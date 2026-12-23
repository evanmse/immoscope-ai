"""DAG de test des alertes : une tâche qui échoue exprès (lancement manuel uniquement).

    docker compose exec airflow-scheduler airflow dags trigger immoscope_test_alerte

L'échec doit déclencher la notification ALERT_WEBHOOK_URL (ntfy…) avec le lien vers le journal.
"""

import sys
from datetime import datetime

from airflow.decorators import dag, task

sys.path.insert(0, "/opt/airflow/src")
from immoscope.alerts import on_task_failure  # noqa: E402


@dag(dag_id="immoscope_test_alerte", start_date=datetime(2026, 12, 1), schedule=None, catchup=False,
     default_args={"retries": 0, "on_failure_callback": on_task_failure}, tags=["immoscope", "test"],
     doc_md=__doc__)
def immoscope_test_alerte():
    @task
    def echec_volontaire():
        raise RuntimeError("échec volontaire pour tester la chaîne d'alerte")

    echec_volontaire()


immoscope_test_alerte()
