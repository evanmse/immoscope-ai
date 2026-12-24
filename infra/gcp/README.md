# Infrastructure GCP

Créée le 2026-12-09, URLs publiques et comptes ajoutés le 2026-12-24.

| Ressource | Valeur |
|---|---|
| Projet | `immoscope-ai` (organisation hasfy.fr), facturation liée |
| Région | `europe-west1` (zone `europe-west1-b`) |
| Data lake | `gs://immoscope-ai-datalake` : accès uniforme, accès public bloqué |
| Compte de service | `immoscope-pipeline@immoscope-ai.iam.gserviceaccount.com`, rôle `storage.objectAdmin` sur le bucket seulement |
| VM | `immoscope-vm`, e2-standard-4 (4 vCPU, 16 Go), Debian 12, disque 60 Go, Secure Boot |
| IP publique | `immoscope-ip` = 34.156.207.17 (statique) |
| Pare-feu | `immoscope-allow-web` (80/443 publics), `immoscope-allow-iap-ssh` (22 depuis IAP seulement) ; les règles par défaut `default-allow-ssh` et `default-allow-rdp`, ouvertes à Internet, sont supprimées |
| Relais Cloud Run | `immoscope-relais-app`, `-airflow`, `-kibana` (Caddy, 0 instance au repos), compte de service `immoscope-relais` |
| Secrets (Secret Manager) | `immoscope-demo-password` (compte admin `immoscope`), `immoscope-jury-password` (compte `jury`), `immoscope-proxy-key` (relais → VM), `immoscope-alert-url` (sujet ntfy des alertes) |
| Budget | 150 €/mois sur le projet, alertes à 50 %, 90 %, 100 % et 100 % prévisionnel |

Aucune clé JSON de compte de service : la VM utilise le compte de service attaché,
le poste de développement `gcloud auth application-default login`.

## Exposition

```
navigateur -> Firebase Hosting (*.web.app) -> relais Cloud Run -> Caddy de la VM (sslip.io) -> service
```

| Service | URL publique | Adresse directe | Accès |
|---|---|---|---|
| Application | https://immoscope-ai.web.app | https://immoscope.34-156-207-17.sslip.io | public, lecture seule |
| Airflow | https://immoscope-airflow.web.app | https://airflow.34-156-207-17.sslip.io | compte `jury` (Viewer) ou `immoscope` (Admin) |
| Kibana | https://immoscope-kibana.web.app | https://kibana.34-156-207-17.sslip.io | compte `jury` (lecture) ou `immoscope` (admin) |

- Firebase ne transmet qu'un cookie, nommé `__session` : Airflow et Kibana sont configurés avec ce nom.
- Le relais ajoute l'en-tête secret `X-Proxy-Key` ; Caddy n'accepte le nom public qu'avec cet en-tête.
- Elasticsearch (sécurité X-Pack active) et les ports internes ne sont publiés que sur 127.0.0.1.
- Les adresses directes utilisent des certificats Let's Encrypt obtenus par Caddy.

## Déployer ou mettre à jour

```bash
bash infra/gcp/deploy.sh               # URLs publiques + code + secrets + docker compose sur la VM
bash infra/gcp/deploy.sh --skip-urls   # sans toucher aux relais ni à Firebase
```

Première fois seulement : Firebase doit être ajouté au projet par un propriétaire, qui accepte
les conditions sur https://console.firebase.google.com (« Ajouter Firebase à un projet Google Cloud »).

`deploy.sh` recrée les conteneurs dont l'image ou la configuration a changé : ne pas le lancer
pendant un run du DAG.

Lire le mot de passe du jury, ou retrouver le sujet ntfy des alertes :

```bash
gcloud secrets versions access latest --secret immoscope-jury-password --project immoscope-ai
gcloud secrets versions access latest --secret immoscope-alert-url --project immoscope-ai
```

## Coûts et arrêt

VM e2-standard-4 ≈ 0,15 €/h (~110 €/mois allumée en continu), disque et IP ≈ 10 €/mois.
Firebase Hosting et les relais Cloud Run restent dans les quotas gratuits à l'échelle d'une démo.
Arrêter la VM entre deux démos (les données restent dans GCS et sur le disque) :

```bash
gcloud compute instances stop immoscope-vm --zone=europe-west1-b --project=immoscope-ai
gcloud compute instances start immoscope-vm --zone=europe-west1-b --project=immoscope-ai
```

Au redémarrage, Docker relance la stack (`restart: unless-stopped`) ; l'IP est statique,
les URLs ne changent pas.
