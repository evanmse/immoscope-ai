// Types du contrat d'API (app/API.md). Les noms de champs suivent exactement le contrat.
// Montants en euros, surfaces en m², pourcentages en points (5.8 = 5,8 %).
// Tout champ numérique peut valoir `null` quand la donnée manque : l'interface affiche « — ».

export type TypeLocal = 'Appartement' | 'Maison';
export type Fiabilite = 'élevée' | 'moyenne' | 'faible';
export type Objectif = 'rendement' | 'equilibre' | 'patrimoine';
export type Risque = 'faible' | 'modere' | 'eleve';

export type ComposanteKey =
  | 'rentabilite'
  | 'valorisation'
  | 'dynamique'
  | 'attractivite'
  | 'accessibilite'
  | 'risques';

export type Composantes = Record<ComposanteKey, number | null>;
export type Ponderations = Record<ComposanteKey, number>;

/* ---------- GET /api/meta ---------- */

export interface Source {
  id: string;
  nom: string;
  producteur: string;
  licence: string;
  url?: string | null;
  frequence: string;
  periode: string;
  volume: number | null;
  archive_annees?: number[] | null;
  archive_volume?: number | null;
}

export interface Importance {
  variable: string;
  importance: number;
}

export interface Modele {
  algorithme: string;
  cible: string;
  periode_train: string;
  periode_test: string;
  n_train: number | null;
  n_test: number | null;
  mae_modele: number | null;
  mae_baseline: number | null;
  gain_mae_pct: number | null;
  mape_modele: number | null;
  mape_baseline: number | null;
  r2_modele: number | null;
  couverture_intervalle_80: number | null;
  baseline: string;
  importances: Importance[];
}

export interface Hypotheses {
  frais_notaire_pct?: number;
  taux_credit_pct?: number;
  assurance_emprunteur_pct?: number;
  vacance_mois_par_an?: number;
  charges_non_recuperables_pct_loyer?: number;
  taxe_fonciere_mois_de_loyer?: number;
  cout_renovation_passoire_m2?: number;
  taux_endettement_max_pct?: number;
  loyers_retenus_par_la_banque_pct?: number;
  [cle: string]: number | undefined;
}

export interface Appariement {
  ventes_avec_adresse: number;
  ventes_appariees: number;
  taux_appariement_pct: number;
  appariements_surs: number;
  dpe_avant_vente: number;
  archive_dpe?: string;
  methode?: string;
}

export interface ValeurVerte {
  type_local: TypeLocal;
  etiquette_dpe: string;
  nb_ventes: number;
  ecart_prix_median_pct: number;
  prix_m2_median: number;
}

export interface Meta {
  date_version: string;
  region: string;
  departements: string[];
  sources: Source[];
  modele: Modele;
  appariement?: Appariement | null;
  valeur_verte?: ValeurVerte[];
  part_ventes_avec_dpe_pct?: { train: number; test: number } | null;
  ponderations: Ponderations;
  hypotheses: Hypotheses;
}

/* ---------- GET /api/stats ---------- */

export interface Stats {
  nb_ventes: number | null;
  nb_ventes_12m: number | null;
  nb_dpe_12m: number | null;
  nb_communes: number | null;
  nb_communes_notees?: number | null;
  dernier_dpe: string | null;
  derniere_vente: string | null;
  prix_m2_median_idf: Partial<Record<TypeLocal, number | null>>;
}

/* ---------- GET /api/communes ---------- */

export interface CommuneResume {
  code_insee: string;
  nom_commune: string;
  code_departement: string;
  type_local: TypeLocal;
  latitude: number | null;
  longitude: number | null;
  immoscore: number | null;
  fiabilite: Fiabilite;
  prix_m2_median: number | null;
  loyer_m2: number | null;
  rendement_brut_pct: number | null;
  nb_ventes_12m: number | null;
}

export interface CommunesResponse {
  items: CommuneResume[];
}

/* ---------- GET /api/communes/{code_insee} ---------- */

export interface Penalite {
  libelle: string;
  points: number;
}

