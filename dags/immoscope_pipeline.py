"""DAG ImmoScope : ingestion -> formatted -> usage (combinaison, ML, score) -> Elasticsearch -> Kibana.

`ds` (date logique du run) sert de dateVersion dans le data lake : relancer ou
rattraper une date réécrit ses dossiers et ses index, sans doublon.

Sources (API REST / fichiers ouverts, sans clé) :
  DVF géolocalisées, DPE ADEME (hebdomadaire), Carte des loyers, INSEE (Melodi),
  geo.api.gouv.fr, IDF Mobilités, Géorisques.
Les jobs Spark partagent le pool `spark` (2 places) pour ne pas saturer la mémoire.

Rapprochement DVF x DPE : l'archive des DPE des années closes est téléchargée une fois
(ingest_dpe_archive), puis chaque vente est reliée au DPE de son logement (match_dvf_dpe).
Les tables clés sont aussi publiées en Apache Iceberg (snapshots, time travel).
Alertes : échec d'une tâche (après ses reprises) ou SLA dépassé -> ALERT_WEBHOOK_URL (ntfy…).
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta

from airflow.decorators import dag, task
from airflow.utils.task_group import TaskGroup

sys.path.insert(0, "/opt/airflow/src")  # le scheduler parse le DAG avant d'avoir PYTHONPATH partout
from immoscope.alerts import on_sla_miss, on_task_failure  # noqa: E402

SPARK = {"pool": "spark", "execution_timeout": timedelta(hours=1)}


@dag(
    dag_id="immoscope_pipeline",
    description="Opportunités d'investissement locatif : 7 sources ouvertes croisées, ML, ImmoScore, Kibana",
    start_date=datetime(2026, 12, 1),
    schedule="@daily",
    catchup=False,
    max_active_runs=1,
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=5),
        "on_failure_callback": on_task_failure,
        "sla": timedelta(hours=3),
    },
    sla_miss_callback=on_sla_miss,
    tags=["immoscope"],
    doc_md=__doc__,
)
def immoscope_pipeline():
    with TaskGroup("ingestion", tooltip="API -> raw"):

        @task
        def ingest_dvf(ds=None):
            from immoscope.sources import dvf

            return len(dvf.ingest(ds))

        @task(execution_timeout=timedelta(hours=1))
        def ingest_dpe(ds=None):
            from immoscope.sources import dpe

            return len(dpe.ingest(ds))

        @task
        def ingest_rents(ds=None):
            from immoscope.sources import reference

            return len(reference.ingest_rents(ds))

        @task
        def ingest_insee(ds=None):
            from immoscope.sources import reference

            return len(reference.ingest_insee(ds))

        @task
        def ingest_communes(ds=None):
            from immoscope.sources import reference

            return len(reference.ingest_communes(ds))

        @task
        def ingest_stations(ds=None):
            from immoscope.sources import reference

            return len(reference.ingest_stations(ds))

        @task
        def ingest_risks(ds=None):
            from immoscope.sources import reference

            return len(reference.ingest_risks(ds))

        @task(execution_timeout=timedelta(hours=4), sla=None)
        def ingest_dpe_archive(ds=None):
            """DPE des années closes : une fois par an, réutilisé ensuite (quelques secondes)."""
            from immoscope.sources import dpe

            return dpe.ingest_archive(ds)

        i_dvf, i_dpe, i_rents, i_insee = ingest_dvf(), ingest_dpe(), ingest_rents(), ingest_insee()
        i_archive = ingest_dpe_archive()
        i_communes, i_stations = ingest_communes(), ingest_stations()
        i_risks = ingest_risks()
        i_communes >> i_risks  # Géorisques est interrogé avec les codes INSEE des communes

    with TaskGroup("formatting", tooltip="raw -> formatted (Spark, Parquet, UTC, contrôles qualité)"):

        @task(**SPARK)
        def format_dvf(ds=None):
            from immoscope.jobs import format_dvf as job

            return job.run(ds)

        @task(**SPARK)
        def format_dpe(ds=None):
            from immoscope.jobs import format_dpe as job

            return job.run(ds)

        @task(**SPARK)
        def format_rents(ds=None):
            from immoscope.jobs import format_reference as job

            return job.run_rents(ds)

        @task(**SPARK)
        def format_insee(ds=None):
            from immoscope.jobs import format_reference as job

            return job.run_insee(ds)

        @task(**SPARK)
        def format_communes(ds=None):
            from immoscope.jobs import format_reference as job

            return job.run_communes(ds)

        @task(**SPARK)
        def format_stations(ds=None):
            from immoscope.jobs import format_reference as job

            return job.run_stations(ds)

        @task(**SPARK)
        def format_risks(ds=None):
            from immoscope.jobs import format_reference as job

            return job.run_risks(ds)

        @task(pool="spark", execution_timeout=timedelta(hours=2))
        def format_dpe_archive(ds=None):
            from immoscope.jobs import format_dpe as job

            return job.run_archive(ds)

        f_dvf, f_dpe, f_archive = i_dvf >> format_dvf(), i_dpe >> format_dpe(), i_archive >> format_dpe_archive()
        formatted = [
            f_dvf, f_dpe, i_rents >> format_rents(),
            i_insee >> format_insee(), i_communes >> format_communes(), i_stations >> format_stations(),
            i_risks >> format_risks(),
        ]

    with TaskGroup("usage", tooltip="formatted -> usage : combinaison Spark, modèle ML, ImmoScore"):

        @task(**SPARK)
        def combine_market_indicators(ds=None):
            from immoscope.jobs import combine

            return combine.run(ds)

        @task(**SPARK)
        def match_dvf_dpe(ds=None):
            from immoscope.jobs import match_dvf_dpe as job

            return job.run(ds)

        @task(execution_timeout=timedelta(hours=1))
        def train_price_model(ds=None):
            from immoscope.jobs import price_model

            return price_model.run(ds)

        @task
        def score_opportunities(ds=None):
            from immoscope.jobs import score

            return score.run(ds)

        combined = combine_market_indicators()
        formatted >> combined
        matched = match_dvf_dpe()
        [f_dvf, f_dpe, f_archive] >> matched
        trained = train_price_model()
        [combined, matched] >> trained
        scored = trained >> score_opportunities()

    with TaskGroup("lakehouse", tooltip="usage -> tables Apache Iceberg (snapshots, time travel)"):

        @task(**SPARK)
        def publish_iceberg(ds=None):
            from immoscope.jobs import iceberg

            return iceberg.run(ds)

        [scored, matched] >> publish_iceberg()

    with TaskGroup("exposition", tooltip="usage -> Elasticsearch -> Kibana"):

        @task
        def index_elasticsearch(ds=None):
            from immoscope.jobs import index_es

            return index_es.run(ds)

        @task(retries=5, retry_delay=timedelta(minutes=2))
        def publish_kibana_dashboard(ds=None):
            from immoscope.jobs import kibana

            return kibana.run(ds)

        [scored, matched] >> index_elasticsearch() >> publish_kibana_dashboard()


immoscope_pipeline()
