# Architecture ImmoScope AI

## Chaîne de traitement

```mermaid
flowchart LR
  subgraph Sources["Sources ouvertes (API REST, sans clé)"]
    DVF[DVF géolocalisées]
    DPE[DPE ADEME<br/>quotidien]
    LOY[Carte des loyers]
    INSEE[INSEE Melodi]
    GEO[geo.api.gouv.fr]
    IDFM[IDF Mobilités]
    GR[Géorisques]
  end
  subgraph Lake["Data lake GCS gs://immoscope-ai-datalake"]
    RAW[(raw<br/>fichiers d'origine + manifeste)]
    FMT[(formatted<br/>Parquet, UTC)]
    USE[(usage<br/>indicateurs, modèle, scores)]
  end
  Sources -->|Python, 7 tâches| RAW
  RAW -->|Spark : typage, dédoublonnage, contrôles| FMT
  FMT -->|Spark : jointures commune x type| USE
  USE -->|scikit-learn : prix de référence au m²| USE
  USE -->|ImmoScore| USE
  USE --> ES[(Elasticsearch<br/>index versionnés + alias)]
  ES --> KB[Kibana<br/>tableau de bord]
  ES --> APP[FastAPI + React<br/>recommandation personnalisée]
```

Tout est orchestré par un seul DAG Airflow (`dags/immoscope_pipeline.py`), un run par jour,
sur une VM GCE (`docker compose` + surcouche `docker-compose.gcp.yml`), derrière Caddy en HTTPS.

## Choix techniques

| Besoin | Choix | Pourquoi |
|---|---|---|
| Orchestration | Airflow 2.9 (LocalExecutor) dans docker compose | exigence « une seule commande » du sujet ; même stack en local et sur la VM |
| Stockage | dossier local, ou bucket GCS `immoscope-ai-datalake` | GCS = stockage distribué (bonus du sujet) |
| Transformation | PySpark 3.5 en `local[*]` dans le conteneur Airflow, pool de 2 jobs | Spark sans cluster à payer ; connecteur GCS « shaded » dans l'image |
| Format | Parquet partitionné par département | lecture sélective, typage conservé |
| ML | scikit-learn `HistGradientBoostingRegressor` + régressions quantiles | rapide sur ~1 M de ventes, gère les valeurs manquantes |
| Index / dashboard | Elasticsearch + Kibana 8.15, objets Kibana décrits en code | exigé par le sujet ; rien à recréer à la main |
| Application | FastAPI + React (Vite, Leaflet, Recharts), une seule image | le profil est calculé à la volée, jamais stocké |
| Cloud | VM GCE e2-standard-4 + GCS dans le projet `immoscope-ai` | ~10 fois moins cher que Cloud Composer pour un projet d'étude |

## Règles du pipeline

- **Idempotence** : chaque tâche supprime puis réécrit le dossier `<dateVersion>` qu'elle
  produit ; chaque index Elasticsearch est recréé pour la date puis l'alias bascule.
- **Qualité** : `src/immoscope/quality.py` fait échouer la tâche si les données sont vides,
  dupliquées, incomplètes ou hors des plages plausibles ; le modèle doit battre la baseline.
- **Alertes** : `on_failure_callback` journalise l'échec et appelle `ALERT_WEBHOOK_URL`
  si elle est définie ; SLA de 3 h par tâche.
- **Traçabilité** : chaque ingestion écrit un `_manifest.json` (URL, date de collecte,
  SHA-256, volumes) repris dans la page « Méthode » de l'application.
- **RGPD** : uniquement des données ouvertes ; les DPE et ventes sont agrégés par
  commune avant exposition ; le profil investisseur n'est jamais enregistré.

## Prix au m² DVF

Une mutation DVF peut porter sur plusieurs locaux (une ligne par local, même valeur foncière).
Le prix au m² n'est donc calculé que pour les ventes d'un seul logement (appartement ou maison,
dépendances acceptées), de plus de 9 m², à prix positif, puis borné entre 500 et 40 000 €/m².

## Modèle de prix de référence

- **Cible** : prix au m² d'une vente. **Variables** : type, surface, pièces, position,
  distance à la gare, date, et l'environnement de la commune (loyer d'annonce, niveau de
  vie, densité, croissance démographique, vacance, part de locataires, passoires thermiques,
  âge du bâti, gares, risques). Les prix de marché agrégés sont exclus (fuite de données).
- **Validation temporelle** : entraînement sur les ventes antérieures aux 12 derniers mois,
  test sur les 12 derniers mois.
- **Baseline** : médiane du prix au m² de la commune (par type) sur la période d'entraînement.
- **Métriques** : MAE en €/m² (principale), MAPE, R², couverture de l'intervalle 10 %-90 %.
- **Usage** : la décote médiane (prix réel / prix prédit − 1) des ventes récentes d'une
  commune alimente la composante « potentiel de valorisation » de l'ImmoScore. Une décote
  peut aussi traduire un défaut non mesuré : elle est présentée comme un signal, pas une preuve.
