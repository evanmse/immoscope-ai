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


def test_archive_version_reused_by_backfill(tmp_path, monkeypatch):
    from immoscope.sources import common, dpe

    monkeypatch.setenv("DATALAKE_URI", f"file://{tmp_path}")
    years = dpe.archive_years("2026-12-22")
    assert years == [2021, 2022, 2023, 2024, 2025]
    assert dpe.archive_version("2026-12-22") is None
    common.write_manifest("energy", "dpe_archive", "2026-12-22", source="test", licence="lov2", files=[],
                          years=years)
    assert dpe.archive_version("2026-12-23") == "2026-12-22"   # run suivant : réutilisée
    assert dpe.archive_version("2026-12-20") == "2026-12-22"   # rattrapage : réutilisée aussi
    assert dpe.archive_version("2027-01-02") is None           # nouvelle année close : à refaire
