/* Routage racine — GED ENSPD (Jalon 3 « Modération, Versions & Recherche »).
 *
 * Routes publiques :
 *   /connexion       -> Connexion (2 onglets : Connexion / Inscription Étudiant-Enseignant)
 *   /verification    -> Écran de vérification e-mail (lien du back : ?token=…)
 *   /verifier-email  -> même écran (alias, valeur EMAIL_VERIFY_BASE_URL du .env.example)
 * Routes protégées (redirection vers Connexion si non authentifié, même mécanique
 * RouteProtegee que le Jalon 1) :
 *   /                -> Layout applicatif (Sidebar >= 768px, BottomNav < 768px) + Accueil
 *   /explorateur     -> Explorateur (hiérarchie + compteurs + détail)          [Jalon 2]
 *   /depot           -> Dépôt & Indexation (fichier / OCR / Markdown)          [Jalon 2]
 *   /recherche       -> Recherche plein texte multicritère (tous rôles)        [Jalon 3]
 *   /moderation      -> Bannette de validation (MODERATEUR/ADMINISTRATEUR)     [Jalon 3]
 *   /documents/:id   -> Aperçu & versions (tous rôles, visibilité serveur)     [Jalon 3]
 *   /notifications   -> Centre de notifications (tous rôles)                   [Jalon 3]
 * Route /moderation : garde de rôle côté client — tout autre rôle est redirigé vers /
 * avec le message « Accès réservé aux modérateurs. » (le RBAC serveur reste le
 * contrôle final : 403 ACCES_REFUSE si l'API est appelée hors rôles).
 *
 * Routes API consommées (Jalon 1 : 5 auth ; Jalon 2 : 8 routes ; Jalon 3 : 7 routes)
 * — AUCUNE route du Jalon 4 n'est appelée : /moderation/requetes,
 * /moderation/avertissements, /admin/*, /documents/{id}/archive et /annonces sont ignorés.
 */

import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import EcranChargement from './components/common/EcranChargement.jsx';
import AppLayout from './components/layout/AppLayout.jsx';
import { useAuth } from './context/AuthContext.jsx';
import Accueil from './pages/Accueil.jsx';
import ApercuVersions from './pages/ApercuVersions.jsx';
import BannetteValidation from './pages/BannetteValidation.jsx';
import Connexion from './pages/Connexion.jsx';
import DepotIndexation from './pages/DepotIndexation.jsx';
import Explorateur from './pages/Explorateur.jsx';
import Notifications from './pages/Notifications.jsx';
import Recherche from './pages/Recherche.jsx';
import VerificationEmail from './pages/VerificationEmail.jsx';

const ROLES_MODERATION = ['MODERATEUR', 'ADMINISTRATEUR'];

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

/** Garde de rôle : redirige vers l'accueil avec un message si le rôle ne suffit pas. */
function RouteGardeeParRole({ roles, children }) {
  const { estConnecte, chargement, role } = useAuth();
  const location = useLocation();
  if (chargement) {
    return <EcranChargement label="Restauration de la session…" />;
  }
  if (!estConnecte) {
    return <Navigate to="/connexion" replace state={{ de: location.pathname }} />;
  }
  if (role && roles.includes(role)) {
    return children;
  }
  return <Navigate to="/" replace state={{ message: 'Accès réservé aux modérateurs.' }} />;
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
        <Route path="recherche" element={<Recherche />} />
        <Route
          path="moderation"
          element={
            <RouteGardeeParRole roles={ROLES_MODERATION}>
              <BannetteValidation />
            </RouteGardeeParRole>
          }
        />
        <Route path="documents/:id" element={<ApercuVersions />} />
        <Route path="notifications" element={<Notifications />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
