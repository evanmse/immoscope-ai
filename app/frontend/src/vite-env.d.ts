/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** « 1 » : sert les données de src/mocks/ au lieu d'appeler l'API FastAPI. */
  readonly VITE_MOCK?: string;
  /** URL de tuiles Leaflet à la place d'OpenStreetMap (ex. CARTO light_all avec clé). */
  readonly VITE_TILES_URL?: string;
  readonly VITE_TILES_ATTRIBUTION?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
