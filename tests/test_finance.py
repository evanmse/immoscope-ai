from finance import HYPOTHESES, Profil, capacite, mensualite, recommend, simulate


def commune(**kw):
    base = {
        "code_insee": "93066", "nom_commune": "Saint-Denis", "code_departement": "93", "type_local": "Appartement",
        "latitude": 48.93, "longitude": 2.35, "immoscore": 70.0, "fiabilite": "élevée", "penalites": [],
        "penalite_points": 0, "prix_m2_median": 4000, "loyer_m2": 20.0, "part_passoires_pct": 20.0,
        "rendement_brut_pct": 6.0, "nb_ventes_12m": 400, "loyer_precision": "commune", "loyer_nb_annonces": 5000,
        "composantes": {k: 50.0 for k in ("rentabilite", "valorisation", "dynamique", "attractivite",
                                          "accessibilite", "risques")},
    }
    base.update(kw)
    return base


def test_mensualite_matches_annuity_formula():
    # 100 000 € sur 20 ans à 3,3 % : 569,74 € hors assurance + 25 € d'assurance (0,30 %/an)
    assert round(mensualite(100_000, 3.3, 20) - 100_000 * 0.003 / 12, 2) == 569.74


def test_capacity_respects_debt_ratio():
    cap = capacite(Profil(revenus_mensuels=4000, charges_mensuelles=400))
    assert cap["mensualite_max"] == 4000 * 0.35 - 400
    assert cap["budget_effectif"] <= 180_000


def test_simulation_costs_and_yields():
    sim = simulate(commune(), Profil(surface_cible_m2=45), budget=500_000)
    bien = sim["bien"]
    assert bien["surface_m2"] == 45
    assert bien["prix_achat"] == 180_000
    assert bien["frais_notaire"] == round(180_000 * HYPOTHESES["frais_notaire_pct"] / 100, -1)
    # travaux = surface x 350 €/m² x part de passoires
    assert bien["travaux"] == round(45 * 350 * 0.20, -1)
    assert sim["loyer_mensuel"] == 900
    assert sim["rendement_brut_pct"] == 6.0
    assert sim["rendement_net_pct"] < sim["rendement_brut_pct"]


def test_surface_shrinks_then_excluded_when_budget_too_small():
    small = simulate(commune(), Profil(surface_cible_m2=45), budget=150_000)
    assert small["bien"]["surface_m2"] < 45 and small["surface_reduite"]
    assert simulate(commune(), Profil(surface_cible_m2=45), budget=60_000) is None


def test_profile_changes_ranking():
    rentable = commune(code_insee="1", nom_commune="Rentable",
                       composantes={"rentabilite": 95, "valorisation": 10, "dynamique": 40, "attractivite": 60,
                                    "accessibilite": 50, "risques": 50})
    patrimonial = commune(code_insee="2", nom_commune="Patrimoniale",
                          composantes={"rentabilite": 20, "valorisation": 95, "dynamique": 90, "attractivite": 50,
                                       "accessibilite": 70, "risques": 60})
    rich = dict(apport=200_000, budget_max=500_000, revenus_mensuels=8000)
    top_yield = recommend([rentable, patrimonial], Profil(objectif="rendement", **rich))["resultats"][0]
    top_wealth = recommend([rentable, patrimonial], Profil(objectif="patrimoine", **rich))["resultats"][0]
    assert top_yield["nom_commune"] == "Rentable"
    assert top_wealth["nom_commune"] == "Patrimoniale"


def test_low_reliability_excluded_for_cautious_investor():
    shaky = commune(fiabilite="faible")
    assert recommend([shaky], Profil(risque="faible"))["resultats"] == [] or \
        recommend([shaky], Profil(risque="faible"))["nb_eligibles"] == 0
    assert recommend([shaky], Profil(risque="eleve", apport=100_000))["nb_eligibles"] == 1
