"""raw/real_estate/dvf -> formatted/real_estate/transactions (Parquet, dates UTC, colonnes typées)."""

from __future__ import annotations

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F

from immoscope import datalake, quality
from immoscope.jobs.spark import session, to_spark_uri, write_parquet

RESIDENTIAL = ("Appartement", "Maison")


def transform(df: DataFrame) -> DataFrame:
    """Normalise les colonnes utiles et calcule le prix au m² quand il a un sens.

    Une mutation DVF peut couvrir plusieurs locaux (une ligne par local, même
    valeur foncière) : le prix au m² n'est calculé que pour les ventes portant
    sur un seul logement (appartement ou maison), dépendances comprises.
    """
    out = df.select(
        F.col("id_mutation").cast("string"),
        F.to_timestamp("date_mutation", "yyyy-MM-dd").alias("date_mutation_utc"),
        F.col("nature_mutation").cast("string"),
        F.col("valeur_fonciere").cast("double"),
        F.lpad(F.col("code_postal").cast("string"), 5, "0").alias("code_postal"),
        F.col("code_commune").cast("string").alias("code_insee"),
        F.col("nom_commune").cast("string"),
        F.col("code_departement").cast("string"),
        F.col("id_parcelle").cast("string"),
        # Adresse (voies FANTOIR abrégées : « AV », « BD »…) pour le rapprochement avec les DPE.
        F.col("adresse_numero").cast("int").alias("adresse_numero"),
        F.trim(F.col("adresse_suffixe").cast("string")).alias("adresse_suffixe"),
        F.trim(F.col("adresse_nom_voie").cast("string")).alias("adresse_nom_voie"),
        F.col("type_local").cast("string"),
        F.col("surface_reelle_bati").cast("double"),
        F.col("nombre_pieces_principales").cast("int"),
        F.col("longitude").cast("double"),
        F.col("latitude").cast("double"),
    )
    per_mutation = Window.partitionBy("id_mutation")
    residential = F.col("type_local").isin(*RESIDENTIAL)
    # Caves et parkings (« Dépendance ») accompagnent souvent un appartement : ils
    # n'empêchent pas le calcul. Un local commercial dans la même vente, si.
    other_premises = F.col("type_local").isNotNull() & ~residential & (F.col("type_local") != "Dépendance")
    out = out.withColumn(
        "nb_logements_mutation", F.sum(residential.cast("int")).over(per_mutation)
    ).withColumn(
        "nb_autres_locaux_mutation", F.sum(other_premises.cast("int")).over(per_mutation)
    )
    single_home = (
        residential
        & (F.col("nb_logements_mutation") == 1)
        & (F.col("nb_autres_locaux_mutation") == 0)
        & (F.col("nature_mutation") == "Vente")
        & (F.col("surface_reelle_bati") > 9)
        & (F.col("valeur_fonciere") > 0)
    )
    return out.withColumn(
        "prix_m2", F.when(single_home, F.round(F.col("valeur_fonciere") / F.col("surface_reelle_bati"), 2))
    )


def run(date_version: str) -> dict:
    spark = session("immoscope-format-dvf")
    src = to_spark_uri(datalake.path("raw", "real_estate", "dvf", date_version)) + "/*/*.csv.gz"
    dst_uri = datalake.path("formatted", "real_estate", "transactions", date_version)

    df = transform(spark.read.option("header", True).csv(src)).cache()
    quality.check_transactions(df)
    write_parquet(df, dst_uri, partition_by="code_departement")
    rows = df.count()
    df.unpersist()
    return {"path": dst_uri, "rows": rows}
