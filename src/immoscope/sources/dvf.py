"""Ingestion DVF géolocalisées (Etalab) vers la couche raw.

Source : https://files.data.gouv.fr/geo-dvf/latest/csv/<année>/departements/<dep>.csv.gz
Licence : Licence Ouverte 2.0. Données publiées avec un décalage (semestriel) :
la date de mutation est conservée telle quelle, jamais présentée comme actuelle.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from datetime import UTC, datetime

import requests

from immoscope import datalake

BASE_URL = "https://files.data.gouv.fr/geo-dvf/latest/csv"
log = logging.getLogger(__name__)


def departments() -> list[str]:
    """Départements de la région pilote (Île-de-France par défaut)."""
    raw = os.environ.get("PILOT_DEPARTMENTS", "75,77,78,91,92,93,94,95")
    return [d.strip() for d in raw.split(",") if d.strip()]


def years() -> list[int]:
    raw = os.environ.get("DVF_YEARS", "2021,2022,2023,2024,2025")
    return [int(y) for y in raw.split(",") if y.strip()]


def ingest(date_version: str, session: requests.Session | None = None) -> list[str]:
    """Télécharge chaque fichier département × année dans raw/real_estate/dvf/<date_version>/.

    La version du jour est d'abord supprimée : relancer ou rattraper une date
    réécrit ses fichiers au lieu de les dupliquer.
    """
    http = session or requests.Session()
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
            manifest.append({
                "url": url, "path": target, "year": year, "code_departement": dep,
                "bytes": len(resp.content), "sha256": hashlib.sha256(resp.content).hexdigest(),
            })
            log.info("DVF %s %s : %d octets", dep, year, len(resp.content))

    if not written:
        raise RuntimeError("aucun fichier DVF téléchargé : source indisponible ?")
    datalake.write_bytes(
        datalake.path("raw", "real_estate", "dvf", date_version, filename="_manifest.json"),
        json.dumps({
            "source": "geo-dvf (Etalab)", "licence": "Licence Ouverte 2.0",
            "retrieved_at": datetime.now(UTC).isoformat(), "files": manifest,
        }, indent=2).encode(),
    )
    return written
