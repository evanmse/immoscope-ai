"""Ingestion des DPE logements existants (ADEME) vers raw/energy/dpe.

Source : API Data Fair de l'ADEME, jeu `dpe03existant` (DPE depuis juillet 2021),
mise à jour quotidienne par l'ADEME. Licence Ouverte 2.0. Aucune clé d'API.
https://data.ademe.fr/datasets/dpe03existant

Chaque run télécharge une fenêtre glissante (DPE_WINDOW_DAYS, 365 jours par défaut)
qui se termine à la date du run : le tableau de bord suit ainsi, jour après jour,
les nouveaux diagnostics. Les pages de l'API sont stockées telles quelles (NDJSON gzip).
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
from immoscope.sources.common import departments, file_entry, http_session, write_manifest

API = "https://data.ademe.fr/data-fair/api/v1/datasets/dpe03existant"
PAGE_SIZE = 10_000
FIELDS = (
    "numero_dpe", "date_etablissement_dpe", "date_reception_dpe", "date_derniere_modification_dpe",
    "etiquette_dpe", "etiquette_ges", "type_batiment", "annee_construction", "periode_construction",
    "surface_habitable_logement", "nombre_niveau_logement", "conso_5_usages_par_m2_ep",
    "emission_ges_5_usages_par_m2", "cout_total_5_usages", "type_energie_principale_chauffage",
    "code_insee_ban", "code_postal_ban", "nom_commune_ban", "code_departement_ban",
)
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


def _ingest_department(http: requests.Session, date_version: str, dep: str,
                       start: str, end: str) -> list[dict]:
    files, url, params, page = [], f"{API}/lines", _query(dep, start, end), 0
    total = None
    while url:
        resp = http.get(url, params=params, timeout=180)
        resp.raise_for_status()
        body = resp.json()
        total = body.get("total", total)
        results = body.get("results", [])
        if not results:
            break
        page += 1
        content = gzip.compress("\n".join(json.dumps(r, ensure_ascii=False) for r in results).encode())
        target = datalake.path("raw", "energy", "dpe", date_version,
                               partition=f"code_departement={dep}", filename=f"dpe_{dep}_{page:04d}.json.gz")
        datalake.write_bytes(target, content)
        files.append(file_entry(resp.url, target, content, code_departement=dep, rows=len(results)))
        # Le lien `next` porte le curseur de pagination (paramètre `after`).
        url, params = body.get("next"), None
    log.info("DPE %s : %s lignes annoncées, %d pages", dep, total, page)
    return files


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
