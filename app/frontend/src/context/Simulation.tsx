import { useCallback, useMemo, useRef, useState, type ReactNode } from 'react';
import { api } from '../api/client';
import type { ProfilInvestisseur, RecommandationsResponse } from '../api/types';
import { PROFIL_DEFAUT } from '../lib/constants';
import { SimulationCtx as Ctx } from './simulationCtx';

/**
 * État du simulateur gardé au niveau de l'application : en revenant d'une fiche commune,
 * le profil saisi et le classement restent affichés. Rien n'est stocké côté serveur.
 */
export function SimulationProvider({ children }: { children: ReactNode }) {
  const [profil, setProfil] = useState<ProfilInvestisseur>(PROFIL_DEFAUT);
  const [resultat, setResultat] = useState<RecommandationsResponse | null>(null);
  const [profilResultat, setProfilResultat] = useState<ProfilInvestisseur | null>(null);
  const [chargement, setChargement] = useState(false);
  const [erreur, setErreur] = useState<Error | null>(null);
  const [dejaLance, setDejaLance] = useState(false);
  const controleur = useRef<AbortController | null>(null);

  const lancer = useCallback(
    (p?: ProfilInvestisseur) => {
      const envoye = p ?? profil;
      controleur.current?.abort();
      const ctrl = new AbortController();
      controleur.current = ctrl;
      setDejaLance(true);
      setChargement(true);
      setErreur(null);
      api
        .recommandations(envoye, ctrl.signal)
        .then((r) => {
          if (ctrl.signal.aborted) return;
          setResultat(r);
          setProfilResultat(envoye);
        })
        .catch((e: unknown) => {
          if (ctrl.signal.aborted || (e instanceof DOMException && e.name === 'AbortError')) return;
          setErreur(e instanceof Error ? e : new Error(String(e)));
        })
        .finally(() => {
          if (!ctrl.signal.aborted) setChargement(false);
        });
    },
    [profil],
  );

  const value = useMemo(
    () => ({ profil, setProfil, resultat, profilResultat, chargement, erreur, lancer, dejaLance }),
    [profil, resultat, profilResultat, chargement, erreur, lancer, dejaLance],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
