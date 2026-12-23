import { lazy, Suspense } from 'react';
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { Layout } from './components/Layout';
import { Chargement } from './components/ui';
import { SimulationProvider } from './context/Simulation';
import Simulateur from './pages/Simulateur';
import NonTrouve from './pages/NonTrouve';

// Les pages secondaires sont chargées à la demande pour alléger le premier affichage.
const Explorer = lazy(() => import('./pages/Explorer'));
const Commune = lazy(() => import('./pages/Commune'));
const Methode = lazy(() => import('./pages/Methode'));
const Article = lazy(() => import('./pages/Article'));

export default function App() {
  return (
    <BrowserRouter>
      <SimulationProvider>
        <Suspense fallback={<div className="page"><Chargement label="Chargement de la page…" /></div>}>
          <Routes>
            <Route element={<Layout />}>
              <Route index element={<Simulateur />} />
              <Route path="explorer" element={<Explorer />} />
              <Route path="commune/:code" element={<Commune />} />
              <Route path="methode" element={<Methode />} />
              <Route path="article" element={<Article />} />
              <Route path="*" element={<NonTrouve />} />
            </Route>
          </Routes>
        </Suspense>
      </SimulationProvider>
    </BrowserRouter>
  );
}