/** Bloc par type de bien. Quand les données sont insuffisantes, seuls `immoscore` (null) et `fiabilite` sont présents. */
export interface CommuneType {
  immoscore: number | null;
  fiabilite: Fiabilite;
  composantes?: Composantes | null;
  penalites?: Penalite[] | null;
  prix_m2_median?: number | null;
  prix_m2_p25?: number | null;
  prix_m2_p75?: number | null;
  nb_ventes_12m?: number | null;
  surface_mediane?: number | null;
  evolution_prix_1an_pct?: number | null;
  evolution_prix_annuelle_pct?: number | null;
  loyer_m2?: number | null;
  loyer_m2_bas?: number | null;
  loyer_m2_haut?: number | null;
  loyer_precision?: string | null;
  loyer_nb_annonces?: number | null;
  rendement_brut_pct?: number | null;
  decote_modele_pct?: number | null;
}

export interface HistoriquePrix {
  annee: number;
  type_local: TypeLocal;
  prix_m2_median: number | null;
  nb_ventes: number | null;
}

export type ClasseDpe = 'A' | 'B' | 'C' | 'D' | 'E' | 'F' | 'G';

export interface Dpe {
  nb_dpe_12m: number | null;
  part_passoires_pct: number | null;
  annee_construction_mediane: number | null;
  conso_m2_mediane: number | null;
  repartition: Partial<Record<ClasseDpe, number | null>> | null;
}

export interface Territoire {
  croissance_pop_annuelle_pct: number | null;
  niveau_vie_median: number | null;
  taux_pauvrete_pct: number | null;
  taux_vacance_pct: number | null;
  part_locataires_pct: number | null;
}

export interface Transport {
  distance_gare_km: number | null;
  gare_proche: string | null;
  nb_gares_1500m: number | null;
}

export interface CommuneDetail {
  code_insee: string;
  nom_commune: string;
  code_departement: string;
  latitude: number | null;
  longitude: number | null;
  population: number | null;
  types: Partial<Record<TypeLocal, CommuneType>>;
  historique_prix: HistoriquePrix[];
  dpe: Dpe | null;
  territoire: Territoire | null;
  transport: Transport | null;
  risques: string[] | null;
}

/* ---------- POST /api/recommandations ---------- */

export interface ProfilInvestisseur {
  apport: number;
  budget_max: number;
  revenus_mensuels: number;
  charges_mensuelles: number;
  duree_credit_ans: number;
  taux_credit_pct: number;
  type_local: TypeLocal;
  surface_cible_m2: number;
  objectif: Objectif;
  risque: Risque;
  departements: string[];
  travaux_acceptes: boolean;
  limit: number;
}

export interface ProfilCalcule {
  capacite_emprunt: number | null;
  mensualite_max: number | null;
  budget_effectif: number | null;
}

export interface Bien {
  surface_m2: number | null;
  prix_m2: number | null;
  prix_achat: number | null;
  frais_notaire: number | null;
  travaux: number | null;
  cout_total: number | null;
}

export interface Financement {
  emprunt: number | null;
  mensualite: number | null;
  taux_endettement_pct: number | null;
}

export interface Recommandation {
  rang: number;
  code_insee: string;
  nom_commune: string;
  code_departement: string;
  latitude: number | null;
  longitude: number | null;
  score_profil: number | null;
  immoscore: number | null;
  fiabilite: Fiabilite;
  bien: Bien;
  financement: Financement;
  loyer_mensuel: number | null;
  rendement_brut_pct: number | null;
  rendement_net_pct: number | null;
  cashflow_mensuel: number | null;
  composantes: Composantes;
  raisons: string[];
  alertes: string[];
  sources: string[];
}

export interface RecommandationsResponse {
  profil: ProfilCalcule;
  ponderations: Ponderations;
  nb_communes_analysees: number | null;
  nb_hors_budget: number | null;
  resultats: Recommandation[];
}

/* ---------- GET /api/opportunites ---------- */

export interface Opportunite {
  date_mutation: string;
  code_insee: string;
  nom_commune: string;
  type_local: TypeLocal;
  surface_reelle_bati: number | null;
  nombre_pieces_principales: number | null;
  valeur_fonciere: number | null;
  prix_m2: number | null;
  prix_m2_predit: number | null;
  prix_m2_predit_bas: number | null;
  prix_m2_predit_haut: number | null;
  ecart_pct: number | null;
  latitude: number | null;
  longitude: number | null;
}

export interface OpportunitesResponse {
  items: Opportunite[];
}
