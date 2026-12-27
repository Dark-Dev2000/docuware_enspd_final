/* Sidebar PC / tablette (>= 768px) — contrat ARCHITECTURE.md section 7.
 * Jalon 4 : « Administration » -> /admin visible UNIQUEMENT pour ADMINISTRATEUR (garde
 * de rôle, comme Bannette pour MOD/ADMIN) ; « Annonces » -> /annonces à côté de
 * Dépôt, conditionnée aux rôles ENSEIGNANT/MODERATEUR/ADMINISTRATEUR ; « Bannette de
 * validation » et « Recherche » sont des NavLink actifs ; « Notifications » porte le
 * badge du nombre de non-lues (hook partagé useNotifications, un seul intervalle).
 */

import { NavLink } from 'react-router-dom';
import Logo from '../common/Logo.jsx';
import { useAuth } from '../../context/AuthContext.jsx';
import useNotifications from '../../hooks/useNotifications.js';

const LIBELLES_ROLES = {
  ETUDIANT: 'Étudiant',
  ENSEIGNANT: 'Enseignant',
  MODERATEUR: 'Modérateur',
  ADMINISTRATEUR: 'Administrateur',
};

const CLASSES_LIEN = ({ isActive }) =>
  `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
    isActive
      ? 'lien-actif-uv bg-sur-primaire/15 text-sur-primaire'
      : 'text-sur-primaire/80 hover:bg-sur-primaire/10'
  }`;

