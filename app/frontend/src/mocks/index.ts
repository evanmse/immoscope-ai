// Mode maquette : routeur qui imite l'API FastAPI (app/API.md) à partir de src/mocks/communes.ts.
// Chargé uniquement quand VITE_MOCK=1 (import dynamique dans src/api/client.ts).

import { ApiError } from '../api/client';
import type {
  ClasseDpe,
  CommuneDetail,
  CommuneResume,
  CommuneType,
  Composantes,
  ComposanteKey,
  Fiabilite,
  HistoriquePrix,
  Meta,
  Opportunite,
  Penalite,
  Ponderations,
  ProfilInvestisseur,
  Recommandation,
  RecommandationsResponse,
  Stats,
  TypeLocal,
} from '../api/types';
import { PROFIL_DEFAUT } from '../lib/constants';
import { distance, nombre, normalise, pct, pct0dec, pctSigne } from '../lib/format';
import { COMMUNES_BASE, type CommuneBase } from './communes';
import { META, STATS } from './meta';

/* ---------- utilitaires ---------- */

function hash(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

/** Générateur pseudo-aléatoire déterministe (mulberry32) : les maquettes restent stables d'un rechargement à l'autre. */
function rng(seed: string) {
  let a = hash(seed);
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const clamp = (v: number, min = 0, max = 100) => Math.min(max, Math.max(min, v));
const r1 = (v: number) => Math.round(v * 10) / 10;
const r2 = (v: number) => Math.round(v * 100) / 100;

const PONDERATIONS_IMMOSCORE: Ponderations = META.ponderations;
const H = META.hypotheses as Required<Pick<typeof META.hypotheses,
  'frais_notaire_pct' | 'assurance_emprunteur_pct' | 'vacance_mois_par_an' | 'charges_non_recuperables_pct_loyer' |
  'taxe_fonciere_mois_de_loyer' | 'cout_renovation_passoire_m2' | 'taux_endettement_max_pct' | 'loyers_retenus_par_la_banque_pct'>>;

/* ---------- indicateurs dérivés par commune et type ---------- */

interface Indicateurs {
  prix: number | null;
  loyer: number | null;
  ventes: number;
  rendement: number | null;
  evolAnn: number;
  evol1an: number;
  decote: number;
  croissancePop: number;
  vacance: number;
  surfaceMediane: number;
  annonces: number;
  composantes: Composantes | null;
  penalites: Penalite[];
  immoscore: number | null;
  fiabilite: Fiabilite;
}

const cacheIndicateurs = new Map<string, Indicateurs>();

function indicateurs(c: CommuneBase, type: TypeLocal): Indicateurs {
  const cle = `${c.code}-${type}`;
  const hit = cacheIndicateurs.get(cle);
  if (hit) return hit;

  const rand = rng(cle);
  const randCommune = rng(c.code);
  const prix = type === 'Appartement' ? c.prixApp : c.prixMaison;
  const loyer = type === 'Appartement' ? c.loyerApp : c.loyerMaison;
  const ventes = type === 'Appartement' ? c.ventesApp : c.ventesMaison;
  const rendement = prix && loyer ? r1(((loyer * 12) / prix) * 100) : null;

  const paris = c.dep === '75';
  const grandParisExpress = ['93', '94', '92'].includes(c.dep);
  const evolAnn = r1(paris ? -1.4 + rand() * 0.6 : -0.6 + rand() * 2.4 + (grandParisExpress ? 0.6 : 0));
  const evol1an = r1(paris ? -2.8 + rand() * 1.2 : -4.5 + rand() * 4.8);
  const decote = r1(-8 + rand() * 11);
  const croissancePop = r1(paris ? -0.7 + randCommune() * 0.4 : -0.3 + randCommune() * 1.5);
  const vacance = r1(5 + randCommune() * 5);
  const surfaceMediane = Math.round(type === 'Appartement' ? 40 + rand() * 25 : 82 + rand() * 30);
  const annonces = Math.round(c.population * (type === 'Appartement' ? 0.065 : 0.012) * (0.8 + rand() * 0.4));

  let fiabilite: Fiabilite = ventes >= 400 ? 'élevée' : ventes >= 100 ? 'moyenne' : 'faible';
  if (!loyer) fiabilite = 'faible';

  let composantes: Composantes | null = null;
  let penalites: Penalite[] = [];
  let immoscore: number | null = null;

  if (rendement !== null) {
    const accessibilite = c.gareKm === null ? 10 : clamp(100 - c.gareKm * 42 + c.nbGares * 2.5, 5, 99);
    composantes = {
      rentabilite: r1(clamp(((rendement - 3) / 5) * 100, 4, 98)),
      valorisation: r1(clamp(52 + evolAnn * 11 - decote * 1.8 + (rand() - 0.5) * 10, 5, 97)),
      dynamique: r1(clamp(38 + croissancePop * 18 + Math.log10(Math.max(ventes, 1)) * 11 + (rand() - 0.5) * 8, 5, 97)),
      attractivite: r1(clamp(c.locataires * 0.75 + (c.niveauVie - 15000) / 600 - c.pauvrete * 0.35 + 18, 5, 97)),
      accessibilite: r1(accessibilite),
      risques: r1(clamp(92 - c.risques.length * 27 + (rand() - 0.5) * 8, 5, 98)),
    };
    if (c.risques.includes('Inondation')) penalites.push({ libelle: "Risque d'inondation recensé", points: 3 });
    if (c.passoires >= 22) penalites.push({ libelle: `Part élevée de passoires thermiques (${pct0dec(c.passoires)})`, points: 2 });
    if (ventes < 150) penalites.push({ libelle: 'Peu de ventes sur 12 mois', points: 4 });
    const brut = (Object.keys(PONDERATIONS_IMMOSCORE) as ComposanteKey[]).reduce(
      (s, k) => s + (PONDERATIONS_IMMOSCORE[k] * (composantes![k] ?? 0)) / 100,
      0,
    );
    immoscore = r1(clamp(brut - penalites.reduce((s, p) => s + p.points, 0)));
  } else {
    penalites = [];
  }

  const res: Indicateurs = {
    prix, loyer, ventes, rendement, evolAnn, evol1an, decote, croissancePop, vacance,
    surfaceMediane, annonces, composantes, penalites, immoscore, fiabilite,
  };
  cacheIndicateurs.set(cle, res);
  return res;
}

/* ---------- /api/communes ---------- */

function resume(c: CommuneBase, type: TypeLocal): CommuneResume {
  const i = indicateurs(c, type);
  return {
    code_insee: c.code,
    nom_commune: c.nom,
    code_departement: c.dep,
    type_local: type,
    latitude: c.lat,
    longitude: c.lon,
    immoscore: i.immoscore,
    fiabilite: i.fiabilite,
    prix_m2_median: i.prix,
    loyer_m2: i.loyer,
    rendement_brut_pct: i.rendement,
    nb_ventes_12m: i.ventes,
  };
}

function listeCommunes(params: URLSearchParams) {
  const type = params.get('type_local') as TypeLocal | null;
  const dep = params.get('departement');
  const q = params.get('q');
  const limit = Number(params.get('limit') ?? 2000);
  const types: TypeLocal[] = type ? [type] : ['Appartement', 'Maison'];
  const items: CommuneResume[] = [];
  for (const c of COMMUNES_BASE) {
    if (dep && c.dep !== dep) continue;
    if (q && !normalise(c.nom).includes(normalise(q))) continue;
    for (const t of types) items.push(resume(c, t));
  }
  return { items: items.slice(0, limit) };
}

/* ---------- /api/communes/{code} ---------- */

function blocType(c: CommuneBase, type: TypeLocal): CommuneType {
  const i = indicateurs(c, type);
  if (i.immoscore === null && i.prix === null) return { immoscore: null, fiabilite: 'faible' };
  return {
    immoscore: i.immoscore,
    fiabilite: i.fiabilite,
    composantes: i.composantes,
    penalites: i.penalites,
    prix_m2_median: i.prix,
    prix_m2_p25: i.prix ? Math.round((i.prix * 0.84) / 10) * 10 : null,
    prix_m2_p75: i.prix ? Math.round((i.prix * 1.17) / 10) * 10 : null,
    nb_ventes_12m: i.ventes,
    surface_mediane: i.surfaceMediane,
    evolution_prix_1an_pct: i.evol1an,
    evolution_prix_annuelle_pct: i.evolAnn,
    loyer_m2: i.loyer,
    loyer_m2_bas: i.loyer ? r2(i.loyer * 0.78) : null,
    loyer_m2_haut: i.loyer ? r2(i.loyer * 1.28) : null,
    loyer_precision: i.loyer ? (i.annonces >= 400 ? 'commune' : 'maille') : null,
    loyer_nb_annonces: i.loyer ? i.annonces : null,
    rendement_brut_pct: i.rendement,
    decote_modele_pct: i.prix ? i.decote : null,
  };
}

function historique(c: CommuneBase): HistoriquePrix[] {
  const out: HistoriquePrix[] = [];
  const facteursVolume: Record<number, number> = { 2021: 1.3, 2022: 1.22, 2023: 0.96, 2024: 0.86, 2025: 0.47 };
  for (const type of ['Appartement', 'Maison'] as TypeLocal[]) {
    const i = indicateurs(c, type);
    if (!i.prix || i.ventes < 20) continue;
    const rand = rng(`${c.code}-${type}-histo`);
    for (let annee = 2021; annee <= 2025; annee++) {
      const ecartAns = 2025 - annee;
      // Pic de 2022 puis repli, plus la tendance propre à la commune.
      const cycle = annee === 2022 ? 1.035 : annee === 2023 ? 1.02 : annee === 2021 ? 1.0 : 1;
      const prix = (i.prix / Math.pow(1 + i.evolAnn / 100, ecartAns)) * cycle * (0.985 + rand() * 0.03);
      out.push({
        annee,
        type_local: type,
        prix_m2_median: Math.round(prix / 10) * 10,
        nb_ventes: Math.round(i.ventes * facteursVolume[annee] * (0.92 + rand() * 0.16)),
      });
    }
  }
  return out;
}

function repartitionDpe(c: CommuneBase): Record<ClasseDpe, number> {
  const rand = rng(`${c.code}-dpe`);
  const fg = c.passoires;
  const f = fg * (0.58 + rand() * 0.08);
  const g = fg - f;
  const reste = 100 - fg;
  const parts = { A: 1 + rand() * 1.5, B: 3 + rand() * 3, C: 19 + rand() * 6, D: 36 + rand() * 6, E: 24 + rand() * 6 };
  const total = parts.A + parts.B + parts.C + parts.D + parts.E;
  return {
    A: r1((parts.A / total) * reste),
    B: r1((parts.B / total) * reste),
    C: r1((parts.C / total) * reste),
    D: r1((parts.D / total) * reste),
    E: r1((parts.E / total) * reste),
    F: r1(f),
    G: r1(g),
  };
}

function ficheCommune(code: string): CommuneDetail {
  const c = COMMUNES_BASE.find((x) => x.code === code);
  if (!c) throw new ApiError(404, `Commune inconnue : ${code}`);
  const rand = rng(`${c.code}-fiche`);
  const app = indicateurs(c, 'Appartement');
  return {
    code_insee: c.code,
    nom_commune: c.nom,
    code_departement: c.dep,
    latitude: c.lat,
    longitude: c.lon,
    population: c.population,
    types: { Appartement: blocType(c, 'Appartement'), Maison: blocType(c, 'Maison') },
    historique_prix: historique(c),
    dpe: {
      nb_dpe_12m: Math.round(c.population * (0.022 + rand() * 0.01)),
      part_passoires_pct: c.passoires,
      annee_construction_mediane: c.dep === '75' ? 1930 + Math.round(rand() * 20) : 1955 + Math.round(rand() * 35),
      conso_m2_mediane: Math.round(165 + rand() * 60),
      repartition: repartitionDpe(c),
    },
    territoire: {
      croissance_pop_annuelle_pct: app.croissancePop,
      niveau_vie_median: c.niveauVie,
      taux_pauvrete_pct: c.pauvrete,
      taux_vacance_pct: app.vacance,
      part_locataires_pct: c.locataires,
    },
    transport: { distance_gare_km: c.gareKm, gare_proche: c.gare, nb_gares_1500m: c.nbGares },
    risques: c.risques,
  };
}

/* ---------- /api/opportunites ---------- */

function opportunites(params: URLSearchParams): { items: Opportunite[] } {
  const code = params.get('code_insee');
  const type = params.get('type_local') as TypeLocal | null;
  const limit = Number(params.get('limit') ?? 20);
  const communes = code ? COMMUNES_BASE.filter((c) => c.code === code) : COMMUNES_BASE;
  if (code && communes.length === 0) throw new ApiError(404, `Commune inconnue : ${code}`);
  const items: Opportunite[] = [];
  const debut = new Date(2024, 6, 1).getTime();
  const fin = new Date(2025, 5, 30).getTime();
  for (const c of communes) {
    for (const t of (type ? [type] : ['Appartement', 'Maison']) as TypeLocal[]) {
      const i = indicateurs(c, t);
      if (!i.prix || i.ventes < 10) continue;
      const rand = rng(`${c.code}-${t}-opp`);
      const n = Math.min(14, Math.max(2, Math.round(Math.log2(i.ventes) * 1.3)));
      for (let k = 0; k < n; k++) {
        const surface = Math.round(t === 'Appartement' ? 22 + rand() * 60 : 70 + rand() * 70);
        const pieces = t === 'Appartement' ? Math.max(1, Math.min(5, Math.round(surface / 19))) : Math.max(3, Math.min(7, Math.round(surface / 24)));
        const predit = Math.round((i.prix * (0.9 + rand() * 0.25)) / 10) * 10;
        const ecart = r1(-(5 + rand() * 24));
        const prixM2 = Math.round(predit * (1 + ecart / 100));
        const d = new Date(debut + rand() * (fin - debut));
        items.push({
          date_mutation: `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`,
          code_insee: c.code,
          nom_commune: c.nom,
          type_local: t,
          surface_reelle_bati: surface,
          nombre_pieces_principales: pieces,
          valeur_fonciere: Math.round((prixM2 * surface) / 500) * 500,
          prix_m2: prixM2,
          prix_m2_predit: predit,
          prix_m2_predit_bas: Math.round((predit * 0.83) / 10) * 10,
          prix_m2_predit_haut: Math.round((predit * 1.18) / 10) * 10,
          ecart_pct: ecart,
          latitude: r2(c.lat + (rand() - 0.5) * 0.02),
          longitude: r2(c.lon + (rand() - 0.5) * 0.03),
        });
      }
    }
  }
  items.sort((a, b) => (a.ecart_pct ?? 0) - (b.ecart_pct ?? 0));
  return { items: items.slice(0, limit) };
}

/* ---------- POST /api/recommandations ---------- */

const PONDERATIONS_OBJECTIF: Record<ProfilInvestisseur['objectif'], Ponderations> = {
  rendement: { rentabilite: 45, valorisation: 10, dynamique: 10, attractivite: 20, accessibilite: 5, risques: 10 },
  equilibre: { rentabilite: 30, valorisation: 20, dynamique: 15, attractivite: 15, accessibilite: 10, risques: 10 },
  patrimoine: { rentabilite: 15, valorisation: 35, dynamique: 15, attractivite: 15, accessibilite: 10, risques: 10 },
};

function ponderationsProfil(p: ProfilInvestisseur): Ponderations {
  const w = { ...PONDERATIONS_OBJECTIF[p.objectif] };
  const plusGrosse = (Object.keys(w) as ComposanteKey[]).filter((k) => k !== 'risques').sort((a, b) => w[b] - w[a])[0];
  if (p.risque === 'faible') {
    w.risques += 10;
    w[plusGrosse] -= 10;
  } else if (p.risque === 'eleve') {
    w.risques -= 5;
    w[plusGrosse] += 5;
  }
  return w;
}

function mensualiteCredit(capital: number, tauxPct: number, ans: number): number {
  const r = tauxPct / 100 / 12;
  const n = ans * 12;
  const hors = r === 0 ? capital / n : (capital * r) / (1 - Math.pow(1 + r, -n));
  return hors + (capital * (H.assurance_emprunteur_pct / 100)) / 12;
}

function recommandations(body: Partial<ProfilInvestisseur> | undefined): RecommandationsResponse {
  const p: ProfilInvestisseur = { ...PROFIL_DEFAUT, ...(body ?? {}) };
  const ponderations = ponderationsProfil(p);
  const surface = p.surface_cible_m2;

  const loyerRef = 20 * surface;
  const mensualiteMax = Math.max(
    0,
    (H.taux_endettement_max_pct / 100) * (p.revenus_mensuels + (H.loyers_retenus_par_la_banque_pct / 100) * loyerRef) - p.charges_mensuelles,
  );
  const unite = mensualiteCredit(1, p.taux_credit_pct, p.duree_credit_ans);
  const capacite = Math.round(mensualiteMax / unite / 1000) * 1000;
  const budgetEffectif = Math.min(p.budget_max, p.apport + capacite);

  const seuilRisque = p.risque === 'faible' ? 45 : p.risque === 'modere' ? 25 : 0;

  // Percentile de rendement parmi toutes les communes notées (pour les raisons).
  const rendements = COMMUNES_BASE.map((c) => indicateurs(c, p.type_local).rendement).filter((v): v is number => v !== null).sort((a, b) => b - a);

  let analysees = 0;
  let horsBudget = 0;
  const candidats: Omit<Recommandation, 'rang'>[] = [];

  for (const c of COMMUNES_BASE) {
    if (p.departements.length && !p.departements.includes(c.dep)) continue;
    const i = indicateurs(c, p.type_local);
    if (!i.prix || !i.loyer || !i.composantes || i.immoscore === null) continue;
    analysees++;
    const prixAchat = Math.round((i.prix * surface) / 100) * 100;
    if (prixAchat > budgetEffectif) {
      horsBudget++;
      continue;
    }
    if ((i.composantes.risques ?? 0) < seuilRisque) continue;

    const fraisNotaire = Math.round((prixAchat * H.frais_notaire_pct) / 100);
    const travaux = p.travaux_acceptes ? Math.round((c.passoires / 100) * surface * H.cout_renovation_passoire_m2) : 0;
    const coutTotal = prixAchat + fraisNotaire + travaux;
    const emprunt = Math.max(0, coutTotal - p.apport);
    const mensualite = Math.round(mensualiteCredit(emprunt, p.taux_credit_pct, p.duree_credit_ans));
    const loyerMensuel = Math.round(i.loyer * surface);
    const endettement = r1(
      ((mensualite + p.charges_mensuelles) / (p.revenus_mensuels + (H.loyers_retenus_par_la_banque_pct / 100) * loyerMensuel)) * 100,
    );
    const revenuNetAnnuel =
      loyerMensuel * (12 - H.vacance_mois_par_an) * (1 - H.charges_non_recuperables_pct_loyer / 100) -
      loyerMensuel * H.taxe_fonciere_mois_de_loyer;
    const rendementNet = r1((revenuNetAnnuel / coutTotal) * 100);
    const cashflow = Math.round(revenuNetAnnuel / 12 - mensualite);

    let score = (Object.keys(ponderations) as ComposanteKey[]).reduce(
      (s, k) => s + (ponderations[k] * (i.composantes![k] ?? 0)) / 100,
      0,
    );
    score -= i.penalites.reduce((s, x) => s + x.points, 0);
    if (endettement > H.taux_endettement_max_pct) score -= 8;
    if (!p.travaux_acceptes && c.passoires > 15) score -= (c.passoires - 15) * 0.5;
    if (cashflow > 0) score += 3;

    const rangRendement = rendements.findIndex((v) => v <= (i.rendement ?? 0)) + 1;
    const percentile = Math.max(1, Math.round((rangRendement / Math.max(rendements.length, 1)) * 100));
    const typeLibelle = p.type_local === 'Appartement' ? "d'appartements" : 'de maisons';

    const raisons: string[] = [];
    if ((i.rendement ?? 0) >= 5.5) raisons.push(`Rendement brut de ${pct(i.rendement)}, parmi les ${percentile} % les plus élevés d'Île-de-France`);
    if (c.gareKm !== null && c.gareKm <= 0.8 && c.gare) raisons.push(`Gare à ${distance(c.gareKm)} du centre (${c.nbGares} gares à moins de 1,5 km)`);
    if (i.evolAnn >= 0.8) raisons.push(`Prix en hausse de ${pctSigne(i.evolAnn)} par an depuis 2021`);
    if (i.decote <= -3) raisons.push(`Ventes récentes ${pct(Math.abs(i.decote))} sous le prix prédit par le modèle`);
    if (cashflow >= 0) raisons.push("Cash-flow positif : le loyer couvre le crédit et les charges");
    if (c.locataires >= 60) raisons.push(`${pct0dec(c.locataires)} de locataires : demande locative soutenue`);
    if (raisons.length === 0) raisons.push(`ImmoScore de ${Math.round(i.immoscore)} sur 100 pour les ${p.type_local.toLowerCase()}s`);

    const alertes: string[] = [];
    if (c.passoires >= 18) alertes.push(`${pct0dec(c.passoires)} de passoires thermiques (DPE F ou G) dans la commune`);
    if (c.risques.length) alertes.push(`Risques naturels recensés : ${c.risques.join(', ').toLowerCase()}`);
    if (endettement > H.taux_endettement_max_pct) alertes.push(`Taux d'endettement de ${pct(endettement)}, au-delà du plafond de ${H.taux_endettement_max_pct} % fixé par le HCSF`);
    if (cashflow < -150) alertes.push(`Effort d'épargne de ${nombre(-cashflow)} € par mois`);
    if (i.evol1an <= -3) alertes.push(`Prix en baisse de ${pct(Math.abs(i.evol1an))} sur un an`);
    if (i.fiabilite === 'faible') alertes.push('Peu de ventes observées : estimation fragile');

    const sources = [
      `DVF : ${nombre(i.ventes)} ventes ${typeLibelle} entre 2024-07-01 et 2025-06-30`,
      `Carte des loyers 2025 : loyer estimé sur ${nombre(i.annonces)} annonces ${i.annonces >= 400 ? 'de la commune' : 'de la maille'}`,
      `DPE ADEME : ${pct0dec(c.passoires)} de passoires parmi les diagnostics des 12 derniers mois (au 2026-12-08)`,
      c.gare ? `IDF Mobilités : gare ${c.gare} à ${distance(c.gareKm)}` : 'IDF Mobilités : aucune gare à moins de 1,5 km',
      `Géorisques : ${c.risques.length ? c.risques.join(', ') : 'aucun risque naturel majeur recensé'}`,
    ];

    candidats.push({
      code_insee: c.code,
      nom_commune: c.nom,
      code_departement: c.dep,
      latitude: c.lat,
      longitude: c.lon,
      score_profil: r1(clamp(score)),
      immoscore: i.immoscore,
      fiabilite: i.fiabilite,
      bien: { surface_m2: surface, prix_m2: i.prix, prix_achat: prixAchat, frais_notaire: fraisNotaire, travaux, cout_total: coutTotal },
      financement: { emprunt, mensualite, taux_endettement_pct: endettement },
      loyer_mensuel: loyerMensuel,
      rendement_brut_pct: r1(((loyerMensuel * 12) / prixAchat) * 100),
      rendement_net_pct: rendementNet,
      cashflow_mensuel: cashflow,
      composantes: i.composantes,
      raisons: raisons.slice(0, 3),
      alertes: alertes.slice(0, 3),
      sources,
    });
  }

  candidats.sort((a, b) => (b.score_profil ?? 0) - (a.score_profil ?? 0));
  return {
    profil: { capacite_emprunt: capacite, mensualite_max: Math.round(mensualiteMax), budget_effectif: budgetEffectif },
    ponderations,
    nb_communes_analysees: analysees,
    nb_hors_budget: horsBudget,
    resultats: candidats.slice(0, p.limit).map((r, idx) => ({ ...r, rang: idx + 1 })),
  };
}

/* ---------- routeur ---------- */

function attendre(ms: number, signal?: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    const t = setTimeout(resolve, ms);
    signal?.addEventListener('abort', () => {
      clearTimeout(t);
      reject(new DOMException('Requête annulée', 'AbortError'));
    });
  });
}

export async function mockRequest(method: 'GET' | 'POST', path: string, body?: unknown, signal?: AbortSignal): Promise<unknown> {
  // Latence simulée pour voir les états de chargement.
  await attendre(method === 'POST' ? 650 : 220 + Math.random() * 280, signal);
  const url = new URL(path, 'http://maquette.local');
  const route = url.pathname.replace(/\/+$/, '');

  if (method === 'GET' && route === '/api/meta') return structuredClone(META) satisfies Meta;
  if (method === 'GET' && route === '/api/stats') return structuredClone(STATS) satisfies Stats;
  if (method === 'GET' && route === '/api/communes') return listeCommunes(url.searchParams);
  if (method === 'GET' && route.startsWith('/api/communes/')) return ficheCommune(decodeURIComponent(route.split('/').pop() ?? ''));
  if (method === 'GET' && route === '/api/opportunites') return opportunites(url.searchParams);
  if (method === 'POST' && route === '/api/recommandations') return recommandations(body as Partial<ProfilInvestisseur>);
  throw new ApiError(404, `Route inconnue en mode maquette : ${method} ${route}`);
}
