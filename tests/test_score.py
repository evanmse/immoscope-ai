import pandas as pd

from immoscope.jobs.score import score


def frame():
    rows = []
    for i, (rendement, ventes) in enumerate([(7.0, 200), (5.0, 150), (3.5, 300), (6.0, 4)]):
        rows.append({
            "code_insee": f"9300{i}", "nom_commune": f"C{i}", "code_departement": "93", "type_local": "Appartement",
            "prix_m2_median": 4000 + i, "loyer_m2": 20.0, "rendement_brut_pct": rendement,
            "nb_ventes_12m": ventes, "nb_ventes_24m": ventes * 2, "nb_ventes_total": ventes * 5,
            "evolution_prix_annuelle_pct": 1.0, "croissance_pop_annuelle_pct": 0.5, "niveau_vie_median": 20000,
            "emplois_par_actif": 0.6, "part_locataires_pct": 60.0, "taux_vacance_pct": 6.0,
            "densite_hab_km2": 8000, "distance_gare_km": 0.5, "nb_gares_1500m": 3,
            "part_passoires_pct": 15.0, "nb_risques": 2, "risque_inondation": False,
            "loyer_precision": "commune", "loyer_nb_annonces": 1000,
        })
    rows.append({**rows[0], "code_insee": "93009", "prix_m2_median": None, "rendement_brut_pct": None})
    return pd.DataFrame(rows)


def test_higher_yield_scores_higher_and_illiquid_is_penalised():
    df = score(frame(), pd.DataFrame(columns=["code_insee", "type_local", "decote_modele_pct"]))
    s = df.set_index("code_insee")
    assert s.loc["93000", "immoscore"] > s.loc["93001", "immoscore"] > s.loc["93002", "immoscore"]
    assert s.loc["93003", "penalite_points"] >= 10
    assert s.loc["93003", "fiabilite"] == "faible" and s.loc["93003", "statut"] == "trop incertain"


def test_missing_price_gives_no_score():
    df = score(frame(), pd.DataFrame(columns=["code_insee", "type_local", "decote_modele_pct"]))
    row = df.set_index("code_insee").loc["93009"]
    assert pd.isna(row["immoscore"]) and row["statut"] == "données insuffisantes"
    assert df["immoscore"].dropna().between(0, 100).all()
