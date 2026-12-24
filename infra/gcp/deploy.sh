#!/bin/bash
# Déploiement complet depuis le poste (gcloud connecté au projet immoscope-ai) :
#   1. URL publiques *.web.app (Firebase Hosting + relais Cloud Run), écrites dans .public.env ;
#   2. copie du code sur la VM (sans .git, node_modules, .env, data lake local) ;
#   3. secrets Secret Manager -> VM, sans les afficher ;
#   4. vm-setup.sh : .env de la VM + docker compose up.
#   bash infra/gcp/deploy.sh [--skip-urls]
set -euo pipefail
cd "$(dirname "$0")/../.."
P=immoscope-ai; Z=europe-west1-b; VM=immoscope-vm
ssh_vm() { gcloud compute ssh "$VM" --zone "$Z" --project "$P" --tunnel-through-iap --command "$1"; }
push_secret() {  # secret Secret Manager -> fichier de /opt/immoscope
  gcloud secrets versions access latest --secret "$1" --project "$P" | ssh_vm "sudo tee /opt/immoscope/$2 >/dev/null"
}

[ "${1:-}" = "--skip-urls" ] || python3 infra/gcp/firebase/deploy_public_urls.py
TGZ=$(mktemp -t immoscope).tgz
COPYFILE_DISABLE=1 tar --exclude .git --exclude node_modules --exclude ./datalake --exclude .venv \
  --exclude ./.env --exclude ./.public.env --exclude ./docs/livrables/video --exclude ./docs/livrables/captures \
  --exclude .session.json -czf "$TGZ" .
ssh_vm "sudo mkdir -p /opt/immoscope && sudo tar -xzf - -C /opt/immoscope" < "$TGZ"
rm -f "$TGZ"
[ -f .public.env ] && ssh_vm "sudo tee /opt/immoscope/.public.env >/dev/null" < .public.env
push_secret immoscope-demo-password .demo-password
push_secret immoscope-jury-password .jury-password
push_secret immoscope-proxy-key .proxy-key
gcloud secrets describe immoscope-alert-url --project "$P" >/dev/null 2>&1 && push_secret immoscope-alert-url .alert-url
ssh_vm "cd /opt/immoscope && sudo bash infra/gcp/vm-setup.sh"
