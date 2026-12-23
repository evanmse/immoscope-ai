from datetime import datetime

import pytest

pyspark = pytest.importorskip("pyspark")

from pyspark.sql import SparkSession  # noqa: E402
from pyspark.sql import functions as F  # noqa: E402

from immoscope.jobs.match_dvf_dpe import match, street_key  # noqa: E402


@pytest.fixture(scope="module")
def spark():
    s = SparkSession.builder.master("local[1]").config("spark.sql.session.timeZone", "UTC").getOrCreate()
    yield s
    s.stop()


@pytest.mark.parametrize("dvf, ban", [
    ("AV DU GAL LECLERC", "Avenue du Général Leclerc"),
    ("RUE DE LA REPUBLIQUE", "Rue de la République"),
    ("BD ST GERMAIN", "Boulevard Saint-Germain"),
    ("ALL DES TILLEULS", "Allée des Tilleuls"),
    ("PL DU MAL FOCH", "Place du Maréchal Foch"),
    ("RUE D ALESIA", "Rue d'Alésia"),
])
def test_street_key_same_on_both_sides(spark, dvf, ban):
    df = spark.createDataFrame([(dvf, ban)], ["dvf", "ban"])
    row = df.select(street_key("dvf").alias("a"), street_key("ban").alias("b")).first()
    assert row["a"] == row["b"] and row["a"]


def sales(spark, rows):
    cols = ["id_mutation", "date_mutation_utc", "code_insee", "nom_commune", "code_departement", "type_local",
            "surface_reelle_bati", "nombre_pieces_principales", "prix_m2", "valeur_fonciere", "numero", "voie"]
    return spark.createDataFrame(rows, cols)


def dpes(spark, rows):
    cols = ["numero_dpe", "date_etablissement_utc", "etiquette_dpe", "conso_ep_m2", "annee_construction",
            "surface_habitable", "code_insee", "type_local", "numero", "voie"]
    return spark.createDataFrame(rows, cols)


def test_match_prefers_closest_surface_before_sale(spark):
    sale = sales(spark, [("m1", datetime(2024, 6, 1), "93008", "Bobigny", "93", "Appartement", 50.0, 2,
                          3400.0, 170000.0, 12, "PAIX")])
    dpe = dpes(spark, [
        ("d_far", datetime(2024, 3, 1), "D", 200.0, 1970, 54.0, "93008", "Appartement", 12, "PAIX"),  # 8 % : exclu
        ("d_ok", datetime(2024, 2, 1), "E", 250.0, 1970, 50.5, "93008", "Appartement", 12, "PAIX"),
        ("d_after", datetime(2024, 9, 1), "C", 150.0, 1970, 50.5, "93008", "Appartement", 12, "PAIX"),
        ("d_house", datetime(2024, 2, 1), "G", 400.0, 1930, 50.0, "93008", "Maison", 12, "PAIX"),
    ])
    out = match(sale, dpe).collect()
    assert len(out) == 1
    m = out[0]
    assert m["numero_dpe"] == "d_ok" and m["dpe_avant_vente"]
    assert m["nb_candidats"] == 2 and not m["appariement_sur"]  # E et C : deux étiquettes possibles


def test_match_ignores_dpe_too_old(spark):
    sale = sales(spark, [("m1", datetime(2025, 6, 1), "75111", "Paris 11e", "75", "Appartement", 30.0, 1,
                          9000.0, 270000.0, 5, "ROQUETTE")])
    dpe = dpes(spark, [("d_old", datetime(2020, 1, 1), "F", 300.0, 1900, 30.0, "75111", "Appartement", 5,
                        "ROQUETTE")])
    assert match(sale, dpe.withColumn("date_etablissement_utc", F.col("date_etablissement_utc"))).count() == 0
