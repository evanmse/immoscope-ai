import type { ReactNode } from 'react';
import type { Fiabilite } from '../api/types';
import { FIABILITE_AIDE, FIABILITE_LIBELLE } from '../lib/constants';
import { score as fmtScore } from '../lib/format';
import { classeScore } from '../lib/score';

/* ---------- États de chargement, d'erreur et vides ---------- */

export function Chargement({ label = 'Chargement…', compact = false }: { label?: string; compact?: boolean }) {
  return (
    <div className={compact ? 'etat etat--compact' : 'etat'} role="status" aria-live="polite">
      <span className="spinner" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}

export function Erreur({
  error,
  titre = 'Les données n’ont pas pu être chargées.',
  onRetry,
  compact = false,
}: {
  error: Error | null;
  titre?: string;
  onRetry?: () => void;
  compact?: boolean;
}) {
  return (
    <div className={compact ? 'etat etat--erreur etat--compact' : 'etat etat--erreur'} role="alert">
      <div>
        <p className="etat__titre">{titre}</p>
        {error?.message && <p className="etat__detail">{error.message}</p>}
      </div>
      {onRetry && (
        <button type="button" className="btn btn--secondaire btn--petit" onClick={onRetry}>
          Réessayer
        </button>
      )}
    </div>
  );
}

export function Vide({ titre, children }: { titre: string; children?: ReactNode }) {
  return (
    <div className="etat etat--vide">
      <div>
        <p className="etat__titre">{titre}</p>
        {children && <div className="etat__detail">{children}</div>}
      </div>
    </div>
  );
}

/* ---------- Badges ---------- */

const ICONE_FIABILITE: Record<Fiabilite, string> = { élevée: '●●●', moyenne: '●●○', faible: '●○○' };

export function BadgeFiabilite({ fiabilite }: { fiabilite: Fiabilite | null | undefined }) {
  if (!fiabilite) return null;
  const cle = (['élevée', 'moyenne', 'faible'] as Fiabilite[]).includes(fiabilite) ? fiabilite : 'faible';
  return (
    <span className={`badge-fiab badge-fiab--${cle === 'élevée' ? 'elevee' : cle}`} title={FIABILITE_AIDE[cle]}>
      <span className="badge-fiab__points" aria-hidden="true">
        {ICONE_FIABILITE[cle]}
      </span>
      {FIABILITE_LIBELLE[cle] ?? `Fiabilité ${fiabilite}`}
    </span>
  );
}

/** Pastille de score colorée selon l'échelle rouge → vert, avec la valeur toujours écrite. */
export function PastilleScore({ valeur, taille = 'm', decimales = 0 }: { valeur: number | null | undefined; taille?: 's' | 'm' | 'l'; decimales?: number }) {
  const c = classeScore(valeur);
  return (
    <span
      className={`pastille pastille--${taille}`}
      style={{ background: c.fond, color: c.texte }}
      title={valeur === null || valeur === undefined ? 'Données insuffisantes' : `Score ${fmtScore(valeur, decimales)} sur 100`}
    >
      {fmtScore(valeur, decimales)}
    </span>
  );
}

/* ---------- Contrôle segmenté ---------- */

export function Segmente<T extends string | number>({
  options,
  value,
  onChange,
  label,
  name,
  taille = 'm',
}: {
  options: { value: T; label: string; aide?: string }[];
  value: T;
  onChange: (v: T) => void;
  label: string;
  name: string;
  taille?: 's' | 'm';
}) {
  return (
    <div className={`segmente segmente--${taille}`} role="radiogroup" aria-label={label}>
      {options.map((o) => {
        const actif = o.value === value;
        return (
          <button
            key={String(o.value)}
            type="button"
            role="radio"
            aria-checked={actif}
            name={name}
            title={o.aide}
            className={actif ? 'segmente__opt is-actif' : 'segmente__opt'}
            onClick={() => onChange(o.value)}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

/* ---------- Petites briques de mise en page ---------- */

export function Indicateur({
  label,
  valeur,
  detail,
  ton,
}: {
  label: string;
  valeur: ReactNode;
  detail?: ReactNode;
  ton?: 'positif' | 'negatif' | null;
}) {
  return (
    <div className="indic">
      <dt className="indic__label">{label}</dt>
      <dd className={ton ? `indic__valeur num indic__valeur--${ton}` : 'indic__valeur num'}>{valeur}</dd>
      {detail && <dd className="indic__detail">{detail}</dd>}
    </div>
  );
}
