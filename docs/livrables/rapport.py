"""Rapport PDF du projet (10 pages maximum) : HTML généré avec les chiffres de l'API en ligne.

    python3 rapport.py            # écrit rapport.html (chiffres lus sur APP_URL)
    node pdf.mjs                  # rapport.html -> ImmoScope_AI_rapport.pdf

Les captures viennent de captures/ (node captures.mjs) et les résultats des tests
d'exploitation (rattrapage, idempotence, alertes) de resultats.json.
"""

from __future__ import annotations

import html
import json
import os
import statistics
import urllib.request
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
APP = os.environ.get("APP_URL", "https://immoscope-ai.web.app").rstrip("/")
AIRFLOW = os.environ.get("AIRFLOW_URL", "https://immoscope-airflow.web.app")
KIBANA = os.environ.get("KIBANA_URL", "https://immoscope-kibana.web.app")
GITHUB = "https://github.com/evanmse/immoscope-ai"
AUTEURS = os.environ.get("AUTEURS", "Evan Masse")
DEPS = {"75": "Paris", "77": "Seine-et-Marne", "78": "Yvelines", "91": "Essonne", "92": "Hauts-de-Seine",
        "93": "Seine-Saint-Denis", "94": "Val-de-Marne", "95": "Val-d'Oise"}


def get(path: str):
    import ssl

    try:  # Python de python.org sur macOS : pas de magasin de certificats par défaut
        import certifi

        ctx = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        ctx = ssl.create_default_context()
    with urllib.request.urlopen(f"{APP}{path}", timeout=60, context=ctx) as r:
        return json.load(r)


def n(v, dec=0) -> str:
    if v is None:
        return "—"
    s = f"{v:,.{dec}f}".replace(",", " ").replace(".", ",")
    return s


def pct(v, dec=1, sign=False) -> str:
    if v is None:
        return "—"
    return ("+" if sign and v > 0 else "") + n(v, dec) + " %"


def e(s) -> str:
    return html.escape(str(s)) if s is not None else "—"


def img(name: str, caption: str, cls: str = "") -> str:
    path = HERE / "captures" / f"{name}.png"
    if not path.exists():
        return f'<figure class="manque {cls}"><div>Capture « {e(name)} » à produire (node captures.mjs)</div>' \
               f"<figcaption>{e(caption)}</figcaption></figure>"
    return f'<figure class="{cls}"><img src="captures/{name}.png" alt=""><figcaption>{e(caption)}</figcaption></figure>'


