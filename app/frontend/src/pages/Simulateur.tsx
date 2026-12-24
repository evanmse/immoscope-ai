import { useEffect, useRef, useState } from 'react';
import { api } from '../api/client';
import type { ProfilInvestisseur } from '../api/types';
import { CarteResultat } from '../components/simulateur/CarteResultat';
import { CarteResultats } from '../components/simulateur/CarteResultats';
import { FormulaireProfil } from '../components/simulateur/FormulaireProfil';
import { BarrePonderations } from '../components/scores';
import { Chargement, Erreur, Vide } from '../components/ui';
import { useSimulation } from '../context/simulationCtx';
import { useApi } from '../hooks/useApi';
import { OBJECTIFS } from '../lib/constants';
import { compactNombre, date, eur, eurM2, nombre, pluriel } from '../lib/format';

function Hero() {
  const stats = useApi('stats', api.stats);
  const s = stats.data;
  return (
    <section className="hero" aria-labelledby="titre-hero">
      <div className="hero__texte">
        <h1 id="titre-hero" className="hero__titre">
          Où investir en Île-de-France&nbsp;?
        </h1>
        <p className="hero__sous">
          ImmoScope croise sept sources de données ouvertes (ventes DVF, diagnostics DPE, loyers, INSEE, découpage administratif, gares et risques naturels) pour classer les communes selon votre profil d’investisseur.
        </p>
      </div>
      <div className="hero__kpis" aria-live="polite">
        {stats.loading && <Chargement compact label="Chargement des chiffres clés…" />}
        {stats.error && <Erreur compact error={stats.error} titre="Chiffres clés indisponibles." onRetry={stats.reload} />}
        {s && (
          <ul className="kpis">
            <li className="kpi">
              <span className="kpi__val num">{compactNombre(s.nb_ventes)}</span>
              <span className="kpi__lbl">ventes DVF analysées</span>
            </li>
            <li className="kpi">
              <span className="kpi__val num">{nombre(s.nb_communes)}</span>
              <span className="kpi__lbl">communes analysées</span>
            </li>
            <li className="kpi">
              <span className="kpi__val num">{compactNombre(s.nb_dpe_12m)}</span>
              <span className="kpi__lbl">DPE sur 12 mois, dernier le {date(s.dernier_dpe)}</span>
            </li>
            <li className="kpi">
              <span className="kpi__val num">{eurM2(s.prix_m2_median_idf?.Appartement)}</span>
              <span className="kpi__lbl">prix médian d’un appartement, ventes sur 12 mois jusqu’au {date(s.derniere_vente)}</span>
            </li>
          </ul>
        )}
      </div>
    </section>
  );
}

const egal = (a: ProfilInvestisseur | null, b: ProfilInvestisseur) => !!a && JSON.stringify(a) === JSON.stringify(b);

