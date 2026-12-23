"""Modèle de prix de référence au m² (machine learning) et détection de décote.

Question : à quel prix au m² un logement « devrait-il » se vendre compte tenu de
ses caractéristiques (type, surface, pièces, position) et de son environnement
(loyers, revenus, démographie, parc énergétique, transports, risques) ?

- Validation temporelle : entraînement sur les ventes antérieures aux 12 derniers
  mois, test sur les 12 derniers mois (on prédit le futur, jamais le passé).
- Baseline : médiane du prix au m² de la commune (par type) sur la période d'entraînement.
- Modèle : HistGradientBoostingRegressor (perte absolue -> optimise la MAE),
  plus deux modèles quantiles (10 % et 90 %) pour l'intervalle d'incertitude.
- Métriques : MAE en €/m² (principale), MAPE, R², couverture de l'intervalle à 80 %.

Les variables de marché (prix médians, évolutions) ne sont PAS utilisées comme
entrées : elles contiendraient les prix de la période de test (fuite de données).

Quand la vente a été rapprochée de son DPE (job match_dvf_dpe), l'étiquette énergie et
l'année de construction du logement deviennent des variables ; sinon elles restent vides
(le gradient boosting gère les valeurs manquantes).

Sorties (usage/real_estate) : price_model (métriques + modèle), price_predictions
(ventes de test avec prix prédit et écart), price_model_communes (décote médiane).
"""

from __future__ import annotations

import io
import logging
from datetime import timedelta

import numpy as np
import pandas as pd

from immoscope import datalake, quality
from immoscope.sources.common import departments

log = logging.getLogger(__name__)

TYPES = ("Appartement", "Maison")
COMMUNE_FEATURES = [
    "loyer_m2", "niveau_vie_median", "taux_pauvrete_pct", "densite_hab_km2", "croissance_pop_annuelle_pct",
    "taux_vacance_pct", "part_locataires_pct", "part_passoires_pct", "annee_construction_mediane",
    "conso_m2_mediane", "nb_gares_1500m", "nb_risques", "emplois_par_actif",
]
SALE_FEATURES = [
    "maison", "surface_reelle_bati", "nombre_pieces_principales", "latitude", "longitude",
    "departement", "anciennete_annees", "distance_gare_km", "dpe_classe", "annee_construction_logement",
]
FEATURES = SALE_FEATURES + COMMUNE_FEATURES
SEED = 42


def load_sales(dv: str) -> pd.DataFrame:
    cols = ["id_mutation", "date_mutation_utc", "type_local", "prix_m2", "valeur_fonciere",
            "surface_reelle_bati", "nombre_pieces_principales", "latitude", "longitude",
            "code_insee", "nom_commune", "code_departement"]
    df = datalake.read_parquet(
        datalake.path("formatted", "real_estate", "transactions", dv), columns=cols,
        filters=[("code_departement", "in", departments())],
    )
    df = df[df["prix_m2"].notna() & df["type_local"].isin(TYPES) & df["prix_m2"].between(500, 40_000)]
    df["code_departement"] = df["code_departement"].astype(str)
    df["date_mutation_utc"] = pd.to_datetime(df["date_mutation_utc"], utc=True)
    return df.reset_index(drop=True)


def load_dpe_matches(dv: str) -> pd.DataFrame:
    """Étiquette (A=1 ... G=7) et année de construction du DPE apparié à chaque vente."""
    uri = datalake.path("usage", "real_estate", "sales_dpe", dv)
    if not datalake.exists(uri):
        log.warning("pas d'appariement DVF x DPE pour %s : variables DPE vides", dv)
        return pd.DataFrame({"id_mutation": pd.Series(dtype=str), "dpe_classe": pd.Series(dtype=float),
                             "annee_construction_logement": pd.Series(dtype=float)})
    m = datalake.read_parquet(uri, columns=["id_mutation", "etiquette_dpe", "annee_construction"])
    m["dpe_classe"] = m["etiquette_dpe"].map({lab: i + 1 for i, lab in enumerate("ABCDEFG")}).astype(float)
    m["annee_construction_logement"] = m["annee_construction"].astype(float)
    return m[["id_mutation", "dpe_classe", "annee_construction_logement"]]


def nearest_station_km(lat: np.ndarray, lon: np.ndarray, stations: pd.DataFrame) -> np.ndarray:
    from sklearn.neighbors import BallTree

    tree = BallTree(np.radians(stations[["latitude", "longitude"]].to_numpy()), metric="haversine")
    dist, _ = tree.query(np.radians(np.column_stack([lat, lon])), k=1)
    return dist[:, 0] * 6371.0


