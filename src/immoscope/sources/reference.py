"""Ingestion des sources de référence (rafraîchies au plus une fois par an).

- Carte des loyers 2025 (ministère du Logement / ANIL) : ressources découvertes via
  l'API REST de data.gouv.fr, puis CSV téléchargés tels quels.
- INSEE, comparateur de territoires (catalogue Melodi) : population, niveau de vie,
  logements vacants, emplois. ZIP décompressé et regzippé pour que Spark le lise.
- API Découpage administratif (geo.api.gouv.fr) : communes, arrondissements, centres.
- IDF Mobilités : emplacement des gares et stations (API Opendatasoft).
- Géorisques : risques recensés par commune (API GASPAR), par lots de codes INSEE.

Toutes sont sous Licence Ouverte 2.0 (ou ODbL pour IDF Mobilités) et sans clé d'API.
Si un site est indisponible (Géorisques ferme par exemple pendant les fêtes), la dernière
version collectée est reprise, avec sa vraie date de collecte.
"""

from __future__ import annotations

import gzip
import io
import json
import logging
import zipfile

import requests

from immoscope import datalake
from immoscope.sources.common import (
    departments,
    file_entry,
    http_session,
    reuse_if_unavailable,
    write_manifest,
)

log = logging.getLogger(__name__)

DATAGOUV_API = "https://www.data.gouv.fr/api/1/datasets"
RENTS_DATASET = "carte-des-loyers-indicateurs-de-loyers-dannonce-par-commune-en-2025"
# Ressource data.gouv -> type de bien normalisé
RENT_RESOURCES = {
    "pred-app-mef-dhup": "appartement",
    "pred-app12-mef-dhup": "appartement_1_2_pieces",
    "pred-app3-mef-dhup": "appartement_3_pieces_plus",
    "pred-mai-mef-dhup": "maison",
}
INSEE_URL = "https://www.insee.fr/fr/statistiques/fichier/2521169/comparateur_csv.zip"
GEO_API = "https://geo.api.gouv.fr/communes"
STATIONS_URL = ("https://data.iledefrance-mobilites.fr/api/explore/v2.1/catalog/datasets/"
                "emplacement-des-gares-idf/exports/json")
GEORISQUES_URL = "https://georisques.gouv.fr/api/v1/gaspar/risques"


def _get(http: requests.Session, url: str, **kw) -> requests.Response:
    resp = http.get(url, timeout=kw.pop("timeout", 180), **kw)
    resp.raise_for_status()
    return resp


@reuse_if_unavailable("real_estate", "rents")
def ingest_rents(date_version: str, session: requests.Session | None = None) -> list[str]:
    http = session or http_session()
    datalake.delete_prefix(datalake.path("raw", "real_estate", "rents", date_version))
    dataset = _get(http, f"{DATAGOUV_API}/{RENTS_DATASET}/").json()
    files = []
    for res in dataset["resources"]:
        name = res["url"].rsplit("/", 1)[-1].removesuffix(".csv")
        kind = RENT_RESOURCES.get(name)
        if kind is None:
            continue
        content = _get(http, res["url"]).content
        target = datalake.path("raw", "real_estate", "rents", date_version,
                               partition=f"type_bien={kind}", filename=f"{name}.csv")
        datalake.write_bytes(target, content)
        files.append(file_entry(res["url"], target, content, type_bien=kind,
                                last_modified=res.get("last_modified")))
    if len(files) != len(RENT_RESOURCES):
        raise RuntimeError(f"carte des loyers : {len(files)} fichiers trouvés sur {len(RENT_RESOURCES)}")
    write_manifest("real_estate", "rents", date_version,
                   source="Carte des loyers 2025 (ministère du Logement, ANIL) via data.gouv.fr",
                   licence=dataset.get("license", "lov2"), files=files, millesime=2025,
                   dataset_last_update=dataset.get("last_update"))
    return [f["path"] for f in files]


@reuse_if_unavailable("territory", "insee")
def ingest_insee(date_version: str, session: requests.Session | None = None) -> list[str]:
    http = session or http_session()
    datalake.delete_prefix(datalake.path("raw", "territory", "insee", date_version))
    archive = _get(http, INSEE_URL, timeout=600).content
    files = []
    with zipfile.ZipFile(io.BytesIO(archive)) as zf:
        for member in zf.namelist():
            if not member.endswith(".csv"):
                continue
            content = gzip.compress(zf.read(member), compresslevel=6)
            target = datalake.path("raw", "territory", "insee", date_version, filename=f"{member}.gz")
            datalake.write_bytes(target, content)
            files.append(file_entry(INSEE_URL, target, content, member=member))
    if not files:
        raise RuntimeError("comparateur INSEE : archive sans CSV")
    write_manifest("territory", "insee", date_version,
                   source="INSEE - comparateur de territoires (catalogue Melodi)",
                   licence="Licence Ouverte 2.0", files=files, archive_bytes=len(archive))
    return [f["path"] for f in files]