export default function Simulateur() {
  const { profil, setProfil, resultat, profilResultat, chargement, erreur, lancer, dejaLance } = useSimulation();
  const meta = useApi('meta', api.meta);
  const [selection, setSelection] = useState<string | null>(null);
  const [ouverts, setOuverts] = useState<Set<string>>(new Set());
  const refs = useRef(new Map<string, HTMLElement>());

  // Premier affichage : on lance la simulation avec le profil par défaut pour montrer un classement.
  useEffect(() => {
    if (!dejaLance) lancer();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Nouveau classement : on réinitialise la sélection et on ouvre le n° 1.
  useEffect(() => {
    if (!resultat) return;
    setSelection(null);
    setOuverts(new Set(resultat.resultats[0] ? [resultat.resultats[0].code_insee] : []));
  }, [resultat]);

  const choisir = (code: string, depuisCarte: boolean) => {
    setSelection(code);
    if (depuisCarte) {
      const el = refs.current.get(code);
      el?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  };

  const basculer = (code: string) =>
    setOuverts((s) => {
      const n = new Set(s);
      if (n.has(code)) n.delete(code);
      else n.add(code);
      return n;
    });

  const endettementMax = meta.data?.hypotheses?.taux_endettement_max_pct ?? 35;
  const objectifLibelle = OBJECTIFS.find((o) => o.value === profilResultat?.objectif)?.label.toLowerCase();

  return (
    <div className="page page--simulateur">
      <Hero />

      <div className="simu">
        <aside className="simu__profil">
          <FormulaireProfil
            profil={profil}
            onChange={setProfil}
            onSubmit={(p) => lancer(p)}
            chargement={chargement}
            modifie={!!resultat && !egal(profilResultat, profil)}
          />
        </aside>

        <section className="simu__resultats" aria-labelledby="titre-resultats" aria-busy={chargement}>
          {erreur && <Erreur error={erreur} titre="La simulation n’a pas abouti." onRetry={() => lancer()} />}

          {!resultat && chargement && <Chargement label="Classement des communes en cours…" />}

          {resultat && (
            <div className={chargement ? 'resultats is-maj' : 'resultats'}>
              <header className="resultats__tete">
                <div>
                  <h2 id="titre-resultats" className="resultats__titre">
                    {resultat.resultats.length
                      ? `${pluriel(resultat.resultats.length, 'commune')} pour votre profil`
                      : 'Aucune commune ne correspond'}
                  </h2>
                  <p className="resultats__sous">
                    {nombre(resultat.nb_communes_analysees)} communes analysées, dont {nombre(resultat.nb_hors_budget)} hors budget.
                    {profilResultat && (
                      <>
                        {' '}
                        {profilResultat.type_local === 'Appartement' ? 'Appartements' : 'Maisons'} de {nombre(profilResultat.surface_cible_m2)} m², objectif {objectifLibelle}.
                      </>
                    )}
                  </p>
                </div>
                {chargement && <Chargement compact label="Mise à jour…" />}
              </header>

              <dl className="capacite">
                <div>
                  <dt>Capacité d’emprunt</dt>
                  <dd className="num">{eur(resultat.profil?.capacite_emprunt)}</dd>
                </div>
                <div>
                  <dt>Mensualité maximale</dt>
                  <dd className="num">{eur(resultat.profil?.mensualite_max)}</dd>
                </div>
                <div>
                  <dt>Budget retenu</dt>
                  <dd className="num">{eur(resultat.profil?.budget_effectif)}</dd>
                </div>
                <div className="capacite__ponder">
                  <BarrePonderations ponderations={resultat.ponderations} titre="Pondérations appliquées à votre profil" />
                </div>
              </dl>

              {resultat.resultats.length === 0 ? (
                <Vide titre="Aucune commune ne respecte à la fois votre budget et vos critères.">
                  Augmentez le budget ou l’apport, réduisez la surface cible, acceptez davantage de risque ou élargissez les départements.
                </Vide>
              ) : (
                <>
                  <CarteResultats resultats={resultat.resultats} selection={selection} onSelect={(c) => choisir(c, true)} />
                  <ol className="liste-resultats">
                    {resultat.resultats.map((r) => (
                      <li key={r.code_insee}>
                        <CarteResultat
                          ref={(el) => {
                            if (el) refs.current.set(r.code_insee, el);
                            else refs.current.delete(r.code_insee);
                          }}
                          r={r}
                          typeLocal={profilResultat?.type_local ?? profil.type_local}
                          ponderations={resultat.ponderations}
                          selectionne={selection === r.code_insee}
                          ouvert={ouverts.has(r.code_insee)}
                          onSelect={() => choisir(r.code_insee, false)}
                          onToggle={() => basculer(r.code_insee)}
                          endettementMax={endettementMax}
                        />
                      </li>
                    ))}
                  </ol>
                </>
              )}
            </div>
          )}

          <p className="avertissement">
            Outil d’aide à la décision fondé sur des données publiques ; ce n’est pas un conseil en investissement personnalisé.
          </p>
        </section>
      </div>
    </div>
  );
}
