# API de l'application ImmoScope (FastAPI)

Toutes les routes sont en lecture seule, sous `/api`. Les données viennent d'Elasticsearch
(index alimentés par le DAG). Aucune donnée personnelle n'est stockée : le profil
investisseur est envoyé à chaque requête et n'est jamais enregistré.

Montants en euros, surfaces en m², pourcentages en points (5.8 = 5,8 %).
`type_local` vaut `Appartement` ou `Maison`.

## GET /api/meta

Fraîcheur des sources, métriques du modèle et hypothèses de calcul.

```json
{
  "date_version": "2026-12-09",
  "region": "Île-de-France",
  "departements": ["75", "77", "78", "91", "92", "93", "94", "95"],
  "sources": [
    {"id": "dvf", "nom": "Demandes de valeurs foncières géolocalisées", "producteur": "DGFiP / Etalab",
     "licence": "Licence Ouverte 2.0", "url": "https://files.data.gouv.fr/geo-dvf/",
     "frequence": "semestrielle", "periode": "2021-01-01 → 2025-06-30", "volume": 812345}
  ],
  "modele": {
    "algorithme": "HistGradientBoostingRegressor (scikit-learn)",
    "cible": "prix au m² d'une vente",
    "periode_train": "2021-01-01 → 2024-06-30", "periode_test": "2024-07-01 → 2025-06-30",
    "n_train": 512345, "n_test": 98765,
    "mae_modele": 1012.4, "mae_baseline": 1398.2, "gain_mae_pct": 27.6,
    "mape_modele": 14.2, "mape_baseline": 19.8, "r2_modele": 0.81,
    "couverture_intervalle_80": 0.79,
    "baseline": "médiane du prix au m² de la commune (par type de bien) sur la période d'entraînement",
    "importances": [{"variable": "latitude", "importance": 0.31}]
  },
  "appariement": {"ventes_avec_adresse": 512000, "ventes_appariees": 201000, "taux_appariement_pct": 39.3,
                  "appariements_surs": 150000, "dpe_avant_vente": 110000, "archive_dpe": "2026-12-23"},
  "valeur_verte": [{"type_local": "Appartement", "etiquette_dpe": "B", "nb_ventes": 4200,
                    "ecart_prix_median_pct": 9.8, "prix_m2_median": 6900}],
  "part_ventes_avec_dpe_pct": {"train": 31.2, "test": 41.5},
  "ponderations": {"rentabilite": 30, "valorisation": 20, "dynamique": 15,
                   "attractivite": 15, "accessibilite": 10, "risques": 10},
  "hypotheses": {
    "frais_notaire_pct": 7.5, "taux_credit_pct": 3.3, "assurance_emprunteur_pct": 0.3,
    "vacance_mois_par_an": 1, "charges_non_recuperables_pct_loyer": 10,
    "taxe_fonciere_mois_de_loyer": 1.2, "cout_renovation_passoire_m2": 350,
    "taux_endettement_max_pct": 35, "loyers_retenus_par_la_banque_pct": 70
  }
}
```

## GET /api/stats

Chiffres clés pour l'accueil.

```json
{"nb_ventes": 812345, "nb_ventes_12m": 98765, "nb_dpe_12m": 528959, "nb_communes": 1287,
 "dernier_dpe": "2026-12-02", "derniere_vente": "2025-06-30",
 "prix_m2_median_idf": {"Appartement": 6450, "Maison": 3550}}
```

## GET /api/communes?type_local=Appartement&departement=93&q=saint&limit=2000

Liste pour la carte et la recherche (tous les champs facultatifs).

```json
{"items": [
  {"code_insee": "93066", "nom_commune": "Saint-Denis", "code_departement": "93",
   "type_local": "Appartement", "latitude": 48.93, "longitude": 2.35,
   "immoscore": 71.4, "fiabilite": "élevée", "prix_m2_median": 4120,
   "loyer_m2": 20.97, "rendement_brut_pct": 6.1, "nb_ventes_12m": 642}
]}
```

`immoscore` vaut `null` quand les données sont insuffisantes (pas de prix ou pas de loyer).
`fiabilite` : `élevée`, `moyenne` ou `faible`.

## GET /api/communes/{code_insee}

Fiche complète d'une commune (404 si inconnue).