ARCHI = """
<svg viewBox="0 0 900 330" xmlns="http://www.w3.org/2000/svg" font-family="Inter, Helvetica, Arial" font-size="12">
 <defs><marker id="f" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
  <path d="M0 0L10 5L0 10z" fill="#566072"/></marker></defs>
 <rect x="0" y="0" width="900" height="330" fill="#fff"/>
 <g fill="#eef0fa" stroke="#2f3c8f">
  <rect x="10" y="40" width="150" height="250" rx="8"/></g>
 <text x="85" y="30" text-anchor="middle" font-weight="700">7 sources ouvertes</text>
 <g font-size="11"><text x="22" y="66">DVF (DGFiP / Etalab)</text><text x="22" y="98">DPE ADEME (hebdo.)</text>
 <text x="22" y="130">Carte des loyers (ANIL)</text><text x="22" y="162">INSEE Melodi</text>
 <text x="22" y="194">geo.api.gouv.fr</text><text x="22" y="226">IDF Mobilités (gares)</text>
 <text x="22" y="258">Géorisques (GASPAR)</text></g>
 <rect x="190" y="10" width="520" height="310" rx="10" fill="#f8f9fb" stroke="#cdd2db" stroke-dasharray="5 4"/>
 <text x="450" y="30" text-anchor="middle" font-weight="700">Airflow : DAG quotidien immoscope_pipeline (VM GCE, Docker)</text>
 <g stroke="#157a43" fill="#e8f5ed"><rect x="205" y="50" width="490" height="150" rx="8"/></g>
 <text x="450" y="68" text-anchor="middle" font-weight="700" fill="#157a43">Data lake GCS : data/&lt;couche&gt;/&lt;groupe&gt;/&lt;entité&gt;/&lt;dateVersion&gt;/&lt;partition&gt;</text>
 <g fill="#fff" stroke="#157a43"><rect x="220" y="85" width="135" height="95" rx="6"/><rect x="383" y="85" width="135" height="95" rx="6"/>
  <rect x="546" y="85" width="135" height="95" rx="6"/></g>
 <g text-anchor="middle"><text x="287" y="105" font-weight="700">raw</text><text x="287" y="125" font-size="11">JSON / CSV bruts</text>
 <text x="287" y="141" font-size="11">tels que reçus, datés</text><text x="287" y="157" font-size="11">+ manifeste</text>
 <text x="450" y="105" font-weight="700">formatted</text><text x="450" y="125" font-size="11">Parquet typé, UTC</text>
 <text x="450" y="141" font-size="11">contrôles qualité</text><text x="450" y="157" font-size="11">bloquants</text>
 <text x="613" y="105" font-weight="700">usage</text><text x="613" y="125" font-size="11">indicateurs, ventes x DPE</text>
 <text x="613" y="141" font-size="11">prédictions ML</text><text x="613" y="157" font-size="11">ImmoScore</text></g>
 <g stroke="#566072" marker-end="url(#f)"><line x1="160" y1="132" x2="218" y2="132"/><line x1="355" y1="132" x2="381" y2="132"/>
  <line x1="518" y1="132" x2="544" y2="132"/></g>
 <g fill="#fdf4e1" stroke="#8a5300"><rect x="383" y="215" width="135" height="40" rx="6"/><rect x="546" y="215" width="135" height="40" rx="6"/>
  <rect x="220" y="215" width="135" height="40" rx="6"/></g>
 <g text-anchor="middle" font-size="11"><text x="287" y="232" font-weight="700">Python requests</text><text x="287" y="246">ingestion API</text>
 <text x="450" y="232" font-weight="700">Apache Spark</text><text x="450" y="246">formatage, jointures</text>
 <text x="613" y="232" font-weight="700">scikit-learn + Iceberg</text><text x="613" y="246" font-size="10">modèle, tables versionnées</text></g>
 <g fill="#fff" stroke="#2f3c8f"><rect x="300" y="268" width="300" height="40" rx="6"/></g>
 <text x="450" y="286" text-anchor="middle" font-weight="700">Elasticsearch 8 : index versionnés + alias</text>
 <text x="450" y="300" text-anchor="middle" font-size="11">bascule atomique, comptes et rôles X-Pack</text>
 <g stroke="#566072" marker-end="url(#f)"><path d="M560 180V207H532V266" fill="none"/></g>
 <g fill="#eef0fa" stroke="#2f3c8f"><rect x="740" y="60" width="150" height="70" rx="8"/><rect x="740" y="150" width="150" height="70" rx="8"/>
  <rect x="740" y="240" width="150" height="70" rx="8"/></g>
 <g text-anchor="middle"><text x="815" y="85" font-weight="700">Application</text><text x="815" y="102" font-size="11">FastAPI + React</text>
 <text x="815" y="117" font-size="11">immoscope-ai.web.app</text>
 <text x="815" y="175" font-weight="700">Kibana</text><text x="815" y="192" font-size="11">tableau de bord</text>
 <text x="815" y="207" font-size="11">immoscope-kibana.web.app</text>
 <text x="815" y="265" font-weight="700">Airflow UI</text><text x="815" y="282" font-size="11">suivi des runs</text>
 <text x="815" y="297" font-size="11">immoscope-airflow.web.app</text></g>
 <g stroke="#566072" marker-end="url(#f)"><path d="M600 288H724V95H738" fill="none"/>
  <path d="M724 185H738" fill="none"/><path d="M710 305H738" fill="none"/></g>
</svg>
"""