@reuse_if_unavailable("territory", "communes")
def ingest_communes(date_version: str, session: requests.Session | None = None) -> list[str]:
    http = session or http_session()
    datalake.delete_prefix(datalake.path("raw", "territory", "communes", date_version))
    files = []
    for dep in departments():
        resp = _get(http, GEO_API, params={
            "codeDepartement": dep, "type": "commune-actuelle,arrondissement-municipal",
            "fields": "nom,code,codeDepartement,population,surface,centre,codesPostaux",
            "format": "json",
        })
        content = resp.content
        if not json.loads(content):
            raise RuntimeError(f"geo.api.gouv.fr : aucune commune pour le département {dep}")
        target = datalake.path("raw", "territory", "communes", date_version,
                               partition=f"code_departement={dep}", filename=f"communes_{dep}.json")
        datalake.write_bytes(target, content)
        files.append(file_entry(resp.url, target, content, code_departement=dep))
    write_manifest("territory", "communes", date_version,
                   source="API Découpage administratif (geo.api.gouv.fr)",
                   licence="Licence Ouverte 2.0", files=files)
    return [f["path"] for f in files]


@reuse_if_unavailable("mobility", "stations")
def ingest_stations(date_version: str, session: requests.Session | None = None) -> list[str]:
    http = session or http_session()
    datalake.delete_prefix(datalake.path("raw", "mobility", "stations", date_version))
    resp = _get(http, STATIONS_URL)
    stations = resp.json()
    if len(stations) < 100:
        raise RuntimeError(f"IDF Mobilités : seulement {len(stations)} gares")
    target = datalake.path("raw", "mobility", "stations", date_version, filename="gares_idf.json")
    datalake.write_bytes(target, resp.content)
    write_manifest("mobility", "stations", date_version,
                   source="Île-de-France Mobilités - emplacement des gares et stations",
                   licence="ODbL", files=[file_entry(STATIONS_URL, target, resp.content, rows=len(stations))])
    return [target]


def _commune_codes(date_version: str) -> list[str]:
    """Codes INSEE déjà ingérés par ingest_communes pour la même date (sans Paris 75056 :
    Géorisques le connaît, mais DVF et les loyers raisonnent par arrondissement)."""
    codes = []
    for dep in departments():
        uri = datalake.path("raw", "territory", "communes", date_version,
                            partition=f"code_departement={dep}", filename=f"communes_{dep}.json")
        fs, p = datalake.filesystem(uri)
        with fs.open(p, "rb") as f:
            codes += [c["code"] for c in json.loads(f.read())]
    return codes


@reuse_if_unavailable("territory", "risks")
def ingest_risks(date_version: str, session: requests.Session | None = None, batch: int = 20) -> list[str]:
    http = session or http_session()
    datalake.delete_prefix(datalake.path("raw", "territory", "risks", date_version))
    codes = _commune_codes(date_version)
    # L API accepte 20 codes INSEE par appel au maximum.
    # Paris : risques déclarés au niveau de la commune 75056, recopiés sur les arrondissements.
    if any(c.startswith("751") for c in codes):
        codes.append("75056")
    records = []
    for i in range(0, len(codes), batch):
        chunk = codes[i:i + batch]
        page = 1
        while True:
            body = _get(http, GEORISQUES_URL, params={
                "code_insee": ",".join(chunk), "page": page, "page_size": 100,
            }).json()
            records += body.get("data", [])
            if page >= (body.get("total_pages") or 1):
                break
            page += 1
    if not records:
        raise RuntimeError("Géorisques : aucune commune renvoyée")
    content = json.dumps(records, ensure_ascii=False).encode()
    target = datalake.path("raw", "territory", "risks", date_version, filename="gaspar_risques.json")
    datalake.write_bytes(target, content)
    write_manifest("territory", "risks", date_version, source="Géorisques - API GASPAR (risques par commune)",
                   licence="Licence Ouverte 2.0",
                   files=[file_entry(GEORISQUES_URL, target, content, communes=len(records))])
    return [target]
