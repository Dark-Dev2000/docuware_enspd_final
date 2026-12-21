/* Routage racine — GED ENSPD (Jalon 2 « Dépôt, Scan OCR & Explorateur »).
 *
 * Routes publiques :
 *   /connexion       -> Connexion (2 onglets : Connexion / Inscription Étudiant-Enseignant)
 *   /verification    -> Écran de vérification e-mail (lien du back : ?token=…)
 *   /verifier-email  -> même écran (alias, valeur EMAIL_VERIFY_BASE_URL du .env.example)
 * Routes protégées (redirection vers Connexion si non authentifié, même mécanique
 * RouteProtegee que le Jalon 1) :
 *   /              -> Layout applicatif (Sidebar >= 768px, BottomNav < 768px) + Accueil
 *   /explorateur   -> Explorateur (hiérarchie + compteurs + détail)
 *   /depot         -> Dépôt & Indexation (fichier / OCR / Markdown)
 *
 * Routes API consommées (Jalon 1 : 5 auth ; Jalon 2 : 8 routes) — AUCUNE route
 * des jalons 3/4 n'est appelée : /documents/search, /moderation/*, /admin/*,
 * /notifications/*, /annonces, /versions/{id}/decision sont ignorés.
 */

import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import EcranChargement from './components/common/EcranChargement.jsx';
import AppLayout from './components/layout/AppLayout.jsx';
import { useAuth } from './context/AuthContext.jsx';
import Accueil from './pages/Accueil.jsx';
import Connexion from './pages/Connexion.jsx';
import DepotIndexation from './pages/DepotIndexation.jsx';
import Explorateur from './pages/Explorateur.jsx';
import VerificationEmail from './pages/VerificationEmail.jsx';

/** Garde de routes protégées : redirige vers Connexion si non authentifié. */
function RouteProtegee({ children }) {
  const { estConnecte, chargement } = useAuth();
  const location = useLocation();
  if (chargement) {
    return <EcranChargement label="Restauration de la session…" />;
  }
  if (!estConnecte) {
    return <Navigate to="/connexion" replace state={{ de: location.pathname }} />;
  }
  return children;
}

/** Route publique déjà authentifiée : renvoie vers l'accueil. */
function RoutePublique({ children }) {
  const { estConnecte, chargement } = useAuth();
  if (chargement) {
    return <EcranChargement label="Chargement…" />;
  }
  if (estConnecte) {
    return <Navigate to="/" replace />;
  }
  return children;
}

export default function App() {
  return (
    <Routes>
      <Route
        path="/connexion"
        element={
          <RoutePublique>
            <Connexion />
          </RoutePublique>
        }
      />
      <Route path="/verification" element={<VerificationEmail />} />
      <Route path="/verifier-email" element={<VerificationEmail />} />
      <Route
        path="/"
        element={
          <RouteProtegee>
            <AppLayout />
          </RouteProtegee>
        }
      >
        <Route index element={<Accueil />} />
        <Route path="explorateur" element={<Explorateur />} />
        <Route path="depot" element={<DepotIndexation />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