def build() -> str:
    meta, stats = get("/api/meta"), get("/api/stats")
    communes = get("/api/communes?type_local=Appartement")["items"]
    res = json.loads((HERE / "resultats.json").read_text()) if (HERE / "resultats.json").exists() else {}
    mo = meta["modele"]
    app = [c for c in communes if c["type_local"] == "Appartement" and c.get("immoscore") is not None]
    fiables = [c for c in app if c.get("fiabilite") != "faible"]
    top = sorted(fiables, key=lambda c: -c["immoscore"])[:10]
    top20 = Counter(c["code_departement"] for c in sorted(fiables, key=lambda c: -c["immoscore"])[:20])
    par_dep = []
    for code, nom in DEPS.items():
        xs = [c for c in app if c["code_departement"] == code]
        if xs:
            rdt = [c["rendement_brut_pct"] for c in xs if c.get("rendement_brut_pct") is not None]
            prix = [c["prix_m2_median"] for c in xs if c.get("prix_m2_median")]
            par_dep.append((code, nom, len(xs), statistics.median(c["immoscore"] for c in xs),
                            statistics.median(rdt) if rdt else None, statistics.median(prix) if prix else None,
                            top20.get(code, 0)))
    hors_paris_92 = sum(v for k, v in top20.items() if k not in ("75", "92"))
    top20_txt = f"{hors_paris_92} sur 20 sont en Seine-Saint-Denis, Val-de-Marne ou grande couronne"
    a = meta.get("appariement") or {}
    vv = meta.get("valeur_verte") or []
    dpe = next((s for s in meta["sources"] if s["id"] == "dpe"), {})

    sources_rows = "".join(
        f"<tr><td>{e(s['nom'])}</td><td>{e(s['producteur'])}</td><td>{e(s['licence'])}</td>"
        f"<td>{e(s['frequence'])}</td><td class='r'>{n(s.get('volume'))}</td></tr>" for s in meta["sources"])
    top_rows = "".join(
        f"<tr><td>{i}</td><td>{e(c['nom_commune'])}</td><td>{e(c['code_departement'])}</td>"
        f"<td class='r'>{n(c['immoscore'], 1)}</td><td class='r'>{pct(c.get('rendement_brut_pct'))}</td>"
        f"<td class='r'>{n(c.get('prix_m2_median'))} €</td><td>{e(c.get('fiabilite'))}</td></tr>"
        for i, c in enumerate(top, 1))
    dep_rows = "".join(
        f"<tr><td>{code} {e(nom)}</td><td class='r'>{k}</td><td class='r'>{n(s, 1)}</td><td class='r'>{pct(r)}</td>"
        f"<td class='r'>{n(p)} €</td><td class='r'>{t}</td></tr>" for code, nom, k, s, r, p, t in par_dep)
    def vv_table(type_local: str) -> str:
        rows = "".join(
            f"<tr><td><b class='dpe dpe-{e(v['etiquette_dpe'])}'>{e(v['etiquette_dpe'])}</b></td>"
            f"<td class='r'>{n(v['nb_ventes'])}</td><td class='r'>{pct(v['ecart_prix_median_pct'], sign=True)}</td>"
            f"<td class='r'>{n(v['prix_m2_median'])} €</td></tr>" for v in vv if v["type_local"] == type_local)
        return (f"<table><thead><tr><th>{type_local}s</th><th class='r'>Ventes</th><th class='r'>Écart médian</th>"
                f"<th class='r'>Prix médian /m²</th></tr></thead><tbody>{rows}</tbody></table>")

    vv_tables = f"<div class='deux'>{vv_table('Appartement')}{vv_table('Maison')}</div>" if vv else ""
    imp_rows = "".join(f"<tr><td>{e(i['variable'])}</td><td class='r'>{n(i['importance'] * 100, 1)} %</td></tr>"
                       for i in (mo.get("importances") or [])[:8])

    bf = res.get("rattrapage", {})
    bf_rows = "".join(
        f"<tr><td>{e(r['date'])}</td><td>{e(r['etat'])}</td><td class='r'>{e(r.get('duree', '—'))}</td>"
        f"<td class='r'>{n(r.get('lignes_avant'))}</td><td class='r'>{n(r.get('lignes_apres'))}</td></tr>"
        for r in bf.get("runs", []))
    runs = res.get("runs_quotidiens", {})
    alerte = res.get("alerte", {})
    iceberg = res.get("iceberg", {})
    annees = ", ".join(str(y) for y in dpe.get("archive_annees") or []) or "à venir"
    alerte_txt = (f" ; test du {e(alerte.get('date'))} : notification reçue en {e(alerte.get('delai'))}"
                  if alerte else "")
    runs_txt = (f"Depuis la mise en service, {e(runs.get('succes'))} runs quotidiens sur {e(runs.get('total'))} "
                f"ont réussi (durée médiane {e(runs.get('duree_mediane'))})." if runs else "")
    if bf_rows:
        bf_block = ("<table><thead><tr><th>Date rattrapée</th><th>État</th><th class='r'>Durée</th>"
                    "<th class='r'>Lignes avant</th><th class='r'>Lignes après</th></tr></thead>"
                    f"<tbody>{bf_rows}</tbody></table><p class='note'>{e(bf.get('commentaire', ''))}</p>")
    else:
        bf_block = "<p class='note'>Test de rattrapage : voir le README (airflow dags backfill).</p>"
    iceberg_txt = f"Vérifié après le rattrapage : {e(iceberg.get('resume'))}" if iceberg else ""

    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><title>ImmoScope AI - rapport</title>
