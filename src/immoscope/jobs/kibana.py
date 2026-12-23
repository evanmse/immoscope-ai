"""Tableau de bord Kibana décrit en code, importé à chaque run (écrasement : idempotent).

Data views sur les alias Elasticsearch, visualisations Lens et un tableau de bord
« ImmoScope AI ». Rien n'est à cliquer à la main après `docker compose up`.
"""

from __future__ import annotations

import json
import logging
import os
import time

import requests

from immoscope.es_auth import basic_auth

log = logging.getLogger(__name__)
DASHBOARD_ID = "immoscope-dashboard"
VERSION = {"coreMigrationVersion": "8.8.0", "typeMigrationVersion": "8.9.0"}

DATA_VIEWS = {
    "dv-communes": ("immoscope-communes", None, "Communes (ImmoScore)"),
    "dv-ventes": ("immoscope-ventes", "date_mutation_utc", "Ventes récentes et prix prédit"),
    "dv-historique": ("immoscope-prix-historique", None, "Historique des prix"),
    "dv-dpe": ("immoscope-dpe-quotidien", "date", "DPE par jour"),
    "dv-modele": ("immoscope-modele", None, "Évaluations du modèle"),
    "dv-valeur-verte": ("immoscope-valeur-verte", None, "Valeur verte (ventes x DPE)"),
}


# ------------------------------------------------------------- colonnes Lens

def terms(field, label, size, order_by, direction="desc", alphabetical=False):
    order = {"type": "alphabetical", "fallback": False} if alphabetical else {"type": "column", "columnId": order_by}
    return {"label": label, "customLabel": True, "dataType": "string", "operationType": "terms",
            "scale": "ordinal", "sourceField": field, "isBucketed": True,
            "params": {"size": size, "orderBy": order, "orderDirection": direction, "otherBucket": False,
                       "missingBucket": False, "parentFormat": {"id": "terms"}}}


def metric(op, field, label, kql=None, decimals=None, suffix=None):
    col = {"label": label, "customLabel": True, "dataType": "number", "operationType": op,
           "scale": "ratio", "sourceField": field, "isBucketed": False, "params": {"emptyAsNull": True}}
    if field == "___records___":
        col["params"] = {}
    if kql:
        col["filter"] = {"query": kql, "language": "kuery"}
    if decimals is not None:
        fmt = {"id": "number", "params": {"decimals": decimals}}
        if suffix:
            fmt["params"]["suffix"] = suffix
        col["params"]["format"] = fmt
    return col


def date_histogram(field, label, interval="d"):
    return {"label": label, "customLabel": True, "dataType": "date", "operationType": "date_histogram",
            "scale": "interval", "sourceField": field, "isBucketed": True,
            "params": {"interval": interval, "includeEmptyRows": True, "dropPartials": False}}


def lens(obj_id, title, data_view, columns: dict, visualization: dict, vis_type: str, kql=""):
    state = {
        "datasourceStates": {"formBased": {"layers": {"l1": {
            # Lens exige les colonnes de regroupement avant les métriques dans columnOrder.
            "columns": columns, "columnOrder": sorted(columns, key=lambda c: not columns[c]["isBucketed"]),
            "incompleteColumns": {}, "sampling": 1}}}},
        "visualization": visualization,
        "query": {"query": kql, "language": "kuery"},
        "filters": [], "internalReferences": [], "adHocDataViews": {},
    }
    return {"type": "lens", "id": obj_id, **VERSION,
            "attributes": {"title": title, "visualizationType": vis_type, "state": state, "description": ""},
            "references": [{"type": "index-pattern", "id": data_view,
                            "name": "indexpattern-datasource-layer-l1"}]}


def metric_vis(obj_id, title, dv, col, kql=""):
    return lens(obj_id, title, dv, {"c1": col}, {"layerId": "l1", "layerType": "data", "metricAccessor": "c1"},
                "lnsMetric", kql)


def xy(obj_id, title, dv, columns, x, ys, series="bar_horizontal", split=None, kql="", y_title=None):
    layer = {"layerId": "l1", "layerType": "data", "seriesType": series, "accessors": ys,
             "position": "top", "showGridlines": False}
    if x:
        layer["xAccessor"] = x
    if split:
        layer["splitAccessor"] = split
    vis = {"legend": {"isVisible": bool(split) or len(ys) > 1, "position": "right"}, "valueLabels": "hide",
           "preferredSeriesType": series, "layers": [layer], "fittingFunction": "None",
           "axisTitlesVisibilitySettings": {"x": True, "yLeft": True, "yRight": True},
           "gridlinesVisibilitySettings": {"x": True, "yLeft": True, "yRight": True}}
    if y_title:
        vis["yTitle"] = y_title
    return lens(obj_id, title, dv, columns, vis, "lnsXY", kql)


