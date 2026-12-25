# Architecture ImmoScope AI

## Chaîne de traitement

```mermaid
flowchart LR
  subgraph Sources["Sources ouvertes (API REST, sans clé)"]
    DVF[DVF géolocalisées]
    DPE[DPE ADEME<br/>hebdomadaire]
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
  Sources -->|Python, 7 tâches + archive DPE| RAW
  RAW -->|Spark : typage, dédoublonnage, contrôles| FMT
  FMT -->|Spark : jointures commune x type| USE
  FMT -->|Spark : vente x DPE à l'adresse| USE
  USE -->|scikit-learn : prix de référence au m²| USE
  USE -->|ImmoScore| USE
  FMT & USE -->|Spark| ICE[(Apache Iceberg<br/>snapshots, time travel)]
  USE --> ES[(Elasticsearch<br/>index versionnés + alias<br/>sécurité X-Pack)]
  ES --> KB[Kibana<br/>tableau de bord]
  ES --> APP[FastAPI + React<br/>recommandation personnalisée]
```

Tout est orchestré par un seul DAG Airflow (`dags/immoscope_pipeline.py`), un run par jour,
sur une VM GCE (`docker compose` + surcouche `docker-compose.gcp.yml`), derrière Caddy en HTTPS.

## Exposition publique

```mermaid
flowchart LR
  U[Navigateur] -->|HTTPS| FH[Firebase Hosting<br/>immoscope-ai.web.app<br/>immoscope-airflow.web.app<br/>immoscope-kibana.web.app]
  FH -->|réécriture ** | CR[Relais Cloud Run<br/>Caddy, image publique]
  CR -->|HTTPS + X-Proxy-Key<br/>+ X-Public-Host| VM[Caddy de la VM<br/>*.sslip.io]
  VM --> A[app:8000]
  VM --> AF[airflow-webserver:8080]
  VM --> K[kibana:5601]
```

- Firebase Hosting donne des noms `*.web.app` gratuits avec un certificat Google ; il ne peut
  réécrire que vers Cloud Run, d'où un relais Caddy minimal par service (aucune image à construire).
- Le relais ajoute une clé secrète (`immoscope-proxy-key`) : seules ces requêtes peuvent imposer
  l'hôte public (`X-Forwarded-Host`) vu par Airflow et Kibana, pour des liens et redirections corrects.
- Firebase ne transmet que le cookie `__session` : c'est le nom du cookie de session d'Airflow
  (`airflow/webserver_config.py`) et de Kibana (`infra/kibana/kibana.yml`).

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
| Table format | Apache Iceberg 1.6 (catalogue Hadoop sur GCS) | snapshots et time travel sans service de catalogue à héberger |
| URL publiques | Firebase Hosting + relais Cloud Run | noms `*.web.app` gratuits, sans nom de domaine à acheter |
| Comptes | sécurité X-Pack (rôles `immoscope_lecture`, `immoscope_api`), rôles Airflow | compte de démonstration en lecture seule pour le jury |

## Règles du pipeline

- **Idempotence** : chaque tâche supprime puis réécrit le dossier `<dateVersion>` qu'elle
  produit ; chaque index Elasticsearch est recréé pour la date puis l'alias bascule.
- **Source indisponible** : `reuse_if_unavailable` (`sources/common.py`) reprend la dernière collecte
  d'une source de référence, 45 jours au plus, et garde sa date d'origine dans le manifeste.
- **Qualité** : `src/immoscope/quality.py` fait échouer la tâche si les données sont vides,
  dupliquées, incomplètes ou hors des plages plausibles ; le modèle doit battre la baseline.
- **Alertes** : `src/immoscope/alerts.py` ; `on_failure_callback` (après les reprises) et
  `sla_miss_callback` (SLA de 3 h) envoient une notification à `ALERT_WEBHOOK_URL` : sujet ntfy
  (notification push avec titre, priorité et lien vers le journal) ou webhook JSON générique.
- **Traçabilité** : chaque ingestion écrit un `_manifest.json` (URL, date de collecte,
  SHA-256, volumes) repris dans la page « Méthode » de l'application.
- **RGPD** : uniquement des données ouvertes, sans nom ni identité ; les adresses ne servent
  qu'au rapprochement vente x DPE dans le data lake et ne sont jamais exposées ; pages non
  indexées (`X-Robots-Tag: noindex`) ; le profil investisseur n'est jamais enregistré.

## Rapprochement vente DVF x DPE

- **Clé** : code INSEE, numéro dans la voie, nom de voie normalisé (`street_key` : majuscules,
  sans accents, type de voie retiré, abréviations unifiées « ST », « GAL », « MAL », mots vides
  retirés), type de logement.
- **Filtres** : surface à 7 % près (2 m² au moins), DPE établi entre 4 ans avant et 1 an après
  la vente. **Choix** : écart de surface le plus faible, puis DPE antérieur à la vente, puis
  date la plus proche. Un rapprochement est « sûr » quand tous les candidats ont la même étiquette.
- **Archive** : la base DPE actuelle commence en juillet 2021 ; les années closes sont
  téléchargées une fois (`ingest_dpe_archive`, manifeste écrit en dernier) et réutilisées
  jusqu'au 1er janvier suivant ; la fenêtre glissante de 365 jours couvre le reste.
- **Valeur verte** : écart médian du prix au m² d'une vente à la médiane de sa commune, de son
  type et de son année (10 ventes au moins), par étiquette, sur les rapprochements sûrs.

## Prix au m² DVF

Une mutation DVF peut porter sur plusieurs locaux (une ligne par local, même valeur foncière).
Le prix au m² n'est donc calculé que pour les ventes d'un seul logement (appartement ou maison,
dépendances acceptées), de plus de 9 m², à prix positif, puis borné entre 500 et 40 000 €/m².

## Modèle de prix de référence

- **Cible** : prix au m² d'une vente. **Variables** : type, surface, pièces, position,
  distance à la gare, date, étiquette DPE et année de construction du logement quand la vente
  est rapprochée, et l'environnement de la commune (loyer d'annonce, niveau de
  vie, densité, croissance démographique, vacance, part de locataires, passoires thermiques,
  âge du bâti, gares, risques). Les prix de marché agrégés sont exclus (fuite de données).
- **Validation temporelle** : entraînement sur les ventes antérieures aux 12 derniers mois,
  test sur les 12 derniers mois.
- **Baseline** : médiane du prix au m² de la commune (par type) sur la période d'entraînement.
- **Métriques** : MAE en €/m² (principale), MAPE, R², couverture de l'intervalle 10 %-90 %.
- **Usage** : la décote médiane (prix réel / prix prédit − 1) des ventes récentes d'une
  commune alimente la composante « potentiel de valorisation » de l'ImmoScore. Une décote
  peut aussi traduire un défaut non mesuré : elle est présentée comme un signal, pas une preuve.
