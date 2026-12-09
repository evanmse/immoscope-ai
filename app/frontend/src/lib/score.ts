import { isNum } from './format';

/** Échelle des scores /100, du rouge (défavorable) au vert (favorable). Gris = données insuffisantes. */
export interface ClasseScore {
  min: number;
  label: string;
  fond: string;
  texte: string;
}

export const CLASSES_SCORE: ClasseScore[] = [
  { min: 70, label: '70 et plus', fond: '#1f8a4c', texte: '#ffffff' },
  { min: 60, label: '60 à 69', fond: '#6fae45', texte: '#10240f' },
  { min: 50, label: '50 à 59', fond: '#d9a62e', texte: '#2b1d02' },
  { min: 40, label: '40 à 49', fond: '#e47a32', texte: '#2e1404' },
  { min: -Infinity, label: 'moins de 40', fond: '#c8382e', texte: '#ffffff' },
];

export const SCORE_NUL: ClasseScore = {
  min: NaN,
  label: 'Données insuffisantes',
  fond: '#a7adb7',
  texte: '#1a2130',
};

export function classeScore(v: number | null | undefined): ClasseScore {
  if (!isNum(v)) return SCORE_NUL;
  return CLASSES_SCORE.find((c) => v >= c.min) ?? CLASSES_SCORE[CLASSES_SCORE.length - 1];
}

export const couleurScore = (v: number | null | undefined) => classeScore(v).fond;
