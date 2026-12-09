import { createContext, useContext, type Dispatch, type SetStateAction } from 'react';
import type { ProfilInvestisseur, RecommandationsResponse } from '../api/types';

export interface SimulationState {
  profil: ProfilInvestisseur;
  setProfil: Dispatch<SetStateAction<ProfilInvestisseur>>;
  resultat: RecommandationsResponse | null;
  /** Profil effectivement envoyé pour le résultat affiché. */
  profilResultat: ProfilInvestisseur | null;
  chargement: boolean;
  erreur: Error | null;
  lancer: (p?: ProfilInvestisseur) => void;
  dejaLance: boolean;
}

export const SimulationCtx = createContext<SimulationState | null>(null);

export function useSimulation(): SimulationState {
  const v = useContext(SimulationCtx);
  if (!v) throw new Error('useSimulation doit être utilisé dans SimulationProvider');
  return v;
}
