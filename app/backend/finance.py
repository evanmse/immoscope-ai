"""Moteur de rentabilité et de recommandation personnalisée.

Toutes les hypothèses sont explicites (HYPOTHESES) et renvoyées à l'utilisateur :
les données publiques ne disent rien des charges ou de la fiscalité d'un bien précis.
"""

from __future__ import annotations

from dataclasses import dataclass, field

HYPOTHESES = {
    "frais_notaire_pct": 7.5,
    "taux_credit_pct": 3.3,
    "assurance_emprunteur_pct": 0.30,
    "vacance_mois_par_an": 1,
    "charges_non_recuperables_pct_loyer": 10,
    "taxe_fonciere_mois_de_loyer": 1.2,
    "assurance_pno_par_an": 150,
    "cout_renovation_passoire_m2": 350,
    "taux_endettement_max_pct": 35,
    "loyers_retenus_par_la_banque_pct": 70,
}

DEFAULT_WEIGHTS = {"rentabilite": 30, "valorisation": 20, "dynamique": 15,
                   "attractivite": 15, "accessibilite": 10, "risques": 10}
WEIGHTS = {
    "rendement": {"rentabilite": 45, "valorisation": 10, "dynamique": 10,
                  "attractivite": 20, "accessibilite": 5, "risques": 10},
    "equilibre": DEFAULT_WEIGHTS,
    "patrimoine": {"rentabilite": 15, "valorisation": 35, "dynamique": 20,
                   "attractivite": 10, "accessibilite": 10, "risques": 10},
}
RISK_FACTOR = {"faible": 1.5, "modere": 1.0, "eleve": 0.6}
COMPONENTS = tuple(DEFAULT_WEIGHTS)


@dataclass
class Profil:
    apport: float = 35_000
    budget_max: float = 180_000
    revenus_mensuels: float = 3_500
    charges_mensuelles: float = 600
    duree_credit_ans: int = 20
    taux_credit_pct: float = HYPOTHESES["taux_credit_pct"]
    type_local: str = "Appartement"
    surface_cible_m2: float = 45
    objectif: str = "rendement"
    risque: str = "modere"
    departements: list[str] = field(default_factory=list)
    travaux_acceptes: bool = True
    limit: int = 10


def mensualite(capital: float, taux_pct: float, annees: int) -> float:
    """Mensualité d'un prêt amortissable + assurance emprunteur sur le capital initial."""
    if capital <= 0:
        return 0.0
    n, i = annees * 12, taux_pct / 100 / 12
    base = capital / n if i == 0 else capital * i / (1 - (1 + i) ** -n)
    return base + capital * HYPOTHESES["assurance_emprunteur_pct"] / 100 / 12


def capital_empruntable(mensualite_max: float, taux_pct: float, annees: int) -> float:
    """Inverse de `mensualite` : capital maximal pour une mensualité donnée."""
    if mensualite_max <= 0:
        return 0.0
    one = mensualite(1.0, taux_pct, annees)
    return mensualite_max / one


def capacite(p: Profil) -> dict:
    mens_max = max(0.0, p.revenus_mensuels * HYPOTHESES["taux_endettement_max_pct"] / 100 - p.charges_mensuelles)
    cap = capital_empruntable(mens_max, p.taux_credit_pct, p.duree_credit_ans)
    return {"capacite_emprunt": round(cap, -2), "mensualite_max": round(mens_max),
            "budget_effectif": round(min(p.budget_max, p.apport + cap), -2)}


def _rent_m2(c: dict, p: Profil) -> float | None:
    if p.type_local == "Appartement":
        if p.surface_cible_m2 <= 45 and c.get("loyer_m2_t1_t2"):
            return c["loyer_m2_t1_t2"]
        if p.surface_cible_m2 >= 60 and c.get("loyer_m2_t3_plus"):
            return c["loyer_m2_t3_plus"]
    return c.get("loyer_m2")


