import pytest

pyspark = pytest.importorskip("pyspark")

from pyspark.sql import SparkSession  # noqa: E402

from immoscope import quality  # noqa: E402
from immoscope.jobs.combine import haversine_km  # noqa: E402
from immoscope.jobs.format_dpe import transform as transform_dpe  # noqa: E402
from immoscope.jobs.format_reference import transform_rents, transform_risks  # noqa: E402


@pytest.fixture(scope="module")
def spark():
    s = SparkSession.builder.master("local[1]").config("spark.sql.session.timeZone", "UTC").getOrCreate()
    yield s
    s.stop()


def test_rents_french_decimals_and_codes(spark):
    df = spark.createDataFrame(
        [("1", "5066", "La Haute-Beaume", "05", "9,75", "7,57", "12,56", "maille", "0", "484", "0,77",
          "appartement")],
        ["id_zone", "INSEE_C", "LIBGEO", "DEP", "loypredm2", "lwr.IPm2", "upr.IPm2", "TYPPRED", "nbobs_com",
         "nbobs_mail", "R2_adj", "type_bien"],
    )
    row = transform_rents(df).first()
    assert row["code_insee"] == "05066"
    assert row["loyer_m2"] == 9.75 and row["loyer_m2_haut"] == 12.56
    assert row["niveau_prediction"] == "maille"


def test_dpe_keeps_latest_version_and_flags_passoires(spark):
    cols = ["numero_dpe", "date_etablissement_dpe", "date_reception_dpe", "date_derniere_modification_dpe",
            "etiquette_dpe", "etiquette_ges", "type_batiment", "annee_construction", "periode_construction",
            "surface_habitable_logement", "nombre_niveau_logement", "conso_5_usages_par_m2_ep",
            "emission_ges_5_usages_par_m2", "cout_total_5_usages", "type_energie_principale_chauffage",
            "code_insee_ban", "code_postal_ban", "nom_commune_ban", "code_departement_ban"]
    base = ["2025-01-02", "2025-01-02", "2025-01-02", "E", "C", "appartement", 1960.0, "1948-1974", 40.0, 1.0,
            300.0, 20.0, 900.0, "Gaz", "93066", "93200", "Saint-Denis", "93"]
    newer = list(base)
    newer[2], newer[3] = "2025-03-01", "G"
    rows = [
        ["X1", *base],
        ["X1", newer[0], newer[1], newer[2], newer[3], *newer[4:]],
        ["X2", *base[:3], "Z", *base[4:]],  # étiquette invalide : écartée
    ]
    out = transform_dpe(spark.createDataFrame(rows, cols)).collect()
    assert len(out) == 1
    assert out[0]["etiquette_dpe"] == "G" and out[0]["passoire_thermique"] is True


def test_risks_families_and_flags(spark):
    df = spark.createDataFrame(
        [("77288", [("11", "Inondation"), ("112", "Crue lente"), ("12", "Mouvement de terrain")]),
         ("75056", [("24", "Transport de marchandises dangereuses")])],
        "code_insee string, risques_detail array<struct<num_risque:string,libelle_risque_long:string>>",
    )
    rows = {r["code_insee"]: r for r in transform_risks(df).collect()}
    assert rows["77288"]["nb_risques"] == 2
    assert rows["77288"]["risque_inondation"] and not rows["77288"]["risque_technologique"]
    assert rows["75056"]["risque_technologique"]


def test_generic_quality_check_rejects_duplicates(spark):
    df = spark.createDataFrame([("a", 1.0), ("a", 2.0)], ["k", "v"])
    with pytest.raises(quality.DataQualityError):
        quality.check_table(df, "t", key=["k"])


def test_haversine_paris_to_saint_denis(spark):
    from pyspark.sql import functions as F

    df = spark.createDataFrame([(48.8566, 2.3522, 48.9362, 2.3574)], ["a", "b", "c", "d"])
    km = df.select(haversine_km(F.col("a"), F.col("b"), F.col("c"), F.col("d")).alias("km")).first()["km"]
    assert 8.5 < km < 9.5
