import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { useEffect } from 'react';
import { api, MOCK_MODE } from '../api/client';
import type { Meta } from '../api/types';
import { useApi } from '../hooks/useApi';
import { GITHUB_URL } from '../lib/constants';
import { date } from '../lib/format';

export function Logo() {
  return (
    <span className="logo">
      <svg className="logo__mark" viewBox="0 0 32 32" aria-hidden="true">
        <rect width="32" height="32" rx="8" fill="currentColor" />
        <circle cx="14" cy="14" r="7" fill="none" stroke="#fff" strokeWidth="2.6" />
        <path d="M19.2 19.2 25 25" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" />
        <path d="M10.5 16.5v-3l3.5-2.8 3.5 2.8v3" fill="none" stroke="#9fe0b0" strokeWidth="1.8" strokeLinejoin="round" />
      </svg>
      <span className="logo__texte">
        ImmoScope <span className="logo__ai">AI</span>
      </span>
    </span>
  );
}

function Fraicheur({ meta }: { meta: Meta | null }) {
  if (!meta) return null;
  const dvf = meta.sources.find((s) => s.id === 'dvf');
  const dpe = meta.sources.find((s) => s.id === 'dpe');
  const fin = (p?: string) => (p && p.includes('→') ? p.split('→')[1].trim() : null);
  return (
    <ul className="pied__fraicheur">
      <li>
        Version des données : <strong>{date(meta.date_version)}</strong>
      </li>
      {fin(dvf?.periode) && <li>Ventes DVF jusqu’au {date(fin(dvf?.periode))}</li>}
      {fin(dpe?.periode) && <li>DPE ADEME jusqu’au {date(fin(dpe?.periode))}</li>}
    </ul>
  );
}

export function Layout() {
  const { pathname } = useLocation();
  const meta = useApi('meta', api.meta);

  useEffect(() => {
    // Changement de page : retour en haut sans animation (le défilement doux est réservé aux ancres).
    window.scrollTo({ top: 0, left: 0, behavior: 'instant' as ScrollBehavior });
  }, [pathname]);

  const pleineHauteur = pathname.startsWith('/explorer');

  return (
    <div className={pleineHauteur ? 'app app--pleine' : 'app'}>
      <a className="lien-evitement" href="#contenu">
        Aller au contenu
      </a>
      <header className="nav">
        <div className="nav__inner">
          <NavLink to="/" className="nav__logo" aria-label="ImmoScope AI, accueil">
            <Logo />
          </NavLink>
          <nav aria-label="Navigation principale">
            <ul className="nav__liens">
              <li>
                <NavLink to="/" end>
                  Simulateur
                </NavLink>
              </li>
              <li>
                <NavLink to="/explorer">Explorer</NavLink>
              </li>
              <li>
                <NavLink to="/methode">Méthode</NavLink>
              </li>
              <li>
                <NavLink to="/article">Article</NavLink>
              </li>
            </ul>
          </nav>
          <div className="nav__droite">
            {MOCK_MODE && (
              <span className="tag-maquette" title="VITE_MOCK=1 : les données viennent de src/mocks/, pas de l'API">
                Données de maquette
              </span>
            )}
            <span className="nav__region">Île-de-France</span>
          </div>
        </div>
      </header>

      <main id="contenu" className="contenu">
        <Outlet />
      </main>

      {!pleineHauteur && (
        <footer className="pied">
          <div className="pied__inner">
            <div className="pied__bloc">
              <Logo />
              <p className="pied__texte">
                Projet d’étude Big Data. Données publiques ouvertes, aucun profil investisseur n’est enregistré.
              </p>
            </div>
            <div className="pied__bloc">
              {meta.data ? <Fraicheur meta={meta.data} /> : meta.error ? <p className="pied__texte">Fraîcheur des données indisponible.</p> : <p className="pied__texte">Chargement de la fraîcheur des données…</p>}
              <p className="pied__texte">
                Code source sur{' '}
                <a href={GITHUB_URL} target="_blank" rel="noreferrer">
                  GitHub (evanmse/immoscope-ai)
                </a>
              </p>
            </div>
          </div>
        </footer>
      )}
    </div>
  );
}
