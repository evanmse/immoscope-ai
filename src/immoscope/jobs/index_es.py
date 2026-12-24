"""Couche usage -> Elasticsearch.

Chaque entité est écrite dans un index versionné (`immoscope-communes-2026-12-09`)
puis l'alias stable (`immoscope-communes`) bascule dessus en une seule opération :
relancer une date réécrit son index, l'application et Kibana ne voient jamais
un index à moitié rempli. Les deux dernières versions sont gardées.
"""

from __future__ import annotations

import logging
import math
import os
from datetime import date, datetime

import numpy as np
import pandas as pd

from immoscope import datalake
from immoscope.sources.common import read_manifest
from immoscope.sources.dpe import archive_version

log = logging.getLogger(__name__)
KEEP_VERSIONS = 2

GEO = {"location": {"type": "geo_point"}}
KW = {"type": "keyword"}
NAME = {"type": "keyword", "fields": {"text": {"type": "text", "analyzer": "french"}}}
DATE = {"type": "date"}

ENTITIES = {
    "communes": {
        "source": ("real_estate", "opportunity_scores"),
        "id": lambda r: f"{r['code_insee']}-{r['type_local']}",
        "mapping": {"code_insee": KW, "nom_commune": NAME, "code_departement": KW, "type_local": KW,
                    "fiabilite": KW, "statut": KW, "loyer_precision": KW, "gare_proche": NAME,
                    "risques": KW, "date_reference_ventes": DATE, "penalites": {"type": "object"}, **GEO},
    },
    "ventes": {
        "source": ("real_estate", "price_predictions"),
        "id": lambda r: f"{r['id_mutation']}-{r['type_local']}",
        "mapping": {"id_mutation": KW, "code_insee": KW, "nom_commune": NAME, "code_departement": KW,
                    "type_local": KW, "date_mutation_utc": DATE, **GEO},
    },
    "prix-historique": {
        "source": ("real_estate", "price_history"),
        "id": lambda r: f"{r['code_insee']}-{r['type_local']}-{r['annee']}",
        "mapping": {"code_insee": KW, "nom_commune": NAME, "code_departement": KW, "type_local": KW,
                    # keyword : Kibana affiche « 2021 » et non « 2,021 » ; le _source reste un entier.
                    "annee": KW, "date_annee": DATE},
    },
    "dpe-quotidien": {
        "source": ("energy", "dpe_daily"),
        "id": lambda r: f"{r['date']}-{r['code_insee']}-{r['etiquette_dpe']}-{r['type_batiment']}",
        "mapping": {"date": DATE, "code_insee": KW, "nom_commune": NAME, "code_departement": KW,
                    "etiquette_dpe": KW, "type_batiment": KW, "nb_dpe": {"type": "integer"}, **GEO},
    },
    "valeur-verte": {
        "source": ("real_estate", "green_value"),
        "id": lambda r: f"{r['code_departement']}-{r['type_local']}-{r['etiquette_dpe']}",
        "mapping": {"code_departement": KW, "type_local": KW, "etiquette_dpe": KW, "perimetre": KW,
                    "nb_ventes": {"type": "integer"}},
    },
}

SOURCES = [
    # (id, groupe, entité, nom, producteur, fréquence, url)
    ("dvf", "real_estate", "dvf", "Demandes de valeurs foncières géolocalisées", "DGFiP / Etalab",
     "semestrielle", "https://files.data.gouv.fr/geo-dvf/"),
    ("dpe", "energy", "dpe", "Diagnostics de performance énergétique (logements existants)", "ADEME",
     "hebdomadaire", "https://data.ademe.fr/datasets/dpe03existant"),
    ("loyers", "real_estate", "rents", "Carte des loyers 2025", "Ministère du Logement / ANIL",
     "annuelle", "https://www.data.gouv.fr/datasets/carte-des-loyers-indicateurs-de-loyers-dannonce-par-commune-en-2025"),
    ("insee", "territory", "insee", "Comparateur de territoires (catalogue Melodi)", "INSEE",
     "annuelle", "https://www.insee.fr/fr/statistiques/2521169"),
    ("communes", "territory", "communes", "Découpage administratif", "IGN / Etalab (geo.api.gouv.fr)",
     "annuelle", "https://geo.api.gouv.fr/decoupage-administratif"),
    ("gares", "mobility", "stations", "Emplacement des gares et stations", "Île-de-France Mobilités",
     "mensuelle", "https://data.iledefrance-mobilites.fr/explore/dataset/emplacement-des-gares-idf/"),
    ("risques", "territory", "risks", "Risques recensés par commune (GASPAR)", "Géorisques (MTE / BRGM)",
     "mensuelle", "https://georisques.gouv.fr/doc-api"),
]


