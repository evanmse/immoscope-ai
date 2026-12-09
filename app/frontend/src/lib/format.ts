// Formatage français des nombres. Toute valeur absente (null, undefined, NaN) s'affiche « — ».

export const DASH = '—';

export function isNum(v: unknown): v is number {
  return typeof v === 'number' && Number.isFinite(v);
}

const eur0 = new Intl.NumberFormat('fr-FR', { style: 'currency', currency: 'EUR', maximumFractionDigits: 0 });
const eurSigned = new Intl.NumberFormat('fr-FR', {
  style: 'currency',
  currency: 'EUR',
  maximumFractionDigits: 0,
  signDisplay: 'exceptZero',
});
const int = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 0 });
const dec1 = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const dec2 = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const pct1 = new Intl.NumberFormat('fr-FR', { style: 'percent', minimumFractionDigits: 1, maximumFractionDigits: 1 });
const pct0 = new Intl.NumberFormat('fr-FR', { style: 'percent', maximumFractionDigits: 0 });
const pct1Signed = new Intl.NumberFormat('fr-FR', {
  style: 'percent',
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
  signDisplay: 'exceptZero',
});
const compact = new Intl.NumberFormat('fr-FR', { notation: 'compact', maximumFractionDigits: 1 });

/** 185400 → « 185 400 € » */
export const eur = (v: number | null | undefined) => (isNum(v) ? eur0.format(v) : DASH);
/** −120 → « −120 € », 85 → « +85 € » */
export const eurSigne = (v: number | null | undefined) => (isNum(v) ? eurSigned.format(v) : DASH);
/** 4120 → « 4 120 €/m² » */
export const eurM2 = (v: number | null | undefined) => (isNum(v) ? `${eur0.format(v)}/m²` : DASH);
/** 20.97 → « 21,0 €/m² » (loyers) */
export const loyerM2 = (v: number | null | undefined) => (isNum(v) ? `${dec1.format(v)} €/m²` : DASH);
/** 812345 → « 812 345 » */
export const nombre = (v: number | null | undefined) => (isNum(v) ? int.format(v) : DASH);
/** 1 décimale, ex. R² ou score détaillé */
export const decimal1 = (v: number | null | undefined) => (isNum(v) ? dec1.format(v) : DASH);
export const decimal2 = (v: number | null | undefined) => (isNum(v) ? dec2.format(v) : DASH);
/** 2 145 000 → « 2,1 M » */
export const compactNombre = (v: number | null | undefined) => (isNum(v) ? compact.format(v) : DASH);

/** Pourcentage exprimé en points (6.1 → « 6,1 % »). */
export const pct = (v: number | null | undefined) => (isNum(v) ? pct1.format(v / 100) : DASH);
export const pct0dec = (v: number | null | undefined) => (isNum(v) ? pct0.format(v / 100) : DASH);
/** Variation en points avec signe (−3.1 → « −3,1 % »). */
export const pctSigne = (v: number | null | undefined) => (isNum(v) ? pct1Signed.format(v / 100) : DASH);

/**
 * Ratio qui peut arriver en fraction (0.79) ou en points (79) : le contrat d'API donne
 * `couverture_intervalle_80` en fraction alors que les autres pourcentages sont en points.
 */
export const pctFromRatio = (v: number | null | undefined) => {
  if (!isNum(v)) return DASH;
  return pct0.format(Math.abs(v) <= 1 ? v : v / 100);
};

/** Score sur 100 : entier par défaut, une décimale pour le score de classement. */
export const score = (v: number | null | undefined, decimales = 0) =>
  isNum(v) ? (decimales ? dec1.format(v) : int.format(Math.round(v))) : DASH;

/** 0.4 → « 400 m », 1.25 → « 1,3 km » */
export function distance(km: number | null | undefined): string {
  if (!isNum(km)) return DASH;
  if (km < 1) return `${int.format(Math.round((km * 1000) / 10) * 10)} m`;
  return `${dec1.format(km)} km`;
}

function parseIsoDate(s: string | null | undefined): Date | null {
  if (!s) return null;
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s);
  if (!m) return null;
  return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
}

const dateLong = new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' });
const dateCourte = new Intl.DateTimeFormat('fr-FR', { day: '2-digit', month: '2-digit', year: 'numeric' });

/** « 2026-12-02 » → « 2 décembre 2026 » */
export const date = (s: string | null | undefined) => {
  const d = parseIsoDate(s);
  return d ? dateLong.format(d) : s || DASH;
};
/** « 2025-03-14 » → « 14/03/2025 » */
export const dateNum = (s: string | null | undefined) => {
  const d = parseIsoDate(s);
  return d ? dateCourte.format(d) : s || DASH;
};

/** « 2021-01-01 → 2025-06-30 » → « janv. 2021 – juin 2025 » ; sinon renvoie la chaîne telle quelle. */
const dateMoyenne = new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' });
const moisAnnee = new Intl.DateTimeFormat('fr-FR', { month: 'short', year: 'numeric' });
export function periode(s: string | null | undefined): string {
  if (!s) return DASH;
  const parts = s.split('→').map((p) => p.trim());
  if (parts.length === 2) {
    const a = parseIsoDate(parts[0]);
    const b = parseIsoDate(parts[1]);
    if (a && b) return `${moisAnnee.format(a)} – ${moisAnnee.format(b)}`;
  }
  // Dates ISO isolées (« au 2026-12-01 ») réécrites en toutes lettres.
  return s.replace(/\b(\d{4}-\d{2}-\d{2})\b/g, (iso) => {
    const d = parseIsoDate(iso);
    return d ? dateMoyenne.format(d) : iso;
  });
}

/** Comparaison insensible aux accents et à la casse (« evry » trouve « Évry-Courcouronnes »). */
export function normalise(s: string): string {
  return s
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/[-'’]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

export function pluriel(n: number | null | undefined, singulier: string, plurielForme?: string): string {
  const forme = isNum(n) && Math.abs(n) >= 2 ? plurielForme ?? `${singulier}s` : singulier;
  return `${nombre(n)} ${forme}`;
}
