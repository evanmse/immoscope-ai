# Infrastructure GCP

Créée le 2026-12-09.

| Ressource | Valeur |
|---|---|
| Projet | `immoscope-ai` (organisation hasfy.fr), facturation liée |
| Région | `europe-west1` |
| Data lake | `gs://immoscope-ai-datalake` : accès uniforme, accès public bloqué |
| Compte de service | `immoscope-pipeline@immoscope-ai.iam.gserviceaccount.com`, rôle `storage.objectAdmin` sur le bucket seulement |
| Budget | 150 €/mois sur le projet, alertes à 50 %, 90 %, 100 % et 100 % prévisionnel |
| API activées | compute, storage, iam, iamcredentials, secretmanager, artifactregistry, billingbudgets |

Aucune clé JSON de compte de service n'est créée : la VM utilise le compte de
service attaché, le poste de développement utilise
`gcloud auth application-default login`.

## VM de démonstration (à créer quand la stack tourne en local)

```bash
gcloud compute instances create immoscope-vm \
  --project=immoscope-ai --zone=europe-west1-b \
  --machine-type=e2-standard-4 --boot-disk-size=50GB \
  --image-family=debian-12 --image-project=debian-cloud \
  --service-account=immoscope-pipeline@immoscope-ai.iam.gserviceaccount.com \
  --scopes=cloud-platform --tags=immoscope
```

Puis Docker, `git clone` et
`docker compose -f docker-compose.yml -f docker-compose.gcp.yml up -d`.
Arrêter la VM quand elle ne sert pas : `gcloud compute instances stop immoscope-vm --zone=europe-west1-b`.
L'exposition web (Kibana, appli) passe par un accès protégé (IAP ou mot de passe),
jamais par un port ouvert sans authentification.
