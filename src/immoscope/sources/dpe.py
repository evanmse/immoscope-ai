"""Ingestion des DPE logements existants (ADEME) vers raw/energy/dpe.

Source : API Data Fair de l'ADEME, jeu `dpe03existant` (DPE depuis juillet 2021),
mise à jour hebdomadaire par l'ADEME (suspendue du 15/12/2026 à début janvier 2027).
Licence Ouverte 2.0. Aucune clé d'API.
https://data.ademe.fr/datasets/dpe03existant

Chaque run télécharge une fenêtre glissante (DPE_WINDOW_DAYS, 365 jours par défaut)
qui se termine à la date du run : les nouveaux diagnostics sont repris dès leur
publication, sans intervention. Les pages de l'API sont stockées telles quelles (NDJSON gzip).

Archive (raw/energy/dpe_archive) : les DPE des années civiles terminées, depuis 2021,
servent à retrouver le DPE de chaque logement vendu (les ventes DVF ont plusieurs mois
de retard sur les DPE). Une année close ne change presque plus : l'archive n'est
téléchargée qu'une fois, puis réutilisée par les runs suivants jusqu'au 1er janvier.
"""

from __future__ import annotations

import gzip
import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import requests

from immoscope import datalake
from immoscope.sources.common import (
    departments,
    file_entry,
    get_json,
    http_session,
    read_manifest,
    write_manifest,
)

API = "https://data.ademe.fr/data-fair/api/v1/datasets/dpe03existant"
PAGE_SIZE = 10_000
FIELDS = (
    "numero_dpe", "date_etablissement_dpe", "date_reception_dpe", "date_derniere_modification_dpe",
    "etiquette_dpe", "etiquette_ges", "type_batiment", "annee_construction", "periode_construction",
    "surface_habitable_logement", "nombre_niveau_logement", "conso_5_usages_par_m2_ep",
    "emission_ges_5_usages_par_m2", "cout_total_5_usages", "type_energie_principale_chauffage",
    "code_insee_ban", "code_postal_ban", "nom_commune_ban", "code_departement_ban",
    # Adresse BAN géocodée : clé du rapprochement avec les ventes DVF.
    "numero_voie_ban", "nom_rue_ban", "identifiant_ban", "score_ban", "_geopoint",
)
FIRST_YEAR = 2021  # premier millésime du jeu dpe03existant (nouvelle méthode, juillet 2021)
log = logging.getLogger(__name__)


def window(date_version: str) -> tuple[str, str]:
    days = int(os.environ.get("DPE_WINDOW_DAYS", "365"))
    end = date.fromisoformat(date_version)
    return (end - timedelta(days=days)).isoformat(), end.isoformat()


def _query(dep: str, start: str, end: str) -> dict:
    return {
        "size": PAGE_SIZE,
        "select": ",".join(FIELDS),
        "qs": f'code_departement_ban:"{dep}" AND date_etablissement_dpe:[{start} TO {end}]',
    }


def _ingest_chunk(http: requests.Session, entity: str, date_version: str, dep: str,
                  start: str, end: str, tag: str) -> list[dict]:
    files, url, params, page = [], f"{API}/lines", _query(dep, start, end), 0
    total = None
    while url:
        page_url, body = get_json(http, url, params)
        total = body.get("total", total)
        results = body.get("results", [])
        if not results:
            break
        page += 1
        content = gzip.compress("\n".join(json.dumps(r, ensure_ascii=False) for r in results).encode())
        target = datalake.path("raw", "energy", entity, date_version,
                               partition=f"code_departement={dep}", filename=f"dpe_{tag}_{page:04d}.json.gz")
        datalake.write_bytes(target, content)
        files.append(file_entry(page_url, target, content, code_departement=dep, rows=len(results)))
        # Le lien `next` porte le curseur de pagination (paramètre `after`).
        url, params = body.get("next"), None
    log.info("DPE %s %s : %s lignes annoncées, %d pages", entity, tag, total, page)
    return files


def _ingest_department(http: requests.Session, date_version: str, dep: str,
                       start: str, end: str) -> list[dict]:
    return _ingest_chunk(http, "dpe", date_version, dep, start, end, dep)


