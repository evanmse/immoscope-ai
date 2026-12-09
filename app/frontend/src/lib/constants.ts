import type { ComposanteKey, Fiabilite, Objectif, ProfilInvestisseur, Risque, TypeLocal } from '../api/types';

export const DEPARTEMENTS: { code: string; nom: string }[] = [
  { code: '75', nom: 'Paris' },
  { code: '77', nom: 'Seine-et-Marne' },
  { code: '78', nom: 'Yvelines' },
  { code: '91', nom: 'Essonne' },
  { code: '92', nom: 'Hauts-de-Seine' },
  { code: '93', nom: 'Seine-Saint-Denis' },
  { code: '94', nom: 'Val-de-Marne' },
  { code: '95', nom: "Val-d'Oise" },
];

export const nomDepartement = (code: string | null | undefined) =>
  DEPARTEMENTS.find((d) => d.code === code)?.nom ?? (code ? `Département ${code}` : '—');

export const TYPES_LOCAL: TypeLocal[] = ['Appartement', 'Maison'];

/** Ordre fixe des composantes : il sert partout (barres, pondérations, légendes). */
export const COMPOSANTES: ComposanteKey[] = [
  'rentabilite',
  'valorisation',
  'dynamique',
  'attractivite',
  'accessibilite',
  'risques',
];

export const COMPOSANTE_LIBELLE: Record<ComposanteKey, string> = {
  rentabilite: 'Rentabilité',
  valorisation: 'Valorisation',
  dynamique: 'Dynamique',
  attractivite: 'Attractivité',
  accessibilite: 'Accessibilité',
  risques: 'Risques',
};

export const COMPOSANTE_AIDE: Record<ComposanteKey, string> = {
  rentabilite: 'Rendement locatif brut et net attendu (prix DVF, loyers de la Carte des loyers).',
  valorisation: 'Évolution des prix et décote par rapport au prix prédit par le modèle.',
  dynamique: 'Volume de ventes récentes et croissance de la population (DVF, INSEE).',
  attractivite: 'Demande locative : part de locataires, vacance, niveau de vie (INSEE).',
  accessibilite: 'Distance à la gare la plus proche et nombre de gares à 1,5 km (IDF Mobilités).',
  risques: 'Risques naturels recensés (Géorisques). Un score élevé signifie peu de risques.',
};

/**
 * Couleurs catégorielles des composantes, dans l'ordre fixe ci-dessus.
 * Palette vérifiée (lisibilité, daltonisme, contraste) et volontairement sans rouge,
 * orange vif ni vert pour ne pas se confondre avec l'échelle des scores.
 */
export const COMPOSANTE_COULEUR: Record<ComposanteKey, string> = {
  rentabilite: '#3949ab',
  valorisation: '#1aa39a',
  dynamique: '#7c4fcf',
  attractivite: '#a5742a',
  accessibilite: '#3b8fd9',
  risques: '#b8478f',
};

export const OBJECTIFS: { value: Objectif; label: string; aide: string }[] = [
  { value: 'rendement', label: 'Rendement', aide: 'Maximiser le loyer par euro investi' },
  { value: 'equilibre', label: 'Équilibré', aide: 'Rendement et valorisation à parts égales' },
  { value: 'patrimoine', label: 'Patrimoine', aide: 'Privilégier la valorisation à long terme' },
];

export const RISQUES: { value: Risque; label: string }[] = [
  { value: 'faible', label: 'Faible' },
  { value: 'modere', label: 'Modéré' },
  { value: 'eleve', label: 'Élevé' },
];

export const DUREES = [15, 20, 25] as const;

export const PROFIL_DEFAUT: ProfilInvestisseur = {
  apport: 35000,
  budget_max: 180000,
  revenus_mensuels: 3500,
  charges_mensuelles: 600,
  duree_credit_ans: 20,
  taux_credit_pct: 3.3,
  type_local: 'Appartement',
  surface_cible_m2: 45,
  objectif: 'rendement',
  risque: 'modere',
  departements: [],
  travaux_acceptes: true,
  limit: 10,
};

export const FIABILITE_LIBELLE: Record<Fiabilite, string> = {
  élevée: 'Fiabilité élevée',
  moyenne: 'Fiabilité moyenne',
  faible: 'Fiabilité faible',
};

export const FIABILITE_AIDE: Record<Fiabilite, string> = {
  élevée: 'Beaucoup de ventes et de loyers observés : indicateurs robustes.',
  moyenne: 'Volume de données correct mais limité : à confirmer sur le terrain.',
  faible: 'Peu de ventes ou de loyers observés : indicateurs fragiles.',
};

export const DPE_COULEURS: Record<string, string> = {
  A: '#009c6d',
  B: '#52b153',
  C: '#a5cc74',
  D: '#f4e70f',
  E: '#f0b50f',
  F: '#eb8235',
  G: '#d7221f',
};

export const GITHUB_URL = 'https://github.com/evanmse/immoscope-ai';

/**
 * Fond de carte. Par défaut : tuiles OpenStreetMap standard (sans clé), désaturées en CSS pour un rendu clair.
 * Les tuiles CARTO « light_all » (https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png) renvoient
 * désormais une image « API KEY REQUIRED » sans clé : pour les utiliser, définir VITE_TILES_URL
 * (et VITE_TILES_ATTRIBUTION) avec l'URL fournie par CARTO.
 */
const TUILES_OSM = {
  url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
};

export const TUILES = {
  url: import.meta.env.VITE_TILES_URL || TUILES_OSM.url,
  attribution:
    import.meta.env.VITE_TILES_ATTRIBUTION ||
    (import.meta.env.VITE_TILES_URL
      ? '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions">CARTO</a>'
      : TUILES_OSM.attribution),
  subdomains: 'abcd',
  /** Les tuiles OSM standard sont très colorées : on les passe en gris clair pour laisser la couleur aux scores. */
  attenuer: !import.meta.env.VITE_TILES_URL,
};

/** Centre approximatif de l'Île-de-France. */
export const CENTRE_IDF: [number, number] = [48.79, 2.45];