def simulate(c: dict, p: Profil, budget: float) -> dict | None:
    """Simulation d'achat-location d'un bien type dans la commune ; None si hors budget."""
    prix_m2, loyer_m2 = c.get("prix_m2_median"), _rent_m2(c, p)
    if not prix_m2 or not loyer_m2:
        return None
    notaire = HYPOTHESES["frais_notaire_pct"] / 100
    passoires = (c.get("part_passoires_pct") or 0) / 100
    travaux_m2 = HYPOTHESES["cout_renovation_passoire_m2"] * passoires if p.travaux_acceptes else 0.0
    cost_m2 = prix_m2 * (1 + notaire) + travaux_m2
    surface = p.surface_cible_m2
    if surface * cost_m2 > budget:
        surface = budget / cost_m2
        if surface < max(18.0, 0.6 * p.surface_cible_m2):
            return None
    surface = round(surface, 1)
    prix = surface * prix_m2
    frais = prix * notaire
    travaux = surface * travaux_m2
    total = prix + frais + travaux
    loyer = surface * loyer_m2
    annuel = loyer * 12
    encaisse = loyer * (12 - HYPOTHESES["vacance_mois_par_an"])
    depenses = (annuel * HYPOTHESES["charges_non_recuperables_pct_loyer"] / 100
                + loyer * HYPOTHESES["taxe_fonciere_mois_de_loyer"] + HYPOTHESES["assurance_pno_par_an"])
    emprunt = max(0.0, total - p.apport)
    mens = mensualite(emprunt, p.taux_credit_pct, p.duree_credit_ans)
    revenus_banque = p.revenus_mensuels + loyer * HYPOTHESES["loyers_retenus_par_la_banque_pct"] / 100
    return {
        "bien": {"surface_m2": surface, "prix_m2": round(prix_m2), "prix_achat": round(prix, -2),
                 "frais_notaire": round(frais, -1), "travaux": round(travaux, -1), "cout_total": round(total, -2)},
        "financement": {"emprunt": round(emprunt, -2), "mensualite": round(mens),
                        "taux_endettement_pct": round((mens + p.charges_mensuelles) / revenus_banque * 100, 1)},
        "loyer_mensuel": round(loyer),
        "loyer_m2": round(loyer_m2, 2),
        "rendement_brut_pct": round(annuel / prix * 100, 2),
        "rendement_net_pct": round((encaisse - depenses) / total * 100, 2),
        "cashflow_mensuel": round((encaisse - depenses) / 12 - mens),
        "surface_reduite": surface < p.surface_cible_m2,
    }


def _pct(v: float | None, digits: int = 1) -> str:
    return "—" if v is None else f"{v:.{digits}f}".replace(".", ",")


def explain(c: dict, sim: dict, p: Profil) -> tuple[list[str], list[str], list[str]]:
    comps = c.get("composantes", {})
    raisons, alertes = [], []
    if comps.get("rentabilite", 0) >= 70:
        top = max(1, round(100 - comps["rentabilite"]))
        raisons.append(f"Rendement brut de {_pct(c.get('rendement_brut_pct'))} % dans la commune, "
                       f"parmi les {top} % les plus élevés de la région")
    if (c.get("decote_modele_pct") or 0) <= -3:
        raisons.append(f"Ventes récentes {_pct(-c['decote_modele_pct'])} % sous le prix prédit par le modèle "
                       "pour des biens comparables")
    if (c.get("evolution_prix_annuelle_pct") or 0) >= 1:
        raisons.append(f"Prix en hausse de {_pct(c['evolution_prix_annuelle_pct'])} % par an sur 3 ans")
    if c.get("distance_gare_km") is not None and c["distance_gare_km"] <= 1.0:
        raisons.append(f"Gare ou station à {round(c['distance_gare_km'] * 1000, -1):.0f} m du centre "
                       f"({c.get('nb_gares_1500m', 0)} à moins de 1,5 km)")
    if (c.get("croissance_pop_annuelle_pct") or 0) >= 0.5:
        raisons.append(f"Population en croissance de {_pct(c['croissance_pop_annuelle_pct'])} % par an")
    if (c.get("part_locataires_pct") or 0) >= 55:
        raisons.append(f"{_pct(c['part_locataires_pct'], 0)} % de locataires : demande locative installée")
    if sim["cashflow_mensuel"] >= 0:
        raisons.append(f"Cash-flow positif estimé : +{sim['cashflow_mensuel']} € par mois après crédit")

    alertes += [pen["libelle"] for pen in c.get("penalites") or []]
    if sim["cashflow_mensuel"] < 0:
        alertes.append(f"Effort d'épargne de {-sim['cashflow_mensuel']} € par mois (cash-flow négatif)")
    if sim["financement"]["taux_endettement_pct"] > HYPOTHESES["taux_endettement_max_pct"]:
        alertes.append(f"Taux d'endettement de {_pct(sim['financement']['taux_endettement_pct'])} % : "
                       "au-delà des 35 % recommandés par le HCSF")
    if sim["surface_reduite"]:
        alertes.append(f"Budget atteint pour {_pct(sim['bien']['surface_m2'], 0)} m² seulement "
                       f"(cible {p.surface_cible_m2:.0f} m²)")
    if not p.travaux_acceptes and (c.get("part_passoires_pct") or 0) >= 30:
        alertes.append("Beaucoup de passoires thermiques alors que vous excluez les travaux")
    if c.get("fiabilite") == "faible":
        alertes.append("Fiabilité faible : peu de ventes ou loyer estimé hors commune")
    if c.get("fenetre_prix") == "24 mois":
        alertes.append("Prix calculé sur 24 mois faute de ventes suffisantes sur 12 mois")

    type_label = "d'appartements" if p.type_local == "Appartement" else "de maisons"
    sources = [f"DVF : {int(c.get('nb_ventes_12m') or 0):,} ventes {type_label} sur 12 mois ".replace(",", " ") +
               f"(jusqu'au {c.get('date_reference_ventes', '—')})"]
    if c.get("loyer_precision") == "commune":
        sources.append(f"Carte des loyers 2025 : loyer estimé sur {c.get('loyer_nb_annonces') or 0:,} annonces "
                       "de la commune".replace(",", " "))
    else:
        sources.append("Carte des loyers 2025 : loyer estimé sur une maille plus large que la commune")
    if c.get("nb_dpe_12m"):
        sources.append(f"DPE ADEME : {int(c['nb_dpe_12m']):,} diagnostics sur 12 mois".replace(",", " "))
    return raisons, alertes, sources


