"""API ImmoScope (FastAPI) : lecture seule sur les index Elasticsearch du pipeline.

Le profil investisseur est reçu à chaque requête et n'est jamais stocké (RGPD).
Le front React compilé est servi à la racine.
"""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from typing import Literal

from elasticsearch import Elasticsearch, NotFoundError
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from finance import COMPONENTS, DEFAULT_WEIGHTS, HYPOTHESES, Profil, recommend
from pydantic import BaseModel, Field

# Compte en lecture seule sur immoscope-* (rôle immoscope_api) quand la sécurité X-Pack est active.
_ES_AUTH = (os.environ.get("ES_USERNAME", "immoscope_app"), os.environ["ES_PASSWORD"]) \
    if os.environ.get("ES_PASSWORD") else None
ES = Elasticsearch(os.environ.get("ELASTICSEARCH_URL", "http://elasticsearch:9200"), request_timeout=30,
                   basic_auth=_ES_AUTH)
STATIC = Path(os.environ.get("FRONTEND_DIST", Path(__file__).parent / "static"))
CACHE_TTL = 120

app = FastAPI(title="ImmoScope AI", version="1.0",
              description="Recommandation d'investissement locatif à partir de données ouvertes.",
              docs_url="/api/docs", openapi_url="/api/openapi.json")

_cache: dict = {"at": 0.0, "version": None, "communes": []}
_lock = threading.Lock()

COMMUNE_FIELDS = [
    "code_insee", "nom_commune", "code_departement", "type_local", "latitude", "longitude", "population",
    "immoscore", "fiabilite", "statut", "rang_region", "penalites", "penalite_points",
    "prix_m2_median", "prix_m2_p25", "prix_m2_p75", "fenetre_prix", "nb_ventes_12m", "nb_ventes_24m",
    "surface_mediane", "evolution_prix_1an_pct", "evolution_prix_annuelle_pct", "date_reference_ventes",
    "loyer_m2", "loyer_m2_bas", "loyer_m2_haut", "loyer_m2_t1_t2", "loyer_m2_t3_plus", "loyer_precision",
    "loyer_nb_annonces", "rendement_brut_pct", "decote_modele_pct", "nb_ventes_test",
    "nb_dpe_12m", "part_passoires_pct", "part_dpe_ab_pct", "conso_m2_mediane", "annee_construction_mediane",
    "dpe_perimetre", *[f"dpe_{lab}_pct" for lab in "abcdefg"],
    "population_insee", "croissance_pop_annuelle_pct", "niveau_vie_median", "taux_pauvrete_pct",
    "taux_vacance_pct", "part_locataires_pct", "densite_hab_km2", "emplois_par_actif",
    "gare_proche", "distance_gare_km", "nb_gares_1500m", "metro_rer_1500m",
    "nb_risques", "risques", "risque_inondation", *[f"score_{k}" for k in COMPONENTS],
]


def _meta() -> dict:
    try:
        return ES.get(index="immoscope-meta", id="current")["_source"]
    except NotFoundError as exc:
        raise HTTPException(503, "Données pas encore indexées : lancez le DAG immoscope_pipeline") from exc


def _normalize(doc: dict) -> dict:
    doc["composantes"] = {k: doc.pop(f"score_{k}", None) for k in COMPONENTS}
    return doc


def communes() -> list[dict]:
    """Toutes les fiches commune x type, gardées en mémoire (≈ 2 600 documents)."""
    with _lock:
        if time.time() - _cache["at"] < CACHE_TTL and _cache["communes"]:
            return _cache["communes"]
        version = _meta()["date_version"]
        if version != _cache["version"] or not _cache["communes"]:
            res = ES.search(index="immoscope-communes", size=10_000, source=COMMUNE_FIELDS,
                            query={"match_all": {}})
            _cache["communes"] = [_normalize(h["_source"]) for h in res["hits"]["hits"]]
            _cache["version"] = version
        _cache["at"] = time.time()
        return _cache["communes"]


@app.get("/api/health")
def health():
    return {"status": "ok", "elasticsearch": ES.ping()}


