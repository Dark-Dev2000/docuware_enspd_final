/* Routage racine — GED ENSPD (Jalon 4 « Admin, Alertes & Finitions »).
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
 *   /documents/:id   -> Aperçu & versions (tous rôles, visibilité serveur)     [Jalon 3+4]
 *   /notifications   -> Centre de notifications (tous rôles)                   [Jalon 3+4]
 *   /annonces        -> Publication d'annonces ciblées (ENSEIGNANT/MOD/ADMIN)  [Jalon 4]
 *   /admin           -> AdminDashboard (ADMINISTRATEUR uniquement)             [Jalon 4]
 *   /parametres      -> Paramètres d'affichage : thème clair/sombre/système +
 *                       « réduire les animations » (tous rôles)                [Lot 5]
 * Gardes de rôle côté client (même pattern que le Jalon 3) : tout autre rôle est
 * redirigé vers / avec un message « Accès réservé… » (le RBAC serveur reste le
 * contrôle final : 403 ACCES_REFUSE si l'API est appelée hors rôles). L'Administration
 * n'entre PAS dans la BottomNav : accès PC via la Sidebar, mobile via la carte
 * d'action rapide Accueil.
 *
 * Routes API consommées (Jalon 1 : 5 auth ; Jalon 2 : 8 routes ; Jalon 3 : 7 routes ;
 * Jalon 4 : 10 routes contrat : /admin/users, /admin/moderateurs + perimetre + {id},
 * /admin/journal, /admin/requetes + traiter, /moderation/requetes,
 * /moderation/avertissements, /documents/{id}/archive, /annonces).
 */

import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import EcranChargement from './components/common/EcranChargement.jsx';
import AppLayout from './components/layout/AppLayout.jsx';
import { useAuth } from './context/AuthContext.jsx';
import Accueil from './pages/Accueil.jsx';
import AdminDashboard from './pages/AdminDashboard.jsx';
import Annonces from './pages/Annonces.jsx';
import ApercuVersions from './pages/ApercuVersions.jsx';
import BannetteValidation from './pages/BannetteValidation.jsx';
import Connexion from './pages/Connexion.jsx';
import DepotIndexation from './pages/DepotIndexation.jsx';
import Explorateur from './pages/Explorateur.jsx';
import Notifications from './pages/Notifications.jsx';
import Parametres from './pages/Parametres.jsx';
import Recherche from './pages/Recherche.jsx';
import VerificationEmail from './pages/VerificationEmail.jsx';
import ReinitialisationMotDePasse from './pages/ReinitialisationMotDePasse.jsx';
import { MESSAGE_GARDE_ADMIN } from './utils/admin.js';
import { MESSAGE_GARDE_ANNONCES } from './utils/annonces.js';

const ROLES_MODERATION = ['MODERATEUR', 'ADMINISTRATEUR'];
const ROLES_ANNONCES = ['ENSEIGNANT', 'MODERATEUR', 'ADMINISTRATEUR'];
const ROLES_ADMIN = ['ADMINISTRATEUR'];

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
function RouteGardeeParRole({ roles, message, children }) {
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
  return <Navigate to="/" replace state={{ message: message ?? 'Accès réservé.' }} />;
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
      {/* M5c (revue 2026-12-24) : page consommée par le lien du mot de passe oublié */}
      <Route path="/reinitialisation" element={<ReinitialisationMotDePasse />} />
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
            <RouteGardeeParRole
              roles={ROLES_MODERATION}
              message="Accès réservé aux modérateurs."
            >
              <BannetteValidation />
            </RouteGardeeParRole>
          }
        />
        <Route
          path="annonces"
          element={
            <RouteGardeeParRole roles={ROLES_ANNONCES} message={MESSAGE_GARDE_ANNONCES}>
              <Annonces />
            </RouteGardeeParRole>
          }
        />
        <Route
          path="admin"
          element={
            <RouteGardeeParRole roles={ROLES_ADMIN} message={MESSAGE_GARDE_ADMIN}>
              <AdminDashboard />
            </RouteGardeeParRole>
          }
        />
        <Route path="documents/:id" element={<ApercuVersions />} />
        <Route path="notifications" element={<Notifications />} />
        {/* LOT 5 : préférences d'affichage — tous rôles (aucune garde) */}
        <Route path="parametres" element={<Parametres />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
