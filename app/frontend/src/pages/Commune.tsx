import { useMemo } from 'react';
import { CircleMarker } from 'react-leaflet';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { ApiError, api, paths } from '../api/client';
import type { CommuneDetail, CommuneType, Ponderations, TypeLocal } from '../api/types';
import { CarteBase } from '../components/CarteBase';
import { GraphiqueDpe, GraphiqueHistorique } from '../components/graphiques';
import { BarresComposantes, Jauge } from '../components/scores';
import { BadgeFiabilite, Chargement, Erreur, Indicateur, Vide } from '../components/ui';
import { useApi } from '../hooks/useApi';
import { TYPES_LOCAL, nomDepartement } from '../lib/constants';
import {
  dateNum,
  distance,
  eur,
  eurM2,
  isNum,
  loyerM2,
  nombre,
  pct,
  pct0dec,
  pctSigne,
  score as fmtScore,
} from '../lib/format';
import { couleurScore } from '../lib/score';

const ton = (v: number | null | undefined, inverse = false): 'positif' | 'negatif' | null => {
  if (!isNum(v) || v === 0) return null;
  return (v > 0) !== inverse ? 'positif' : 'negatif';
};

function BlocType({ t, type, ponderations, historique }: { t: CommuneType | undefined; type: TypeLocal; ponderations: Ponderations | null; historique: CommuneDetail['historique_prix'] }) {
  if (!t) return <Vide titre={`Aucune donnée pour les ${type === 'Appartement' ? 'appartements' : 'maisons'} dans cette commune.`} />;
  const penalites = t.penalites ?? [];
  const pluriel = type === 'Appartement' ? 'appartements' : 'maisons';
  const histo = historique.filter((h) => h.type_local === type);
  const sansDonnees = !isNum(t.immoscore) && !isNum(t.prix_m2_median) && !isNum(t.loyer_m2) && !t.composantes && histo.length === 0;
  if (sansDonnees) {
    return (
      <div className="fiche-grille fiche-grille--score">
        <section className="panneau-blanc score-bloc" aria-labelledby="titre-immoscore">
          <h2 id="titre-immoscore" className="bloc-titre">
            ImmoScore des {pluriel}
          </h2>
          <Jauge valeur={null} taille={200} />
          <BadgeFiabilite fiabilite={t.fiabilite} />
        </section>
        <Vide titre={`Pas assez de données sur les ${pluriel} de cette commune.`}>
          Trop peu de ventes ou de loyers observés pour calculer un prix de référence, un rendement ou un ImmoScore fiables. Consultez l’onglet de l’autre type de bien.
        </Vide>
      </div>
    );
  }
  return (
    <div className="fiche-type">
      <div className="fiche-grille fiche-grille--score">
        <section className="panneau-blanc score-bloc" aria-labelledby="titre-immoscore">
          <h2 id="titre-immoscore" className="bloc-titre">
            ImmoScore des {pluriel}
          </h2>
          <Jauge valeur={t.immoscore} taille={200} />
          <BadgeFiabilite fiabilite={t.fiabilite} />
          {!isNum(t.immoscore) && <p className="texte-doux centre">Données insuffisantes : il manque le prix ou le loyer de référence.</p>}
          <div className="penalites">
            <h3 className="sous-titre">Pénalités</h3>
            {penalites.length ? (
              <ul>
                {penalites.map((p) => (
                  <li key={p.libelle}>
                    <span className="penalites__pts num">−{nombre(p.points)} pt{p.points >= 2 ? 's' : ''}</span>
                    {p.libelle}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="texte-doux">Aucune pénalité appliquée.</p>
            )}
          </div>
        </section>

        <section className="panneau-blanc" aria-labelledby="titre-composantes">
          <h2 id="titre-composantes" className="bloc-titre">
            Composantes du score
          </h2>
          <p className="bloc-sous">Chaque composante est notée sur 100. Le pourcentage indique son poids dans l’ImmoScore.</p>
          {t.composantes ? <BarresComposantes composantes={t.composantes} ponderations={ponderations} /> : <p className="texte-doux">Composantes non calculées.</p>}
        </section>
      </div>

      <section className="panneau-blanc" aria-labelledby="titre-indicateurs">
        <h2 id="titre-indicateurs" className="bloc-titre">
          Indicateurs clés
        </h2>
        <dl className="indicateurs">
          <Indicateur
            label="Prix médian"
            valeur={eurM2(t.prix_m2_median)}
            detail={isNum(t.prix_m2_p25) && isNum(t.prix_m2_p75) ? `de ${eur(t.prix_m2_p25)} à ${eurM2(t.prix_m2_p75)} (quartiles)` : undefined}
          />
          <Indicateur
            label="Loyer médian"
            valeur={loyerM2(t.loyer_m2)}
            detail={
              isNum(t.loyer_m2_bas) && isNum(t.loyer_m2_haut)
                ? `fourchette ${loyerM2(t.loyer_m2_bas)} à ${loyerM2(t.loyer_m2_haut)}`
                : undefined
            }
          />
          <Indicateur label="Rendement brut" valeur={pct(t.rendement_brut_pct)} detail="loyer annuel rapporté au prix" />
          <Indicateur label="Évolution sur 1 an" valeur={pctSigne(t.evolution_prix_1an_pct)} ton={ton(t.evolution_prix_1an_pct)} detail="prix médian au m²" />
          <Indicateur label="Évolution annuelle moyenne" valeur={pctSigne(t.evolution_prix_annuelle_pct)} ton={ton(t.evolution_prix_annuelle_pct)} detail="depuis 2021" />
          <Indicateur
            label="Décote modèle"
            valeur={pctSigne(t.decote_modele_pct)}
            detail="écart médian entre prix réels et prix prédits ; négatif = moins cher que prévu"
          />
          <Indicateur label="Ventes sur 12 mois" valeur={nombre(t.nb_ventes_12m)} detail={isNum(t.surface_mediane) ? `surface médiane ${nombre(t.surface_mediane)} m²` : undefined} />
          <Indicateur
            label="Annonces de loyer"
            valeur={nombre(t.loyer_nb_annonces)}
            detail={t.loyer_precision ? `estimation à l’échelle ${t.loyer_precision === 'commune' ? 'de la commune' : `de la ${t.loyer_precision}`}` : undefined}
          />
        </dl>
      </section>

      <section className="panneau-blanc" aria-labelledby="titre-historique">
        <h2 id="titre-historique" className="bloc-titre">
          Prix médian au m² des {pluriel} par année
        </h2>
        <p className="bloc-sous">Ventes DVF. La dernière année est partielle (DVF est publié avec un délai d’environ six mois).</p>
        <GraphiqueHistorique points={histo} />
      </section>
    </div>
  );
}

function Opportunites({ code, type }: { code: string; type: TypeLocal }) {
  const req = { code_insee: code, type_local: type, limit: 20 };
  const opp = useApi(paths.opportunites(req), () => api.opportunites(req));
  const pluriel = type === 'Appartement' ? 'appartements' : 'maisons';
  return (
    <section className="panneau-blanc bloc-opp" aria-labelledby="titre-opp">
      <h2 id="titre-opp" className="bloc-titre">
        Ventes récentes sous le prix de référence
      </h2>
      <p className="bloc-sous">
        Ce sont des ventes passées ({pluriel}), pas des annonces : elles montrent où le marché a été moins cher que les caractéristiques des biens le laissaient prévoir. Le prix prédit est celui du modèle, avec son intervalle à 80 %. Les écarts de plus de 50 % sont écartés : ce sont presque toujours des ventes hors marché (viager, part indivise, vente entre proches).
      </p>
      {opp.loading && <Chargement compact label="Chargement des ventes…" />}
      {opp.error && <Erreur compact error={opp.error} titre="Ventes indisponibles." onRetry={opp.reload} />}
      {opp.data && opp.data.items.length === 0 && <Vide titre="Aucune vente récente sous le prix de référence pour ce type de bien." />}
      {opp.data && opp.data.items.length > 0 && (
        <div className="table-defile">
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Date</th>
                <th scope="col">Type</th>
                <th scope="col" className="droite">
                  Surface
                </th>
                <th scope="col" className="droite">
                  Pièces
                </th>
                <th scope="col" className="droite">
                  Prix
                </th>
                <th scope="col" className="droite">
                  Prix au m²
                </th>
                <th scope="col" className="droite">
                  Prix prédit au m²
                </th>
                <th scope="col" className="droite">
                  Écart
                </th>
              </tr>
            </thead>
            <tbody>
              {opp.data.items.map((o, i) => (
                <tr key={`${o.date_mutation}-${i}`}>
                  <td className="num">{dateNum(o.date_mutation)}</td>
                  <td>{o.type_local}</td>
                  <td className="droite num">{isNum(o.surface_reelle_bati) ? `${nombre(o.surface_reelle_bati)} m²` : '—'}</td>
                  <td className="droite num">{nombre(o.nombre_pieces_principales)}</td>
                  <td className="droite num">{eur(o.valeur_fonciere)}</td>
                  <td className="droite num">{eurM2(o.prix_m2)}</td>
                  <td className="droite num">
                    {eurM2(o.prix_m2_predit)}
                    {isNum(o.prix_m2_predit_bas) && isNum(o.prix_m2_predit_haut) && (
                      <span className="table__sous">
                        {nombre(o.prix_m2_predit_bas)} à {nombre(o.prix_m2_predit_haut)}
                      </span>
                    )}
                  </td>
                  <td className="droite num ecart">{pctSigne(o.ecart_pct)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export default function Commune() {
  const { code = '' } = useParams();
  const [params, setParams] = useSearchParams();
  const fiche = useApi(paths.commune(code), () => api.commune(code));
  const meta = useApi('meta', api.meta);
  const c = fiche.data;

  const typeDefaut = useMemo<TypeLocal>(() => {
    if (!c) return 'Appartement';
    return TYPES_LOCAL.find((t) => isNum(c.types?.[t]?.immoscore)) ?? 'Appartement';
  }, [c]);
  const demande = params.get('type');
  const type: TypeLocal = demande === 'Maison' || demande === 'Appartement' ? demande : typeDefaut;

  if (fiche.loading) return <div className="page"><Chargement label="Chargement de la fiche commune…" /></div>;
  if (fiche.error || !c) {
    const introuvable = fiche.error instanceof ApiError && fiche.error.status === 404;
    return (
      <div className="page">
        <Link to="/explorer" className="fil">
          Explorer
        </Link>
        {introuvable ? (
          <Vide titre={`Aucune commune ne correspond au code INSEE ${code}.`}>
            Vérifiez le code ou recherchez la commune depuis la carte. <Link to="/explorer">Ouvrir l’explorateur</Link>
          </Vide>
        ) : (
          <Erreur error={fiche.error} titre="La fiche commune n’a pas pu être chargée." onRetry={fiche.reload} />
        )}
      </div>
    );
  }

  const coords: [number, number] | null = isNum(c.latitude) && isNum(c.longitude) ? [c.latitude, c.longitude] : null;
  const t = c.types?.[type];

  return (
    <div className="page page--commune">
      <nav aria-label="Fil d’Ariane">
        <Link to={`/explorer?c=${c.code_insee}${type === 'Maison' ? '&type=Maison' : ''}`} className="fil">
          Explorer
        </Link>
      </nav>

      <header className="fiche-tete">
        <div className="fiche-tete__texte">
          <h1 className="fiche-tete__titre">{c.nom_commune}</h1>
          <dl className="fiche-tete__meta">
            <div>
              <dt>Département</dt>
              <dd>
                {nomDepartement(c.code_departement)} ({c.code_departement})
              </dd>
            </div>
            <div>
              <dt>Population</dt>
              <dd className="num">{isNum(c.population) ? `${nombre(c.population)} habitants` : '—'}</dd>
            </div>
            <div>
              <dt>Code INSEE</dt>
              <dd className="num">{c.code_insee}</dd>
            </div>
          </dl>
        </div>
        {coords && (
          <div className="fiche-tete__carte" aria-hidden="true">
            <CarteBase centre={coords} zoom={11} interactive={false} className="carte--mini">
              <CircleMarker center={coords} radius={9} pathOptions={{ color: '#ffffff', weight: 2, fillColor: couleurScore(t?.immoscore), fillOpacity: 1 }} />
            </CarteBase>
          </div>
        )}
      </header>

      <div className="onglets" role="tablist" aria-label="Type de bien">
        {TYPES_LOCAL.map((tl) => {
          const actif = tl === type;
          const s = c.types?.[tl]?.immoscore;
          return (
            <button
              key={tl}
              type="button"
              role="tab"
              id={`onglet-${tl}`}
              aria-selected={actif}
              aria-controls="panneau-type"
              className={actif ? 'onglet is-actif' : 'onglet'}
              onClick={() => setParams(tl === typeDefaut ? {} : { type: tl }, { replace: true })}
            >
              {tl}
              <span className="onglet__score" style={{ background: couleurScore(s) }} aria-hidden="true" />
              <span className="num onglet__val">{fmtScore(s)}</span>
            </button>
          );
        })}
      </div>

      <div id="panneau-type" role="tabpanel" aria-labelledby={`onglet-${type}`}>
        <BlocType t={t} type={type} ponderations={meta.data?.ponderations ?? null} historique={c.historique_prix ?? []} />
      </div>

      <h2 className="section-titre">La commune</h2>
      <div className="fiche-grille fiche-grille--commune">
        <section className="panneau-blanc" aria-labelledby="titre-dpe">
          <h3 id="titre-dpe" className="bloc-titre">
            Performance énergétique des logements
          </h3>
          <p className="bloc-sous">
            {nombre(c.dpe?.nb_dpe_12m)} DPE réalisés sur 12 mois (ADEME). Classe A la plus sobre, G la plus énergivore.
          </p>
          <GraphiqueDpe dpe={c.dpe} />
          <dl className="mini-indic">
            <Indicateur label="Passoires (F et G)" valeur={pct(c.dpe?.part_passoires_pct)} />
            <Indicateur label="Consommation médiane" valeur={isNum(c.dpe?.conso_m2_mediane) ? `${nombre(c.dpe?.conso_m2_mediane)} kWh/m²/an` : '—'} />
            <Indicateur label="Construction médiane" valeur={isNum(c.dpe?.annee_construction_mediane) ? String(c.dpe?.annee_construction_mediane) : '—'} />
          </dl>
        </section>

        <div className="pile">
          <section className="panneau-blanc" aria-labelledby="titre-territoire">
            <h3 id="titre-territoire" className="bloc-titre">
              Territoire
            </h3>
            <dl className="mini-indic mini-indic--2">
              <Indicateur label="Croissance de la population" valeur={pctSigne(c.territoire?.croissance_pop_annuelle_pct)} detail="par an" />
              <Indicateur label="Niveau de vie médian" valeur={eur(c.territoire?.niveau_vie_median)} detail="par an et par unité de consommation" />
              <Indicateur label="Taux de pauvreté" valeur={pct0dec(c.territoire?.taux_pauvrete_pct)} />
              <Indicateur label="Logements vacants" valeur={pct(c.territoire?.taux_vacance_pct)} />
              <Indicateur label="Ménages locataires" valeur={pct0dec(c.territoire?.part_locataires_pct)} />
            </dl>
          </section>

          <section className="panneau-blanc" aria-labelledby="titre-transport">
            <h3 id="titre-transport" className="bloc-titre">
              Transport
            </h3>
            <dl className="mini-indic mini-indic--2">
              <Indicateur label="Gare la plus proche" valeur={c.transport?.gare_proche ?? '—'} detail={isNum(c.transport?.distance_gare_km) ? `à ${distance(c.transport?.distance_gare_km)} du centre` : undefined} />
              <Indicateur label="Gares à moins de 1,5 km" valeur={nombre(c.transport?.nb_gares_1500m)} />
            </dl>
          </section>

          <section className="panneau-blanc" aria-labelledby="titre-risques">
            <h3 id="titre-risques" className="bloc-titre">
              Risques naturels
            </h3>
            {c.risques === null || c.risques === undefined ? (
              <p className="texte-doux">Information indisponible.</p>
            ) : c.risques.length ? (
              <ul className="etiquettes">
                {c.risques.map((r) => (
                  <li key={r} className="etiquette etiquette--alerte">
                    <span aria-hidden="true">⚠</span> {r}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="texte-doux">Aucun risque naturel majeur recensé par Géorisques.</p>
            )}
          </section>
        </div>
      </div>

      <Opportunites code={c.code_insee} type={type} />
    </div>
  );
}
