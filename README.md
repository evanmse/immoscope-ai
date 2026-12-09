# ImmoScope AI

Moteur Big Data qui croise sept sources de données ouvertes (immobilier, énergie,
loyers, démographie, transports, risques) pour classer les communes d'Île-de-France
selon leur intérêt pour un investissement locatif, puis recommande les secteurs
adaptés au profil d'un investisseur (budget, apport, revenus, objectif, risque).

Projet d'étude « Big Data Project » : ingestion par API REST, data lake
`raw → formatted → usage` sur GCS, transformation Spark, modèle de machine learning
évalué contre une baseline, indexation Elasticsearch, tableau de bord Kibana,
application web FastAPI + React, le tout orchestré par un DAG Airflow.

## Démo en ligne

| Service | URL | Accès |
|---|---|---|
| Application | https://immoscope.34-156-207-17.sslip.io | public (lecture seule) |
| Airflow | https://airflow.34-156-207-17.sslip.io | compte `immoscope` |
| Kibana | https://kibana.34-156-207-17.sslip.io | compte `immoscope` |
| API (OpenAPI) | https://immoscope.34-156-207-17.sslip.io/api/docs | public |

Le mot de passe du compte `immoscope` est dans Secret Manager :

```bash
gcloud secrets versions access latest --secret=immoscope-demo-password --project=immoscope-ai
```

## Démarrage en une commande

Prérequis : Docker et Docker Compose v2.24+, 10 Go de RAM libres. Aucune clé d'API :
toutes les sources sont ouvertes.

```bash
cp .env.example .env      # puis changer AIRFLOW_ADMIN_PASSWORD
docker compose up -d      # premier lancement : construction des images (~8 min)
```

| Service | URL locale |
|---|---|
| Application | http://localhost:8000 |
| Airflow | http://localhost:8088 (identifiants du `.env`) |
| Kibana | http://localhost:5601 (tableau de bord « ImmoScope AI ») |
| Elasticsearch | http://localhost:9200 (local uniquement) |

Le DAG `immoscope_pipeline` est actif dès le démarrage et tourne chaque jour : son
premier run part tout seul. Il ingère, formate, combine, entraîne le modèle, calcule
l'ImmoScore, indexe dans Elasticsearch et importe le tableau de bord Kibana.
Pour le relancer : bouton ▶ dans Airflow, ou

```bash
docker compose exec airflow-scheduler airflow dags trigger immoscope_pipeline
```

Rattrapage d'une date passée (le DAG est idempotent : la date est réécrite, sans doublon) :

```bash
docker compose exec airflow-scheduler airflow dags backfill -s 2026-12-01 -e 2026-12-03 immoscope_pipeline
```

Pour une démo plus rapide en local, réduire le périmètre dans `.env` :
`PILOT_DEPARTMENTS=92`, `DVF_YEARS=2023,2024,2025`, `DPE_WINDOW_DAYS=60`.

## Le DAG

```
ingestion (7 API) ──► formatting (7 jobs Spark) ──► usage ──────────────────────► exposition
 dvf, dpe, loyers,      Parquet, dates UTC,          combine (Spark)               index_elasticsearch
 insee, communes,       dédoublonnage,               train_price_model (ML)        publish_kibana_dashboard
 gares, risques         contrôles qualité            score_opportunities
```

- **Idempotence** : chaque tâche supprime puis réécrit le dossier `<dateVersion>` qu'elle
  produit ; les index Elasticsearch sont versionnés par date derrière un alias.
- **Qualité** : contrôles entre couches (volumes, unicité, valeurs vides, plages
  plausibles) dans `src/immoscope/quality.py` ; la tâche échoue au lieu de propager.
- **Supervision** : 2 reprises par tâche, SLA de 3 h, alerte webhook (`ALERT_WEBHOOK_URL`).

## Data lake

Convention : `data/<layer>/<group>/<dataEntity>/<dateVersion>/<partition>/<fichier>`

