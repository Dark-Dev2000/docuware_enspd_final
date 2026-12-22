/* BottomNav mobile (< 768px) — contrat ARCHITECTURE.md section 7 (MAX 5 items).
 * Jalon 3 : « Recherche » remplace le placeholder « Profil (Jalon 4) » ; « Validation »
 * (5e item) n'apparaît QUE pour MODERATEUR / ADMINISTRATEUR. Les notifications restent
 * accessibles via la cloche du bandeau supérieur (voir AppLayout).
 */

import { NavLink } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext.jsx';

const ONGLETS_BASE = [
  {
    label: 'Accueil',
    to: '/',
    end: true,
    icone: (
      <svg viewBox="0 0 20 20" className="h-6 w-6" fill="currentColor" aria-hidden="true">
        <path d="M10 2.5 3 8v9h5v-5h4v5h5V8l-7-5.5Z" />
      </svg>
    ),
  },
  {
    label: 'Explorateur',
    to: '/explorateur',
    icone: (
      <svg viewBox="0 0 20 20" className="h-6 w-6" fill="currentColor" aria-hidden="true">
        <path d="M4 4h12v3H4V4Zm0 4.5h8v3H4v-3Zm0 4.5h12v3H4v-3Z" />
      </svg>
    ),
  },
  {
    label: 'Dépôt',
    to: '/depot',
    icone: (
      <svg viewBox="0 0 20 20" className="h-6 w-6" fill="currentColor" aria-hidden="true">
        <path d="M10 3a1.5 1.5 0 0 1 1.5 1.5V8h3.5a1.5 1.5 0 1 1 0 3h-3.5v3.5a1.5 1.5 0 1 1-3 0V11H5a1.5 1.5 0 1 1 0-3h3.5V4.5A1.5 1.5 0 0 1 10 3Z" />
      </svg>
    ),
  },
  {
    label: 'Recherche',
    to: '/recherche',
    icone: (
      <svg viewBox="0 0 20 20" className="h-6 w-6" fill="currentColor" aria-hidden="true">
        <path d="M9 3a6 6 0 1 1 0 12A6 6 0 0 1 9 3Zm0 2a4 4 0 1 0 0 8 4 4 0 0 0 0-8Zm8.7 10.3-3.4-3.4a1 1 0 1 0-1.4 1.4l3.4 3.4a1 1 0 0 0 1.4-1.4Z" />
      </svg>
    ),
  },
];

const ONGLET_VALIDATION = {
  label: 'Validation',
  to: '/moderation',
  icone: (
    <svg viewBox="0 0 20 20" className="h-6 w-6" fill="currentColor" aria-hidden="true">
      <path d="M10 2a1 1 0 0 1 1 1v1.05A5.5 5.5 0 0 1 15.5 9.5v3l1.2 2.1a1 1 0 0 1-.87 1.5H4.17a1 1 0 0 1-.87-1.5L4.5 12.5v-3A5.5 5.5 0 0 1 9 4.05V3a1 1 0 0 1 1-1Zm-2.4 15h4.8a2.4 2.4 0 0 1-4.8 0Z" />
    </svg>
  ),
};

export default function BottomNav() {
  const { role } = useAuth();
  const estStaff = role === 'MODERATEUR' || role === 'ADMINISTRATEUR';
  const onglets = estStaff ? [...ONGLETS_BASE, ONGLET_VALIDATION] : ONGLETS_BASE;

  return (
    <nav
      className="fixed inset-x-0 bottom-0 z-30 border-t border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] md:hidden"
      aria-label="Navigation mobile"
    >
      <ul className={estStaff ? 'grid grid-cols-5' : 'grid grid-cols-4'}>
        {onglets.map((onglet) => (
          <li key={onglet.label}>
            <NavLink
              to={onglet.to}
              end={onglet.end}
              className={({ isActive }) =>
                `flex flex-col items-center gap-0.5 py-2 text-[11px] font-medium ${
                  isActive ? 'text-primaire' : 'text-slate-500'
                }`
              }
            >
              {onglet.icone}
              {onglet.label}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}
