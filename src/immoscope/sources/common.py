"""Outils partagés par les jobs d'ingestion : session HTTP polie et manifeste."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from datetime import UTC, datetime

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from immoscope import datalake

log = logging.getLogger(__name__)

USER_AGENT = "open-data-etl/1.0"


def http_session(retries: int = 5) -> requests.Session:
    """Session avec reprises exponentielles sur 429/5xx (respect des limites des API)."""
    retry = Retry(
        total=retries, backoff_factor=2, status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",), respect_retry_after_header=True,
    )
    s = requests.Session()
    s.headers["User-Agent"] = USER_AGENT
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.mount("http://", HTTPAdapter(max_retries=retry))
    return s


def get_json(http: requests.Session, url: str, params: dict | None = None, attempts: int = 5) -> tuple[str, dict]:
    """GET JSON avec reprise quand la connexion est coupée pendant la lecture du corps.

    Les reprises de `http_session` couvrent les erreurs HTTP et de connexion, pas une réponse
    interrompue en cours de route (IncompleteRead) : la page est alors redemandée.
    """
    for attempt in range(1, attempts + 1):
        try:
            resp = http.get(url, params=params, timeout=180)
            resp.raise_for_status()
            return resp.url, resp.json()
        except (requests.exceptions.ChunkedEncodingError, requests.exceptions.ConnectionError,
                requests.exceptions.Timeout, requests.exceptions.JSONDecodeError) as e:
            if attempt == attempts:
                raise
            wait = 5 * 2 ** (attempt - 1)
            log.warning("page interrompue (%s), nouvel essai %d/%d dans %d s", type(e).__name__, attempt + 1,
                        attempts, wait)
            time.sleep(wait)
    raise AssertionError("inatteignable")


def departments() -> list[str]:
    """Départements de la région pilote (Île-de-France par défaut)."""
    raw = os.environ.get("PILOT_DEPARTMENTS", "75,77,78,91,92,93,94,95")
    return [d.strip() for d in raw.split(",") if d.strip()]


def file_entry(url: str, target: str, content: bytes, **extra) -> dict:
    return {"url": url, "path": target, "bytes": len(content),
            "sha256": hashlib.sha256(content).hexdigest(), **extra}


def write_manifest(group: str, entity: str, date_version: str, source: str, licence: str,
                   files: list[dict], **extra) -> None:
    """Trace de chaque ingestion : origine, licence, date de collecte, empreintes."""
    datalake.write_bytes(
        datalake.path("raw", group, entity, date_version, filename="_manifest.json"),
        json.dumps({
            "source": source, "licence": licence,
            "retrieved_at": datetime.now(UTC).isoformat(), "files": files, **extra,
        }, indent=2, ensure_ascii=False).encode(),
    )


def read_manifest(group: str, entity: str, date_version: str) -> dict:
    fs, p = datalake.filesystem(datalake.path("raw", group, entity, date_version, filename="_manifest.json"))
    with fs.open(p, "rb") as f:
        return json.loads(f.read())
