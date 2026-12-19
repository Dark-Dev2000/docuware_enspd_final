/* BottomNav mobile (< 768px) — contrat ARCHITECTURE.md section 7.
 * Placeholder du Jalon 1 : seul « Accueil » est navigable ; les autres entrées
 * (Explorateur, Dépôt, Profil) annoncent les jalons suivants sans inventer de route.
 */

import { NavLink } from 'react-router-dom';

const ONGLETS = [
  {
    label: 'Accueil',
    to: '/',
    actif: true,
    icone: (
      <svg viewBox="0 0 20 20" className="h-6 w-6" fill="currentColor" aria-hidden="true">
        <path d="M10 2.5 3 8v9h5v-5h4v5h5V8l-7-5.5Z" />
      </svg>
    ),
  },
  {
    label: 'Explorateur',
    aVenir: 'Jalon 2',
    icone: (
      <svg viewBox="0 0 20 20" className="h-6 w-6" fill="currentColor" aria-hidden="true">
        <path d="M4 4h12v3H4V4Zm0 4.5h8v3H4v-3Zm0 4.5h12v3H4v-3Z" />
      </svg>
    ),
  },
  {
    label: 'Dépôt',
    aVenir: 'Jalon 2',
    icone: (
      <svg viewBox="0 0 20 20" className="h-6 w-6" fill="currentColor" aria-hidden="true">
        <path d="M10 3a1.5 1.5 0 0 1 1.5 1.5V8h3.5a1.5 1.5 0 1 1 0 3h-3.5v3.5a1.5 1.5 0 1 1-3 0V11H5a1.5 1.5 0 1 1 0-3h3.5V4.5A1.5 1.5 0 0 1 10 3Z" />
      </svg>
    ),
  },
  {
    label: 'Profil',
    aVenir: 'Jalon 4',
    icone: (
      <svg viewBox="0 0 20 20" className="h-6 w-6" fill="currentColor" aria-hidden="true">
        <path d="M10 3a3.5 3.5 0 1 1 0 7 3.5 3.5 0 0 1 0-7Zm-7 14a7 7 0 0 1 14 0v1H3v-1Z" />
      </svg>
    ),
  },
];

export default function BottomNav() {
  return (
    <nav
      className="fixed inset-x-0 bottom-0 z-30 border-t border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] md:hidden"
      aria-label="Navigation mobile"
    >
      <ul className="grid grid-cols-4">
        {ONGLETS.map((onglet) => (
          <li key={onglet.label}>
            {onglet.actif ? (
              <NavLink
                to={onglet.to}
                end
                className={({ isActive }) =>
                  `flex flex-col items-center gap-0.5 py-2 text-[11px] font-medium ${
                    isActive ? 'text-primaire' : 'text-slate-500'
                  }`
                }
              >
                {onglet.icone}
                {onglet.label}
              </NavLink>
            ) : (
              <span
                className="flex flex-col items-center gap-0.5 py-2 text-[11px] font-medium text-slate-400"
                title={`Disponible au ${onglet.aVenir}`}
              >
                {onglet.icone}
                {onglet.label}
              </span>
            )}
          </li>
        ))}
      </ul>
    </nav>
  );
}