def client():
    from elasticsearch import Elasticsearch

    from immoscope.es_auth import basic_auth

    return Elasticsearch(os.environ.get("ELASTICSEARCH_URL", "http://elasticsearch:9200"), request_timeout=120,
                         basic_auth=basic_auth())


def _clean(value):
    if value is None:
        return None
    if isinstance(value, float | np.floating):
        return None if math.isnan(value) or math.isinf(value) else float(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, pd.Timestamp | datetime):
        return None if pd.isna(value) else value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, np.ndarray | list | tuple):
        return [_clean(v) for v in value]
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if value is pd.NaT:
        return None
    return value


def to_docs(df: pd.DataFrame):
    for rec in df.to_dict("records"):
        doc = {k: _clean(v) for k, v in rec.items()}
        if doc.get("latitude") is not None and doc.get("longitude") is not None:
            doc["location"] = {"lat": doc["latitude"], "lon": doc["longitude"]}
        yield doc


def publish(es, entity: str, dv: str, df: pd.DataFrame, mapping: dict, make_id) -> int:
    from elasticsearch import helpers

    alias = f"immoscope-{entity}"
    index = f"{alias}-{dv}"
    if es.indices.exists(index=index):
        es.indices.delete(index=index)
    es.indices.create(index=index, settings={"number_of_shards": 1, "number_of_replicas": 0,
                                             "refresh_interval": "-1"},
                      mappings={"dynamic_templates": [{"strings": {"match_mapping_type": "string",
                                                                    "mapping": KW}}],
                                "properties": mapping})
    actions = ({"_index": index, "_id": make_id(doc), "_source": doc} for doc in to_docs(df))
    ok, errors = helpers.bulk(es, actions, chunk_size=2000, raise_on_error=False, stats_only=False)
    if errors:
        raise RuntimeError(f"{index} : {len(errors)} documents rejetés, ex. {errors[0]}")
    es.indices.put_settings(index=index, settings={"refresh_interval": "1s"})
    es.indices.refresh(index=index)
    count = es.count(index=index)["count"]
    if count != len(df):
        raise RuntimeError(f"{index} : {count} documents indexés sur {len(df)}")

    current = list(es.indices.get_alias(name=alias).keys()) if es.indices.exists_alias(name=alias) else []
    newer = [i for i in current if i[-10:] > dv]
    if newer:
        # Rattrapage d'une date passée : son index est réécrit, mais l'alias reste sur la version
        # la plus récente (l'application ne doit pas revenir en arrière).
        log.info("%s : rattrapage de %s, alias conservé sur %s", alias, dv, newer[0])
    else:
        es.indices.update_aliases(actions=[
            *({"remove": {"index": i, "alias": alias}} for i in current if i != index),
            {"add": {"index": index, "alias": alias}},
        ])
    versions = sorted(es.indices.get(index=f"{alias}-*").keys())
    for old in versions[:-KEEP_VERSIONS]:
        if old != index:
            es.indices.delete(index=old)
    log.info("%s -> %s : %d documents", alias, index, count)
    return count


def _sales_period(dv: str) -> tuple[str, str, int]:
    dates = datalake.read_parquet(datalake.path("formatted", "real_estate", "transactions", dv),
                                  columns=["date_mutation_utc"])["date_mutation_utc"]
    return str(dates.min().date()), str(dates.max().date()), int(len(dates))