# ------------------------------------------------------------- objets

def saved_objects() -> list[dict]:
    objs = [
        {"type": "index-pattern", "id": dv_id, **{"coreMigrationVersion": "8.8.0", "typeMigrationVersion": "8.0.0"},
         "attributes": {"title": pattern, "name": name, **({"timeFieldName": tf} if tf else {})},
         "references": []}
        for dv_id, (pattern, tf, name) in DATA_VIEWS.items()
    ]
    appart = 'type_local : "Appartement"'
    vis = [
        metric_vis("immo-kpi-communes", "Communes notées", "dv-communes",
                   metric("unique_count", "code_insee", "Communes notées", kql="immoscore >= 0")),
        metric_vis("immo-kpi-prix", "Prix médian au m² (appartements)", "dv-communes",
                   metric("median", "prix_m2_median", "Prix au m², médiane des communes (appart.)", kql=appart,
                          decimals=0, suffix=" €")),
        metric_vis("immo-kpi-rendement", "Rendement brut médian (appartements)", "dv-communes",
                   metric("median", "rendement_brut_pct", "Rendement brut, médiane des communes", kql=appart,
                          decimals=1, suffix=" %")),
        metric_vis("immo-kpi-dpe", "DPE reçus sur la période", "dv-dpe",
                   metric("sum", "nb_dpe", "DPE sur la période", decimals=0)),
        metric_vis("immo-kpi-mae", "Erreur du modèle (MAE €/m²)", "dv-modele",
                   {**metric("last_value", "modele.mae", "MAE modèle (€/m²)", decimals=0),
                    "params": {"sortField": "date", "showArrayValues": False,
                               "format": {"id": "number", "params": {"decimals": 0}}}}),
        xy("immo-top-communes", "Top 15 ImmoScore - appartements (fiabilité élevée ou moyenne)", "dv-communes",
           {"c1": terms("nom_commune", "Commune", 15, "c2"), "c2": metric("max", "immoscore", "ImmoScore")},
           "c1", ["c2"], kql=f'{appart} and not fiabilite : "faible"'),
        xy("immo-dpe-jour", "Nouveaux DPE par jour et par étiquette", "dv-dpe",
           {"c1": date_histogram("date", "Date d'établissement"),
            "c3": terms("etiquette_dpe", "Étiquette", 7, "c2", direction="asc", alphabetical=True),
            "c2": metric("sum", "nb_dpe", "DPE")},
           "c1", ["c2"], series="bar_stacked", split="c3"),
        lens("immo-dpe-repartition", "Répartition des étiquettes DPE", "dv-dpe",
             {"c1": terms("etiquette_dpe", "Étiquette", 7, "c2", direction="asc", alphabetical=True),
              "c2": metric("sum", "nb_dpe", "DPE")},
             {"shape": "donut", "layers": [{"layerId": "l1", "layerType": "data", "primaryGroups": ["c1"],
                                            "metrics": ["c2"], "numberDisplay": "percent",
                                            "categoryDisplay": "default", "legendDisplay": "default",
                                            "nestedLegend": False}]}, "lnsPie"),
        xy("immo-rendement-dep", "Rendement brut médian par département", "dv-communes",
           {"c1": terms("code_departement", "Département", 10, "c2", direction="asc", alphabetical=True),
            "c2": metric("median", "rendement_brut_pct", "Rendement brut médian (%)", decimals=1),
            "c3": terms("type_local", "Type", 2, "c2")},
           "c1", ["c2"], series="bar", split="c3"),
        xy("immo-prix-annee", "Prix médian au m² par année (médiane des communes)", "dv-historique",
           {"c1": terms("annee", "Année", 10, "c2", direction="asc", alphabetical=True),
            "c2": metric("median", "prix_m2_median", "Prix au m² (€)", decimals=0),
            "c3": terms("type_local", "Type", 2, "c2")},
           "c1", ["c2"], series="line", split="c3"),
        xy("immo-modele-baseline", "Modèle ML contre baseline (MAE en €/m², plus bas = mieux)", "dv-modele",
           {"c2": metric("max", "modele.mae", "Modèle (gradient boosting)", decimals=0),
            "c3": metric("max", "baseline_metrics.mae", "Baseline (médiane communale)", decimals=0)},
           None, ["c2", "c3"], series="bar", y_title="MAE (€/m²)"),
        lens("immo-table-opportunites", "Meilleures opportunités (communes notées)", "dv-communes",
             {"c1": terms("nom_commune", "Commune", 40, "c2"),
              "c5": terms("type_local", "Type", 2, "c2"),
              "c2": metric("max", "immoscore", "ImmoScore", decimals=1),
              "c3": metric("max", "rendement_brut_pct", "Rendement brut (%)", decimals=1),
              "c4": metric("max", "prix_m2_median", "Prix médian €/m²", decimals=0),
              "c6": metric("max", "nb_ventes_12m", "Ventes 12 mois", decimals=0)},
             {"layerId": "l1", "layerType": "data",
              "columns": [{"columnId": c} for c in ("c1", "c5", "c2", "c3", "c4", "c6")]},
             "lnsDatatable", kql='statut : "évalué"'),
        xy("immo-valeur-verte", "Valeur verte : écart de prix au m² par étiquette DPE (ventes comparables)",
           "dv-valeur-verte",
           {"c1": terms("etiquette_dpe", "Étiquette DPE du logement vendu", 7, "c2", direction="asc",
                        alphabetical=True),
            "c2": metric("max", "ecart_prix_median_pct", "Écart de prix médian (%)", decimals=1, suffix=" %"),
            "c3": terms("type_local", "Type", 2, "c2")},
           "c1", ["c2"], series="bar", split="c3", kql='perimetre : "Île-de-France"',
           y_title="Écart au prix médian de la commune (%)"),
    ]
    objs += vis
    objs.append(map_object())

    layout = [  # (id, type, x, y, w, h)
        ("immo-kpi-communes", "lens", 0, 0, 10, 7), ("immo-kpi-prix", "lens", 10, 0, 10, 7),
        ("immo-kpi-rendement", "lens", 20, 0, 9, 7), ("immo-kpi-dpe", "lens", 29, 0, 10, 7),
        ("immo-kpi-mae", "lens", 39, 0, 9, 7),
        ("immo-map", "map", 0, 7, 28, 22), ("immo-top-communes", "lens", 28, 7, 20, 22),
        ("immo-dpe-jour", "lens", 0, 29, 32, 14), ("immo-dpe-repartition", "lens", 32, 29, 16, 14),
        ("immo-rendement-dep", "lens", 0, 43, 24, 14), ("immo-prix-annee", "lens", 24, 43, 24, 14),
        ("immo-table-opportunites", "lens", 0, 57, 32, 18), ("immo-modele-baseline", "lens", 32, 57, 16, 18),
        ("immo-valeur-verte", "lens", 0, 75, 48, 14),
    ]
    panels, refs = [], []
    for i, (oid, otype, x, y, w, h) in enumerate(layout):
        pid = f"p{i}"
        panels.append({"type": otype, "gridData": {"x": x, "y": y, "w": w, "h": h, "i": pid},
                       "panelIndex": pid,
                       # Les tuiles KPI portent déjà leur libellé : pas de titre de panneau en double.
                       "embeddableConfig": {"enhancements": {}, **({"hidePanelTitles": True}
                                                                  if oid.startswith("immo-kpi") else {})},
                       "panelRefName": f"panel_{pid}"})
        refs.append({"name": f"{pid}:panel_{pid}", "type": otype, "id": oid})
    objs.append({
        "type": "dashboard", "id": DASHBOARD_ID, **VERSION,
        "attributes": {
            "title": "ImmoScope AI - opportunités immobilières en Île-de-France",
            "description": "DVF x DPE ADEME x Carte des loyers x INSEE x IDF Mobilités x Géorisques",
            "panelsJSON": json.dumps(panels), "timeRestore": True, "timeFrom": "now-1y", "timeTo": "now",
            "refreshInterval": {"pause": True, "value": 0},
            "optionsJSON": json.dumps({"useMargins": True, "syncColors": True, "hidePanelTitles": False}),
            "kibanaSavedObjectMeta": {"searchSourceJSON": json.dumps(
                {"query": {"query": "", "language": "kuery"}, "filter": []})},
        },
        "references": refs,
    })
    return objs


