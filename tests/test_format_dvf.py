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
    from pyspark.sql import functions as F

    df = spark.createDataFrame(data, COLUMNS)
    for col in ("adresse_numero", "adresse_suffixe", "adresse_nom_voie"):
        df = df.withColumn(col, F.lit(None).cast("string"))
    return df


def test_price_per_m2_only_for_single_home_sales(spark):
    df = transform(rows(spark, [
        # vente d'un appartement seul : prix au m² calculé
        ("A", "2024-01-04", "Vente", "300000", "75020", "75120", "Paris 20e", "75", "p1",
         "Appartement", "50", "2", "2.4", "48.8"),
        # appartement + cave : prix au m² calculé sur la ligne de l'appartement
        ("B", "2024-02-01", "Vente", "500000", "75011", "75111", "Paris 11e", "75", "p2",
         "Appartement", "50", "3", "2.4", "48.8"),
        ("B", "2024-02-01", "Vente", "500000", "75011", "75111", "Paris 11e", "75", "p2",
         "Dépendance", None, None, "2.4", "48.8"),
        # appartement + local commercial : pas de prix au m²
        ("D", "2024-05-01", "Vente", "900000", "75003", "75103", "Paris 3e", "75", "p4",
         "Appartement", "70", "3", "2.3", "48.8"),
        ("D", "2024-05-01", "Vente", "900000", "75003", "75103", "Paris 3e", "75", "p4",
         "Local industriel. commercial ou assimilé", "40", None, "2.3", "48.8"),
    ]))
    prices = {
        (r["id_mutation"], r["type_local"]): r["prix_m2"]
        for r in df.select("id_mutation", "type_local", "prix_m2").collect()
    }
    assert prices[("A", "Appartement")] == 6000.0
    assert prices[("B", "Appartement")] == 10000.0
    assert prices[("B", "Dépendance")] is None
    assert prices[("D", "Appartement")] is None


def test_quality_rejects_negative_price(spark):
    df = transform(rows(spark, [
        ("C", "2024-03-01", "Vente", "-1", "75001", "75101", "Paris 1er", "75", "p3",
         "Maison", "80", "4", "2.3", "48.8"),
    ]))
    with pytest.raises(quality.DataQualityError):
        quality.check_transactions(df)