<link rel="stylesheet" href="rapport.css"></head><body>

<section class="garde">
  <p class="sur">Projet Big Data · décembre 2026</p>
  <h1>ImmoScope AI</h1>
  <p class="sous">Où investir dans l’immobilier locatif en Île-de-France ? Une chaîne de données de bout en bout qui croise
  sept sources ouvertes, un modèle de prix et un score d’opportunité par commune.</p>
  <p class="auteurs">{e(AUTEURS)}</p>
  <table class="liens">
    <tr><th>Application (public)</th><td><a href="{APP}">{APP}</a></td></tr>
    <tr><th>Article de blog</th><td><a href="{APP}/article">{APP}/article</a></td></tr>
    <tr><th>Kibana</th><td><a href="{KIBANA}">{KIBANA}</a> (compte de démonstration fourni au jury)</td></tr>
    <tr><th>Airflow</th><td><a href="{AIRFLOW}">{AIRFLOW}</a> (même compte, lecture seule)</td></tr>
    <tr><th>API (OpenAPI)</th><td><a href="{APP}/api/docs">{APP}/api/docs</a></td></tr>
    <tr><th>Code source</th><td><a href="{GITHUB}">{GITHUB}</a></td></tr>
  </table>
  <div class="chiffres">
    <div><b>{n(stats.get('nb_ventes'))}</b><span>ventes DVF (2021-2025)</span></div>
    <div><b>{n(stats.get('nb_dpe_12m'))}</b><span>DPE des 12 derniers mois</span></div>
    <div><b>{n(stats.get('nb_communes_notees'))}</b><span>communes notées</span></div>
    <div><b>−{n(mo.get('gain_mae_pct'), 1)} %</b><span>d’erreur du modèle face à la baseline</span></div>
  </div>
  <h2>Résumé</h2>
  <p>Un investisseur qui compare des communes doit réunir des prix de vente, des loyers, des diagnostics énergétiques, la
  desserte et les risques naturels, publiés par sept producteurs à des rythmes différents. ImmoScope AI automatise cette
  collecte dans un DAG Airflow quotidien, range les données dans un data lake GCS en trois couches (raw, formatted, usage),
  les transforme avec Spark, entraîne un modèle de prix au m² comparé à une baseline, calcule un ImmoScore par commune et
  par type de bien, et expose le résultat dans Elasticsearch, Kibana et une application web avec simulateur. Une analyse
  originale rapproche chaque vente du DPE de son logement pour mesurer la « valeur verte » : en Île-de-France, un
  appartement classé B se vend plus cher que les ventes comparables de sa commune, un appartement classé F moins cher.</p>
</section>

<section>
<h2>1. Question et valeur produite</h2>
<p><b>Question :</b> pour un profil donné (apport, revenus, objectif rendement ou patrimoine, tolérance au risque), quelles
communes franciliennes offrent le meilleur compromis entre rendement locatif, perspective de valorisation, dynamisme,
desserte et risques ? <b>Utilisateur cible :</b> un particulier qui prépare un premier investissement locatif.</p>
<ul>
<li><b>ImmoScore</b> (0 à 100) par commune et par type de bien : six composantes pondérées (rentabilité, valorisation,
dynamique, attractivité, accessibilité, risques), moins des pénalités (risque d’inondation, part de passoires thermiques,
marché trop étroit), avec un niveau de fiabilité selon le volume de ventes et d’annonces observées.</li>
<li><b>Simulateur</b> : coût total, mensualité, cash-flow, rendement net et taux d’endettement HCSF pour chaque commune.</li>
<li><b>Modèle de prix</b> : prix au m² attendu d’une vente et intervalle à 80 %, pour repérer les communes où le marché a été
moins cher que les caractéristiques des biens ne le laissaient prévoir.</li>
<li><b>Valeur verte</b> : écart de prix au m² selon l’étiquette DPE du logement vendu, mesuré vente par vente.</li>
</ul>

