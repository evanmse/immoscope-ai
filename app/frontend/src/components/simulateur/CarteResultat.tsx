import { forwardRef } from 'react';
import { Link } from 'react-router-dom';
import type { Ponderations, Recommandation, TypeLocal } from '../../api/types';
import { nomDepartement } from '../../lib/constants';
import { eur, eurM2, eurSigne, isNum, pct, score as fmtScore } from '../../lib/format';
import { classeScore } from '../../lib/score';
import { BarresComposantes } from '../scores';
import { BadgeFiabilite } from '../ui';

export const CarteResultat = forwardRef<
  HTMLElement,
  {
    r: Recommandation;
    typeLocal: TypeLocal;
    ponderations: Ponderations;
    selectionne: boolean;
    ouvert: boolean;
    onSelect: () => void;
    onToggle: () => void;
    endettementMax: number;
  }
>(function CarteResultat({ r, typeLocal, ponderations, selectionne, ouvert, onSelect, onToggle, endettementMax }, ref) {
  const c = classeScore(r.score_profil);
  const cf = r.cashflow_mensuel;
  const endettement = r.financement?.taux_endettement_pct;
  const idDetail = `detail-${r.code_insee}`;

  return (
    <article ref={ref} className={selectionne ? 'resultat is-sel' : 'resultat'} aria-labelledby={`nom-${r.code_insee}`}>
      <div className="resultat__tete">
        <span className="resultat__rang num" style={{ background: c.fond, color: c.texte }} aria-label={`Rang ${r.rang}`}>
          {r.rang}
        </span>
        <div className="resultat__ident">
          <h3 id={`nom-${r.code_insee}`} className="resultat__nom">
            <button type="button" className="resultat__nom-btn" onClick={onSelect} aria-pressed={selectionne}>
              {r.nom_commune}
            </button>
          </h3>
          <p className="resultat__sous">
            <span>
              {nomDepartement(r.code_departement)} ({r.code_departement})
            </span>
            <span className="resultat__immo">
              ImmoScore <strong className="num">{fmtScore(r.immoscore)}</strong>
            </span>
            <BadgeFiabilite fiabilite={r.fiabilite} />
          </p>
        </div>
        <div className="resultat__score">
          <span className="resultat__score-val num">{fmtScore(r.score_profil, 1)}</span>
          <span className="resultat__score-lbl">score profil</span>
        </div>
      </div>

      <dl className="resultat__chiffres">
        <div>
          <dt>Prix d’achat</dt>
          <dd className="num">{eur(r.bien?.prix_achat)}</dd>
          <dd className="resultat__mini num">
            {r.bien?.surface_m2 ?? '—'} m² à {eurM2(r.bien?.prix_m2)}
          </dd>
        </div>
        <div>
          <dt>Loyer estimé</dt>
          <dd className="num">{eur(r.loyer_mensuel)}</dd>
          <dd className="resultat__mini">par mois</dd>
        </div>
        <div>
          <dt>Rendement</dt>
          <dd className="num">{pct(r.rendement_brut_pct)}</dd>
          <dd className="resultat__mini num">net {pct(r.rendement_net_pct)}</dd>
        </div>
        <div>
          <dt>Cash-flow</dt>
          <dd className={`num ${isNum(cf) ? (cf >= 0 ? 'positif' : 'negatif') : ''}`}>{eurSigne(cf)}</dd>
          <dd className="resultat__mini">par mois</dd>
        </div>
        <div>
          <dt>Mensualité</dt>
          <dd className="num">{eur(r.financement?.mensualite)}</dd>
          <dd className="resultat__mini">assurance comprise</dd>
        </div>
        <div>
          <dt>Endettement</dt>
          <dd className={`num ${isNum(endettement) && endettement > endettementMax ? 'negatif' : ''}`}>{pct(endettement)}</dd>
          <dd className="resultat__mini">plafond {endettementMax} %</dd>
        </div>
      </dl>

      <button type="button" className="resultat__toggle" aria-expanded={ouvert} aria-controls={idDetail} onClick={onToggle}>
        {ouvert ? 'Masquer le détail' : 'Voir le détail du calcul'}
        <svg viewBox="0 0 12 12" aria-hidden="true" className={ouvert ? 'chevron is-ouvert' : 'chevron'}>
          <path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>

      {ouvert && (
        <div id={idDetail} className="resultat__detail">
          <section className="detail-bloc">
            <h4 className="detail-titre">Composantes du score</h4>
            <BarresComposantes composantes={r.composantes} ponderations={ponderations} compact />
          </section>

          <section className="detail-bloc">
            <h4 className="detail-titre">Pourquoi cette commune</h4>
            {r.raisons?.length ? (
              <ul className="liste-motifs">
                {r.raisons.map((t) => (
                  <li key={t} className="motif motif--ok">
                    <span className="motif__icone" aria-hidden="true">
                      ✓
                    </span>
                    {t}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="texte-doux">Aucun point fort particulier relevé.</p>
            )}
            <h4 className="detail-titre detail-titre--espace">Points de vigilance</h4>
            {r.alertes?.length ? (
              <ul className="liste-motifs">
                {r.alertes.map((t) => (
                  <li key={t} className="motif motif--alerte">
                    <span className="motif__icone" aria-hidden="true">
                      ⚠
                    </span>
                    {t}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="texte-doux">Aucune alerte.</p>
            )}
          </section>

          <section className="detail-bloc">
            <h4 className="detail-titre">Plan de financement</h4>
            <table className="table-fin">
              <tbody>
                <tr>
                  <th scope="row">Prix d’achat</th>
                  <td className="num">{eur(r.bien?.prix_achat)}</td>
                </tr>
                <tr>
                  <th scope="row">Frais de notaire</th>
                  <td className="num">{eur(r.bien?.frais_notaire)}</td>
                </tr>
                <tr>
                  <th scope="row">Travaux</th>
                  <td className="num">{eur(r.bien?.travaux)}</td>
                </tr>
                <tr className="table-fin__total">
                  <th scope="row">Coût total</th>
                  <td className="num">{eur(r.bien?.cout_total)}</td>
                </tr>
                <tr>
                  <th scope="row">Montant emprunté</th>
                  <td className="num">{eur(r.financement?.emprunt)}</td>
                </tr>
              </tbody>
            </table>
          </section>

          <section className="detail-bloc detail-bloc--large">
            <h4 className="detail-titre">Sources des chiffres</h4>
            <ul className="liste-sources">
              {(r.sources ?? []).map((s) => (
                <li key={s}>{s}</li>
              ))}
            </ul>
            <Link className="btn btn--secondaire btn--petit" to={`/commune/${r.code_insee}?type=${encodeURIComponent(typeLocal)}`}>
              Ouvrir la fiche de {r.nom_commune}
            </Link>
          </section>
        </div>
      )}
    </article>
  );
});
