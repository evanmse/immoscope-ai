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
| Application | https://immoscope-ai.web.app | public (lecture seule) |
| Article de blog | https://immoscope-ai.web.app/article | public |
| API (OpenAPI) | https://immoscope-ai.web.app/api/docs | public |
| Airflow | https://immoscope-airflow.web.app | compte `jury` (lecture seule) ou `immoscope` (admin) |
| Kibana | https://immoscope-kibana.web.app | compte `jury` (lecture seule) ou `immoscope` (admin) |

Les mots de passe sont dans Secret Manager :

```bash
gcloud secrets versions access latest --secret=immoscope-jury-password --project=immoscope-ai   # compte jury
gcloud secrets versions access latest --secret=immoscope-demo-password --project=immoscope-ai   # compte immoscope
```

Les URL `*.web.app` (Firebase Hosting, gratuit) passent par un relais Cloud Run jusqu'à la
VM ; les adresses directes `https://<service>.34-156-207-17.sslip.io` restent valables.
Livrables : [rapport PDF](docs/livrables/ImmoScope_AI_rapport.pdf), vidéo de démonstration
(`docs/livrables/video/`, hors Git) et [article](https://immoscope-ai.web.app/article).

## Démarrage en une commande

Prérequis : Docker et Docker Compose v2.24+, 10 Go de RAM libres. Aucune clé d'API :
toutes les sources sont ouvertes.

```bash
cp .env.example .env      # puis changer les mots de passe (Airflow, Elasticsearch, comptes de démo)
docker compose up -d      # premier lancement : construction des images (~8 min)
```

| Service | URL locale |
|---|---|
| Application | http://localhost:8000 |
| Airflow | http://localhost:8088 (`AIRFLOW_ADMIN_USER`, ou `jury` / `JURY_PASSWORD` en lecture seule) |
| Kibana | http://localhost:5601 (`immoscope` / `DEMO_PASSWORD`, ou `jury` / `JURY_PASSWORD`) |
| Elasticsearch | http://localhost:9200 (local uniquement, `elastic` / `ELASTIC_PASSWORD`) |

Elasticsearch tourne avec la sécurité X-Pack : le service `es-setup` crée à chaque démarrage
les rôles et les comptes (`immoscope_app` en lecture seule pour l'API, `jury` en lecture
seule pour Kibana, `immoscope` administrateur).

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
ingestion (7 API + archive DPE) ──► formatting (Spark) ──► usage ─────────────────────► exposition
 dvf, dpe, loyers, insee,           Parquet, dates UTC,     combine (Spark)               index_elasticsearch
 communes, gares, risques,          dédoublonnage,          match_dvf_dpe (Spark)         publish_kibana_dashboard
 dpe_archive (années closes)        contrôles qualité       train_price_model (ML)
                                                            score_opportunities ──► lakehouse : publish_iceberg
```

- **Idempotence** : chaque tâche supprime puis réécrit le dossier `<dateVersion>` qu'elle
  produit ; les index Elasticsearch sont versionnés par date derrière un alias ; les tables
  Iceberg remplacent leur partition `date_version`.
- **Qualité** : contrôles entre couches (volumes, unicité, valeurs vides, plages
  plausibles) dans `src/immoscope/quality.py` ; la tâche échoue au lieu de propager.
- **Source indisponible** : si le site d'une source de référence (loyers, INSEE, communes, gares,
  Géorisques) ne répond pas, la dernière collecte (45 jours au plus) est reprise avec sa vraie
  date, et une alerte part. DVF et DPE en sont exclus : leur absence reste un échec visible.
- **Supervision** : 2 reprises par tâche, SLA de 3 h ; échec ou SLA dépassé envoient une
  notification à `ALERT_WEBHOOK_URL` (`https://ntfy.sh/<sujet>` pour une notification push
  sur téléphone, ou tout webhook Slack / Discord / Google Chat). Test de bout en bout :
  `airflow dags trigger immoscope_test_alerte` (une tâche qui échoue exprès).

### Ventes × DPE et valeur verte

`match_dvf_dpe` relie chaque vente DVF au DPE de son logement : adresses normalisées des deux
côtés (numéro, voie sans accents ni abréviations, commune), même type de logement, surface à
7 % près, DPE établi entre 4 ans avant et 1 an après la vente. L'archive des DPE des années
closes (depuis juillet 2021) est téléchargée une fois par an (`ingest_dpe_archive`) puis
réutilisée. Sorties : `usage/real_estate/sales_dpe` (une ligne par vente rapprochée) et
`usage/real_estate/green_value` (écart de prix médian par étiquette, région et département).
L'étiquette rapprochée sert aussi de variable au modèle de prix.

### Apache Iceberg

