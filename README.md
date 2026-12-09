# ImmoScope AI

Moteur Big Data qui croise les données ouvertes immobilières, économiques et
géographiques françaises pour repérer les opportunités d'investissement locatif
adaptées au profil d'un investisseur (budget, apport, objectifs, risque).

Projet d'étude « Big Data Project » : ingestion par API REST, data lake
`raw → formatted → usage`, transformation Spark, indexation Elasticsearch,
tableau de bord Kibana, orchestration Airflow.

## Démarrage en une commande

Prérequis : Docker et Docker Compose v2, 8 Go de RAM libres.

```bash
cp .env.example .env      # puis changer AIRFLOW_ADMIN_PASSWORD
docker compose up -d      # premier lancement : construction de l'image (~5 min)
```

| Service | URL |
|---|---|
| Airflow | http://localhost:8088 (identifiants du `.env`) |
| Kibana | http://localhost:5601 |
| Elasticsearch | http://localhost:9200 (local uniquement) |

Le DAG `immoscope_pipeline` est actif dès le démarrage et tourne chaque jour.
Pour le lancer tout de suite : bouton ▶ dans Airflow, ou

```bash
docker compose exec airflow-scheduler airflow dags trigger immoscope_pipeline
```

Rattrapage d'une date passée (le DAG est idempotent : la date est réécrite, sans doublon) :

```bash
docker compose exec airflow-scheduler airflow dags backfill -s 2026-12-01 -e 2026-12-03 immoscope_pipeline
```

## Data lake

Convention : `data/<layer>/<group>/<dataEntity>/<dateVersion>/<partition>/<fichier>`

```
data/
├── raw/real_estate/dvf/2026-12-09/code_departement=75/dvf_75_2024.csv.gz
├── formatted/real_estate/transactions/2026-12-09/code_departement=75/*.parquet
└── usage/…   (indicateurs, rendements, opportunités, prédictions)
```

- En local, le data lake est le dossier `./datalake` (autorisé par le sujet).
- Sur GCP, c'est le bucket `gs://immoscope-ai-datalake` (stockage distribué) :

```bash
docker compose -f docker-compose.yml -f docker-compose.gcp.yml up -d
```

## Sources

| Source | Contenu | Fréquence | État |
|---|---|---|---|
| DVF géolocalisées (Etalab) | ventes réelles, prix, surfaces, coordonnées | semestrielle | ingestion + formatage faits |
| DPE ADEME | classe énergie, année de construction | **quotidienne** (source « daily » du sujet) | à faire |
| INSEE | population, revenus, chômage, vacance | annuelle | à faire |
| Carte des loyers (ANIL / DHUP) | loyers d'annonce au m² par commune | annuelle | à faire |
| Transport, Éducation, Géorisques, Banque de France | enrichissement du score | variable | plus tard |

Chaque observation garde sa date réelle : une donnée ancienne n'est jamais présentée comme actuelle.

## Développement

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
ruff check src dags tests && pytest -q      # Java 8+ requis pour les tests Spark
```

## Documentation

- [Architecture](docs/architecture.md)
- [Infrastructure GCP](infra/gcp/README.md)
- [Application web (à venir)](app/README.md)