def build_meta(dv: str, frames: dict[str, pd.DataFrame], model: dict) -> dict:
    sources = []
    for sid, group, entity, nom, prod, freq, url in SOURCES:
        man = read_manifest(group, entity, dv)
        licence = {"lov2": "Licence Ouverte 2.0", "odc-odbl": "ODbL"}.get(man.get("licence"), man.get("licence"))
        entry = {"id": sid, "nom": nom, "producteur": prod, "licence": licence, "url": url,
                 "frequence": freq, "collecte": man.get("retrieved_at"),
                 "fichiers": len(man.get("files", [])),
                 "octets": sum(f.get("bytes", 0) for f in man.get("files", []))}
        if sid == "dvf":
            start, end, n = _sales_period(dv)
            entry.update(periode=f"{start} → {end}", volume=n)
        elif sid == "dpe":
            w = man.get("window", {})
            entry.update(periode=f"{w.get('start')} → {w.get('end')}", volume=man.get("rows"),
                         mise_a_jour_source=man.get("dataset_updated_at"))
            av = archive_version(dv)
            if av:  # archive des années closes, téléchargée une fois et réutilisée
                arch = read_manifest("energy", "dpe_archive", av)
                entry.update(archive_annees=arch.get("years"), archive_volume=arch.get("rows"),
                             archive_collecte=arch.get("retrieved_at"))
        elif sid == "loyers":
            entry.update(periode="millésime 2025 (annonces 2024)", volume=None)
        else:
            files = man.get("files", [])
            rows = sum(f.get("rows", f.get("communes", 0)) for f in files) or None
            if sid == "communes":
                rows = int(frames["communes"]["code_insee"].nunique())
            entry.update(periode=f"collecte du {dv}", volume=rows)
        sources.append(entry)

    green = frames["valeur-verte"]
    summary_uri = datalake.path("usage", "real_estate", "green_value", dv, filename="_summary.json")
    appariement = datalake.read_json(summary_uri) if datalake.exists(summary_uri) else None
    idf = green[green["perimetre"] == "Île-de-France"].sort_values(["type_local", "etiquette_dpe"])
    communes = frames["communes"]
    dpe = frames["dpe-quotidien"]
    sales = frames["ventes"]
    scored = communes[communes["immoscore"].notna()]
    return {
        "date_version": dv,
        "region": os.environ.get("PILOT_REGION_NAME", "Île-de-France"),
        "departements": sorted(communes["code_departement"].dropna().unique().tolist()),
        "sources": sources,
        "modele": model,
        # Rapprochement vente DVF x DPE du logement, et écart de prix par étiquette (« valeur verte »).
        "appariement": appariement,
        "valeur_verte": [{k: _clean(v) for k, v in r.items()} for r in idf[
            ["type_local", "etiquette_dpe", "nb_ventes", "ecart_prix_median_pct", "prix_m2_median"]
        ].to_dict("records")],
        "stats": {
            "nb_communes": int(communes["code_insee"].nunique()),
            "nb_communes_notees": int(scored["code_insee"].nunique()),
            "nb_ventes_12m": int(communes["nb_ventes_12m"].sum()),
            "nb_dpe_12m": int(dpe["nb_dpe"].sum()),
            "dernier_dpe": str(pd.to_datetime(dpe["date"]).max().date()),
            "derniere_vente": str(pd.to_datetime(communes["date_reference_ventes"]).max().date()),
            # Médiane des ventes réelles des 12 derniers mois (pas la médiane des médianes
            # communales, qui donnerait autant de poids à un village qu'à Paris).
            "prix_m2_median_region": {
                t: _clean(round(g["prix_m2"].median())) for t, g in sales.groupby("type_local")
            },
        },
        "indexe_le": datetime.now().astimezone().isoformat(),
    }


def run(date_version: str) -> dict:
    es = client()
    frames, counts = {}, {}
    for entity, spec in ENTITIES.items():
        group, name = spec["source"]
        df = datalake.read_parquet(datalake.path("usage", group, name, date_version))
        if entity == "prix-historique":
            df["date_annee"] = pd.to_datetime(df["annee"].astype(str) + "-07-01")
        frames[entity] = df
        counts[entity] = publish(es, entity, date_version, df, spec["mapping"], spec["id"])

    metrics = datalake.read_json(datalake.path("usage", "real_estate", "price_model", date_version,
                                               filename="metrics.json"))
    es.index(index="immoscope-modele", id=date_version, document={**metrics, "date": date_version},
             refresh=True)
    meta = build_meta(date_version, frames, metrics)
    es.index(index="immoscope-meta", id=date_version, document=meta, refresh=True)
    try:
        latest = es.get(index="immoscope-meta", id="current")["_source"]["date_version"]
    except Exception:  # noqa: BLE001 - premier run : pas encore de version courante
        latest = ""
    if date_version >= latest:
        es.index(index="immoscope-meta", id="current", document=meta, refresh=True)
    else:
        log.info("rattrapage de %s : la version courante reste %s", date_version, latest)
    return counts