<h2>2. Sources de données</h2>
<p>Toutes les sources sont publiques, sans clé d’API, sous Licence Ouverte 2.0 ou ODbL. L’API DPE de l’ADEME est
la plus vivante : mise à jour chaque semaine. L’ADEME a toutefois suspendu ces mises à jour du 15 décembre 2026 à début janvier
2027 ; le DAG continue de tourner chaque jour et reprendra les nouveaux DPE dès leur publication.</p>
<table><thead><tr><th>Source</th><th>Producteur</th><th>Licence</th><th>Fréquence</th><th class='r'>Volume</th></tr></thead>
<tbody>{sources_rows}</tbody></table>
<p class="note">Volumes de la version du {e(meta['date_version'])}. DPE : fenêtre glissante de 365 jours, plus une archive
des années closes ({e(annees)}) de
{n(dpe.get('archive_volume'))} diagnostics, téléchargée une fois puis réutilisée jusqu’au 1er janvier.</p>
<p><b>RGPD et licences.</b> Les sources ne contiennent ni nom ni identité de personnes ; DVF reste indirectement
identifiant (adresse et prix d’un bien). Conformément à ses conditions de réutilisation, l’application n’affiche aucune
adresse, ne permet pas de retrouver un propriétaire et demande aux moteurs de recherche de ne pas indexer ses pages
(en-tête <code>X-Robots-Tag: noindex</code>). Les adresses ne servent qu’au rapprochement avec les DPE, dans le data lake
privé. L’application ne crée aucun compte utilisateur et ne pose aucun cookie de suivi.</p>
</section>

<section>
<h2>3. Architecture</h2>
<div class="archi">{ARCHI}</div>
<p>Tout tourne dans Docker Compose : <code>docker compose up</code> démarre Postgres, Airflow (webserver et scheduler,
LocalExecutor), Elasticsearch, Kibana et l’application ; la surcouche <code>docker-compose.gcp.yml</code> branche le data
lake sur Google Cloud Storage et ajoute Caddy (HTTPS). En production, la stack tourne sur une VM Compute Engine
(e2-standard-4) ; les URL publiques <code>*.web.app</code> passent par Firebase Hosting et un relais Cloud Run.</p>
<p><b>Convention de nommage :</b> <code>data/&lt;couche&gt;/&lt;groupe&gt;/&lt;entité&gt;/&lt;dateVersion&gt;/&lt;partition&gt;</code>,
par exemple <code>data/formatted/real_estate/transactions/2026-12-23/code_departement=93/</code>. La date du run Airflow
(<code>ds</code>) sert de dateVersion à toutes les couches et aux index Elasticsearch.</p>

<h2>4. Pipeline Airflow</h2>
{img('airflow-graphe', 'Graphe du DAG immoscope_pipeline : ingestion, formatage, usage, lakehouse, exposition.', 'large')}
<ul>
<li><b>Ingestion</b> (7 tâches + archive DPE) : appels REST paginés avec reprises, fichiers bruts compressés et manifeste
(heure de collecte, licence, volumes). Géorisques dépend de la liste des communes.</li>
<li><b>Formatage</b> (Spark) : schémas explicites, dates converties en UTC, colonnes renommées et typées, valeurs aberrantes
bornées (surface, prix, année de construction), dédoublonnage, Parquet partitionné par département.</li>
<li><b>Usage</b> : combinaison Spark (indicateurs par commune), rapprochement ventes x DPE, modèle de prix, ImmoScore.</li>
<li><b>Lakehouse</b> : publication des tables clés en Apache Iceberg.</li>
<li><b>Exposition</b> : indexation Elasticsearch puis import du tableau de bord Kibana.</li>
</ul>
<p><b>Robustesse.</b> Pool Spark de deux places pour la mémoire, deux reprises par tâche, SLA de 3 heures. Une tâche qui
échoue après ses reprises (ou un SLA dépassé) envoie une notification push (ntfy) avec le lien vers son journal{alerte_txt}. {runs_txt}</p>
<p><b>Source indisponible.</b> L’unique échec, le 25 décembre, vient de Géorisques, qui a fermé son API pendant les fêtes. Depuis,
une source de référence (loyers, INSEE, communes, gares, risques) indisponible est remplacée par sa dernière collecte, de 45 jours
au plus, avec sa vraie date et une alerte. DVF et DPE en sont exclus : leur absence reste un échec visible.</p>
</section>