def build_features(sales: pd.DataFrame, communes: pd.DataFrame, stations: pd.DataFrame) -> pd.DataFrame:
    df = sales.merge(communes, on=["code_insee", "type_local"], how="left", suffixes=("", "_commune"))
    # Ventes sans géolocalisation DVF : centre de la commune.
    df["latitude"] = df["latitude"].fillna(df["latitude_commune"])
    df["longitude"] = df["longitude"].fillna(df["longitude_commune"])
    df = df[df["latitude"].notna() & df["longitude"].notna()].copy()
    df["maison"] = (df["type_local"] == "Maison").astype(int)
    df["departement"] = df["code_departement"].astype("category").cat.codes
    t0 = pd.Timestamp("2021-01-01", tz="UTC")
    df["anciennete_annees"] = (df["date_mutation_utc"] - t0).dt.days / 365.25
    df["distance_gare_km"] = nearest_station_km(df["latitude"].to_numpy(), df["longitude"].to_numpy(), stations)
    return df


def temporal_split(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.Timestamp]:
    cutoff = df["date_mutation_utc"].max() - timedelta(days=365)
    train, test = df[df["date_mutation_utc"] <= cutoff], df[df["date_mutation_utc"] > cutoff]
    # Valeurs extrêmes : bornes 1 %-99 % apprises sur l'entraînement seulement.
    bounds = train.groupby("type_local")["prix_m2"].quantile([0.01, 0.99]).unstack()
    def inside(part):
        b = bounds.loc[part["type_local"]].to_numpy()
        return part[(part["prix_m2"].to_numpy() >= b[:, 0]) & (part["prix_m2"].to_numpy() <= b[:, 1])]
    return inside(train), inside(test), cutoff