export default function Sidebar() {
  const { utilisateur, role, deconnexion } = useAuth();
  const { nonLues } = useNotifications();
  const estStaff = role === 'MODERATEUR' || role === 'ADMINISTRATEUR';
  const estAdmin = role === 'ADMINISTRATEUR';
  const peutPublierAnnonce = ['ENSEIGNANT', 'MODERATEUR', 'ADMINISTRATEUR'].includes(role);

  return (
    <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col bg-primaire-profond text-sur-primaire md:flex">
      <div className="px-5 py-6">
        <Logo variante="clair" taille="md" />
      </div>

      <nav className="flex-1 space-y-1 px-3" aria-label="Navigation principale">
        <NavLink
          to="/"
          end
          className={({ isActive }) =>
            `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
              isActive
                ? 'lien-actif-uv bg-sur-primaire/15 text-sur-primaire'
                : 'text-sur-primaire/80 hover:bg-sur-primaire/10'
            }`
          }
        >
          <svg viewBox="0 0 20 20" className="h-5 w-5" fill="currentColor" aria-hidden="true">
            <path d="M10 2.5 3 8v9h5v-5h4v5h5V8l-7-5.5Z" />
          </svg>
          Accueil
        </NavLink>

        <NavLink to="/explorateur" className={CLASSES_LIEN}>
          <svg viewBox="0 0 20 20" className="h-5 w-5" fill="currentColor" aria-hidden="true">
            <path d="M4 4h12v3H4V4Zm0 4.5h8v3H4v-3Zm0 4.5h12v3H4v-3Z" />
          </svg>
          Explorateur
        </NavLink>

        <NavLink to="/depot" className={CLASSES_LIEN}>
          <svg viewBox="0 0 20 20" className="h-5 w-5" fill="currentColor" aria-hidden="true">
            <path d="M10 3a1.5 1.5 0 0 1 1.5 1.5V8h3.5a1.5 1.5 0 1 1 0 3h-3.5v3.5a1.5 1.5 0 1 1-3 0V11H5a1.5 1.5 0 1 1 0-3h3.5V4.5A1.5 1.5 0 0 1 10 3Z" />
          </svg>
          Dépôt &amp; Indexation
        </NavLink>

        {peutPublierAnnonce ? (
          <NavLink to="/annonces" className={CLASSES_LIEN}>
            <svg viewBox="0 0 20 20" className="h-5 w-5" fill="currentColor" aria-hidden="true">
              <path d="M17 4 3 8.5v3L7 12.8l.9 3.6a1 1 0 0 0 1.94-.48l-.75-3 7.91 2.55A1 1 0 0 0 18.3 15V5a1 1 0 0 0-1.3-.95Z" />
            </svg>
            Annonces
          </NavLink>
        ) : null}

        <NavLink to="/recherche" className={CLASSES_LIEN}>
          <svg viewBox="0 0 20 20" className="h-5 w-5" fill="currentColor" aria-hidden="true">
            <path d="M9 3a6 6 0 1 1 0 12A6 6 0 0 1 9 3Zm0 2a4 4 0 1 0 0 8 4 4 0 0 0 0-8Zm8.7 10.3-3.4-3.4a1 1 0 1 0-1.4 1.4l3.4 3.4a1 1 0 0 0 1.4-1.4Z" />
          </svg>
          Recherche
        </NavLink>

        {estStaff ? (
          <NavLink to="/moderation" className={CLASSES_LIEN}>
            <svg viewBox="0 0 20 20" className="h-5 w-5" fill="currentColor" aria-hidden="true">
              <path d="M10 2a1 1 0 0 1 1 1v1.05A5.5 5.5 0 0 1 15.5 9.5v3l1.2 2.1a1 1 0 0 1-.87 1.5H4.17a1 1 0 0 1-.87-1.5L4.5 12.5v-3A5.5 5.5 0 0 1 9 4.05V3a1 1 0 0 1 1-1Zm-2.4 15h4.8a2.4 2.4 0 0 1-4.8 0Z" />
            </svg>
            Bannette de validation
          </NavLink>
        ) : null}

        <NavLink to="/notifications" className={CLASSES_LIEN}>
          <svg viewBox="0 0 20 20" className="h-5 w-5" fill="currentColor" aria-hidden="true">
            <path d="M4 5a1 1 0 0 1 1-1h10a1 1 0 0 1 0 2H5a1 1 0 0 1-1-1Zm0 4a1 1 0 0 1 1-1h10a1 1 0 0 1 0 2H5a1 1 0 0 1-1-1Zm1 3a1 1 0 0 0 0 2h6a1 1 0 0 0 0-2H5Z" />
          </svg>
          <span className="flex-1">Notifications</span>
          {nonLues > 0 ? (
            <span
              className="rounded-full bg-accent px-1.5 py-0.5 text-[10px] font-bold text-sur-accent"
              aria-label={`${nonLues} notification${nonLues > 1 ? 's' : ''} non lue${nonLues > 1 ? 's' : ''}`}
            >
              {nonLues > 9 ? '9+' : nonLues}
            </span>
          ) : null}
        </NavLink>

        {estAdmin ? (
          <NavLink to="/admin" className={CLASSES_LIEN}>
            <svg viewBox="0 0 20 20" className="h-5 w-5" fill="currentColor" aria-hidden="true">
              <path d="M10 2 3 5v5c0 4 3 6.8 7 8 4-1.2 7-4 7-8V5l-7-3Zm0 2.1 5 2.1v3.9c0 3-2.1 5.2-5 6.2-2.9-1-5-3.2-5-6.2V6.2l5-2.1Z" />
            </svg>
            Administration
          </NavLink>
        ) : null}

        {/* LOT 5 : préférences d'affichage — tous rôles, en fin de navigation */}
        <NavLink to="/parametres" className={CLASSES_LIEN}>
          <svg viewBox="0 0 20 20" className="h-5 w-5" fill="currentColor" aria-hidden="true">
            <path d="M4 5h3.6a2.5 2.5 0 0 1 4.8 0H16a1 1 0 1 1 0 2h-3.6a2.5 2.5 0 0 1-4.8 0H4a1 1 0 1 1 0-2Zm0 8h1a2.5 2.5 0 0 1 4.8 0H16a1 1 0 1 1 0 2h-6.2a2.5 2.5 0 0 1-4.8 0H4a1 1 0 1 1 0-2Z" />
          </svg>
          Paramètres
        </NavLink>
      </nav>

      <div className="border-t border-sur-primaire/10 px-5 py-4">
        {utilisateur ? (
          <>
            <p className="text-sm font-semibold">{`${utilisateur.prenom} ${utilisateur.nom}`}</p>
            <p className="mt-0.5 text-xs text-sur-primaire/70">
              {LIBELLES_ROLES[utilisateur.role] ?? utilisateur.role} — {utilisateur.matricule}
            </p>
            <button
              type="button"
              onClick={deconnexion}
              className="mt-3 w-full rounded-lg border border-sur-primaire/25 px-3 py-2 text-xs font-semibold text-sur-primaire/90 transition hover:bg-sur-primaire/10"
            >
              Se déconnecter
            </button>
          </>
        ) : null}
      </div>
    </aside>
  );
}