```json
{
  "code_insee": "93066", "nom_commune": "Saint-Denis", "code_departement": "93",
  "latitude": 48.93, "longitude": 2.35, "population": 113942,
  "types": {
    "Appartement": {
      "immoscore": 71.4, "fiabilite": "élevée",
      "composantes": {"rentabilite": 88.0, "valorisation": 61.2, "dynamique": 70.5,
                      "attractivite": 80.1, "accessibilite": 92.3, "risques": 35.0},
      "penalites": [{"libelle": "Risque d'inondation recensé", "points": 3}],
      "prix_m2_median": 4120, "prix_m2_p25": 3500, "prix_m2_p75": 4800,
      "nb_ventes_12m": 642, "surface_mediane": 52, "evolution_prix_1an_pct": -3.1,
      "evolution_prix_annuelle_pct": 1.2,
      "loyer_m2": 20.97, "loyer_m2_bas": 16.37, "loyer_m2_haut": 26.88,
      "loyer_precision": "commune", "loyer_nb_annonces": 7647,
      "rendement_brut_pct": 6.1, "decote_modele_pct": -4.2
    },
    "Maison": {"immoscore": null, "fiabilite": "faible"}
  },
  "historique_prix": [
    {"annee": 2021, "type_local": "Appartement", "prix_m2_median": 4050, "nb_ventes": 700}
  ],
  "dpe": {"nb_dpe_12m": 3120, "part_passoires_pct": 18.2, "annee_construction_mediane": 1972,
          "conso_m2_mediane": 190,
          "repartition": {"A": 1.2, "B": 3.1, "C": 20.4, "D": 35.0, "E": 22.1, "F": 11.0, "G": 7.2}},
  "territoire": {"croissance_pop_annuelle_pct": 0.8, "niveau_vie_median": 16180,
                 "taux_pauvrete_pct": 37.0, "taux_vacance_pct": 7.4, "part_locataires_pct": 72.0},
  "transport": {"distance_gare_km": 0.4, "gare_proche": "Saint-Denis", "nb_gares_1500m": 6},
  "risques": ["Inondation", "Mouvement de terrain"]
}
```

`decote_modele_pct` : écart médian entre le prix réel des ventes récentes et le prix
prédit par le modèle (négatif = ventes moins chères que leurs caractéristiques le laissent prévoir).

## POST /api/recommandations

Corps (tous les champs ont une valeur par défaut) :

```json
{"apport": 35000, "budget_max": 180000, "revenus_mensuels": 3500, "charges_mensuelles": 600,
 "duree_credit_ans": 20, "taux_credit_pct": 3.3, "type_local": "Appartement",
 "surface_cible_m2": 45, "objectif": "rendement", "risque": "modere",
 "departements": [], "travaux_acceptes": true, "limit": 10}
```

`objectif` : `rendement`, `equilibre` ou `patrimoine`. `risque` : `faible`, `modere` ou `eleve`.

Réponse :

```json
{
  "profil": {"capacite_emprunt": 145000, "mensualite_max": 1050, "budget_effectif": 180000},
  "ponderations": {"rentabilite": 45, "valorisation": 10, "dynamique": 10,
                   "attractivite": 20, "accessibilite": 5, "risques": 10},
  "nb_communes_analysees": 1287, "nb_hors_budget": 412,
  "resultats": [
    {
      "rang": 1, "code_insee": "93066", "nom_commune": "Saint-Denis", "code_departement": "93",
      "latitude": 48.93, "longitude": 2.35,
      "score_profil": 86.5, "immoscore": 71.4, "fiabilite": "élevée",
      "bien": {"surface_m2": 45, "prix_m2": 4120, "prix_achat": 185400, "frais_notaire": 13905,
               "travaux": 2870, "cout_total": 202175},
      "financement": {"emprunt": 167175, "mensualite": 980, "taux_endettement_pct": 31.2},
      "loyer_mensuel": 944, "rendement_brut_pct": 6.1, "rendement_net_pct": 4.3,
      "cashflow_mensuel": -120,
      "composantes": {"rentabilite": 88.0, "valorisation": 61.2, "dynamique": 70.5,
                      "attractivite": 80.1, "accessibilite": 92.3, "risques": 35.0},
      "raisons": ["Rendement brut de 6,1 %, parmi les 12 % les plus élevés d'Île-de-France",
                  "Gare à 400 m du centre (6 gares à moins de 1,5 km)"],
      "alertes": ["18 % de passoires thermiques (DPE F ou G) dans la commune"],
      "sources": ["DVF : 642 ventes d'appartements entre 2024-07-01 et 2025-06-30",
                  "Carte des loyers 2025 : loyer estimé sur 7 647 annonces de la commune"]
    }
  ]
}
```

## GET /api/opportunites?code_insee=93066&type_local=Appartement&limit=20

Ventes récentes (période de test du modèle) vendues sous leur prix de référence prédit.
Les écarts de plus de 50 % sont exclus (ventes presque toujours hors marché : viager, part
indivise, vente entre proches).
Ce sont des ventes passées, pas des annonces : elles montrent où le marché est moins cher
que les caractéristiques des biens le laissent prévoir.

```json
{"items": [
  {"date_mutation": "2025-03-14", "code_insee": "93066", "nom_commune": "Saint-Denis",
   "type_local": "Appartement", "surface_reelle_bati": 48, "nombre_pieces_principales": 2,
   "valeur_fonciere": 150000, "prix_m2": 3125, "prix_m2_predit": 4010,
   "prix_m2_predit_bas": 3300, "prix_m2_predit_haut": 4800, "ecart_pct": -22.1,
   "latitude": 48.93, "longitude": 2.35}
]}
```
