/* Routage racine — GED ENSPD (Jalon 1 « Socle & Auth »).
 *
 * Routes publiques :
 *   /connexion       -> Connexion (2 onglets : Connexion / Inscription Étudiant-Enseignant)
 *   /verification    -> Écran de vérification e-mail (lien du back : ?token=…)
 *   /verifier-email  -> même écran (alias, valeur EMAIL_VERIFY_BASE_URL du .env.example)
 * Routes protégées (redirection vers Connexion si non authentifié) :
 *   /                -> Layout applicatif (Sidebar >= 768px, BottomNav < 768px) + Accueil
 *
 * AUCUNE autre route n'est appelée côté API : le contrat section 6 ne livre
 * au Jalon 1 que /auth/register, /auth/verify-email, /auth/login, /auth/refresh
 * et /auth/me.
 */

import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import EcranChargement from './components/common/EcranChargement.jsx';
import AppLayout from './components/layout/AppLayout.jsx';
import { useAuth } from './context/AuthContext.jsx';
import Accueil from './pages/Accueil.jsx';
import Connexion from './pages/Connexion.jsx';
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
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
