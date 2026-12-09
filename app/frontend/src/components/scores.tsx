import type { ComposanteKey, Composantes, Ponderations } from '../api/types';
import { COMPOSANTES, COMPOSANTE_AIDE, COMPOSANTE_COULEUR, COMPOSANTE_LIBELLE } from '../lib/constants';
import { isNum, score as fmtScore } from '../lib/format';
import { CLASSES_SCORE, SCORE_NUL, classeScore } from '../lib/score';

/** Six barres horizontales, une par composante, dans l'ordre fixe. */
export function BarresComposantes({
  composantes,
  ponderations,
  compact = false,
}: {
  composantes: Composantes | null | undefined;
  ponderations?: Ponderations | null;
  compact?: boolean;
}) {
  return (
    <ul className={compact ? 'barres barres--compact' : 'barres'}>
      {COMPOSANTES.map((k) => {
        const v = composantes?.[k];
        const ok = isNum(v);
        return (
          <li key={k} className="barres__ligne" title={COMPOSANTE_AIDE[k]}>
            <span className="barres__label">
              <span className="puce" style={{ background: COMPOSANTE_COULEUR[k] }} aria-hidden="true" />
              {COMPOSANTE_LIBELLE[k]}
              {ponderations && isNum(ponderations[k]) && <span className="barres__poids num">{ponderations[k]} %</span>}
            </span>
            <span className="barres__piste" aria-hidden="true">
              {ok && <span className="barres__rempli" style={{ width: `${Math.max(2, Math.min(100, v))}%`, background: COMPOSANTE_COULEUR[k] }} />}
            </span>
            <span className="barres__valeur num">{ok ? fmtScore(v) : '—'}</span>
          </li>
        );
      })}
    </ul>
  );
}

/** Barre empilée des pondérations (somme 100), avec libellés directs et légende. */
export function BarrePonderations({ ponderations, titre }: { ponderations: Ponderations | null | undefined; titre?: string }) {
  if (!ponderations) return null;
  const total = COMPOSANTES.reduce((s, k) => s + (isNum(ponderations[k]) ? ponderations[k] : 0), 0) || 100;
  return (
    <figure className="ponder">
      {titre && <figcaption className="ponder__titre">{titre}</figcaption>}
      <div className="ponder__barre" role="img" aria-label={COMPOSANTES.map((k) => `${COMPOSANTE_LIBELLE[k]} ${ponderations[k]} %`).join(', ')}>
        {COMPOSANTES.map((k: ComposanteKey) => {
          const v = ponderations[k];
          if (!isNum(v) || v <= 0) return null;
          return (
            <span
              key={k}
              className="ponder__seg"
              style={{ flexGrow: v, background: COMPOSANTE_COULEUR[k] }}
              title={`${COMPOSANTE_LIBELLE[k]} : ${v} %`}
            >
              {(v / total) * 100 >= 9 && <span className="ponder__val num">{v}</span>}
            </span>
          );
        })}
      </div>
      <ul className="ponder__legende">
        {COMPOSANTES.map((k) => (
          <li key={k}>
            <span className="puce" style={{ background: COMPOSANTE_COULEUR[k] }} aria-hidden="true" />
            {COMPOSANTE_LIBELLE[k]} <span className="num ponder__pct">{isNum(ponderations[k]) ? `${ponderations[k]} %` : '—'}</span>
          </li>
        ))}
      </ul>
    </figure>
  );
}

/** Jauge en demi-cercle pour l'ImmoScore. */
export function Jauge({ valeur, taille = 180 }: { valeur: number | null | undefined; taille?: number }) {
  const c = classeScore(valeur);
  const r = 70;
  const longueur = Math.PI * r;
  const ratio = isNum(valeur) ? Math.max(0, Math.min(100, valeur)) / 100 : 0;
  return (
    <div className="jauge" style={{ width: taille }}>
      <svg viewBox="0 0 180 104" width={taille} height={(taille * 104) / 180} role="img" aria-label={isNum(valeur) ? `ImmoScore ${fmtScore(valeur)} sur 100` : 'ImmoScore non calculé'}>
        <path d="M 20 90 A 70 70 0 0 1 160 90" fill="none" stroke="var(--c-piste)" strokeWidth="14" strokeLinecap="round" />
        {isNum(valeur) && (
          <path
            d="M 20 90 A 70 70 0 0 1 160 90"
            fill="none"
            stroke={c.fond}
            strokeWidth="14"
            strokeLinecap="round"
            strokeDasharray={`${longueur * ratio} ${longueur}`}
          />
        )}
      </svg>
      <div className="jauge__centre">
        <span className="jauge__valeur num" style={{ fontSize: Math.round(taille * 0.24) }}>
          {fmtScore(valeur)}
        </span>
        <span className="jauge__sur">{isNum(valeur) ? 'sur 100' : 'non calculé'}</span>
      </div>
    </div>
  );
}

/** Légende de l'échelle de score (cartes). */
export function LegendeScore({ titre = 'ImmoScore', avecNul = true }: { titre?: string; avecNul?: boolean }) {
  return (
    <div className="legende">
      <p className="legende__titre">{titre}</p>
      <ul>
        {CLASSES_SCORE.map((c) => (
          <li key={c.label}>
            <span className="legende__rond" style={{ background: c.fond }} aria-hidden="true" />
            {c.label}
          </li>
        ))}
        {avecNul && (
          <li>
            <span className="legende__rond legende__rond--nul" aria-hidden="true" />
            {SCORE_NUL.label}
          </li>
        )}
      </ul>
    </div>
  );
}
