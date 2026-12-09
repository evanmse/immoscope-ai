import gzip
import json

import pytest

from immoscope.sources import dvf


class FakeResponse:
    def __init__(self, status_code, content=b""):
        self.status_code = status_code
        self.content = content

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


class FakeSession:
    def __init__(self, missing=()):
        self.missing = set(missing)
        self.urls = []

    def get(self, url, timeout):
        self.urls.append(url)
        if url in self.missing:
            return FakeResponse(404)
        return FakeResponse(200, gzip.compress(b"id_mutation,date_mutation\n1,2024-01-04\n"))


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATALAKE_URI", f"file://{tmp_path}")
    monkeypatch.setenv("PILOT_DEPARTMENTS", "75,92")
    monkeypatch.setenv("DVF_YEARS", "2024")
    return tmp_path


def test_ingest_writes_partitions_and_manifest(env):
    session = FakeSession(missing={f"{dvf.BASE_URL}/2024/departements/92.csv.gz"})
    written = dvf.ingest("2026-12-09", session=session)

    assert len(written) == 1
    base = env / "data/raw/real_estate/dvf/2026-12-09"
    assert (base / "code_departement=75/dvf_75_2024.csv.gz").exists()
    manifest = json.loads((base / "_manifest.json").read_text())
    assert manifest["files"][0]["code_departement"] == "75"


def test_ingest_fails_when_nothing_downloaded():
    session = FakeSession(missing={
        f"{dvf.BASE_URL}/2024/departements/75.csv.gz",
        f"{dvf.BASE_URL}/2024/departements/92.csv.gz",
    })
    with pytest.raises(RuntimeError):
        dvf.ingest("2026-12-09", session=session)
