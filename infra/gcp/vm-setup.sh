#!/bin/bash
# Prépare /opt/immoscope/.env sur la VM puis démarre la stack (idempotent).
# Le mot de passe de démo est lu dans /opt/immoscope/.demo-password (copié depuis
# Secret Manager, jamais commité) ; l'IP publique vient du serveur de métadonnées.
set -euo pipefail
cd /opt/immoscope
PW=$(cat .demo-password)
IP=$(curl -fs -H "Metadata-Flavor: Google" \
  http://metadata.google.internal/computeMetadata/v1/instance/network-interfaces/0/access-configs/0/external-ip)
DOMAIN="${IP//./-}.sslip.io"
HASH=$(docker run --rm caddy:2.8-alpine caddy hash-password --plaintext "$PW")

{
  grep -vE '^(AIRFLOW_ADMIN_USER|AIRFLOW_ADMIN_PASSWORD|DPE_WINDOW_DAYS)=' .env.example
  echo "AIRFLOW_ADMIN_USER=immoscope"
  echo "AIRFLOW_ADMIN_PASSWORD=$PW"
  echo "DEMO_USER=immoscope"
  echo "KIBANA_AUTH_HASH='$HASH'"
  echo "DOMAIN=$DOMAIN"
  echo "AIRFLOW_PUBLIC_URL=https://airflow.$DOMAIN"
  echo "KIBANA_PUBLIC_URL=https://kibana.$DOMAIN"
  echo "DPE_WINDOW_DAYS=365"
} > .env
chmod 600 .env .demo-password
mkdir -p datalake .gcp-empty
docker compose -f docker-compose.yml -f docker-compose.gcp.yml up -d --build "$@"
echo "https://immoscope.$DOMAIN  https://airflow.$DOMAIN  https://kibana.$DOMAIN"
