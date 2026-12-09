import pytest

pyspark = pytest.importorskip("pyspark")

from pyspark.sql import SparkSession  # noqa: E402

from immoscope import quality  # noqa: E402
from immoscope.jobs.format_dvf import transform  # noqa: E402

COLUMNS = [
    "id_mutation", "date_mutation", "nature_mutation", "valeur_fonciere", "code_postal",
    "code_commune", "nom_commune", "code_departement", "id_parcelle", "type_local",
    "surface_reelle_bati", "nombre_pieces_principales", "longitude", "latitude",
]


@pytest.fixture(scope="module")
def spark():
    s = SparkSession.builder.master("local[1]").config("spark.sql.session.timeZone", "UTC").getOrCreate()
    yield s
    s.stop()


def rows(spark, data):
    return spark.createDataFrame(data, COLUMNS)


def test_price_per_m2_only_for_single_home_sales(spark):
    df = transform(rows(spark, [
        # vente d'un appartement seul : prix au m² calculé
        ("A", "2024-01-04", "Vente", "300000", "75020", "75120", "Paris 20e", "75", "p1",
         "Appartement", "50", "2", "2.4", "48.8"),
        # vente groupée appartement + dépendance : pas de prix au m²
        ("B", "2024-02-01", "Vente", "500000", "75011", "75111", "Paris 11e", "75", "p2",
         "Appartement", "60", "3", "2.4", "48.8"),
        ("B", "2024-02-01", "Vente", "500000", "75011", "75111", "Paris 11e", "75", "p2",
         "Dépendance", None, None, "2.4", "48.8"),
    ]))
    prices = {r["id_mutation"]: r["prix_m2"] for r in df.select("id_mutation", "prix_m2").collect()}
    assert prices["A"] == 6000.0
    assert prices["B"] is None


def test_quality_rejects_negative_price(spark):
    df = transform(rows(spark, [
        ("C", "2024-03-01", "Vente", "-1", "75001", "75101", "Paris 1er", "75", "p3",
         "Maison", "80", "4", "2.3", "48.8"),
    ]))
    with pytest.raises(quality.DataQualityError):
        quality.check_transactions(df)