`publish_iceberg` publie `formatted.transactions`, `formatted.dpe`, `usage.market_indicators`,
`usage.opportunity_scores` et `usage.sales_dpe` dans un catalogue Iceberg (type Hadoop,
entrepôt `<racine du lac>/iceberg`), partitionnés par `date_version`, rétention 30 jours.
Démonstration des snapshots et du « time travel » :

```bash
docker compose exec airflow-scheduler python /opt/airflow/scripts/iceberg_demo.py 93008
```

## Data lake

Convention : `data/<layer>/<group>/<dataEntity>/<dateVersion>/<partition>/<fichier>`

```
data/
├── raw/
│   ├── real_estate/dvf/2026-12-09/code_departement=75/dvf_75_2024.csv.gz
│   ├── real_estate/rents/2026-12-09/type_bien=appartement/pred-app-mef-dhup.csv
│   ├── energy/dpe/2026-12-09/code_departement=93/dpe_93_0001.json.gz
│   ├── energy/dpe_archive/2026-12-23/code_departement=93/dpe_archive_93_2023_0001.json.gz
│   ├── territory/{insee,communes,risks}/2026-12-09/…
│   └── mobility/stations/2026-12-09/gares_idf.json          (+ _manifest.json par source)
├── formatted/   (Parquet : transactions, dpe, dpe_archive, rents, insee_indicators, communes, stations, risks)
└── usage/
    ├── real_estate/market_indicators/2026-12-09/    indicateurs commune × type de bien
    ├── real_estate/price_model/2026-12-09/          metrics.json + model.joblib
    ├── real_estate/price_predictions/2026-12-09/    ventes de test, prix prédit, écart
    ├── real_estate/opportunity_scores/2026-12-09/   ImmoScore /100
    ├── real_estate/sales_dpe/2026-12-23/            vente DVF × DPE de son logement
    ├── real_estate/green_value/2026-12-23/          écart de prix par étiquette (+ _summary.json)
    └── energy/dpe_daily/2026-12-09/                 DPE par jour × commune × étiquette
```

iceberg/       tables Apache Iceberg (métadonnées, snapshots), à côté de data/

- En local, le data lake est le dossier `./datalake` (autorisé par le sujet).
- Sur GCP, c'est le bucket `gs://immoscope-ai-datalake` (stockage distribué) :
  `docker compose -f docker-compose.yml -f docker-compose.gcp.yml up -d`.

## Sources (aucune clé d'API)

| Source | Contenu | Fréquence | Accès |
|---|---|---|---|
| DVF géolocalisées (DGFiP / Etalab) | ventes réelles, prix, surfaces, coordonnées | semestrielle | fichiers data.gouv |
| **DPE ADEME** (`dpe03existant`) | étiquette énergie, consommation, année de construction | **hebdomadaire** | API Data Fair |
| Carte des loyers 2025 (ministère / ANIL) | loyer d'annonce au m² par commune | annuelle | API data.gouv.fr |
| INSEE, comparateur de territoires | population, niveau de vie, vacance, emplois | annuelle | catalogue Melodi |
| Découpage administratif | communes, arrondissements, centres | annuelle | geo.api.gouv.fr |
| Île-de-France Mobilités | gares et stations | mensuelle | API Opendatasoft |
| Géorisques (GASPAR) | risques recensés par commune | mensuelle | API Géorisques |

Chaque observation garde sa date réelle : une donnée ancienne n'est jamais présentée
comme actuelle (DVF est publié avec plusieurs mois de décalage ; l'ADEME a suspendu la mise à
jour des DPE du 15/12/2026 à début janvier 2027, le dernier DPE disponible date du 09/12/2026). RGPD : uniquement des
données ouvertes, sans nom ni identité ; l'application n'affiche aucune adresse, demande aux
moteurs de recherche de ne pas indexer ses pages (conditions de réutilisation de DVF) et
n'enregistre jamais le profil investisseur saisi.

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

## Livrables

`docs/livrables/` produit le rapport, les captures et la vidéo à partir de l'application en ligne :

```bash
cd docs/livrables && npm install       # playwright-core (utilise le Chromium du cache Playwright)
node login.mjs                         # facultatif : vous vous connectez à Airflow et Kibana
node captures.mjs                      # captures/*.png
python3 rapport.py && node pdf.mjs     # ImmoScope_AI_rapport.pdf (10 pages au plus)
node video.mjs                         # video/ImmoScope_AI_demo.mp4 (voix off macOS `say`, ffmpeg)
```

## Usage de l'IA générative

Projet réalisé avec **Claude Code** (Anthropic), un assistant qui écrit et exécute du code. Le
sujet, les objectifs et les grands choix (GCS et VM, région pilote, application web, budget)
viennent des auteurs. L'assistant a écrit la majeure partie du code, des tests et de
l'infrastructure, ainsi que la première version de la documentation, du rapport, de l'article et
du script de la vidéo. Le résultat a été contrôlé par l'exécution : tests unitaires, contrôles
qualité bloquants, runs réels sur les données publiques.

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
