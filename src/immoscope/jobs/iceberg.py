"""Tables Apache Iceberg au-dessus du data lake (bonus du sujet).

Le data lake reste la référence (dossiers Parquet data/<couche>/<groupe>/<entité>/<dateVersion>).
Ce job publie en plus les tables clés dans un catalogue Iceberg `lake` (type Hadoop, entrepôt
<racine>/iceberg, sur GCS en production) :

- une partition par dateVersion : relancer un jour remplace sa partition (overwritePartitions),
  sans doublon ni lecture incohérente pendant l'écriture (commit atomique Iceberg) ;
- chaque run crée un snapshot : on peut relire l'état de la table à une date passée
  (« time travel »), voir scripts/iceberg_demo.py ;
- le schéma peut évoluer (nouvelles colonnes) sans réécrire l'historique ;
- rétention : ICEBERG_KEEP_DAYS jours de versions (30 par défaut), snapshots expirés au-delà.

Limite connue : le catalogue Hadoop suppose un seul écrivain à la fois, ce qui est le cas ici
(une seule tâche Airflow écrit dans le catalogue).
"""

from __future__ import annotations

import logging
import os
from datetime import date, datetime, timedelta

from pyspark.sql import functions as F

from immoscope import datalake
from immoscope.jobs.spark import read_parquet, session

log = logging.getLogger(__name__)

# nom de table Iceberg -> (couche, groupe, entité, colonnes de partition en plus de date_version)
TABLES = {
    "formatted.transactions": ("formatted", "real_estate", "transactions", ["code_departement"]),
    "formatted.dpe": ("formatted", "energy", "dpe", ["code_departement"]),
    "usage.market_indicators": ("usage", "real_estate", "market_indicators", []),
    "usage.opportunity_scores": ("usage", "real_estate", "opportunity_scores", []),
    "usage.sales_dpe": ("usage", "real_estate", "sales_dpe", ["code_departement"]),
}


def publish(spark, name: str, layer: str, group: str, entity: str, parts: list[str], dv: str) -> dict:
    df = read_parquet(spark, datalake.path(layer, group, entity, dv)) \
        .withColumn("date_version", F.lit(dv).cast("date"))
    table = f"lake.{name}"
    if not spark.catalog.tableExists(table):
        (df.writeTo(table).using("iceberg")
         .partitionedBy(F.col("date_version"), *[F.col(p) for p in parts])
         .tableProperty("format-version", "2")
         .tableProperty("write.spark.accept-any-schema", "true")
         .create())
    else:
        df.writeTo(table).option("mergeSchema", "true").overwritePartitions()
    keep = int(os.environ.get("ICEBERG_KEEP_DAYS", "30"))
    limit = (date.fromisoformat(dv) - timedelta(days=keep)).isoformat()
    if spark.sql(f"SELECT 1 FROM {table} WHERE date_version < DATE '{limit}' LIMIT 1").count():
        spark.sql(f"DELETE FROM {table} WHERE date_version < DATE '{limit}'")
    older = (datetime.fromisoformat(dv) - timedelta(days=keep)).strftime("%Y-%m-%d %H:%M:%S")
    spark.sql(f"CALL lake.system.expire_snapshots(table => '{name}', older_than => TIMESTAMP '{older}', "
              "retain_last => 10)")
    snaps = spark.sql(f"SELECT count(*) AS n FROM {table}.snapshots").first()["n"]
    versions = spark.sql(f"SELECT count(DISTINCT date_version) AS n FROM {table}").first()["n"]
    rows = spark.sql(f"SELECT count(*) AS n FROM {table} WHERE date_version = DATE '{dv}'").first()["n"]
    log.info("%s : %d lignes pour %s, %d versions, %d snapshots", table, rows, dv, versions, snaps)
    return {"rows": rows, "versions": versions, "snapshots": snaps}


def run(date_version: str) -> dict:
    spark = session("immoscope-iceberg", iceberg=True)
    out = {}
    for name, (layer, group, entity, parts) in TABLES.items():
        if not datalake.exists(datalake.path(layer, group, entity, date_version)):
            log.warning("%s : pas de données pour %s, table inchangée", name, date_version)
            continue
        out[name] = publish(spark, name, layer, group, entity, parts, date_version)
    return out
