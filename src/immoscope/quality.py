"""Contrôles de qualité entre couches.

Le DAG échoue franchement plutôt que de propager des données fausses.
"""

from __future__ import annotations

from pyspark.sql import DataFrame
from pyspark.sql import functions as F


class DataQualityError(RuntimeError):
    pass


def _fail_if(condition: bool, message: str) -> None:
    if condition:
        raise DataQualityError(message)


def check_transactions(df: DataFrame) -> None:
    stats = df.agg(
        F.count(F.lit(1)).alias("rows"),
        F.sum(F.col("id_mutation").isNull().cast("int")).alias("null_id"),
        F.sum(F.col("date_mutation_utc").isNull().cast("int")).alias("null_date"),
        F.sum((F.col("valeur_fonciere") < 0).cast("int")).alias("negative_price"),
        F.sum((F.col("prix_m2") > 100_000).cast("int")).alias("absurd_price_m2"),
    ).first()
    _fail_if(stats["rows"] == 0, "transactions : aucune ligne")
    _fail_if(stats["null_id"] > 0, f"transactions : {stats['null_id']} id_mutation vides")
    _fail_if(stats["null_date"] > 0, f"transactions : {stats['null_date']} dates illisibles")
    _fail_if(stats["negative_price"] > 0, f"transactions : {stats['negative_price']} prix négatifs")
    _fail_if(
        stats["absurd_price_m2"] > stats["rows"] * 0.001,
        f"transactions : {stats['absurd_price_m2']} prix au m² > 100 000 €",
    )
