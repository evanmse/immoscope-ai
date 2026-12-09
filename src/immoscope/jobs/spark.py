"""Session Spark partagée par les jobs (local[*] dans le conteneur Airflow).

Le connecteur du stockage visé (GCS ou S3A) est téléchargé depuis Maven au
premier lancement, puis gardé dans le cache Ivy du conteneur. En local
(file://), aucun connecteur n'est nécessaire.
"""

from __future__ import annotations

import os

from pyspark.sql import SparkSession

from immoscope import datalake

CONNECTORS = {
    "gs://": "com.google.cloud.bigdataoss:gcs-connector:hadoop3-2.2.21",
    "s3://": "org.apache.hadoop:hadoop-aws:3.3.4",
}


def to_spark_uri(uri: str) -> str:
    """s3:// (fsspec) devient s3a:// (Hadoop) ; gs:// et file:// restent tels quels."""
    return "s3a://" + uri[len("s3://"):] if uri.startswith("s3://") else uri


def session(app_name: str) -> SparkSession:
    builder = (
        SparkSession.builder.appName(app_name)
        .master(os.environ.get("SPARK_MASTER", "local[*]"))
        .config("spark.driver.memory", os.environ.get("SPARK_DRIVER_MEMORY", "2g"))
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
        .config("spark.hadoop.fs.gs.impl", "com.google.cloud.hadoop.fs.gcs.GoogleHadoopFileSystem")
        .config("spark.hadoop.google.cloud.auth.type", "APPLICATION_DEFAULT")
    )
    packages = [pkg for scheme, pkg in CONNECTORS.items() if datalake.root().startswith(scheme)]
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
