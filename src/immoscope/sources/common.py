"""Outils partagés par les jobs d'ingestion : session HTTP polie et manifeste."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, datetime

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from immoscope import datalake

USER_AGENT = "ImmoScope-AI/1.0 (projet etudiant Big Data; https://github.com/evanmse/immoscope-ai)"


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