def recommend(communes: list[dict], p: Profil) -> dict:
    cap = capacite(p)
    budget = cap["budget_effectif"]
    weights = WEIGHTS.get(p.objectif, DEFAULT_WEIGHTS)
    factor = RISK_FACTOR.get(p.risque, 1.0)
    pool = [c for c in communes if c.get("type_local") == p.type_local and c.get("immoscore") is not None
            and (not p.departements or c.get("code_departement") in p.departements)]
    results, out_of_budget = [], 0
    for c in pool:
        if c.get("fiabilite") == "faible" and p.risque == "faible":
            continue
        sim = simulate(c, p, budget)
        if sim is None:
            out_of_budget += 1
            continue
        comps = c.get("composantes", {})
        score = sum(weights[k] * comps.get(k, 50) for k in COMPONENTS) / sum(weights.values())
        score -= factor * (c.get("penalite_points") or 0)
        if c.get("fiabilite") == "faible":
            score -= 8 if p.risque == "modere" else 3
        if p.objectif == "rendement":
            score += max(-10.0, min(10.0, sim["cashflow_mensuel"] / max(sim["loyer_mensuel"], 1) * 25))
        if sim["financement"]["taux_endettement_pct"] > HYPOTHESES["taux_endettement_max_pct"]:
            score -= 10
        if not p.travaux_acceptes and (c.get("part_passoires_pct") or 0) >= 30:
            score -= 8
        raisons, alertes, sources = explain(c, sim, p)
        results.append({
            "code_insee": c["code_insee"], "nom_commune": c["nom_commune"],
            "code_departement": c["code_departement"], "latitude": c["latitude"], "longitude": c["longitude"],
            "score_profil": round(max(0.0, min(100.0, score)), 1), "immoscore": c["immoscore"],
            "fiabilite": c.get("fiabilite"),
            **{k: v for k, v in sim.items() if k not in ("surface_reduite", "loyer_m2")},
            "composantes": comps, "raisons": raisons, "alertes": alertes, "sources": sources,
        })
    results.sort(key=lambda r: (-r["score_profil"], -r["immoscore"]))
    for i, r in enumerate(results, 1):
        r["rang"] = i
    return {"profil": cap, "ponderations": weights, "hypotheses": {**HYPOTHESES, "taux_credit_pct": p.taux_credit_pct},
            "nb_communes_analysees": len(pool), "nb_hors_budget": out_of_budget,
            "nb_eligibles": len(results), "resultats": results[: max(1, min(p.limit, 50))]}