```
data/
├── raw/
│   ├── real_estate/dvf/2026-12-09/code_departement=75/dvf_75_2024.csv.gz
│   ├── real_estate/rents/2026-12-09/type_bien=appartement/pred-app-mef-dhup.csv
│   ├── energy/dpe/2026-12-09/code_departement=93/dpe_93_0001.json.gz
│   ├── territory/{insee,communes,risks}/2026-12-09/…
│   └── mobility/stations/2026-12-09/gares_idf.json          (+ _manifest.json par source)
├── formatted/   (Parquet : transactions, dpe, rents, insee_indicators, communes, stations, risks)
└── usage/
    ├── real_estate/market_indicators/2026-12-09/    indicateurs commune × type de bien
    ├── real_estate/price_model/2026-12-09/          metrics.json + model.joblib
    ├── real_estate/price_predictions/2026-12-09/    ventes de test, prix prédit, écart
    ├── real_estate/opportunity_scores/2026-12-09/   ImmoScore /100
    └── energy/dpe_daily/2026-12-09/                 DPE par jour × commune × étiquette
```

- En local, le data lake est le dossier `./datalake` (autorisé par le sujet).
- Sur GCP, c'est le bucket `gs://immoscope-ai-datalake` (stockage distribué) :
  `docker compose -f docker-compose.yml -f docker-compose.gcp.yml up -d`.

## Sources (aucune clé d'API)

| Source | Contenu | Fréquence | Accès |
|---|---|---|---|
| DVF géolocalisées (DGFiP / Etalab) | ventes réelles, prix, surfaces, coordonnées | semestrielle | fichiers data.gouv |
| **DPE ADEME** (`dpe03existant`) | étiquette énergie, consommation, année de construction | **quotidienne** | API Data Fair |
| Carte des loyers 2025 (ministère / ANIL) | loyer d'annonce au m² par commune | annuelle | API data.gouv.fr |
| INSEE, comparateur de territoires | population, niveau de vie, vacance, emplois | annuelle | catalogue Melodi |
| Découpage administratif | communes, arrondissements, centres | annuelle | geo.api.gouv.fr |
| Île-de-France Mobilités | gares et stations | mensuelle | API Opendatasoft |
| Géorisques (GASPAR) | risques recensés par commune | mensuelle | API Géorisques |

Chaque observation garde sa date réelle : une donnée ancienne n'est jamais présentée
comme actuelle (DVF est publié avec plusieurs mois de décalage). RGPD : uniquement des
données ouvertes et agrégées ; le profil investisseur saisi dans l'application n'est
jamais enregistré.

## Résultat : ImmoScore et recommandation

- **ImmoScore /100** par commune × type de bien : rentabilité (30 %), potentiel de
  valorisation (20 %), dynamique démographique et économique (15 %), attractivité
  locative (15 %), accessibilité (10 %), risques et qualité du bâti (10 %), moins des
  pénalités (marché peu liquide, loyer peu fiable, inondation, passoires thermiques).
  Sans prix ou sans loyer : « données insuffisantes » plutôt qu'une note inventée.
- **Modèle ML** : prix au m² de référence (gradient boosting), validation temporelle
  (test = 12 derniers mois), baseline = médiane communale, métrique MAE en €/m².
  L'écart entre prix réel et prix prédit révèle les secteurs vendus sous leur valeur.
- **Application** : l'investisseur saisit apport, budget, revenus, objectif et risque ;
  l'API simule achat, frais, travaux, crédit, loyer, rendements brut/net et cash-flow
  dans chaque commune, puis classe les communes avec des poids adaptés au profil,
  avec raisons, alertes et sources chiffrées.

## Développement

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt fastapi
ruff check src dags tests app/backend && pytest -q    # Java 17 requis pour les tests Spark
cd app/frontend && npm install && npm run dev:mock     # front seul, données de maquette
```

## Documentation

- [Architecture](docs/architecture.md)
- [Infrastructure GCP](infra/gcp/README.md)
- [Application web](app/README.md) et [contrat d'API](app/API.md)
