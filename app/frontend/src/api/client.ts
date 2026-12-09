import type {
  CommuneDetail,
  CommunesResponse,
  Meta,
  OpportunitesResponse,
  ProfilInvestisseur,
  RecommandationsResponse,
  Stats,
  TypeLocal,
} from './types';

/** `VITE_MOCK=1` (ou `npm run dev:mock`) : les réponses viennent de src/mocks/, sans backend. */
export const MOCK_MODE = import.meta.env.VITE_MOCK === '1';

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

function messageFromBody(status: number, body: unknown): string {
  if (body && typeof body === 'object' && 'detail' in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) {
      const msgs = detail
        .map((d) => (d && typeof d === 'object' && 'msg' in d ? String((d as { msg: unknown }).msg) : null))
        .filter(Boolean);
      if (msgs.length) return msgs.join(' ; ');
    }
  }
  if (status === 404) return 'Ressource introuvable.';
  if (status >= 500) return "Le serveur de l'API a rencontré une erreur.";
  return `Requête refusée (code ${status}).`;
}

async function request<T>(method: 'GET' | 'POST', path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  if (MOCK_MODE) {
    const { mockRequest } = await import('../mocks');
    return (await mockRequest(method, path, body, signal)) as T;
  }

  let res: Response;
  try {
    res = await fetch(path, {
      method,
      signal,
      headers: body !== undefined ? { 'Content-Type': 'application/json', Accept: 'application/json' } : { Accept: 'application/json' },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') throw err;
    throw new ApiError(0, "Impossible de joindre l'API. Vérifiez que le serveur FastAPI est démarré.");
  }

  let payload: unknown = null;
  const text = await res.text();
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      if (!res.ok) throw new ApiError(res.status, messageFromBody(res.status, null));
      throw new ApiError(res.status, "Réponse de l'API illisible (JSON attendu).");
    }
  }
  if (!res.ok) throw new ApiError(res.status, messageFromBody(res.status, payload));
  return payload as T;
}

/* Les GET sont mis en cache le temps de la session (les données changent une fois par jour). */
const cache = new Map<string, Promise<unknown>>();

export function getCached<T>(path: string): Promise<T> {
  const hit = cache.get(path);
  if (hit) return hit as Promise<T>;
  const p = request<T>('GET', path).catch((err) => {
    cache.delete(path);
    throw err;
  });
  cache.set(path, p);
  return p;
}

export function invalidate(path: string) {
  cache.delete(path);
}

function qs(params: Record<string, string | number | null | undefined>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== null && v !== undefined && v !== '') sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : '';
}

export const paths = {
  meta: () => '/api/meta',
  stats: () => '/api/stats',
  communes: (p: { type_local?: TypeLocal; departement?: string | null; q?: string; limit?: number }) =>
    `/api/communes${qs({ type_local: p.type_local, departement: p.departement, q: p.q, limit: p.limit ?? 2000 })}`,
  commune: (code: string) => `/api/communes/${encodeURIComponent(code)}`,
  opportunites: (p: { code_insee: string; type_local?: TypeLocal; limit?: number }) =>
    `/api/opportunites${qs({ code_insee: p.code_insee, type_local: p.type_local, limit: p.limit ?? 20 })}`,
};

export const api = {
  meta: () => getCached<Meta>(paths.meta()),
  stats: () => getCached<Stats>(paths.stats()),
  communes: (p: Parameters<typeof paths.communes>[0]) => getCached<CommunesResponse>(paths.communes(p)),
  commune: (code: string) => getCached<CommuneDetail>(paths.commune(code)),
  opportunites: (p: Parameters<typeof paths.opportunites>[0]) => getCached<OpportunitesResponse>(paths.opportunites(p)),
  recommandations: (profil: ProfilInvestisseur, signal?: AbortSignal) =>
    request<RecommandationsResponse>('POST', '/api/recommandations', profil, signal),
};