<section>
<h2>5. Qualité, idempotence et rattrapage</h2>
<p><b>Contrôles qualité bloquants</b> entre les couches (<code>immoscope.quality.check_table</code>) : clé unique,
colonnes obligatoires non nulles, plages de valeurs, volume minimal. Un contrôle qui échoue fait échouer la tâche : une donnée
fausse ne se propage pas vers Kibana. Le rapprochement ventes x DPE échoue aussi si son taux tombe sous 5 %.</p>
<p><b>Idempotence.</b> Chaque tâche efface puis réécrit le dossier de sa dateVersion ; l’indexation écrit dans un index
versionné (<code>immoscope-communes-2026-12-23</code>) puis bascule l’alias en une opération, sans jamais montrer un index
à moitié rempli. Relancer une date donne donc le même résultat, sans doublon.</p>
{bf_block}
<p><b>Apache Iceberg.</b> Les tables formatted.transactions, formatted.dpe, usage.market_indicators,
usage.opportunity_scores et usage.sales_dpe sont publiées dans un catalogue Iceberg sur GCS, partitionnées par dateVersion :
une relance remplace sa partition dans un commit atomique, chaque run crée un snapshot et on peut relire la table telle
qu’elle était à un run passé (<code>VERSION AS OF</code>, script <code>scripts/iceberg_demo.py</code>). Rétention : 30 jours.
{iceberg_txt}</p>

<h2>6. Rapprocher chaque vente du DPE de son logement</h2>
<p>DVF et la base DPE n’ont aucun identifiant commun. Le job <code>match_dvf_dpe</code> (Spark) normalise les adresses des
deux côtés (majuscules, accents, types de voie et abréviations : « AV DU GAL LECLERC » = « Avenue du Général Leclerc »),
joint sur commune, numéro, voie et type de logement, garde les DPE dont la surface diffère de moins de 7 % et qui ont été
établis entre quatre ans avant et un an après la vente, puis retient le meilleur candidat (surface la plus proche, DPE
antérieur à la vente d’abord). Un rapprochement est « sûr » si tous les candidats portent la même étiquette.</p>
<div class="chiffres petits">
  <div><b>{n(a.get('ventes_appariees'))}</b><span>ventes rapprochées</span></div>
  <div><b>{pct(a.get('taux_appariement_pct'))}</b><span>des {n(a.get('ventes_avec_adresse'))} ventes avec adresse</span></div>
  <div><b>{n(a.get('appariements_surs'))}</b><span>rapprochements sûrs</span></div>
  <div><b>{n(a.get('dpe_avant_vente'))}</b><span>DPE établis avant la vente</span></div>
</div>
<p>Le taux est limité par construction : le DPE actuel n’existe que depuis juillet 2021, et un logement vendu sans
diagnostic récent ne peut pas être rapproché. L’étiquette rapprochée devient aussi une variable du modèle de prix.</p>
</section>

<section>
<h2>7. Modèle de prix au m²</h2>
<p>{e(mo.get('algorithme'))}, cible : {e(mo.get('cible'))}. Variables : localisation, surface, pièces, type, contexte
communal (loyer, revenus, densité, gare la plus proche, risques), étiquette DPE et année de construction quand la vente
est rapprochée. Validation temporelle : entraînement sur {e(mo.get('periode_train'))} ({n(mo.get('n_train'))} ventes),
test sur {e(mo.get('periode_test'))} ({n(mo.get('n_test'))} ventes) que le modèle n’a jamais vues.
<b>Baseline :</b> {e(mo.get('baseline'))}.</p>
<div class="deux">
<table><thead><tr><th>Métrique (test)</th><th class="r">Modèle</th><th class="r">Baseline</th></tr></thead><tbody>
<tr><td>MAE (€/m²)</td><td class="r">{n(mo.get('mae_modele'))}</td><td class="r">{n(mo.get('mae_baseline'))}</td></tr>
<tr><td>MAPE</td><td class="r">{pct(mo.get('mape_modele'))}</td><td class="r">{pct(mo.get('mape_baseline'))}</td></tr>
<tr><td>R²</td><td class="r">{n(mo.get('r2_modele'), 3)}</td><td class="r">{n(mo.get('r2_baseline'), 3)}</td></tr>
<tr><td>Couverture de l’intervalle à 80 %</td><td class="r">{pct((mo.get('couverture_intervalle_80') or 0) * 100)}</td><td class="r">—</td></tr>
</tbody></table>
<table><thead><tr><th>Variable</th><th class="r">Importance</th></tr></thead><tbody>{imp_rows}</tbody></table>
</div>
<p>Le modèle réduit l’erreur absolue de {pct(mo.get('gain_mae_pct'))} par rapport à la baseline. Les importances sont
mesurées par permutation sur le jeu de test. L’intervalle à 80 % (régressions quantiles 10 % et 90 %) contient
{pct((mo.get('couverture_intervalle_80') or 0) * 100)} des prix réels, un peu sous la cible.</p>

