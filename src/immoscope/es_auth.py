"""Identifiants Elasticsearch / Kibana lus dans l'environnement (jamais en dur).

ES_USERNAME / ES_PASSWORD : compte du pipeline (indexation, import Kibana).
Sans mot de passe (sécurité X-Pack désactivée en développement), aucune authentification.
"""

from __future__ import annotations

import os


def basic_auth() -> tuple[str, str] | None:
    password = os.environ.get("ES_PASSWORD")
    return (os.environ.get("ES_USERNAME", "elastic"), password) if password else None
