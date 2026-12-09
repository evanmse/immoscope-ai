import pytest

from immoscope import datalake


@pytest.fixture(autouse=True)
def local_lake(tmp_path, monkeypatch):
    monkeypatch.setenv("DATALAKE_URI", f"file://{tmp_path}")
    return tmp_path


def test_path_follows_convention(local_lake):
    p = datalake.path("raw", "real_estate", "dvf", "2026-12-09", "code_departement=75", "dvf_75_2024.csv.gz")
    assert p == f"file://{local_lake}/data/raw/real_estate/dvf/2026-12-09/code_departement=75/dvf_75_2024.csv.gz"


@pytest.mark.parametrize(
    "args",
    [
        ("bronze", "real_estate", "dvf"),
        ("raw", "Real-Estate", "dvf"),
        ("raw", "real_estate", "dvf", "09/12/2026"),
        ("raw", "real_estate", "dvf", "2026-12-09", "75"),
    ],
)
def test_path_rejects_bad_names(args):
    with pytest.raises(ValueError):
        datalake.path(*args)


def test_rewrite_is_idempotent(local_lake):
    version = datalake.path("raw", "real_estate", "dvf", "2026-12-09")
    target = datalake.path("raw", "real_estate", "dvf", "2026-12-09", filename="a.csv")
    for _ in range(2):
        datalake.delete_prefix(version)
        datalake.write_bytes(target, b"x")
    files = list((local_lake / "data/raw/real_estate/dvf/2026-12-09").iterdir())
    assert [f.name for f in files] == ["a.csv"]