def map_object() -> dict:
    layers = [
        {"id": "basemap", "type": "EMS_VECTOR_TILE", "label": "Fond de carte", "visible": True, "alpha": 1,
         "sourceDescriptor": {"type": "EMS_TMS", "isAutoSelect": True, "lightModeDefault": "road_map_desaturated"},
         "style": {"type": "EMS_VECTOR_TILE"}},
        {"id": "communes", "type": "GEOJSON_VECTOR", "label": "ImmoScore des communes (appartements)",
         "visible": True, "alpha": 0.85, "minZoom": 0, "maxZoom": 24,
         "query": {"query": 'type_local : "Appartement" and immoscore >= 0', "language": "kuery"},
         "sourceDescriptor": {"type": "ES_SEARCH", "id": "src-communes", "geoField": "location",
                              "indexPatternRefName": "layer_1_source_index_pattern",
                              "scalingType": "LIMIT", "sortField": "immoscore", "sortOrder": "desc",
                              "filterByMapBounds": True, "topHitsSize": 1,
                              "applyGlobalQuery": True, "applyGlobalTime": False,
                              "tooltipProperties": ["nom_commune", "immoscore", "rendement_brut_pct",
                                                    "prix_m2_median", "fiabilite"]},
         "style": {"type": "VECTOR", "isTimeAware": False, "properties": {
             # Rampe explicite : rouge sous 40, orange, vert au-dessus de 65 (même lecture que l'application).
             "fillColor": {"type": "DYNAMIC", "options": {
                 "color": "Green to Red", "useCustomColorRamp": True,
                 "customColorRamp": [{"stop": 0, "color": "#C0392B"}, {"stop": 40, "color": "#E67E22"},
                                     {"stop": 55, "color": "#F1C40F"}, {"stop": 65, "color": "#27AE60"}],
                 "field": {"name": "immoscore", "origin": "source"},
                 "fieldMetaOptions": {"isEnabled": False, "sigma": 3}, "type": "ORDINAL"}},
             "lineColor": {"type": "STATIC", "options": {"color": "#FFFFFF"}},
             "lineWidth": {"type": "STATIC", "options": {"size": 1}},
             "iconSize": {"type": "STATIC", "options": {"size": 7}},
             "symbolizeAs": {"options": {"value": "circle"}},
             "icon": {"type": "STATIC", "options": {"value": "marker"}}}}},
    ]
    return {
        "type": "map", "id": "immo-map", "coreMigrationVersion": "8.8.0", "typeMigrationVersion": "8.4.0",
        "attributes": {
            "title": "Carte de l'ImmoScore (appartements)", "description": "",
            "layerListJSON": json.dumps(layers),
            "mapStateJSON": json.dumps({"zoom": 7.7, "center": {"lon": 2.5, "lat": 48.71},
                                        "timeFilters": {"from": "now-1y", "to": "now"},
                                        "refreshConfig": {"isPaused": True, "interval": 0},
                                        "query": {"query": "", "language": "kuery"}, "filters": [],
                                        "settings": {"autoFitToDataBounds": False}}),
            "uiStateJSON": json.dumps({"isLayerTOCOpen": False, "openTOCDetails": []}),
        },
        "references": [{"name": "layer_1_source_index_pattern", "type": "index-pattern", "id": "dv-communes"}],
    }


