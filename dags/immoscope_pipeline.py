"""DAG ImmoScope : ingestion -> formatted -> usage -> index, un run par jour.

`ds` (date logique du run) sert de dateVersion dans le data lake : relancer ou
rattraper une date réécrit ses dossiers, sans doublon.
Les tâches EmptyOperator sont les étapes encore à écrire (voir le backlog Plane).
"""

from __future__ import annotations

import json
import logging
import os
import urllib.request
from datetime import datetime, timedelta

from airflow.decorators import dag, task
from airflow.operators.empty import EmptyOperator
from airflow.utils.task_group import TaskGroup

log = logging.getLogger(__name__)


def alert_on_failure(context) -> None:
    """Alerte d'échec : journal Airflow + webhook optionnel (ALERT_WEBHOOK_URL)."""
    ti = context["task_instance"]
    message = f"ImmoScope : échec de {ti.dag_id}.{ti.task_id} pour {context['ds']} ({ti.log_url})"
    log.error(message)
    url = os.environ.get("ALERT_WEBHOOK_URL")
    if url:
        body = json.dumps({"text": message}).encode()
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=10)


@dag(
    dag_id="immoscope_pipeline",
    start_date=datetime(2026, 12, 1),
    schedule="@daily",
    catchup=False,
    max_active_runs=1,
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=5),
        "on_failure_callback": alert_on_failure,
    },
    tags=["immoscope"],
)
def immoscope_pipeline():
    with TaskGroup("ingestion") as ingestion:

        @task
        def ingest_dvf(ds=None):
            from immoscope.sources import dvf

            return len(dvf.ingest(ds))

        ingest_dvf()
        # Source à rafraîchissement quotidien exigée par le sujet : DPE ADEME.
        EmptyOperator(task_id="ingest_dpe")
        EmptyOperator(task_id="ingest_insee")
        EmptyOperator(task_id="ingest_loyers")

    with TaskGroup("formatting") as formatting:

        @task
        def format_dvf(ds=None):
            from immoscope.jobs import format_dvf as job

            return job.run(ds)

        format_dvf()
        EmptyOperator(task_id="format_dpe")
        EmptyOperator(task_id="format_insee")
        EmptyOperator(task_id="format_loyers")

    combine = EmptyOperator(task_id="combine_market_indicators")
    score = EmptyOperator(task_id="score_opportunities")
    index = EmptyOperator(task_id="index_elasticsearch")

    ingestion >> formatting >> combine >> score >> index


immoscope_pipeline()
