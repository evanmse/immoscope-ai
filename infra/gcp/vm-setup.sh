#!/bin/bash
# Prépare /opt/immoscope/.env sur la VM puis démarre la stack (idempotent).
# Secrets copiés depuis Secret Manager par infra/gcp/deploy.sh (jamais commités) :
#   .demo-password (compte immoscope), .jury-password (compte jury), .proxy-key (relais Cloud Run),
#   .alert-url (sujet ntfy des alertes, facultatif), .public.env (URL publiques *.web.app, facultatif).
# Les mots de passe internes (Elasticsearch, Kibana) sont tirés une fois et gardés dans .secrets/.
# L'IP publique vient du serveur de métadonnées.
set -euo pipefail
cd /opt/immoscope
umask 077
mkdir -p .secrets datalake .gcp-empty
secret() {  # tire une valeur aléatoire au premier passage, la relit ensuite
  [ -s ".secrets/$1" ] || openssl rand -hex "${2:-16}" > ".secrets/$1"
  cat ".secrets/$1"
}
PW=$(cat .demo-password)
JURY=$(cat .jury-password)
PROXY=$(cat .proxy-key)
ALERT=$(cat .alert-url 2>/dev/null || true)
IP=$(curl -fs -H "Metadata-Flavor: Google" \
  http://metadata.google.internal/computeMetadata/v1/instance/network-interfaces/0/access-configs/0/external-ip)
DOMAIN="${IP//./-}.sslip.io"
AIRFLOW_PUBLIC_URL="https://airflow.$DOMAIN"
KIBANA_PUBLIC_URL="https://kibana.$DOMAIN"
APP_PUBLIC_URL="https://immoscope.$DOMAIN"
# shellcheck disable=SC1091
[ -f .public.env ] && . ./.public.env

{
  grep -vE '^(AIRFLOW_ADMIN_USER|AIRFLOW_ADMIN_PASSWORD|DPE_WINDOW_DAYS|ALERT_WEBHOOK_URL|ELASTIC_PASSWORD|KIBANA_SYSTEM_PASSWORD|ES_APP_PASSWORD|KIBANA_ENCRYPTION_KEY|DEMO_PASSWORD|JURY_PASSWORD)=' .env.example
  echo "AIRFLOW_ADMIN_USER=immoscope"
  echo "AIRFLOW_ADMIN_PASSWORD=$PW"
  echo "DEMO_PASSWORD=$PW"
  echo "JURY_PASSWORD=$JURY"
  echo "ELASTIC_PASSWORD=$(secret elastic)"
  echo "KIBANA_SYSTEM_PASSWORD=$(secret kibana_system)"
  echo "ES_APP_PASSWORD=$(secret es_app)"
  echo "KIBANA_ENCRYPTION_KEY=$(secret kibana_key 24)"
  echo "PROXY_KEY=$PROXY"
  echo "ALERT_WEBHOOK_URL=$ALERT"
  echo "DOMAIN=$DOMAIN"
  echo "APP_PUBLIC_URL=$APP_PUBLIC_URL"
  echo "AIRFLOW_PUBLIC_URL=$AIRFLOW_PUBLIC_URL"
  echo "KIBANA_PUBLIC_URL=$KIBANA_PUBLIC_URL"
  echo "DPE_WINDOW_DAYS=365"
} > .env
chmod 600 .env .demo-password .jury-password .proxy-key
docker compose -f docker-compose.yml -f docker-compose.gcp.yml up -d --build --remove-orphans "$@"
echo "$APP_PUBLIC_URL  $AIRFLOW_PUBLIC_URL  $KIBANA_PUBLIC_URL"