@app.get("/api/meta")
def meta():
    m = _meta()
    mod = m.get("modele", {})
    base = mod.get("baseline_metrics", {})
    model = mod.get("modele", {})
    return {
        "date_version": m["date_version"], "region": m.get("region"), "departements": m.get("departements"),
        "sources": m.get("sources", []),
        "modele": {
            "algorithme": mod.get("algorithme"), "cible": mod.get("cible"), "baseline": mod.get("baseline"),
            "validation": mod.get("validation"),
            "periode_train": mod.get("periode_train"), "periode_test": mod.get("periode_test"),
            "n_train": mod.get("n_train"), "n_test": mod.get("n_test"),
            "mae_modele": model.get("mae"), "mae_baseline": base.get("mae"), "gain_mae_pct": mod.get("gain_mae_pct"),
            "mape_modele": model.get("mape"), "mape_baseline": base.get("mape"),
            "r2_modele": model.get("r2"), "r2_baseline": base.get("r2"),
            "couverture_intervalle_80": mod.get("couverture_intervalle_80"),
            "par_type": mod.get("par_type"), "importances": mod.get("importances", [])[:12],
        },
        "appariement": m.get("appariement"),
        "valeur_verte": m.get("valeur_verte", []),
        "part_ventes_avec_dpe_pct": mod.get("part_ventes_avec_dpe_pct"),
        "ponderations": DEFAULT_WEIGHTS,
        "hypotheses": HYPOTHESES,
        "indexe_le": m.get("indexe_le"),
    }


@app.get("/api/stats")
def stats():
    s = _meta().get("stats", {})
    return {"nb_ventes": next((x.get("volume") for x in _meta().get("sources", []) if x["id"] == "dvf"), None),
            "nb_ventes_12m": s.get("nb_ventes_12m"), "nb_dpe_12m": s.get("nb_dpe_12m"),
            "nb_communes": s.get("nb_communes"), "nb_communes_notees": s.get("nb_communes_notees"),
            "dernier_dpe": s.get("dernier_dpe"), "derniere_vente": s.get("derniere_vente"),
            "prix_m2_median_idf": s.get("prix_m2_median_region", {})}


@app.get("/api/communes")
def list_communes(type_local: Literal["Appartement", "Maison"] | None = None, departement: str | None = None,
                  q: str | None = None, limit: int = Query(3000, le=10_000)):
    keep = ("code_insee", "nom_commune", "code_departement", "type_local", "latitude", "longitude",
            "immoscore", "fiabilite", "prix_m2_median", "loyer_m2", "rendement_brut_pct", "nb_ventes_12m")
    needle = (q or "").strip().lower()
    items = [
        {k: c.get(k) for k in keep} for c in communes()
        if (not type_local or c["type_local"] == type_local)
        and (not departement or c["code_departement"] == departement)
        and (not needle or needle in c["nom_commune"].lower() or c["code_insee"].startswith(needle))
    ]
    return {"items": items[:limit]}


@app.get("/api/communes/{code_insee}")
def commune(code_insee: str):
    rows = [c for c in communes() if c["code_insee"] == code_insee]
    if not rows:
        raise HTTPException(404, f"commune {code_insee} inconnue")
    first = rows[0]
    hist = ES.search(index="immoscope-prix-historique", size=100, sort=[{"annee": "asc"}],
                     query={"term": {"code_insee": code_insee}},
                     source=["annee", "type_local", "prix_m2_median", "nb_ventes"])["hits"]["hits"]
    type_fields = ("immoscore", "fiabilite", "statut", "rang_region", "composantes", "penalites",
                   "prix_m2_median", "prix_m2_p25", "prix_m2_p75", "fenetre_prix", "nb_ventes_12m",
                   "surface_mediane", "evolution_prix_1an_pct", "evolution_prix_annuelle_pct",
                   "loyer_m2", "loyer_m2_bas", "loyer_m2_haut", "loyer_precision", "loyer_nb_annonces",
                   "rendement_brut_pct", "decote_modele_pct", "date_reference_ventes")
    appart = next((c for c in rows if c["type_local"] == "Appartement"), first)
    return {
        "code_insee": code_insee, "nom_commune": first["nom_commune"], "code_departement": first["code_departement"],
        "latitude": first["latitude"], "longitude": first["longitude"],
        "population": first.get("population_insee") or first.get("population"),
        "types": {c["type_local"]: {k: c.get(k) for k in type_fields} for c in rows},
        "historique_prix": [h["_source"] for h in hist],
        "dpe": {"nb_dpe_12m": appart.get("nb_dpe_12m"), "part_passoires_pct": appart.get("part_passoires_pct"),
                "annee_construction_mediane": appart.get("annee_construction_mediane"),
                "conso_m2_mediane": appart.get("conso_m2_mediane"), "perimetre": appart.get("dpe_perimetre"),
                "repartition": {lab.upper(): appart.get(f"dpe_{lab}_pct") for lab in "abcdefg"}},
        "territoire": {k: first.get(k) for k in ("croissance_pop_annuelle_pct", "niveau_vie_median",
                                                  "taux_pauvrete_pct", "taux_vacance_pct", "part_locataires_pct",
                                                  "densite_hab_km2", "emplois_par_actif")},
        "transport": {k: first.get(k) for k in ("distance_gare_km", "gare_proche", "nb_gares_1500m",
                                                 "metro_rer_1500m")},
        "risques": first.get("risques") or [],
    }


