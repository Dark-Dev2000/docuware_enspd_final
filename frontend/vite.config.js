import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Front-end GED ENSPD — Jalon 1 « Socle & Auth ».
// Le proxy /api cible le backend FastAPI lancé par le docker-compose de la branche `back`
// (ou uvicorn en local). Aucune orchestration Docker n'appartient à cette branche.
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
