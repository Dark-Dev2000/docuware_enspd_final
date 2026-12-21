/* Sidebar PC / tablette (>= 768px) — contrat ARCHITECTURE.md section 7.
 * Jalon 2 : « Explorateur » et « Dépôt & Indexation » sont des NavLink actifs ;
 * Bannière de validation (Jalon 3) et Administration (Jalon 4) restent des
 * placeholders — aucune route inventée.
 */

import { NavLink } from 'react-router-dom';
import Logo from '../common/Logo.jsx';
import { useAuth } from '../../context/AuthContext.jsx';

const LIBELLES_ROLES = {
  ETUDIANT: 'Étudiant',
  ENSEIGNANT: 'Enseignant',
  MODERATEUR: 'Modérateur',
  ADMINISTRATEUR: 'Administrateur',
};

const CLASSES_LIEN = ({ isActive }) =>
  `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
    isActive ? 'bg-white/15 text-white' : 'text-white/80 hover:bg-white/10'
  }`;

const ENTREES_A_VENIR = [
  { label: 'Bannière de validation', jalon: 'Jalon 3' },
  { label: 'Administration', jalon: 'Jalon 4' },
];

export default function Sidebar() {
  const { utilisateur, deconnexion } = useAuth();

  return (
    <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col bg-primaire text-white md:flex">
      <div className="px-5 py-6">
        <Logo variante="clair" taille="md" />
      </div>

      <nav className="flex-1 space-y-1 px-3" aria-label="Navigation principale">
        <NavLink
          to="/"
          end
          className={({ isActive }) =>
            `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
              isActive ? 'bg-white/15 text-white' : 'text-white/80 hover:bg-white/10'
            }`
          }
        >
          <svg viewBox="0 0 20 20" className="h-5 w-5" fill="currentColor" aria-hidden="true">
            <path d="M10 2.5 3 8v9h5v-5h4v5h5V8l-7-5.5Z" />
          </svg>
          Accueil
        </NavLink>

        <NavLink
          to="/explorateur"
          className={CLASSES_LIEN}
        >
          <svg viewBox="0 0 20 20" className="h-5 w-5" fill="currentColor" aria-hidden="true">
            <path d="M4 4h12v3H4V4Zm0 4.5h8v3H4v-3Zm0 4.5h12v3H4v-3Z" />
          </svg>
          Explorateur
        </NavLink>

        <NavLink
          to="/depot"
          className={CLASSES_LIEN}
        >
          <svg viewBox="0 0 20 20" className="h-5 w-5" fill="currentColor" aria-hidden="true">
            <path d="M10 3a1.5 1.5 0 0 1 1.5 1.5V8h3.5a1.5 1.5 0 1 1 0 3h-3.5v3.5a1.5 1.5 0 1 1-3 0V11H5a1.5 1.5 0 1 1 0-3h3.5V4.5A1.5 1.5 0 0 1 10 3Z" />
          </svg>
          Dépôt &amp; Indexation
        </NavLink>

        {ENTREES_A_VENIR.map((entree) => (
          <span
            key={entree.label}
            className="flex cursor-not-allowed items-center justify-between rounded-lg px-3 py-2.5 text-sm font-medium text-white/45"
            title={`Disponible au ${entree.jalon}`}
          >
            {entree.label}
            <span className="rounded bg-white/10 px-1.5 py-0.5 text-[10px] uppercase tracking-wide">
              {entree.jalon}
            </span>
          </span>
        ))}
      </nav>

      <div className="border-t border-white/10 px-5 py-4">
        {utilisateur ? (
          <>
            <p className="text-sm font-semibold">{`${utilisateur.prenom} ${utilisateur.nom}`}</p>
            <p className="mt-0.5 text-xs text-white/70">
              {LIBELLES_ROLES[utilisateur.role] ?? utilisateur.role} — {utilisateur.matricule}
            </p>
            <button
              type="button"
              onClick={deconnexion}
              className="mt-3 w-full rounded-lg border border-white/25 px-3 py-2 text-xs font-semibold text-white/90 transition hover:bg-white/10"
            >
              Se déconnecter
            </button>
          </>
        ) : null}
      </div>
    </aside>
  );
}
