import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// `npm run build` écrit dans app/frontend/dist, servi par FastAPI à la racine `/`.
// En développement, les appels relatifs `/api/...` sont relayés vers l'API FastAPI locale.
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    chunkSizeWarningLimit: 900,
  },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
});