<h2>8. Résultats</h2>
<h3>Valeur verte en Île-de-France</h3>
<p>Écart médian entre le prix au m² d’une vente et la médiane des ventes de la même commune, du même type et de la même
année, selon l’étiquette DPE du logement (rapprochements sûrs, 30 ventes au moins par case).</p>
{vv_tables}
<p class="note">Corrélation et non effet causal : l’étiquette va de pair avec l’âge, l’état et le type d’immeuble. Pour les
appartements, la prime des étiquettes A à C est nette ; la décote de E à G reste faible, sans écart notable entre F et G. Pour les
maisons, les écarts sont de quelques pour cent.</p>
</section>

<section>
<h3>Où investir ? ImmoScore des appartements</h3>
<table><thead><tr><th>#</th><th>Commune</th><th>Dép.</th><th class='r'>ImmoScore</th><th class='r'>Rendement brut</th>
<th class='r'>Prix médian /m²</th><th>Fiabilité</th></tr></thead><tbody>{top_rows}</tbody></table>
<table><thead><tr><th>Département</th><th class='r'>Communes</th><th class='r'>ImmoScore médian</th><th class='r'>Rendement brut médian</th>
<th class='r'>Prix médian /m²</th><th class='r'>Dans le top 20</th></tr></thead><tbody>{dep_rows}</tbody></table>
<p><b>Interprétation.</b> Les meilleurs scores se concentrent en Seine-Saint-Denis et en grande couronne bien desservie,
où le loyer reste élevé par rapport au prix d’achat : {e(top20_txt)} des 20 premières communes. Paris a les prix les plus
élevés, donc le rendement brut le plus faible, ce qui le pénalise dans le score par défaut ; le simulateur ajuste les
pondérations selon l’objectif choisi (rendement ou patrimoine) et le niveau de risque accepté. Les communes à fiabilité
faible (peu de ventes ou d’annonces) sont écartées du classement.</p>
<div class="deux">{img('app-explorer', 'Explorer : carte de l’ImmoScore et filtres.')}{img('app-commune', 'Fiche commune : composantes, prix, ventes sous le prix prédit.')}</div>
</section>

<section>
<h2>9. Exposition : Kibana et application</h2>
{img('kibana-dashboard', 'Tableau de bord Kibana : indicateurs, carte, top communes, DPE quotidiens, modèle contre baseline, valeur verte.', 'large')}
<p>Sept index Elasticsearch (communes, ventes, historique des prix, DPE quotidiens, valeur verte, modèle, métadonnées)
alimentent Kibana et l’API FastAPI. L’application React propose un simulateur, une carte, une fiche par commune, une page
Méthode qui documente sources, calculs et limites, et l’article de blog. Le tableau de bord est importé automatiquement
par le DAG (objets enregistrés en API) : rien n’est configuré à la main.</p>
<div class="deux">{img('app-simulateur', 'Simulateur : profil investisseur et classement personnalisé.')}{img('app-methode-dpe', 'Page Méthode : rapprochement ventes x DPE et valeur verte.')}</div>
</section>

