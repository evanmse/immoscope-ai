import { useCallback, useEffect, useState } from 'react';

export interface ApiState<T> {
  data: T | null;
  error: Error | null;
  loading: boolean;
  reload: () => void;
}

/**
 * Charge une ressource à partir d'une fonction qui renvoie une promesse.
 * `key` identifie la requête : quand il change, la ressource est rechargée ; `null` suspend le chargement.
 */
export function useApi<T>(key: string | null, fetcher: () => Promise<T>): ApiState<T> {
  const [state, setState] = useState<{ data: T | null; error: Error | null; loading: boolean; key: string | null }>({
    data: null,
    error: null,
    loading: key !== null,
    key,
  });
  const [tick, setTick] = useState(0);

  useEffect(() => {
    if (key === null) return;
    let vivant = true;
    setState((s) => ({ data: s.key === key ? s.data : null, error: null, loading: true, key }));
    fetcher()
      .then((data) => vivant && setState({ data, error: null, loading: false, key }))
      .catch((error: unknown) => {
        if (!vivant) return;
        const err = error instanceof Error ? error : new Error(String(error));
        setState({ data: null, error: err, loading: false, key });
      });
    return () => {
      vivant = false;
    };
    // fetcher est recréé à chaque rendu : seule la clé pilote le rechargement.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, tick]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  const courant = state.key === key;
  return {
    data: courant ? state.data : null,
    error: courant ? state.error : null,
    loading: key !== null && (!courant || state.loading),
    reload,
  };
}