def ingest(date_version: str, session: requests.Session | None = None) -> list[str]:
    http = session or http_session()
    version_dir = datalake.path("raw", "energy", "dpe", date_version)
    datalake.delete_prefix(version_dir)
    start, end = window(date_version)

    meta = http.get(API, timeout=60)
    meta.raise_for_status()
    info = meta.json()

    workers = int(os.environ.get("DPE_WORKERS", "3"))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        # Une session par département : requests.Session n'est pas garantie thread-safe.
        chunks = list(pool.map(
            lambda d: _ingest_department(session or http_session(), date_version, d, start, end),
            departments(),
        ))
    files = [f for chunk in chunks for f in chunk]
    if not files:
        raise RuntimeError(f"aucun DPE entre {start} et {end} : API ADEME indisponible ?")
    write_manifest(
        "energy", "dpe", date_version, source="ADEME - DPE logements existants (dpe03existant)",
        licence="Licence Ouverte 2.0", files=files, window={"start": start, "end": end},
        dataset_updated_at=info.get("dataUpdatedAt"), dataset_total=info.get("count"),
        rows=sum(f["rows"] for f in files),
    )
    return [f["path"] for f in files]


# ------------------------------------------------------------------ archive


def archive_years(date_version: str) -> list[int]:
    """Années civiles closes à la date du run, depuis le premier millésime."""
    return list(range(FIRST_YEAR, date.fromisoformat(date_version).year))


def archive_version(date_version: str) -> str | None:
    """Version d'archive qui couvre toutes les années closes de la date du run.

    De préférence la plus récente antérieure ou égale à la date ; sinon (rattrapage d'une date
    passée après le premier téléchargement) la plus ancienne postérieure : les années closes ne
    dépendent pas de la date du run, inutile de les retélécharger.
    """
    needed = set(archive_years(date_version))
    versions = datalake.list_versions("raw", "energy", "dpe_archive")
    before = [v for v in reversed(versions) if v <= date_version]
    after = [v for v in versions if v > date_version]
    for dv in before + after:
        try:
            man = read_manifest("energy", "dpe_archive", dv)
        except FileNotFoundError:
            continue  # téléchargement interrompu : pas de manifeste, version ignorée
        if needed <= set(man.get("years", [])):
            return dv
    return None


def _ingest_archive_chunk(http: requests.Session, date_version: str, dep: str, year: int) -> list[dict]:
    """Un département et une année. Un témoin est écrit à la fin : une relance saute ce qui est déjà complet."""
    version_dir = datalake.path("raw", "energy", "dpe_archive", date_version)
    marker = f"{version_dir}/_chunks/{dep}_{year}.json"
    if datalake.exists(marker):
        return datalake.read_json(marker)
    fs, folder = datalake.filesystem(f"{version_dir}/code_departement={dep}")
    for leftover in fs.glob(f"{folder}/dpe_{dep}_{year}_*.json.gz"):  # pages d'un essai interrompu
        fs.rm(leftover)
    files = _ingest_chunk(http, "dpe_archive", date_version, dep, f"{year}-01-01", f"{year}-12-31", f"{dep}_{year}")
    datalake.write_json(marker, files)
    return files


def ingest_archive(date_version: str, session: requests.Session | None = None) -> dict:
    """Télécharge l'archive des années closes, sauf si une version complète existe déjà.

    Environ 3 millions de DPE au débit limité par l'API : une relance reprend où l'essai
    précédent s'est arrêté, département par département et année par année.
    """
    existing = archive_version(date_version)
    if existing:
        log.info("archive DPE %s réutilisée (années %s)", existing, archive_years(date_version))
        return {"version": existing, "downloaded": False}
    years = archive_years(date_version)
    chunks = [(dep, y) for dep in departments() for y in years]
    workers = int(os.environ.get("DPE_ARCHIVE_WORKERS", "4"))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        parts = list(pool.map(
            lambda c: _ingest_archive_chunk(session or http_session(), date_version, *c), chunks,
        ))
    files = [f for part in parts for f in part]
    if not files:
        raise RuntimeError("archive DPE vide : API ADEME indisponible ?")
    # Le manifeste est écrit en dernier : sans lui, la version est considérée incomplète.
    write_manifest(
        "energy", "dpe_archive", date_version, source="ADEME - DPE logements existants (dpe03existant)",
        licence="Licence Ouverte 2.0", files=files, years=years, rows=sum(f["rows"] for f in files),
    )
    return {"version": date_version, "downloaded": True, "rows": sum(f["rows"] for f in files)}