<section>
<h2>10. Déploiement, sécurité et coûts</h2>
<ul>
<li><b>Cloud :</b> projet GCP <code>immoscope-ai</code> (europe-west1). Data lake dans un bucket à accès uniforme, sans
accès public ; la VM utilise un compte de service limité au bucket, sans clé JSON.</li>
<li><b>Accès :</b> application publique en lecture seule. Kibana et Airflow demandent un compte : administrateur
<code>immoscope</code>, et compte de démonstration <code>jury</code> en lecture seule (rôle Elasticsearch
<code>immoscope_lecture</code> limité aux index <code>immoscope-*</code> et aux tableaux de bord, rôle Airflow Viewer).
L’API lit Elasticsearch avec un compte dédié en lecture seule. SSH uniquement par IAP, mots de passe dans Secret Manager.</li>
<li><b>URL :</b> Firebase Hosting (certificat Google) devant trois relais Cloud Run, qui transmettent à la VM avec une clé
secrète ; seul ce relais peut imposer le nom public vu par Airflow et Kibana.</li>
<li><b>Coût estimé :</b> VM e2-standard-4 environ 0,15 €/h, soit environ 110 €/mois allumée en continu, plus disque et IP
(environ 10 €/mois) ; data lake et Cloud Run : moins de 2 €/mois ; Firebase Hosting : gratuit. Arrêter la VM entre deux
démonstrations ramène le coût à une dizaine d’euros par mois. Budget GCP de 150 €/mois avec alertes.</li>
</ul>

<h2>11. Barème couvert</h2>
<table class="bareme"><thead><tr><th>Critère</th><th>Réalisation</th></tr></thead><tbody>
<tr><td>Ingestion N sources (obligatoire) + FS distribué</td><td>7 sources REST, data lake GCS</td></tr>
<tr><td>Parquet (obligatoire), UTC, Spark</td><td>jobs Spark raw vers formatted, dates UTC</td></tr>
<tr><td>Combinaison (obligatoire), Spark, ML + baseline</td><td>indicateurs Spark, ventes x DPE, gradient boosting contre médiane communale</td></tr>
<tr><td>Indexation Elastic et tableau de bord (obligatoires)</td><td>index versionnés + alias, tableau de bord Kibana importé par le DAG</td></tr>
<tr><td>Nommage propre, docker compose up</td><td>data/&lt;couche&gt;/&lt;groupe&gt;/&lt;entité&gt;/&lt;dateVersion&gt;, une commande</td></tr>
<tr><td>Qualité, idempotence / rattrapage, alertes</td><td>contrôles bloquants, réécriture par date, ntfy + SLA</td></tr>
<tr><td>Iceberg, cloud, blog, vidéo</td><td>catalogue Iceberg sur GCS, URL web.app, article en ligne, vidéo de démonstration</td></tr>
</tbody></table>

<h2>12. Usage de l’IA générative</h2>
<p>Ce projet a été réalisé avec <b>Claude Code</b> (Anthropic), un assistant qui écrit et exécute du code. Le sujet, les objectifs
et les grands choix (data lake sur GCS et VM plutôt que Cloud Composer, région pilote, application web, budget) viennent des auteurs.
L’assistant a écrit la majeure partie du code, des tests et de l’infrastructure, ainsi que la première version de la documentation,
de ce rapport, de l’article et du script de la vidéo, dont la voix est une voix de synthèse.</p>
<p>Le résultat a été contrôlé par l’exécution : tests unitaires, contrôles qualité bloquants, runs réels sur les données publiques.
Ces contrôles ont révélé des erreurs de l’assistant, corrigées ensuite : un conflit de dépendances du connecteur GCS, une source
décrite comme quotidienne alors qu’elle est hebdomadaire, des ventes hors marché présentées comme des opportunités.</p>

<h2>13. Limites et suites</h2>
<ul>
<li>DVF est publié avec environ six mois de retard ; les loyers sont des loyers d’annonce, pas des loyers signés.</li>
<li>La valeur verte est une corrélation ; une suite serait un modèle à effets fixes par immeuble ou par période de construction.</li>
<li>Extension à la France entière : le code est paramétré par département (PILOT_DEPARTMENTS) ; il faudrait passer Spark
sur Dataproc ou un cluster pour tenir les volumes.</li>
</ul>
</section>
</body></html>
"""


if __name__ == "__main__":
    (HERE / "rapport.html").write_text(build(), encoding="utf-8")
    (HERE / "architecture.svg").write_text(ARCHI.strip(), encoding="utf-8")  # réutilisé par la vidéo
    print(f"rapport.html écrit (données : {APP})")