def wait_for_kibana(url: str, timeout: int = 600) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = requests.get(f"{url}/api/status", timeout=10, auth=basic_auth())
            if r.ok and r.json().get("status", {}).get("overall", {}).get("level") == "available":
                return
        except requests.RequestException:
            pass
        time.sleep(10)
    raise RuntimeError(f"Kibana indisponible sur {url}")


def run(date_version: str | None = None) -> dict:
    url = os.environ.get("KIBANA_URL", "http://kibana:5601").rstrip("/")
    wait_for_kibana(url)
    ndjson = "\n".join(json.dumps(o, ensure_ascii=False) for o in saved_objects()) + "\n"
    resp = requests.post(f"{url}/api/saved_objects/_import", params={"overwrite": "true"},
                         headers={"kbn-xsrf": "immoscope"}, auth=basic_auth(),
                         files={"file": ("immoscope.ndjson", ndjson.encode(), "application/ndjson")}, timeout=120)
    resp.raise_for_status()
    body = resp.json()
    if not body.get("success"):
        raise RuntimeError(f"import Kibana partiel : {json.dumps(body.get('errors'))[:2000]}")
    requests.post(f"{url}/api/kibana/settings", headers={"kbn-xsrf": "immoscope"}, timeout=30, auth=basic_auth(),
                  json={"changes": {"defaultIndex": "dv-communes",
                                    "defaultRoute": f"/app/dashboards#/view/{DASHBOARD_ID}",
                                    "dateFormat:tz": "Europe/Paris", "theme:darkMode": False}})
    log.info("Kibana : %d objets importés", body.get("successCount", 0))
    return {"imported": body.get("successCount", 0), "dashboard": f"/app/dashboards#/view/{DASHBOARD_ID}"}