def baseline_predict(train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
    commune = train.groupby(["code_insee", "type_local"])["prix_m2"].median().rename("b_commune")
    dep = train.groupby(["code_departement", "type_local"])["prix_m2"].median().rename("b_dep")
    out = test.join(commune, on=["code_insee", "type_local"]).join(dep, on=["code_departement", "type_local"])
    return out["b_commune"].fillna(out["b_dep"]).fillna(train["prix_m2"].median()).to_numpy()


def make_model(loss: str = "absolute_error", quantile: float | None = None):
    from sklearn.ensemble import HistGradientBoostingRegressor

    params = dict(max_iter=900, learning_rate=0.08, max_leaf_nodes=63, min_samples_leaf=40,
                  l2_regularization=1.0, categorical_features=["departement"], random_state=SEED,
                  early_stopping=True, validation_fraction=0.1, n_iter_no_change=30)
    if quantile is not None:
        return HistGradientBoostingRegressor(loss="quantile", quantile=quantile, **params)
    return HistGradientBoostingRegressor(loss=loss, **params)


def metrics(y: np.ndarray, pred: np.ndarray) -> dict:
    from sklearn.metrics import mean_absolute_error, r2_score

    return {
        "mae": round(float(mean_absolute_error(y, pred)), 1),
        "mdae": round(float(np.median(np.abs(y - pred))), 1),
        "mape": round(float(np.mean(np.abs(y - pred) / y) * 100), 2),
        "r2": round(float(r2_score(y, pred)), 3),
    }


def importances(model, X: pd.DataFrame, y: np.ndarray) -> list[dict]:
    from sklearn.inspection import permutation_importance

    sample = X.sample(min(len(X), 20_000), random_state=SEED)
    res = permutation_importance(model, sample, y[X.index.get_indexer(sample.index)], n_repeats=3,
                                 random_state=SEED, scoring="neg_mean_absolute_error", n_jobs=1)
    imp = np.clip(res.importances_mean, 0, None)
    total = imp.sum() or 1.0
    ranked = sorted(zip(X.columns, imp / total, strict=True), key=lambda kv: -kv[1])
    return [{"variable": k, "importance": round(float(v), 4)} for k, v in ranked]


def run(date_version: str) -> dict:
    import joblib

    communes = datalake.read_parquet(
        datalake.path("usage", "real_estate", "market_indicators", date_version),
        columns=["code_insee", "type_local", "latitude", "longitude", *COMMUNE_FEATURES],
    ).rename(columns={"latitude": "latitude_commune", "longitude": "longitude_commune"})
    stations = datalake.read_parquet(datalake.path("formatted", "mobility", "stations", date_version),
                                     columns=["latitude", "longitude"])
    sales = load_sales(date_version).merge(load_dpe_matches(date_version), on="id_mutation", how="left")
    df = build_features(sales, communes, stations)
    train, test, cutoff = temporal_split(df)
    if len(train) < 10_000 or len(test) < 1_000:
        raise quality.DataQualityError(f"modèle : trop peu de ventes (train {len(train)}, test {len(test)})")
    log.info("modèle : %d ventes d'entraînement, %d de test (coupure %s)", len(train), len(test), cutoff.date())

    X_train, y_train = train[FEATURES], train["prix_m2"].to_numpy()
    X_test, y_test = test[FEATURES], test["prix_m2"].to_numpy()
    model = make_model().fit(X_train, y_train)
    low = make_model(quantile=0.1).fit(X_train, y_train)
    high = make_model(quantile=0.9).fit(X_train, y_train)

    pred, pred_low, pred_high = model.predict(X_test), low.predict(X_test), high.predict(X_test)
    pred_low, pred_high = np.minimum(pred_low, pred), np.maximum(pred_high, pred)
    base = baseline_predict(train, test)
    m_model, m_base = metrics(y_test, pred), metrics(y_test, base)
    coverage = float(np.mean((y_test >= pred_low) & (y_test <= pred_high)))
    by_type = {
        t: {"modele": metrics(y_test[mask], pred[mask]), "baseline": metrics(y_test[mask], base[mask]),
            "n_test": int(mask.sum())}
        for t in TYPES if (mask := (test["type_local"] == t).to_numpy()).sum() > 0
    }
    gain = round((1 - m_model["mae"] / m_base["mae"]) * 100, 1)
    # Le modèle doit battre la baseline, sinon on ne s'en sert pas pour détecter des décotes.
    if gain <= 0:
        raise quality.DataQualityError(f"modèle : MAE {m_model['mae']} ne bat pas la baseline {m_base['mae']}")

    report = {
        "date_version": date_version,
        "algorithme": "HistGradientBoostingRegressor (scikit-learn), perte absolue",
        "cible": "prix au m² d'une vente (appartement ou maison seul)",
        "baseline": "médiane du prix au m² de la commune (par type de bien) sur la période d'entraînement",
        "validation": "séparation temporelle : test = 12 derniers mois de ventes DVF",
        "periode_train": f"{train['date_mutation_utc'].min().date()} → {cutoff.date()}",
        "periode_test": f"{(cutoff + timedelta(days=1)).date()} → {test['date_mutation_utc'].max().date()}",
        "n_train": int(len(train)), "n_test": int(len(test)),
        "modele": m_model, "baseline_metrics": m_base, "gain_mae_pct": gain,
        "couverture_intervalle_80": round(coverage, 3),
        "par_type": by_type,
        "variables": FEATURES,
        "importances": importances(model, X_test.reset_index(drop=True), y_test),
        "iterations": int(model.n_iter_),
        "part_ventes_avec_dpe_pct": {
            "train": round(float(train["dpe_classe"].notna().mean()) * 100, 1),
            "test": round(float(test["dpe_classe"].notna().mean()) * 100, 1),
        },
    }
    out_dir = datalake.path("usage", "real_estate", "price_model", date_version)
    datalake.delete_prefix(out_dir)
    datalake.write_json(f"{out_dir}/metrics.json", report)
    buf = io.BytesIO()
    joblib.dump({"model": model, "low": low, "high": high, "features": FEATURES}, buf, compress=3)
    datalake.write_bytes(f"{out_dir}/model.joblib", buf.getvalue())

    preds = test[["id_mutation", "date_mutation_utc", "code_insee", "nom_commune", "code_departement",
                  "type_local", "surface_reelle_bati", "nombre_pieces_principales", "valeur_fonciere",
                  "prix_m2", "latitude", "longitude", "distance_gare_km"]].copy()
    preds["prix_m2_predit"] = pred.round(0)
    preds["prix_m2_predit_bas"] = pred_low.round(0)
    preds["prix_m2_predit_haut"] = pred_high.round(0)
    preds["ecart_pct"] = ((preds["prix_m2"] / preds["prix_m2_predit"] - 1) * 100).round(1)
    preds["sous_intervalle"] = preds["prix_m2"] < preds["prix_m2_predit_bas"]
    preds["date_version"] = date_version
    pred_dir = datalake.path("usage", "real_estate", "price_predictions", date_version)
    datalake.delete_prefix(pred_dir)
    datalake.write_parquet(preds, pred_dir)

    by_commune = preds.groupby(["code_insee", "type_local"]).agg(
        decote_modele_pct=("ecart_pct", "median"), nb_ventes_test=("ecart_pct", "size"),
        part_sous_intervalle_pct=("sous_intervalle", "mean"),
    ).reset_index()
    by_commune = by_commune[by_commune["nb_ventes_test"] >= 5]
    by_commune["decote_modele_pct"] = by_commune["decote_modele_pct"].round(1)
    by_commune["part_sous_intervalle_pct"] = (by_commune["part_sous_intervalle_pct"] * 100).round(1)
    com_dir = datalake.path("usage", "real_estate", "price_model_communes", date_version)
    datalake.delete_prefix(com_dir)
    datalake.write_parquet(by_commune, com_dir)
    log.info("modèle : MAE %.0f €/m² contre %.0f pour la baseline (gain %.1f %%)",
             m_model["mae"], m_base["mae"], gain)
    return {"mae": m_model["mae"], "mae_baseline": m_base["mae"], "gain_mae_pct": gain,
            "n_train": len(train), "n_test": len(test)}
