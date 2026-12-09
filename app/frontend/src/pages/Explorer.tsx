import { useMemo, useState, type KeyboardEvent } from 'react';
import { CircleMarker, Tooltip } from 'react-leaflet';
import { Link, useSearchParams } from 'react-router-dom';
import { api, paths } from '../api/client';
import type { CommuneResume, TypeLocal } from '../api/types';
import { Cadrage, CarteBase, SuiviTaille, VolerVers } from '../components/CarteBase';
import { Jauge, LegendeScore } from '../components/scores';
import { BadgeFiabilite, Chargement, Erreur, Segmente } from '../components/ui';
import { useApi } from '../hooks/useApi';
import { DEPARTEMENTS, TYPES_LOCAL, nomDepartement } from '../lib/constants';
import { eurM2, isNum, loyerM2, nombre, normalise, pct, score as fmtScore } from '../lib/format';
import { classeScore, couleurScore } from '../lib/score';

function Recherche({ items, onChoisir }: { items: CommuneResume[]; onChoisir: (c: CommuneResume) => void }) {
  const [q, setQ] = useState('');
  const [ouvert, setOuvert] = useState(false);
  const [actif, setActif] = useState(0);
  const suggestions = useMemo(() => {
    const n = normalise(q);
    if (!n) return [];
    return items
      .filter((c) => normalise(c.nom_commune).includes(n) || c.code_insee.startsWith(n))
      .sort((a, b) => Number(normalise(b.nom_commune).startsWith(n)) - Number(normalise(a.nom_commune).startsWith(n)) || a.nom_commune.localeCompare(b.nom_commune, 'fr'))
      .slice(0, 8);
  }, [q, items]);

  const choisir = (c: CommuneResume) => {
    onChoisir(c);
    setQ(c.nom_commune);
    setOuvert(false);
  };

  const clavier = (e: KeyboardEvent<HTMLInputElement>) => {
    if (!suggestions.length) return;
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setOuvert(true);
      setActif((a) => (a + 1) % suggestions.length);
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActif((a) => (a - 1 + suggestions.length) % suggestions.length);
    } else if (e.key === 'Enter') {
      e.preventDefault();
      choisir(suggestions[Math.min(actif, suggestions.length - 1)]);
    } else if (e.key === 'Escape') {
      setOuvert(false);
    }
  };

  const montrer = ouvert && q.trim().length > 0;

  return (
    <div className="recherche">
      <label htmlFor="recherche-commune" className="sr-only">
        Rechercher une commune
      </label>
      <svg className="recherche__icone" viewBox="0 0 16 16" aria-hidden="true">
        <circle cx="7" cy="7" r="4.5" fill="none" stroke="currentColor" strokeWidth="1.6" />
        <path d="m10.5 10.5 3 3" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
      </svg>
      <input
        id="recherche-commune"
        type="search"
        className="recherche__input"
        placeholder="Rechercher une commune"
        autoComplete="off"
        role="combobox"
        aria-expanded={montrer}
        aria-controls="suggestions-communes"
        aria-autocomplete="list"
        aria-activedescendant={montrer && suggestions[actif] ? `sugg-${suggestions[actif].code_insee}` : undefined}
        value={q}
        onChange={(e) => {
          setQ(e.target.value);
          setActif(0);
          setOuvert(true);
        }}
        onFocus={() => setOuvert(true)}
        onBlur={() => setTimeout(() => setOuvert(false), 150)}
        onKeyDown={clavier}
      />
      {montrer && (
        <ul id="suggestions-communes" className="recherche__liste" role="listbox">
          {suggestions.length === 0 && <li className="recherche__vide">Aucune commune trouvée dans cette sélection.</li>}
          {suggestions.map((c, i) => (
            <li
              key={c.code_insee}
              id={`sugg-${c.code_insee}`}
              role="option"
              aria-selected={i === actif}
              className={i === actif ? 'recherche__opt is-actif' : 'recherche__opt'}
              onMouseDown={(e) => {
                e.preventDefault();
                choisir(c);
              }}
              onMouseEnter={() => setActif(i)}
            >
              <span>{c.nom_commune}</span>
              <span className="recherche__meta num">{c.code_departement}</span>
              <span className="recherche__score num" style={{ background: classeScore(c.immoscore).fond, color: classeScore(c.immoscore).texte }} aria-label={`ImmoScore ${fmtScore(c.immoscore)}`}>
                {fmtScore(c.immoscore)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Panneau({
  c,
  rang,
  nbNotes,
  onFermer,
}: {
  c: CommuneResume;
  rang: number | null;
  nbNotes: number;
  onFermer: () => void;
}) {
  return (
    <aside className="panneau" aria-labelledby="panneau-titre">
      <button type="button" className="panneau__fermer" onClick={onFermer} aria-label="Fermer le panneau">
        <svg viewBox="0 0 16 16" aria-hidden="true">
          <path d="m4 4 8 8M12 4l-8 8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
        </svg>
      </button>
      <p className="panneau__dep">
        {nomDepartement(c.code_departement)} ({c.code_departement})
      </p>
      <h2 id="panneau-titre" className="panneau__titre">
        {c.nom_commune}
      </h2>
      <div className="panneau__score">
        <Jauge valeur={c.immoscore} taille={160} />
        <div className="panneau__score-txt">
          <p className="panneau__type">ImmoScore {c.type_local === 'Appartement' ? 'appartements' : 'maisons'}</p>
          <BadgeFiabilite fiabilite={c.fiabilite} />
          {rang !== null && (
            <p className="texte-doux num">
              {rang === 1 ? '1re' : `${rang}e`} sur {nombre(nbNotes)} communes notées dans cette sélection
            </p>
          )}
        </div>
      </div>
      {!isNum(c.immoscore) && (
        <p className="panneau__note">Données insuffisantes pour calculer l’ImmoScore : il manque le prix ou le loyer de référence.</p>
      )}
      <dl className="panneau__chiffres">
        <div>
          <dt>Prix médian</dt>
          <dd className="num">{eurM2(c.prix_m2_median)}</dd>
        </div>
        <div>
          <dt>Loyer médian</dt>
          <dd className="num">{loyerM2(c.loyer_m2)}</dd>
        </div>
        <div>
          <dt>Rendement brut</dt>
          <dd className="num">{pct(c.rendement_brut_pct)}</dd>
        </div>
        <div>
          <dt>Ventes sur 12 mois</dt>
          <dd className="num">{nombre(c.nb_ventes_12m)}</dd>
        </div>
      </dl>
      <Link className="btn btn--primaire" to={`/commune/${c.code_insee}?type=${encodeURIComponent(c.type_local)}`}>
        Ouvrir la fiche complète
      </Link>
    </aside>
  );
}

export default function Explorer() {
  const [params, setParams] = useSearchParams();
  const type: TypeLocal = params.get('type') === 'Maison' ? 'Maison' : 'Appartement';
  const dep = params.get('dep') ?? '';
  const selection = params.get('c');

  const maj = (modifs: Record<string, string | null>) => {
    const n = new URLSearchParams(params);
    for (const [k, v] of Object.entries(modifs)) {
      if (v) n.set(k, v);
      else n.delete(k);
    }
    setParams(n, { replace: true });
  };

  const requete = { type_local: type, departement: dep || null };
  const communes = useApi(paths.communes(requete), () => api.communes(requete));
  const items = useMemo(() => communes.data?.items ?? [], [communes.data]);
  const avecCoord = useMemo(() => items.filter((c) => isNum(c.latitude) && isNum(c.longitude)), [items]);
  const notes = useMemo(() => [...items].filter((c) => isNum(c.immoscore)).sort((a, b) => (b.immoscore ?? 0) - (a.immoscore ?? 0)), [items]);
  const sel = items.find((c) => c.code_insee === selection) ?? null;
  const rang = sel && isNum(sel.immoscore) ? notes.findIndex((c) => c.code_insee === sel.code_insee) + 1 : null;
  const [cible, setCible] = useState<[number, number] | null>(null);

  const choisir = (c: CommuneResume, voler: boolean) => {
    maj({ c: c.code_insee });
    if (voler && isNum(c.latitude) && isNum(c.longitude)) setCible([c.latitude, c.longitude]);
  };

  // Cadrage sur la sélection courante (toute l'IDF ou un département), sans tenir compte de la commune choisie.
  const cadrage = useMemo(() => avecCoord.map((c) => [c.latitude as number, c.longitude as number] as [number, number]), [avecCoord]);

  // Les communes non notées sont dessinées d'abord, les mieux notées au-dessus.
  const ordonnees = useMemo(
    () => [...avecCoord].sort((a, b) => (a.immoscore ?? -1) - (b.immoscore ?? -1)),
    [avecCoord],
  );

  return (
    <div className={sel ? 'explorer avec-panneau' : 'explorer'}>
      <div className="explorer__carte">
        <CarteBase preferCanvas molette className="carte--pleine" positionZoom="topright">
          <SuiviTaille dep={!!sel} />
          <Cadrage points={cadrage} maxZoom={11} margeGauche={360} />
          <VolerVers cible={cible} zoom={11} />
          {ordonnees.map((c) => {
            const estSel = c.code_insee === selection;
            const nul = !isNum(c.immoscore);
            return (
              <CircleMarker
                key={`${c.code_insee}-${c.type_local}`}
                center={[c.latitude as number, c.longitude as number]}
                radius={estSel ? 11 : 7}
                pathOptions={
                  nul
                    ? // Sans score : rond blanc cerclé de gris, lisible sur le fond de carte gris.
                      { color: estSel ? '#1a2130' : '#6b7383', weight: estSel ? 3 : 2, fillColor: '#ffffff', fillOpacity: 1 }
                    : {
                        color: estSel ? '#1a2130' : '#ffffff',
                        weight: estSel ? 3 : 1.5,
                        fillColor: couleurScore(c.immoscore),
                        fillOpacity: 0.95,
                      }
                }
                eventHandlers={{ click: () => choisir(c, false) }}
              >
                <Tooltip direction="top" offset={[0, -6]}>
                  <strong>{c.nom_commune}</strong>
                  <br />
                  {nul ? 'Données insuffisantes' : `ImmoScore ${fmtScore(c.immoscore)}`}
                </Tooltip>
              </CircleMarker>
            );
          })}
        </CarteBase>

        <div className="explorer__outils">
          <h1 className="explorer__titre">Explorer les communes</h1>
          <div className="explorer__filtres">
            <Segmente
              name="type-explorer"
              label="Type de bien"
              taille="s"
              value={type}
              onChange={(v) => maj({ type: v === 'Appartement' ? null : v })}
              options={TYPES_LOCAL.map((t) => ({ value: t, label: t }))}
            />
            <label className="sr-only" htmlFor="filtre-dep">
              Département
            </label>
            <select id="filtre-dep" className="select" value={dep} onChange={(e) => maj({ dep: e.target.value || null, c: null })}>
              <option value="">Tous les départements</option>
              {DEPARTEMENTS.map((d) => (
                <option key={d.code} value={d.code}>
                  {d.code} {d.nom}
                </option>
              ))}
            </select>
          </div>
          <Recherche items={items} onChoisir={(c) => choisir(c, true)} />
          <div className="explorer__statut" aria-live="polite">
            {communes.loading && <Chargement compact label="Chargement des communes…" />}
            {communes.error && <Erreur compact error={communes.error} titre="Communes indisponibles." onRetry={communes.reload} />}
            {communes.data && (
              <p className="texte-doux num">
                {nombre(avecCoord.length)} communes affichées, dont {nombre(avecCoord.length - avecCoord.filter((c) => isNum(c.immoscore)).length)} sans score.
              </p>
            )}
          </div>
        </div>

        <div className="explorer__legende">
          <LegendeScore titre={`ImmoScore ${type === 'Appartement' ? 'appartements' : 'maisons'}`} />
        </div>
      </div>

      {sel && <Panneau c={sel} rang={rang} nbNotes={notes.length} onFermer={() => maj({ c: null })} />}
    </div>
  );
}
