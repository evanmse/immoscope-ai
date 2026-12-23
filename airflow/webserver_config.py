"""Configuration du serveur web Airflow (montée dans /opt/airflow/webserver_config.py)."""

from flask_appbuilder.const import AUTH_DB

AUTH_TYPE = AUTH_DB
WTF_CSRF_ENABLED = True
WTF_CSRF_TIME_LIMIT = None

# Firebase Hosting (URL publiques *.web.app) ne transmet à l'origine que le cookie nommé
# « __session » : la session Airflow doit porter ce nom pour que la connexion tienne.
# (Cookie « Secure » : AIRFLOW__WEBSERVER__COOKIE_SECURE, Airflow l'applique après ce fichier.)
SESSION_COOKIE_NAME = "__session"
