import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Front-end GED ENSPD (React 18 + Vite + Tailwind — PWA).
// Le proxy /api cible le backend FastAPI : uvicorn en local ou le docker-compose
// (service `backend` sur :8000). Le service compose `frontend` (nginx :8080) utilise
// son propre proxy (frontend/nginx.conf), ce fichier ne sert qu'au mode dev.
export default defineConfig({
  plugins: [react()],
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
