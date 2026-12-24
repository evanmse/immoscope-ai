"""Inventaire du data lake par dateVersion : lignes et empreinte du contenu (test d'idempotence).

    docker compose exec airflow-scheduler python /opt/airflow/scripts/inventaire.py 2026-12-21 2026-12-22

L'empreinte ne dépend ni de l'ordre des lignes ni du découpage en fichiers : deux exécutions
d'une même date donnent la même empreinte si et seulement si les données sont identiques.
Sortie : une ligne JSON par date.
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, "/opt/airflow/src")

import pandas as pd  # noqa: E402

from immoscope import datalake  # noqa: E402

TABLES = [("formatted", "real_estate", "transactions"), ("formatted", "energy", "dpe"),
          ("usage", "real_estate", "market_indicators"), ("usage", "real_estate", "opportunity_scores"),
          ("usage", "real_estate", "sales_dpe"), ("usage", "real_estate", "green_value")]


def fingerprint(uri: str) -> dict | None:
    if not datalake.exists(uri):
        return None
    df = datalake.read_parquet(uri)
    df = df[sorted(df.columns)]
    for col in df.columns:  # listes et dictionnaires ne sont pas hachables ; flottants à 6 décimales
        if df[col].dtype == object:
            df[col] = df[col].astype(str)
        elif pd.api.types.is_float_dtype(df[col]):
            df[col] = df[col].round(6)
        elif isinstance(df[col].dtype, pd.CategoricalDtype):
            df[col] = df[col].astype(str)
    total = int(pd.util.hash_pandas_object(df, index=False).sum())
    return {"lignes": len(df), "colonnes": len(df.columns), "empreinte": f"{total & (2**64 - 1):016x}"}


for dv in sys.argv[1:]:
    with ThreadPoolExecutor(3) as pool:
        res = pool.map(fingerprint, [datalake.path(*t, dv) for t in TABLES])
        print(json.dumps({"date": dv, **{t[2]: r for t, r in zip(TABLES, res, strict=True)}}), flush=True)
