"""Source de référence indisponible : reprise de la dernière version, sans masquer sa date."""

import json
from datetime import UTC, datetime, timedelta

import pytest
import requests

from immoscope import datalake
from immoscope.sources import common, reference


@pytest.fixture
def lake(tmp_path, monkeypatch):
    monkeypatch.setenv("DATALAKE_URI", f"file://{tmp_path}")
    sent = []
    monkeypatch.setattr(common.alerts, "send", lambda **kw: sent.append(kw))
    return sent


def store(dv: str, content: bytes, days_old: int = 1) -> str:
    target = datalake.path("raw", "territory", "risks", dv, filename="gaspar_risques.json")
    datalake.write_bytes(target, content)
    common.write_manifest("territory", "risks", dv, source="Géorisques", licence="lov2",
                          files=[common.file_entry("https://x", target, content)])
    man = common.read_manifest("territory", "risks", dv)
    man["retrieved_at"] = (datetime.now(UTC) - timedelta(days=days_old)).isoformat()
    datalake.write_json(datalake.path("raw", "territory", "risks", dv, filename="_manifest.json"), man)
    return man["retrieved_at"]


class Maintenance:
    """Géorisques fermé : redirection vers une page HTML, donc pas de JSON."""

    def get(self, url, **kw):
        resp = requests.Response()
        resp.status_code, resp._content = 200, b"<html>Service temporairement indisponible</html>"
        return resp


def test_reprend_la_derniere_version(lake, monkeypatch):
    monkeypatch.setattr(reference, "_commune_codes", lambda dv: ["93008"])
    collected = store("2026-12-23", b"[1]")
    paths = reference.ingest_risks("2026-12-24", session=Maintenance())
    assert paths[0].endswith("risks/2026-12-24/gaspar_risques.json") and datalake.exists(paths[0])
    man = common.read_manifest("territory", "risks", "2026-12-24")
    assert man["retrieved_at"] == collected and man["reprise_de"] == "2026-12-23"
    assert len(lake) == 1 and lake[0]["priority"] == "low" and collected[:10] in lake[0]["message"]
    # Le lendemain, toujours fermé : l'origine reste la vraie collecte, pas la copie.
    reference.ingest_risks("2026-12-25", session=Maintenance())
    assert common.read_manifest("territory", "risks", "2026-12-25")["reprise_de"] == "2026-12-23"
    assert json.dumps(common.read_manifest("territory", "risks", "2026-12-23")).count("2026-12-24/") == 0


def test_echoue_sans_version_recente(lake, monkeypatch):
    monkeypatch.setattr(reference, "_commune_codes", lambda dv: ["93008"])
    with pytest.raises(requests.exceptions.RequestException):
        reference.ingest_risks("2026-12-24", session=Maintenance())
    store("2026-10-01", b"[1]", days_old=60)
    with pytest.raises(requests.exceptions.RequestException):
        reference.ingest_risks("2026-12-24", session=Maintenance())
    assert lake == []
