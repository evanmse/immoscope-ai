"""Chemins et stockage du data lake ImmoScope.

Convention imposée par le sujet :
    data/<layer>/<group>/<dataEntity>/<dateVersion>/<partition>/<fichier>

Le même code écrit en local (file://), sur MinIO (s3://) ou sur GCS (gs://) :
seule la variable DATALAKE_URI change.
"""

from __future__ import annotations

import os
import re
from datetime import date

import fsspec

LAYERS = ("raw", "formatted", "usage")
_NAME = re.compile(r"^[a-z][a-z0-9_]*$")
_PARTITION = re.compile(r"^[a-z][a-z0-9_]*=[A-Za-z0-9_.-]+$")


def _check_name(kind: str, value: str) -> None:
    if not _NAME.match(value):
        raise ValueError(f"{kind} '{value}' : snake_case attendu (a-z, 0-9, _)")


def root() -> str:
    """Racine du data lake, sans '/' final (ex. s3://immoscope-datalake)."""
    return os.environ.get("DATALAKE_URI", "file:///opt/airflow/datalake").rstrip("/")


def path(
    layer: str,
    group: str,
    entity: str,
    date_version: str | date | None = None,
    partition: str | None = None,
    filename: str | None = None,
) -> str:
    """Construit un chemin conforme à la convention du data lake."""
    if layer not in LAYERS:
        raise ValueError(f"couche '{layer}' inconnue, attendu : {LAYERS}")
    _check_name("groupe", group)
    _check_name("entité", entity)
    parts = [root(), "data", layer, group, entity]
    if date_version is not None:
        dv = date_version.isoformat() if isinstance(date_version, date) else date_version
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", dv):
            raise ValueError(f"dateVersion '{dv}' : format AAAA-MM-JJ attendu")
        parts.append(dv)
    if partition is not None:
        if not _PARTITION.match(partition):
            raise ValueError(f"partition '{partition}' : format cle=valeur attendu")
        parts.append(partition)
    if filename is not None:
        parts.append(filename)
    return "/".join(parts)


def storage_options(uri: str | None = None) -> dict:
    """Options fsspec selon le schéma (MinIO a besoin de son endpoint)."""
    uri = uri or root()
    if uri.startswith("s3://"):
        endpoint = os.environ.get("S3_ENDPOINT_URL")
        return {"client_kwargs": {"endpoint_url": endpoint}} if endpoint else {}
    return {}


def filesystem(uri: str | None = None):
    """Renvoie (fs, chemin) pour l'URI donnée."""
    uri = uri or root()
    return fsspec.core.url_to_fs(uri, **storage_options(uri))


def write_bytes(uri: str, data: bytes) -> None:
    """Écrit (ou écrase) un objet : relancer une date ne crée pas de doublon."""
    fs, p = filesystem(uri)
    parent = p.rsplit("/", 1)[0]
    if parent:
        fs.makedirs(parent, exist_ok=True)
    with fs.open(p, "wb") as f:
        f.write(data)


def delete_prefix(uri: str) -> None:
    """Supprime un dossier de version avant réécriture (idempotence)."""
    fs, p = filesystem(uri)
    if fs.exists(p):
        fs.rm(p, recursive=True)