class ProfilIn(BaseModel):
    apport: float = Field(35_000, ge=0)
    budget_max: float = Field(180_000, gt=0)
    revenus_mensuels: float = Field(3_500, ge=0)
    charges_mensuelles: float = Field(600, ge=0)
    duree_credit_ans: int = Field(20, ge=5, le=30)
    taux_credit_pct: float = Field(HYPOTHESES["taux_credit_pct"], ge=0, le=15)
    type_local: Literal["Appartement", "Maison"] = "Appartement"
    surface_cible_m2: float = Field(45, ge=9, le=400)
    objectif: Literal["rendement", "equilibre", "patrimoine"] = "rendement"
    risque: Literal["faible", "modere", "eleve"] = "modere"
    departements: list[str] = []
    travaux_acceptes: bool = True
    limit: int = Field(10, ge=1, le=50)


@app.post("/api/recommandations")
def recommandations(profil: ProfilIn):
    return recommend(communes(), Profil(**profil.model_dump()))


ECART_MIN_PCT = -50


@app.get("/api/opportunites")
def opportunites(code_insee: str | None = None, type_local: Literal["Appartement", "Maison"] | None = None,
                 limit: int = Query(20, le=200)):
    # Au-delà de -50 % sous le prix prédit, il s'agit presque toujours d'une vente hors marché
    # (viager, part indivise, vente entre proches, lot mal décrit) : écartée de la liste.
    filters = [{"range": {"ecart_pct": {"lt": 0, "gte": ECART_MIN_PCT}}}]
    if code_insee:
        filters.append({"term": {"code_insee": code_insee}})
    if type_local:
        filters.append({"term": {"type_local": type_local}})
    res = ES.search(index="immoscope-ventes", size=limit, sort=[{"ecart_pct": "asc"}],
                    query={"bool": {"filter": filters}},
                    source=["date_mutation_utc", "code_insee", "nom_commune", "type_local", "surface_reelle_bati",
                            "nombre_pieces_principales", "valeur_fonciere", "prix_m2", "prix_m2_predit",
                            "prix_m2_predit_bas", "prix_m2_predit_haut", "ecart_pct", "latitude", "longitude"])
    items = []
    for h in res["hits"]["hits"]:
        s = h["_source"]
        s["date_mutation"] = (s.pop("date_mutation_utc", None) or "")[:10]
        items.append(s)
    return {"items": items}


class HashedAssets(StaticFiles):
    """Fichiers Vite nommés par empreinte : cache navigateur d'un an, sans revalidation."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


if STATIC.exists():
    app.mount("/assets", HashedAssets(directory=STATIC / "assets"), name="assets")
    ROOT = STATIC.resolve()
    # index.html est revalidé à chaque visite : après un déploiement, le navigateur ne doit pas
    # garder une page qui pointe vers des bundles qui n'existent plus.
    NO_CACHE = {"Cache-Control": "no-cache"}

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "route inconnue")
        target = (STATIC / path).resolve()
        if path and target.is_file() and target.is_relative_to(ROOT) and target.name != "index.html":
            return FileResponse(target)
        return FileResponse(STATIC / "index.html", headers=NO_CACHE)
