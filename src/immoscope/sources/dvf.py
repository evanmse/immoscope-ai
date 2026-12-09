"""Ingestion DVF géolocalisées (Etalab) vers la couche raw.

Source : https://files.data.gouv.fr/geo-dvf/latest/csv/<année>/departements/<dep>.csv.gz
Licence : Licence Ouverte 2.0. Données publiées avec un décalage (semestriel) :
la date de mutation est conservée telle quelle, jamais présentée comme actuelle.
"""

from __future__ import annotations

import logging
import os

import requests

from immoscope import datalake
from immoscope.sources.common import departments, file_entry, http_session, write_manifest

BASE_URL = "https://files.data.gouv.fr/geo-dvf/latest/csv"
log = logging.getLogger(__name__)


def years() -> list[int]:
    raw = os.environ.get("DVF_YEARS", "2021,2022,2023,2024,2025")
    return [int(y) for y in raw.split(",") if y.strip()]


def ingest(date_version: str, session: requests.Session | None = None) -> list[str]:
    """Télécharge chaque fichier département × année dans raw/real_estate/dvf/<date_version>/.

    La version du jour est d'abord supprimée : relancer ou rattraper une date
    réécrit ses fichiers au lieu de les dupliquer.
    """
    http = session or http_session()
    version_dir = datalake.path("raw", "real_estate", "dvf", date_version)
    datalake.delete_prefix(version_dir)

    written, manifest = [], []
    for year in years():
        for dep in departments():
            url = f"{BASE_URL}/{year}/departements/{dep}.csv.gz"
            resp = http.get(url, timeout=120)
            if resp.status_code == 404:
                log.warning("DVF absent : %s", url)
                continue
            resp.raise_for_status()
            target = datalake.path(
                "raw", "real_estate", "dvf", date_version,
                partition=f"code_departement={dep}", filename=f"dvf_{dep}_{year}.csv.gz",
            )
            datalake.write_bytes(target, resp.content)
            written.append(target)
            manifest.append(file_entry(url, target, resp.content, year=year, code_departement=dep))
            log.info("DVF %s %s : %d octets", dep, year, len(resp.content))

    if not written:
        raise RuntimeError("aucun fichier DVF téléchargé : source indisponible ?")
    write_manifest("real_estate", "dvf", date_version, source="geo-dvf (DGFiP, Etalab)",
                   licence="Licence Ouverte 2.0", files=manifest)
    return written
