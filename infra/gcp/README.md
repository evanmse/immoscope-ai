# Infrastructure GCP

Créée le 2026-12-09.

| Ressource | Valeur |
|---|---|
| Projet | `immoscope-ai` (organisation hasfy.fr), facturation liée |
| Région | `europe-west1` (zone `europe-west1-b`) |
| Data lake | `gs://immoscope-ai-datalake` : accès uniforme, accès public bloqué |
| Compte de service | `immoscope-pipeline@immoscope-ai.iam.gserviceaccount.com`, rôle `storage.objectAdmin` sur le bucket seulement |
| VM | `immoscope-vm`, e2-standard-4 (4 vCPU, 16 Go), Debian 12, disque 60 Go, Secure Boot |
| IP publique | `immoscope-ip` = 34.156.207.17 (statique) |
| Pare-feu | `immoscope-allow-web` (80/443 publics), `immoscope-allow-iap-ssh` (22 depuis IAP seulement) |
| Secret | `immoscope-demo-password` (Secret Manager) : mot de passe du compte de démo `immoscope` |
| Budget | 150 €/mois sur le projet, alertes à 50 %, 90 %, 100 % et 100 % prévisionnel |

Aucune clé JSON de compte de service : la VM utilise le compte de service attaché,
le poste de développement `gcloud auth application-default login`.

## Exposition

Caddy (`infra/caddy/Caddyfile`, service `caddy` de `docker-compose.gcp.yml`) obtient
les certificats Let's Encrypt pour des noms `sslip.io` qui résolvent vers l'IP de la VM :

| URL | Protection |
|---|---|
| https://immoscope.34-156-207-17.sslip.io | publique : lecture seule, données ouvertes, aucun profil stocké |
| https://airflow.34-156-207-17.sslip.io | authentification Airflow (compte `immoscope`) |
| https://kibana.34-156-207-17.sslip.io | mot de passe HTTP devant Kibana (compte `immoscope`) |

Elasticsearch et les ports internes ne sont publiés que sur 127.0.0.1.

## Déployer ou mettre à jour

```bash
# depuis le poste : copier le code (sans .git ni node_modules) sur la VM
COPYFILE_DISABLE=1 tar --exclude .git --exclude node_modules --exclude ./datalake --exclude .venv \
  --exclude ./.env -czf /tmp/immoscope.tgz . && \
gcloud compute ssh immoscope-vm --zone europe-west1-b --tunnel-through-iap \
  --command "sudo tar -xzf - -C /opt/immoscope" < /tmp/immoscope.tgz

# mot de passe de démo : Secret Manager -> VM, sans l'afficher
gcloud secrets versions access latest --secret immoscope-demo-password | \
  gcloud compute ssh immoscope-vm --zone europe-west1-b --tunnel-through-iap \
  --command "sudo tee /opt/immoscope/.demo-password >/dev/null"

# sur la VM : .env + docker compose (base + surcouche GCP), puis URLs affichées
gcloud compute ssh immoscope-vm --zone europe-west1-b --tunnel-through-iap \
  --command "cd /opt/immoscope && sudo bash infra/gcp/vm-setup.sh"
```

## Coûts et arrêt

VM e2-standard-4 ≈ 0,15 €/h (~110 €/mois allumée en continu), disque et IP ≈ 10 €/mois.
Arrêter la VM entre deux démos (les données restent dans GCS et sur le disque) :

```bash
gcloud compute instances stop immoscope-vm --zone=europe-west1-b --project=immoscope-ai
gcloud compute instances start immoscope-vm --zone=europe-west1-b --project=immoscope-ai
```

Au redémarrage, Docker relance la stack (`restart: unless-stopped`) ; l'IP est statique,
les URLs ne changent pas.
