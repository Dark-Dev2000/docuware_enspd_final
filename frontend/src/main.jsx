import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import App from './App.jsx';
import { AuthProvider } from './context/AuthContext.jsx';
import { initialiserTheme } from './utils/theme.js';
import './index.css';

/* LOT 1 (refonte-ui) : le thème est déjà posé AVANT le premier affichage par le
 * script inline de index.html (aucun flash). initialiserTheme() refait la même
 * application (idempotent) et installe le suivi À CHAUD :
 *   - prefers-color-scheme quand la préférence vaut « systeme » ;
 *   - préférences modifiées depuis un autre onglet (storage event, lot 5).
 */
initialiserTheme(
  document,
  window.localStorage,
  window.matchMedia('(prefers-color-scheme: dark)'),
  // LOT 5 : l'événement « storage » est émis sur le WINDOW (correctif du
  // défaut du lot 1 — voir theme.js) ; synchronisation inter-onglets.
  window,
);

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <App />
      </AuthProvider>
    </BrowserRouter>
  </React.StrictMode>
);

// PWA : le service worker est enregistré uniquement en production (build).
if ('serviceWorker' in navigator && import.meta.env.PROD) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => {
      /* l'application reste fonctionnelle sans service worker */
    });
  });
}
