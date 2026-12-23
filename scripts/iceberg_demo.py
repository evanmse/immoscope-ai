"""Démonstration Iceberg : historique des snapshots et lecture d'un état passé (time travel).

    docker compose exec airflow-scheduler python /opt/airflow/scripts/iceberg_demo.py [code_insee]

Affiche, pour la table usage.opportunity_scores :
1. les snapshots (un par run du DAG) ;
2. l'ImmoScore d'une commune à chaque dateVersion ;
3. le nombre de lignes de la table telle qu'elle était au premier snapshot (VERSION AS OF).
"""

import sys

sys.path.insert(0, "/opt/airflow/src")

from immoscope.jobs.spark import session  # noqa: E402

code = sys.argv[1] if len(sys.argv) > 1 else "93008"  # Bobigny
spark = session("immoscope-iceberg-demo", iceberg=True)
t = "lake.usage.opportunity_scores"

print("\n== Snapshots ==")
spark.sql(f"SELECT committed_at, snapshot_id, operation, summary['added-records'] AS lignes_ajoutees "
          f"FROM {t}.snapshots ORDER BY committed_at").show(truncate=False)

print(f"== ImmoScore de la commune {code} par dateVersion ==")
spark.sql(f"SELECT date_version, type_local, immoscore, fiabilite FROM {t} "
          f"WHERE code_insee = '{code}' ORDER BY date_version, type_local").show(50, truncate=False)

first = spark.sql(f"SELECT snapshot_id FROM {t}.snapshots ORDER BY committed_at LIMIT 1").first()
if first:
    sid = first["snapshot_id"]
    print(f"== Time travel : la table au premier snapshot ({sid}) ==")
    spark.sql(f"SELECT count(*) AS lignes, count(DISTINCT date_version) AS versions FROM {t} VERSION AS OF {sid}") \
        .show()
    print("== La table aujourd'hui ==")
    spark.sql(f"SELECT count(*) AS lignes, count(DISTINCT date_version) AS versions FROM {t}").show()
