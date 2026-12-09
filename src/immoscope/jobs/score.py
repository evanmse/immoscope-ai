"""ImmoScore /100 par commune x type de bien (couche usage).

Six composantes notées de 0 à 100 par rang centile au sein de la région pilote
(100 = meilleure commune pour ce critère), pondérées par défaut :

| Composante      | Poids | Indicateurs                                                        |
|-----------------|-------|--------------------------------------------------------------------|
| rentabilite     | 30    | rendement brut (loyer d'annonce / prix médian)                     |
| valorisation    | 20    | décote vs modèle ML (60 %), tendance de prix annuelle (40 %)       |
| dynamique       | 15    | croissance démographique, niveau de vie médian, emplois par actif  |
| attractivite    | 15    | part de locataires, faible vacance, densité                        |
| accessibilite   | 10    | distance à la gare la plus proche, gares à moins de 1,5 km         |
| risques         | 10    | peu de passoires thermiques, peu de familles de risques naturels   |

Pénalités : marché peu liquide, loyer estimé hors commune, risque d'inondation,
beaucoup de passoires thermiques. Sans prix ou sans loyer, pas de score :
le système préfère dire « données insuffisantes » qu'inventer une note.
L'application recalcule le score avec des poids adaptés au profil de l'investisseur.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from immoscope import datalake, quality

WEIGHTS = {"rentabilite": 30, "valorisation": 20, "dynamique": 15,
           "attractivite": 15, "accessibilite": 10, "risques": 10}

# composante -> [(colonne, sens, poids interne)] ; sens +1 : plus c'est haut, mieux c'est.
COMPONENTS = {
    "rentabilite": [("rendement_brut_pct", +1, 1.0)],
    "valorisation": [("decote_modele_pct", -1, 0.6), ("evolution_prix_annuelle_pct", +1, 0.4)],
    "dynamique": [("croissance_pop_annuelle_pct", +1, 0.4), ("niveau_vie_median", +1, 0.3),
                  ("emplois_par_actif", +1, 0.3)],
    "attractivite": [("part_locataires_pct", +1, 0.4), ("taux_vacance_pct", -1, 0.4),
                     ("densite_hab_km2", +1, 0.2)],
    "accessibilite": [("distance_gare_km", -1, 0.6), ("nb_gares_1500m", +1, 0.4)],
    "risques": [("part_passoires_pct", -1, 0.6), ("nb_risques", -1, 0.4)],
}


def penalties(row: pd.Series) -> list[dict]:
    out = []
    if row["nb_ventes_12m"] < 10:
        out.append({"code": "marche_peu_liquide", "points": 10,
                    "libelle": f"Marché peu liquide : {int(row['nb_ventes_12m'])} ventes en 12 mois"})
    if row.get("loyer_precision") == "maille" and (row.get("loyer_nb_annonces") or 0) < 30:
        out.append({"code": "loyer_peu_fiable", "points": 5,
                    "libelle": "Loyer estimé sur une zone plus large que la commune (peu d'annonces)"})
    if bool(row.get("risque_inondation")):
        out.append({"code": "inondation", "points": 3, "libelle": "Risque d'inondation recensé (Géorisques)"})
    if (row.get("part_passoires_pct") or 0) >= 35:
        out.append({"code": "passoires", "points": 5,
                    "libelle": f"{row['part_passoires_pct']:.0f} % de passoires thermiques (DPE F ou G) : "
                               "travaux probables"})
    return out


def reliability(row: pd.Series) -> str:
    if row["nb_ventes_12m"] >= 30 and row.get("loyer_precision") == "commune":
        return "élevée"
    if row["nb_ventes_24m"] >= 10:
        return "moyenne"
    return "faible"


def component_scores(df: pd.DataFrame) -> pd.DataFrame:
    """Rang centile 0-100 au sein de chaque type de bien ; valeur manquante = 50 (neutre)."""
    out = pd.DataFrame(index=df.index)
    for name, parts in COMPONENTS.items():
        total = pd.Series(0.0, index=df.index)
        for col, sense, weight in parts:
            ranks = df.groupby("type_local")[col].rank(pct=True, ascending=sense > 0)
            total += weight * ranks.fillna(0.5)
        out[name] = (total * 100).round(1)
    return out


def score(ind: pd.DataFrame, decote: pd.DataFrame) -> pd.DataFrame:
    df = ind.merge(decote, on=["code_insee", "type_local"], how="left")
    for c in ("nb_ventes_12m", "nb_ventes_24m", "nb_ventes_total"):
        df[c] = df[c].fillna(0).astype(int)
    scorable = df["prix_m2_median"].notna() & df["loyer_m2"].notna()
    comps = component_scores(df.where(scorable))
    df = pd.concat([df, comps.add_prefix("score_")], axis=1)
    raw = sum(comps[k] * w for k, w in WEIGHTS.items()) / sum(WEIGHTS.values())
    df["penalites"] = df.apply(penalties, axis=1)
    df["penalite_points"] = df["penalites"].apply(lambda ps: sum(p["points"] for p in ps))
    df["immoscore"] = np.where(scorable, (raw - df["penalite_points"]).clip(0, 100).round(1), np.nan)
    df["fiabilite"] = df.apply(reliability, axis=1)
    df["statut"] = np.where(~scorable, "données insuffisantes",
                            np.where(df["fiabilite"] == "faible", "trop incertain", "évalué"))
    df["rang_region"] = df.groupby("type_local")["immoscore"].rank(ascending=False, method="min")
    return df


def run(date_version: str) -> dict:
    ind = datalake.read_parquet(datalake.path("usage", "real_estate", "market_indicators", date_version))
    decote = datalake.read_parquet(datalake.path("usage", "real_estate", "price_model_communes", date_version))
    df = score(ind, decote)
    scored = df["immoscore"].notna()
    if scored.sum() < len(df) * 0.3:
        raise quality.DataQualityError(f"score : {scored.sum()}/{len(df)} communes notées seulement")
    if not df.loc[scored, "immoscore"].between(0, 100).all():
        raise quality.DataQualityError("score : ImmoScore hors de [0, 100]")
    if df.duplicated(["code_insee", "type_local"]).any():
        raise quality.DataQualityError("score : doublons commune x type")
    dst = datalake.path("usage", "real_estate", "opportunity_scores", date_version)
    datalake.delete_prefix(dst)
    datalake.write_parquet(df, dst)
    return {"path": dst, "rows": len(df), "scored": int(scored.sum()),
            "top": df.loc[scored].nlargest(5, "immoscore")[["nom_commune", "type_local", "immoscore"]]
            .to_dict("records")}
