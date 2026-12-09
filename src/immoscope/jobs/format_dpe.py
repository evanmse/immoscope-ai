"""raw/energy/dpe -> formatted/energy/dpe (Parquet, dates UTC, un DPE par numéro)."""

from __future__ import annotations

from datetime import date

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

from immoscope import datalake, quality
from immoscope.jobs.spark import session, to_spark_uri, write_parquet

LABELS = ("A", "B", "C", "D", "E", "F", "G")

RAW_SCHEMA = T.StructType([
    T.StructField(name, kind) for name, kind in [
        ("numero_dpe", T.StringType()),
        ("date_etablissement_dpe", T.StringType()),
        ("date_reception_dpe", T.StringType()),
        ("date_derniere_modification_dpe", T.StringType()),
        ("etiquette_dpe", T.StringType()),
        ("etiquette_ges", T.StringType()),
        ("type_batiment", T.StringType()),
        ("annee_construction", T.DoubleType()),
        ("periode_construction", T.StringType()),
        ("surface_habitable_logement", T.DoubleType()),
        ("nombre_niveau_logement", T.DoubleType()),
        ("conso_5_usages_par_m2_ep", T.DoubleType()),
        ("emission_ges_5_usages_par_m2", T.DoubleType()),
        ("cout_total_5_usages", T.DoubleType()),
        ("type_energie_principale_chauffage", T.StringType()),
        ("code_insee_ban", T.StringType()),
        ("code_postal_ban", T.StringType()),
        ("nom_commune_ban", T.StringType()),
        ("code_departement_ban", T.StringType()),
    ]
])


def _clean_number(col: str, lo: float, hi: float):
    return F.when(F.col(col).between(lo, hi), F.col(col))


def transform(df: DataFrame) -> DataFrame:
    """Typage, dates UTC, valeurs aberrantes mises à vide, dédoublonnage.

    Un DPE peut être modifié après réception : on garde sa dernière version.
    """
    this_year = date.today().year
    out = df.select(
        F.trim("numero_dpe").alias("numero_dpe"),
        F.to_timestamp("date_etablissement_dpe", "yyyy-MM-dd").alias("date_etablissement_utc"),
        F.to_timestamp("date_reception_dpe", "yyyy-MM-dd").alias("date_reception_utc"),
        F.to_timestamp("date_derniere_modification_dpe", "yyyy-MM-dd").alias("date_modification_utc"),
        F.upper(F.trim("etiquette_dpe")).alias("etiquette_dpe"),
        F.upper(F.trim("etiquette_ges")).alias("etiquette_ges"),
        F.lower(F.trim("type_batiment")).alias("type_batiment"),
        _clean_number("annee_construction", 1600, this_year).cast("int").alias("annee_construction"),
        F.col("periode_construction"),
        _clean_number("surface_habitable_logement", 5, 1000).alias("surface_habitable"),
        _clean_number("conso_5_usages_par_m2_ep", 0, 2000).alias("conso_ep_m2"),
        _clean_number("emission_ges_5_usages_par_m2", 0, 500).alias("ges_m2"),
        _clean_number("cout_total_5_usages", 0, 50_000).alias("cout_energie_annuel"),
        F.col("type_energie_principale_chauffage").alias("energie_chauffage"),
        F.col("code_insee_ban").alias("code_insee"),
        F.lpad(F.col("code_postal_ban"), 5, "0").alias("code_postal"),
        F.col("nom_commune_ban").alias("nom_commune"),
        F.col("code_departement_ban").alias("code_departement"),
    ).where(F.col("numero_dpe").isNotNull() & F.col("etiquette_dpe").isin(*LABELS))

    latest = Window.partitionBy("numero_dpe").orderBy(
        F.col("date_modification_utc").desc_nulls_last(), F.col("date_reception_utc").desc_nulls_last()
    )
    return (
        out.withColumn("_rn", F.row_number().over(latest)).where("_rn = 1").drop("_rn")
        .withColumn("passoire_thermique", F.col("etiquette_dpe").isin("F", "G"))
    )


def run(date_version: str) -> dict:
    spark = session("immoscope-format-dpe")
    src = to_spark_uri(datalake.path("raw", "energy", "dpe", date_version)) + "/*/*.json.gz"
    dst = datalake.path("formatted", "energy", "dpe", date_version)
    df = transform(spark.read.schema(RAW_SCHEMA).json(src)).cache()
    rows = quality.check_table(
        df, "dpe", key=["numero_dpe"], not_null=("date_etablissement_utc", "code_departement"),
        ranges={"annee_construction": (1600, date.today().year)}, min_rows=1000,
    )
    write_parquet(df, dst, partition_by="code_departement")
    df.unpersist()
    return {"path": dst, "rows": rows}
