/* Layout applicatif authentifié : Sidebar PC/tablette (>= 768px) + BottomNav
 * mobile (< 768px), en-tête utilisateur et zone de contenu (Outlet).
 * Lot 1 (refonte-ui) : palette claire/sombre (variables CSS + Tailwind) et
 * animation d'entrée de page « .apparition » (300 ms, transform/opacity) —
 * <main> est re-clé par chemin pour rejouer l'entrée à chaque navigation.
 * Jalon 3 : cloche « Notifications » dans le bandeau supérieur mobile avec point
 * rouge du nombre de non-lues (le badge du compteur est partagé avec la Sidebar
 * via useNotifications : UN SEUL intervalle de polling pour tout le layout).
 */

import { Link, Outlet, useLocation } from 'react-router-dom';
import Sidebar from './Sidebar.jsx';
import BottomNav from './BottomNav.jsx';
import { useAuth } from '../../context/AuthContext.jsx';
import useNotifications from '../../hooks/useNotifications.js';

const LIBELLES_ROLES = {
  ETUDIANT: 'Étudiant',
  ENSEIGNANT: 'Enseignant',
  MODERATEUR: 'Modérateur',
  ADMINISTRATEUR: 'Administrateur',
};

/** Cloche mobile : accès Notifications avec point rouge si non-lues (>9 : « 9+ »). */
function ClocheNotifications({ nonLues }) {
  const etiquete = nonLues > 0 ? `Notifications (${nonLues} non lue${nonLues > 1 ? 's' : ''})` : 'Notifications';
  return (
    <Link
      to="/notifications"
      className="relative inline-flex items-center rounded-lg p-1.5 text-slate-500 transition hover:bg-slate-100"
      aria-label={etiquete}
    >
      <svg viewBox="0 0 20 20" className="h-6 w-6" fill="currentColor" aria-hidden="true">
        <path d="M10 2a1 1 0 0 1 1 1v1.05A5.5 5.5 0 0 1 15.5 9.5v3l1.2 2.1a1 1 0 0 1-.87 1.5H4.17a1 1 0 0 1-.87-1.5L4.5 12.5v-3A5.5 5.5 0 0 1 9 4.05V3a1 1 0 0 1 1-1Zm-2.4 15h4.8a2.4 2.4 0 0 1-4.8 0Z" />
      </svg>
      {nonLues > 0 ? (
        <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-600 px-1 text-[9px] font-bold leading-none text-white">
          {nonLues > 9 ? '9+' : nonLues}
        </span>
      ) : null}
    </Link>
  );
}

export default function AppLayout() {
  const { utilisateur, deconnexion } = useAuth();
  const { nonLues } = useNotifications();
  const location = useLocation();

  return (
    <div className="min-h-screen">
      <Sidebar />
      <div className="flex min-h-screen flex-col md:pl-64">
        <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 backdrop-blur">
          <div className="flex items-center justify-between gap-3 px-4 py-3 md:px-8">
            <div className="flex items-center gap-2 md:hidden">
              <span className="text-base font-bold text-primaire">GED ENSPD</span>
              <ClocheNotifications nonLues={nonLues} />
            </div>
            <div className="hidden md:block">
              <p className="text-sm font-semibold text-slate-800">Espace documentaire</p>
              <p className="text-xs text-slate-500">
                École Nationale Supérieure Polytechnique de Douala — Université de Douala
              </p>
            </div>
            {utilisateur ? (
              <div className="flex items-center gap-3">
                <span className="hidden rounded-full bg-accent-pale px-3 py-1 text-xs font-semibold text-amber-800 sm:inline">
                  {LIBELLES_ROLES[utilisateur.role] ?? utilisateur.role}
                </span>
                <span className="text-sm font-medium text-slate-700">
                  {`${utilisateur.prenom} ${utilisateur.nom}`}
                </span>
                <button
                  type="button"
                  onClick={deconnexion}
                  className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-600 transition hover:bg-slate-50"
                >
                  Déconnexion
                </button>
              </div>
            ) : null}
          </div>
        </header>

        {/* clé = chemin : rejoue l'animation d'apparition à chaque page.
            Respecte « réduire les animations » (double garde CSS). */}
        <main
          key={location.pathname}
          className="apparition flex-1 px-4 pb-24 pt-6 md:px-8 md:pb-10"
        >
          <Outlet />
        </main>
      </div>
      <BottomNav />
    </div>
  );
}
