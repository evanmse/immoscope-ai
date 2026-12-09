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


def check_table(
    df: DataFrame,
    name: str,
    key: list[str],
    not_null: tuple[str, ...] = (),
    ranges: dict[str, tuple[float, float]] | None = None,
    max_out_of_range: float = 0.001,
    min_rows: int = 1,
) -> int:
    """Contrôle générique d'une table formatée : volume, unicité de la clé,
    colonnes obligatoires, valeurs dans une plage plausible. Renvoie le nombre de lignes."""
    ranges = ranges or {}
    aggs = [F.count(F.lit(1)).alias("rows"), F.countDistinct(*[F.col(k) for k in key]).alias("keys")]
    aggs += [F.sum(F.col(c).isNull().cast("int")).alias(f"null_{c}") for c in (*key, *not_null)]
    aggs += [
        F.sum(((F.col(c) < lo) | (F.col(c) > hi)).cast("int")).alias(f"range_{c}")
        for c, (lo, hi) in ranges.items()
    ]
    stats = df.agg(*aggs).first()
    rows = stats["rows"]
    _fail_if(rows < min_rows, f"{name} : {rows} lignes (minimum {min_rows})")
    _fail_if(stats["keys"] != rows, f"{name} : {rows - stats['keys']} doublons sur la clé {key}")
    for c in (*key, *not_null):
        _fail_if(stats[f"null_{c}"] > 0, f"{name} : {stats[f'null_{c}']} valeurs vides dans {c}")
    for c, (lo, hi) in ranges.items():
        bad = stats[f"range_{c}"] or 0
        _fail_if(bad > rows * max_out_of_range, f"{name} : {bad} valeurs de {c} hors de [{lo}, {hi}]")
    return rows
