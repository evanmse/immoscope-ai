"""Ingestion DPE : reprise d'une page coupée et relance d'une archive interrompue."""

import pytest
import requests

from immoscope import datalake
from immoscope.sources import common, dpe


class FakeHTTP:
    """Une page de deux DPE par (département, année) ; `broken` : appels qui échouent."""

    def __init__(self, broken=()):
        self.calls, self.broken = 0, set(broken)

    def get(self, url, params=None, timeout=None):
        self.calls += 1
        if self.calls in self.broken:
            raise requests.exceptions.ChunkedEncodingError("IncompleteRead")
        body = {"total": 2, "results": [{"numero_dpe": "a"}, {"numero_dpe": "b"}], "next": None}
        resp = requests.Response()
        resp.status_code, resp.url = 200, url
        resp.json = lambda: body
        return resp


def test_page_coupee_redemandee(monkeypatch):
    monkeypatch.setattr(common.time, "sleep", lambda s: None)
    http = FakeHTTP(broken={1, 2})
    assert common.get_json(http, "https://x")[1]["total"] == 2
    assert http.calls == 3
    with pytest.raises(requests.exceptions.ChunkedEncodingError):
        common.get_json(FakeHTTP(broken=range(1, 9)), "https://x", attempts=3)


def test_archive_reprend_ou_elle_s_est_arretee(tmp_path, monkeypatch):
    monkeypatch.setenv("DATALAKE_URI", f"file://{tmp_path}")
    monkeypatch.setenv("PILOT_DEPARTMENTS", "75,92")
    monkeypatch.setenv("DPE_ARCHIVE_WORKERS", "1")
    monkeypatch.setattr(common.time, "sleep", lambda s: None)
    # 10 morceaux (2 départements x 5 ans) ; panne durable à partir du 8e appel.
    with pytest.raises(requests.exceptions.ChunkedEncodingError):
        dpe.ingest_archive("2026-12-23", session=FakeHTTP(broken=range(8, 99)))
    assert dpe.archive_version("2026-12-23") is None  # incomplète : jamais utilisée
    http = FakeHTTP()
    out = dpe.ingest_archive("2026-12-23", session=http)
    assert http.calls == 3                            # seuls les morceaux manquants
    assert out == {"version": "2026-12-23", "downloaded": True, "rows": 20}
    man = common.read_manifest("energy", "dpe_archive", "2026-12-23")
    assert len(man["files"]) == 10 and all(datalake.exists(f["path"]) for f in man["files"])
