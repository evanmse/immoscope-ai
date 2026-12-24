"""Alertes du pipeline : journal Airflow + notification vers ALERT_WEBHOOK_URL.

- ntfy (https://ntfy.sh/<sujet> ou une instance auto-hébergée) : notification push sur
  téléphone ou navigateur, sans compte, avec titre, priorité et lien vers le journal ;
- tout autre webhook (Slack, Discord, Google Chat, Mattermost…) : JSON {"text", "content"}.

Une alerte qui n'arrive pas à partir ne doit jamais masquer l'erreur d'origine :
l'échec d'envoi est journalisé, pas relancé.
"""

from __future__ import annotations

import json
import logging
import os
import urllib.request
from datetime import UTC, datetime, timedelta

log = logging.getLogger(__name__)

# Run quotidien : date du run + 1 jour (fin de l'intervalle) + 3 h de SLA + 6 h de marge.
SLA_MAX_AGE = timedelta(hours=33)


def send(title: str, message: str, link: str | None = None, priority: str = "high",
         url: str | None = None) -> bool:
    url = url or os.environ.get("ALERT_WEBHOOK_URL")
    log.error("%s - %s", title, message)
    if not url:
        return False
    if "ntfy" in url.split("/")[2]:
        headers = {"Title": title.encode("utf-8").decode("latin-1", "ignore"), "Priority": priority,
                   "Tags": "warning,house"}
        if link:
            headers["Click"] = link
        req = urllib.request.Request(url, data=message.encode(), headers=headers, method="POST")
    else:
        text = f"{title}\n{message}" + (f"\n{link}" if link else "")
        req = urllib.request.Request(url, data=json.dumps({"text": text, "content": text}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return 200 <= resp.status < 300
    except Exception as exc:  # noqa: BLE001 - l'alerte ne doit pas faire échouer le callback
        log.warning("alerte non envoyée (%s) : %s", url.split("/")[2], exc)
        return False


def on_task_failure(context) -> None:
    """on_failure_callback Airflow : appelé quand une tâche a épuisé ses reprises."""
    ti = context["task_instance"]
    exc = context.get("exception")
    send(
        title=f"ImmoScope : échec de {ti.task_id}",
        message=f"DAG {ti.dag_id}, run du {context['ds']}, tentative {ti.try_number}.\n"
                f"Erreur : {str(exc)[:300] if exc else 'inconnue'}",
        link=ti.log_url,
    )


def on_sla_miss(dag, task_list, blocking_task_list, slas, blocking_tis) -> None:
    """sla_miss_callback Airflow : une tâche n'a pas fini dans le délai prévu.

    Airflow compte le délai depuis la date du run : relancer ou rattraper une date passée le
    dépasse forcément. Seuls les dépassements récents (run quotidien en retard) sont signalés.
    """
    now = datetime.now(UTC)
    late = [s for s in slas if now - s.execution_date < SLA_MAX_AGE]
    if not late:
        log.info("SLA dépassé sur un rattrapage (%d tâches) : pas d'alerte", len(slas))
        return
    tasks = ", ".join(sorted({s.task_id for s in late}))
    send(title="ImmoScope : SLA dépassé", message=f"DAG {dag.dag_id} : {tasks} toujours en cours après le délai.",
         priority="default")
