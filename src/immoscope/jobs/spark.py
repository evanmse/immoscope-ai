"""Session Spark partagée par les jobs (local[*] dans le conteneur Airflow).

Le connecteur du stockage visé (GCS ou S3A) est téléchargé depuis Maven au
premier lancement, puis gardé dans le cache Ivy du conteneur. En local
(file://), aucun connecteur n'est nécessaire.
"""

from __future__ import annotations

import os

from pyspark.sql import SparkSession

from immoscope import datalake

# GCS : jar « shaded » de Google déposé dans l'image (le jar Maven non shaded entre en
# conflit avec la version de Guava livrée avec Spark). S3/MinIO : résolu depuis Maven.
GCS_CONNECTOR_JAR = os.environ.get("GCS_CONNECTOR_JAR", "/opt/spark-jars/gcs-connector-hadoop3-2.2.21.jar")
S3_PACKAGE = "org.apache.hadoop:hadoop-aws:3.3.4"
# Apache Iceberg : jar déposé dans l'image, sinon résolu depuis Maven (poste de développement).
ICEBERG_JAR = os.environ.get("ICEBERG_JAR", "/opt/spark-jars/iceberg-spark-runtime-3.5_2.12-1.6.1.jar")
ICEBERG_PACKAGE = "org.apache.iceberg:iceberg-spark-runtime-3.5_2.12:1.6.1"


def iceberg_warehouse() -> str:
    """Entrepôt Iceberg à côté de data/ (gs://…/iceberg ou file://…/iceberg)."""
    return to_spark_uri(datalake.root() + "/iceberg")


def to_spark_uri(uri: str) -> str:
    """s3:// (fsspec) devient s3a:// (Hadoop) ; gs:// et file:// restent tels quels."""
    return "s3a://" + uri[len("s3://"):] if uri.startswith("s3://") else uri


def session(app_name: str, iceberg: bool = False) -> SparkSession:
    builder = (
        SparkSession.builder.appName(app_name)
        .master(os.environ.get("SPARK_MASTER", "local[*]"))
        .config("spark.driver.memory", os.environ.get("SPARK_DRIVER_MEMORY", "2g"))
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
        # Dates anciennes (gares mises en service au XIXe siècle) : calendrier grégorien proleptique.
        .config("spark.sql.parquet.datetimeRebaseModeInWrite", "CORRECTED")
        .config("spark.sql.parquet.int96RebaseModeInWrite", "CORRECTED")
        .config("spark.sql.execution.arrow.pyspark.enabled", "true")
        .config("spark.sql.shuffle.partitions", os.environ.get("SPARK_SHUFFLE_PARTITIONS", "32"))
        .config("spark.ui.showConsoleProgress", "false")
        .config("spark.hadoop.fs.gs.impl", "com.google.cloud.hadoop.fs.gcs.GoogleHadoopFileSystem")
        .config("spark.hadoop.fs.AbstractFileSystem.gs.impl", "com.google.cloud.hadoop.fs.gcs.GoogleHadoopFS")
    )
    root = datalake.root()
    jars, packages = [], []
    if root.startswith("gs://"):
        jars.append(GCS_CONNECTOR_JAR)
    elif root.startswith("s3://"):
        packages.append(S3_PACKAGE)
    if iceberg:
        if os.path.exists(ICEBERG_JAR):
            jars.append(ICEBERG_JAR)
        else:
            packages.append(ICEBERG_PACKAGE)
        builder = (
            builder.config("spark.sql.extensions",
                           "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions")
            .config("spark.sql.catalog.lake", "org.apache.iceberg.spark.SparkCatalog")
            .config("spark.sql.catalog.lake.type", "hadoop")
            .config("spark.sql.catalog.lake.warehouse", iceberg_warehouse())
        )
    if jars:
        builder = builder.config("spark.jars", ",".join(jars))
    if packages:
        builder = builder.config("spark.jars.packages", ",".join(packages))
    endpoint = os.environ.get("S3_ENDPOINT_URL")
    if endpoint:
        builder = (
            builder.config("spark.hadoop.fs.s3a.endpoint", endpoint)
            .config("spark.hadoop.fs.s3a.path.style.access", "true")
            .config("spark.hadoop.fs.s3a.connection.ssl.enabled", str(endpoint.startswith("https")).lower())
            .config("spark.hadoop.fs.s3a.access.key", os.environ.get("AWS_ACCESS_KEY_ID", ""))
            .config("spark.hadoop.fs.s3a.secret.key", os.environ.get("AWS_SECRET_ACCESS_KEY", ""))
        )
    return builder.getOrCreate()


def write_parquet(df, uri: str, partition_by: str | None = None) -> None:
    """Réécrit entièrement le dossier de version (idempotence, même si le périmètre change)."""
    datalake.delete_prefix(uri)
    writer = df.write.mode("overwrite")
    if partition_by:
        writer = writer.partitionBy(partition_by)
    writer.parquet(to_spark_uri(uri))


def read_parquet(spark, uri: str):
    return spark.read.parquet(to_spark_uri(uri))
