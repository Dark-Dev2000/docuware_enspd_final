/* Layout applicatif authentifié : Sidebar PC/tablette (>= 768px) + BottomNav
 * mobile (< 768px), en-tête utilisateur et zone de contenu (Outlet).
 * Couleurs institutionnelles ENSPD : primaire #00355F, accents #0F766E.
 * Jalon 2 : Explorateur + Dépôt & Indexation livrés.
 */

import { Outlet } from 'react-router-dom';
import Sidebar from './Sidebar.jsx';
import BottomNav from './BottomNav.jsx';
import { useAuth } from '../../context/AuthContext.jsx';

const LIBELLES_ROLES = {
  ETUDIANT: 'Étudiant',
  ENSEIGNANT: 'Enseignant',
  MODERATEUR: 'Modérateur',
  ADMINISTRATEUR: 'Administrateur',
};

export default function AppLayout() {
  const { utilisateur, deconnexion } = useAuth();

  return (
    <div className="min-h-screen">
      <Sidebar />
      <div className="flex min-h-screen flex-col md:pl-64">
        <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 backdrop-blur">
          <div className="flex items-center justify-between gap-3 px-4 py-3 md:px-8">
            <div className="md:hidden">
              <span className="text-base font-bold text-primaire">GED ENSPD</span>
            </div>
            <div className="hidden md:block">
              <p className="text-sm font-semibold text-slate-800">Espace documentaire</p>
              <p className="text-xs text-slate-500">Jalon 2 — Dépôt, Scan OCR &amp; Explorateur</p>
            </div>
            {utilisateur ? (
              <div className="flex items-center gap-3">
                <span className="hidden rounded-full bg-accent-pale px-3 py-1 text-xs font-semibold text-accent sm:inline">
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

        <main className="flex-1 px-4 pb-24 pt-6 md:px-8 md:pb-10">
          <Outlet />
        </main>
      </div>
      <BottomNav />
    </div>
  );
}
