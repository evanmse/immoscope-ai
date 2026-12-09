# Architecture ImmoScope AI

## Chaîne de traitement

```mermaid
flowchart LR
  subgraph Sources
    DVF[DVF géolocalisées]
    DPE[DPE ADEME]
    INSEE[INSEE]
    LOY[Carte des loyers]
  end
  subgraph Lake["Data lake (local ou GCS)"]
    RAW[(raw)]
    FMT[(formatted<br/>Parquet puis Iceberg)]
    USE[(usage)]
  end
  DVF & DPE & INSEE & LOY -->|Python, API REST| RAW
  RAW -->|Spark : typage, dates UTC, contrôles| FMT
  FMT -->|Spark : jointures commune / parcelle| USE
  USE -->|ML : prix de référence au m²| USE
  USE -->|ImmoScore| ES[(Elasticsearch)]
  ES --> KB[Kibana]
  ES --> APP[App FastAPI + React]
```

Tout est orchestré par un seul DAG Airflow (`dags/immoscope_pipeline.py`), un run par jour.

## Choix techniques

| Besoin | Choix | Pourquoi |
|---|---|---|
| Orchestration | Airflow 2.9 (LocalExecutor) dans docker compose | exigence « une seule commande » du sujet ; même stack en local et sur la VM |
| Stockage | dossier local, ou bucket GCS `immoscope-ai-datalake` | GCS donne le point « distributed file system » |
| Transformation | PySpark 3.5 en `local[*]` dans le conteneur Airflow | point Spark du sujet sans cluster à payer ; Dataproc Serverless possible plus tard |
| Format | Parquet, puis Apache Iceberg | Iceberg = point « table format » |
| Index / dashboard | Elasticsearch + Kibana 8.15 | exigé par le sujet |
| ML | scikit-learn / XGBoost | prix de référence au m², baseline = médiane communale, métrique MAE |
| Cloud | VM GCE + GCS dans le projet `immoscope-ai` | moins cher que Cloud Composer (~350 €/mois) pour un projet d'étude |

## Règles du pipeline

- **Idempotence** : chaque tâche supprime puis réécrit le dossier `<dateVersion>` qu'elle produit.
- **Qualité** : `src/immoscope/quality.py` fait échouer la tâche si les données sont vides, incohérentes ou absurdes.
- **Alertes** : `on_failure_callback` journalise l'échec et appelle `ALERT_WEBHOOK_URL` si elle est définie.
- **RGPD** : le data lake ne contient que des données ouvertes. Les profils investisseurs restent dans la base de l'application, hors data lake.

## Prix au m² DVF

Une mutation DVF peut porter sur plusieurs locaux (une ligne par local, même valeur foncière).
Le prix au m² n'est donc calculé que pour les ventes d'un seul logement (appartement ou maison),
de plus de 9 m², à prix positif.
