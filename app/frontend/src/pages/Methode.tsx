import { api } from '../api/client';
import type { Hypotheses, Meta } from '../api/types';
import { GraphiqueImportances } from '../components/graphiques';
import { BarrePonderations } from '../components/scores';
import { Chargement, Erreur } from '../components/ui';
import { useApi } from '../hooks/useApi';
import { COMPOSANTES, COMPOSANTE_AIDE, COMPOSANTE_COULEUR, COMPOSANTE_LIBELLE } from '../lib/constants';
import { date, decimal1, decimal2, eur, isNum, nombre, pct, pctFromRatio, periode } from '../lib/format';

const SOMMAIRE = [
  { id: 'sources', titre: 'Sources de données' },
  { id: 'pipeline', titre: 'Chaîne de traitement' },
  { id: 'dpe-dvf', titre: 'Ventes × DPE' },
  { id: 'immoscore', titre: 'ImmoScore' },
  { id: 'modele', titre: 'Modèle de prix' },
  { id: 'hypotheses', titre: 'Hypothèses financières' },
  { id: 'limites', titre: 'Limites' },
];

/* ---------- Sources ---------- */

function TableSources({ meta }: { meta: Meta }) {
  return (
    <div className="table-defile">
      <table className="table table--sources">
        <thead>
          <tr>
            <th scope="col">Source</th>
            <th scope="col">Producteur</th>
            <th scope="col">Licence</th>
            <th scope="col">Fréquence</th>
            <th scope="col">Période ou fraîcheur</th>
            <th scope="col" className="droite">
              Volume
            </th>
          </tr>
        </thead>
        <tbody>
          {meta.sources.map((s) => (
            <tr key={s.id}>
              <td>
                {s.url ? (
                  <a href={s.url} target="_blank" rel="noreferrer">
                    {s.nom}
                  </a>
                ) : (
                  s.nom
                )}
              </td>
              <td>{s.producteur}</td>
              <td>{s.licence}</td>
              <td>
                <span className={s.frequence === 'hebdomadaire' ? 'etiquette etiquette--accent' : 'etiquette'}>{s.frequence}</span>
              </td>
              <td className="num">{periode(s.periode)}</td>
              <td className="droite num">{nombre(s.volume)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/* ---------- Chaîne de traitement ---------- */

const ETAPES = [
  { titre: 'Sources', texte: '7 API et fichiers open data, collectés en Python' },
  { titre: 'raw', texte: 'fichiers bruts, datés, jamais modifiés' },
  { titre: 'formatted', texte: 'Parquet typé, dates UTC, contrôles qualité' },
  { titre: 'usage', texte: 'indicateurs par commune, prédictions, ImmoScore' },
  { titre: 'Elasticsearch', texte: 'index interrogés par l’API et Kibana' },
  { titre: 'Application', texte: 'API FastAPI et interface React' },
];

function Pipeline() {
  return (
    <div className="pipeline">
      <ol className="pipeline__etapes">
        {ETAPES.map((e, i) => (
          <li key={e.titre} className={i >= 1 && i <= 3 ? 'pipeline__etape pipeline__etape--lac' : 'pipeline__etape'}>
            <span className="pipeline__num num" aria-hidden="true">
              {i + 1}
            </span>
            <span className="pipeline__titre">{e.titre}</span>
            <span className="pipeline__texte">{e.texte}</span>
          </li>
        ))}
      </ol>
      <div className="pipeline__bandes" aria-hidden="false">
        <div className="bande bande--lac">
          <strong>Data lake</strong> sur Google Cloud Storage : <code>raw → formatted → usage</code>, un dossier par date de version
        </div>
        <div className="bande bande--spark">
          <strong>Spark</strong> : formatage, rapprochement vente × DPE à l’adresse, agrégats ; tables clés publiées en <strong>Apache Iceberg</strong> (historique et retour dans le temps)
        </div>
        <div className="bande bande--airflow">
          <strong>Airflow</strong> orchestre l’ensemble : un DAG quotidien, idempotent, qui échoue si un contrôle qualité ne passe pas
        </div>
      </div>
    </div>
  );
}

/* ---------- Ventes × DPE ---------- */

const ETIQUETTE_COULEUR: Record<string, string> = {
  A: '#1a9850', B: '#66bd63', C: '#a6d96a', D: '#fee08b', E: '#fdae61', F: '#f46d43', G: '#d73027',
};

function ValeurVerte({ meta }: { meta: Meta }) {
  const a = meta.appariement;
  const lignes = meta.valeur_verte ?? [];
  if (!a) return <p className="prose texte-doux">Le rapprochement n’a pas encore tourné pour cette version des données.</p>;
  const max = Math.max(5, ...lignes.map((l) => Math.abs(l.ecart_prix_median_pct)));
  return (
    <>
      <p className="prose">
        DVF donne le prix d’une vente, le DPE l’étiquette énergétique d’un logement, mais aucun identifiant commun ne les relie. Le pipeline
        normalise les adresses des deux côtés (numéro, voie sans accents ni abréviations, commune) puis garde, pour chaque vente, le DPE du même
        type de logement dont la surface diffère de moins de 7 %, établi entre quatre ans avant et un an après la vente.
      </p>
      <dl className="chiffres-modele">
        <div>
          <dt>Ventes rapprochées</dt>
          <dd className="num">{nombre(a.ventes_appariees)}</dd>
          <dd className="chiffres-modele__aide">sur {nombre(a.ventes_avec_adresse)} ventes de logement avec adresse ({decimal1(a.taux_appariement_pct)} %)</dd>
        </div>
        <div>
          <dt>Rapprochements sûrs</dt>
          <dd className="num">{nombre(a.appariements_surs)}</dd>
          <dd className="chiffres-modele__aide">un seul DPE possible, ou des candidats qui ont tous la même étiquette</dd>
        </div>
        <div>
          <dt>DPE établi avant la vente</dt>
          <dd className="num">{nombre(a.dpe_avant_vente)}</dd>
          <dd className="chiffres-modele__aide">l’étiquette était connue de l’acheteur</dd>
        </div>
      </dl>
      {lignes.length > 0 && (
        <>
          <h3 className="sous-section">Valeur verte en {meta.region}</h3>
          <p className="bloc-sous">
            Écart médian entre le prix au m² d’une vente et la médiane des ventes de la même commune, du même type et de la même année,
            selon l’étiquette du logement vendu (rapprochements sûrs, 30 ventes au moins).
          </p>
          <div className="panneau-blanc vv">
            {(['Appartement', 'Maison'] as const).map((t) => {
              const ls = lignes.filter((l) => l.type_local === t);
              if (!ls.length) return null;
              return (
                <figure key={t} className="vv__groupe">
                  <figcaption className="comp__titre">{t === 'Appartement' ? 'Appartements' : 'Maisons'}</figcaption>
                  {ls.map((l) => (
                    <div key={l.etiquette_dpe} className="vv__ligne">
                      <span className="vv__etiquette" style={{ background: ETIQUETTE_COULEUR[l.etiquette_dpe] ?? '#999' }}>
                        {l.etiquette_dpe}
                      </span>
                      <span className="vv__piste">
                        <span
                          className={l.ecart_prix_median_pct >= 0 ? 'vv__barre vv__barre--plus' : 'vv__barre vv__barre--moins'}
                          style={{ width: `${(Math.abs(l.ecart_prix_median_pct) / max) * 50}%` }}
                        />
                      </span>
                      <span className="vv__val num">{l.ecart_prix_median_pct > 0 ? '+' : ''}{decimal1(l.ecart_prix_median_pct)} %</span>
                      <span className="vv__n texte-doux num">{nombre(l.nb_ventes)} ventes</span>
                    </div>
                  ))}
                </figure>
              );
            })}
          </div>
          <p className="texte-doux">
            Lecture : un écart de −5 % signifie que ces logements se sont vendus 5 % moins cher que les ventes comparables. L’écart mêle l’effet
            de l’étiquette et celui de ce qui l’accompagne (âge, état, étage) : c’est une corrélation, pas un effet causal.
          </p>
        </>
      )}
    </>
  );
}

/* ---------- Modèle ---------- */

function Comparaison({
  titre,
  modele,
  baseline,
  format,
}: {
  titre: string;
  modele: number | null;
  baseline: number | null;
  format: (v: number | null) => string;
}) {
  const max = Math.max(isNum(modele) ? modele : 0, isNum(baseline) ? baseline : 0) || 1;
  const lignes = [
    { label: 'Modèle', v: modele, cls: 'comp__barre--modele' },
    { label: 'Baseline', v: baseline, cls: 'comp__barre--baseline' },
  ];
  return (
    <figure className="comp">
      <figcaption className="comp__titre">{titre}</figcaption>
      {lignes.map((l) => (
        <div key={l.label} className="comp__ligne">
          <span className="comp__label">{l.label}</span>
          <span className="comp__piste">
            {isNum(l.v) && <span className={`comp__barre ${l.cls}`} style={{ width: `${(l.v / max) * 100}%` }} />}
          </span>
          <span className="comp__val num">{format(l.v)}</span>
        </div>
      ))}
    </figure>
  );
}

function Modele({ meta }: { meta: Meta }) {
  const m = meta.modele;
  return (
    <>
      <p className="prose">
        Un <strong>{m.algorithme}</strong> prédit le {m.cible}, à partir de la localisation, des caractéristiques du bien et du contexte de la
        commune. Il est comparé à une baseline simple : la {m.baseline}. Le modèle est entraîné sur les ventes passées et évalué sur des ventes
        plus récentes qu’il n’a jamais vues, pour mesurer ce qu’il vaut réellement sur le marché actuel.
      </p>

      <div className="modele-grille">
        <div className="panneau-blanc">
          <Comparaison titre="Erreur absolue moyenne (MAE), en €/m²" modele={m.mae_modele} baseline={m.mae_baseline} format={(v) => (isNum(v) ? `${nombre(v)} €` : '—')} />
          <Comparaison titre="Erreur relative moyenne (MAPE)" modele={m.mape_modele} baseline={m.mape_baseline} format={(v) => pct(v)} />
          <p className="texte-doux">Plus la barre est courte, plus la prédiction est précise.</p>
        </div>

        <dl className="chiffres-modele">
          <div>
            <dt>Gain sur la MAE</dt>
            <dd className="num">{isNum(m.gain_mae_pct) ? `−${decimal1(m.gain_mae_pct)} %` : '—'}</dd>
            <dd className="chiffres-modele__aide">d’erreur par rapport à la baseline</dd>
          </div>
          <div>
            <dt>R² sur le test</dt>
            <dd className="num">{decimal2(m.r2_modele)}</dd>
            <dd className="chiffres-modele__aide">part de la variance des prix expliquée</dd>
          </div>
          <div>
            <dt>Couverture de l’intervalle à 80 %</dt>
            <dd className="num">{pctFromRatio(m.couverture_intervalle_80)}</dd>
            <dd className="chiffres-modele__aide">des prix réels tombent dans l’intervalle prédit (cible : 80 %)</dd>
          </div>
        </dl>
      </div>

      <div className="periodes">
        <div className="periode periode--train">
          <span className="periode__lbl">Entraînement</span>
          <span className="num">{periode(m.periode_train)}</span>
          <span className="texte-doux num">{nombre(m.n_train)} ventes</span>
        </div>
        <div className="periode periode--test">
          <span className="periode__lbl">Test</span>
          <span className="num">{periode(m.periode_test)}</span>
          <span className="texte-doux num">{nombre(m.n_test)} ventes</span>
        </div>
      </div>

      <h3 className="sous-section">Variables les plus utiles au modèle</h3>
      <p className="bloc-sous">Importance relative de chaque variable dans les prédictions, telle que publiée par le pipeline d’entraînement.</p>
      <div className="panneau-blanc">
        <GraphiqueImportances importances={m.importances ?? []} />
      </div>
    </>
  );
}

/* ---------- Hypothèses ---------- */

const HYPOTHESES: { cle: keyof Hypotheses; label: string; format: (v: number) => string }[] = [
  { cle: 'frais_notaire_pct', label: 'Frais de notaire (ancien)', format: (v) => `${pct(v)} du prix` },
  { cle: 'taux_credit_pct', label: 'Taux de crédit par défaut', format: (v) => `${pct(v)} par an` },
  { cle: 'assurance_emprunteur_pct', label: 'Assurance emprunteur', format: (v) => `${pct(v)} du capital par an` },
  { cle: 'vacance_mois_par_an', label: 'Vacance locative', format: (v) => `${decimal1(v).replace(',0', '')} mois par an` },
  { cle: 'charges_non_recuperables_pct_loyer', label: 'Charges non récupérables', format: (v) => `${pct(v)} du loyer` },
  { cle: 'taxe_fonciere_mois_de_loyer', label: 'Taxe foncière', format: (v) => `${decimal1(v)} mois de loyer` },
  { cle: 'cout_renovation_passoire_m2', label: 'Rénovation d’une passoire (DPE F ou G)', format: (v) => `${eur(v)} par m²` },
  { cle: 'taux_endettement_max_pct', label: 'Taux d’endettement maximal (HCSF)', format: (v) => pct(v) },
  { cle: 'loyers_retenus_par_la_banque_pct', label: 'Loyers retenus par la banque', format: (v) => `${pct(v)} du loyer` },
];

function TableHypotheses({ h }: { h: Hypotheses }) {
  const connues = new Set(HYPOTHESES.map((x) => x.cle));
  const autres = Object.entries(h).filter(([k, v]) => !connues.has(k) && isNum(v));
  return (
    <dl className="hypotheses">
      {HYPOTHESES.filter((x) => isNum(h[x.cle])).map((x) => (
        <div key={x.cle}>
          <dt>{x.label}</dt>
          <dd className="num">{x.format(h[x.cle] as number)}</dd>
        </div>
      ))}
      {autres.map(([k, v]) => (
        <div key={k}>
          <dt>{k.replace(/_/g, ' ')}</dt>
          <dd className="num">{nombre(v as number)}</dd>
        </div>
      ))}
    </dl>
  );
}

/* ---------- Page ---------- */

export default function Methode() {
  const meta = useApi('meta', api.meta);
  const stats = useApi('stats', api.stats);
  const m = meta.data;

  return (
    <div className="page page--methode">
      <header className="methode-tete">
        <h1 className="page-titre">Méthode</h1>
        <p className="page-intro">
          D’où viennent les chiffres, comment ils sont calculés et jusqu’où on peut leur faire confiance.
          {m && <> Données en version du {date(m.date_version)}, région {m.region}.</>}
        </p>
      </header>

      <div className="methode">
        <nav className="sommaire" aria-label="Sommaire de la méthode">
          <ol>
            {SOMMAIRE.map((s) => (
              <li key={s.id}>
                <a href={`#${s.id}`}>{s.titre}</a>
              </li>
            ))}
          </ol>
        </nav>

        <div className="methode__corps">
          {meta.loading && <Chargement label="Chargement des métadonnées…" />}
          {meta.error && <Erreur error={meta.error} titre="Les métadonnées n’ont pas pu être chargées." onRetry={meta.reload} />}

          {m && (
            <>
              <section id="sources" className="methode__section">
                <h2 className="section-titre">Sources de données</h2>
                <p className="prose">
                  {m.sources.length} jeux de données publics, sous licence ouverte (Licence Ouverte 2.0 ou ODbL), couvrent les {m.departements.length} départements d’Île-de-France.
                  {stats.data && (
                    <>
                      {' '}
                      Au total, {nombre(stats.data.nb_ventes)} ventes DVF (5 ans) et {nombre(stats.data.nb_dpe_12m)} DPE des 12 derniers mois alimentent les indicateurs de{' '}
                      {nombre(stats.data.nb_communes)} communes.
                    </>
                  )}
                </p>
                <TableSources meta={m} />
              </section>

              <section id="pipeline" className="methode__section">
                <h2 className="section-titre">Chaîne de traitement</h2>
                <p className="prose">
                  Chaque jour, un DAG Airflow collecte les sources, les range dans le data lake puis recalcule les indicateurs. Chaque couche est
                  datée : une donnée ancienne n’est jamais présentée comme actuelle, et une exécution peut être rejouée sans doublon.
                </p>
                <Pipeline />
              </section>

              <section id="dpe-dvf" className="methode__section">
                <h2 className="section-titre">Ventes × DPE : l’étiquette énergétique a-t-elle un prix ?</h2>
                <ValeurVerte meta={m} />
              </section>

              <section id="immoscore" className="methode__section">
                <h2 className="section-titre">ImmoScore</h2>
                <p className="prose">
                  L’ImmoScore note chaque commune sur 100, séparément pour les appartements et les maisons. Il additionne six composantes notées
                  sur 100, pondérées comme ci-dessous, puis retire des pénalités. Le simulateur réutilise les mêmes composantes mais ajuste les
                  pondérations à l’objectif et au risque choisis.
                </p>
                <div className="panneau-blanc">
                  <BarrePonderations ponderations={m.ponderations} titre="Pondérations par défaut" />
                </div>
                <ul className="composantes-liste">
                  {COMPOSANTES.map((k) => (
                    <li key={k}>
                      <span className="puce puce--grande" style={{ background: COMPOSANTE_COULEUR[k] }} aria-hidden="true" />
                      <div>
                        <p className="composantes-liste__nom">
                          {COMPOSANTE_LIBELLE[k]} <span className="num texte-doux">{isNum(m.ponderations[k]) ? `${m.ponderations[k]} %` : '—'}</span>
                        </p>
                        <p className="texte-doux">{COMPOSANTE_AIDE[k]}</p>
                      </div>
                    </li>
                  ))}
                </ul>
                <h3 className="sous-section">Pénalités et fiabilité</h3>
                <ul className="prose-liste">
                  <li>Des points sont retirés pour un risque naturel recensé (inondation notamment), une forte part de passoires thermiques ou un volume de ventes trop faible. Chaque fiche commune détaille les pénalités appliquées.</li>
                  <li>
                    L’ImmoScore n’est pas calculé (carte en gris) quand il manque le prix ou le loyer de référence.
                  </li>
                  <li>
                    La fiabilité (élevée, moyenne ou faible) dépend du nombre de ventes et d’annonces de loyer observées : un score fondé sur dix ventes
                    vaut moins qu’un score fondé sur six cents.
                  </li>
                </ul>
              </section>

              <section id="modele" className="methode__section">
                <h2 className="section-titre">Modèle de prix au m²</h2>
                <Modele meta={m} />
              </section>

              <section id="hypotheses" className="methode__section">
                <h2 className="section-titre">Hypothèses financières</h2>
                <p className="prose">
                  Le simulateur estime pour chaque commune un achat de la surface demandée au prix médian, financé par l’apport et un crédit amortissable.
                </p>
                <TableHypotheses h={m.hypotheses} />
                <ul className="formules">
                  <li>
                    <strong>Rendement brut</strong> = loyer annuel ÷ prix d’achat
                  </li>
                  <li>
                    <strong>Rendement net</strong> = (loyers encaissés hors vacance − charges non récupérables − taxe foncière) ÷ coût total
                  </li>
                  <li>
                    <strong>Cash-flow mensuel</strong> = revenu locatif net mensuel − mensualité du crédit, assurance comprise
                  </li>
                  <li>
                    <strong>Taux d’endettement</strong> = (mensualité + charges) ÷ (revenus + part des loyers retenue par la banque)
                  </li>
                </ul>
              </section>

              <section id="limites" className="methode__section">
                <h2 className="section-titre">Limites et précautions</h2>
                <ul className="prose-liste">
                  <li>
                    DVF est publié avec un délai d’environ six mois
                    {stats.data?.derniere_vente && <> : les ventes les plus récentes datent du {date(stats.data.derniere_vente)}</>}. Les prix
                    affichés ne reflètent donc pas les derniers mois du marché.
                  </li>
                  <li>
                    Les loyers de la Carte des loyers sont des loyers d’annonce, charges comprises, et non des loyers signés : ils peuvent surestimer
                    les loyers réellement perçus.
                  </li>
                  <li>
                    Un DPE n’est établi qu’à la vente ou à la location : les diagnostics récents ne couvrent qu’une partie du parc de logements.
                    L’ADEME publie les nouveaux DPE chaque semaine, avec une suspension annoncée du 15 décembre 2026 à début janvier 2027
                    {stats.data?.dernier_dpe && <> : le plus récent ici date du {date(stats.data.dernier_dpe)}</>}.
                  </li>
                  <li>
                    Le prix prédit est une référence statistique, pas une estimation d’expert : un bien précis peut s’en écarter fortement (état,
                    étage, vue, copropriété).
                  </li>
                  <li>
                    Les « ventes sous le prix de référence » sont des ventes passées, pas des biens disponibles à l’achat.
                  </li>
                  <li>
                    La simulation ignore la fiscalité (micro-foncier, réel, LMNP), les frais de gestion et l’évolution future des taux et des loyers.
                  </li>
                  <li>
                    Les pondérations de l’ImmoScore sont un choix de méthode, discutable et documenté, pas une vérité.
                  </li>
                  <li>
                    <strong>Outil d’aide à la décision fondé sur des données publiques ; ce n’est pas un conseil en investissement personnalisé.</strong>
                  </li>
                </ul>
              </section>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
