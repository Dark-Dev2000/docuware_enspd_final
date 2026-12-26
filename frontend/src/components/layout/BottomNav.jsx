/* BottomNav mobile (< 768px) — LOT 3 (refonte-ui) : barre mobile COMPLÈTE.
 *
 * Avant ce lot, « Annonces » (enseignant/staff) et « Administration » (admin)
 * n'étaient atteignables QUE depuis la Sidebar PC : sur téléphone, ces sections
 * étaient perdues. La barre donne désormais accès à TOUTES les destinations du
 * rôle sans dépasser la limite d'ergonomie de 5 onglets :
 *
 * - onglets directs (logique dans utils/navigationMobile.js, testée) : Accueil,
 *   Explorateur, Dépôt, Recherche ; pour MODERATEUR/ADMINISTRATEUR « Validation »
 *   remplace « Dépôt » (fonction principale du staff) et « Dépôt » rejoint la
 *   feuille « Plus » ;
 * - 5e onglet « Plus » : feuille (bottom sheet) listant le reste du rôle —
 *   Notifications (badge du compteur partagé useNotifications : UN SEUL
 *   intervalle de polling pour tout le layout), Annonces, Dépôt & Indexation
 *   (staff), Administration (admin), Paramètres (lot 5, tous rôles) et
 *   Se déconnecter ;
 * - « Plus » est actif quand la page courante est une destination de la feuille ;
 *   point rouge du compteur non lues sur l'onglet ;
 * - fermeture : lien activé, Échap, clic sur l'overlay, bouton fermer ; focus
 *   rendu au bouton « Plus » ; role="dialog" + aria-modal + aria-expanded ;
 * - thème : mêmes noms Tailwind mappés sur les variables du design system
 *   (lot 1) — clair/sombre automatiques, aucun hexadécimal codé en dur ;
 * - zéro CDN : icônes SVG inline (règle 3).
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext.jsx';
import useNotifications from '../../hooks/useNotifications.js';
import { destinationsPlus, ongletsDirects, plusActif } from '../../utils/navigationMobile.js';

const CLASSES_ONGLET = ({ isActive }) =>
  `relative flex flex-col items-center gap-0.5 py-2 text-[11px] font-medium transition ${
    isActive ? 'text-primaire' : 'text-slate-500'
  }`;

const ICONES = {
  accueil: (
    <svg viewBox="0 0 20 20" className="h-6 w-6" fill="currentColor" aria-hidden="true">
      <path d="M10 2.5 3 8v9h5v-5h4v5h5V8l-7-5.5Z" />
    </svg>
  ),
  explorateur: (
    <svg viewBox="0 0 20 20" className="h-6 w-6" fill="currentColor" aria-hidden="true">
      <path d="M4 4h12v3H4V4Zm0 4.5h8v3H4v-3Zm0 4.5h12v3H4v-3Z" />
    </svg>
  ),
  depot: (
    <svg viewBox="0 0 20 20" className="h-6 w-6" fill="currentColor" aria-hidden="true">
      <path d="M10 3a1.5 1.5 0 0 1 1.5 1.5V8h3.5a1.5 1.5 0 1 1 0 3h-3.5v3.5a1.5 1.5 0 1 1-3 0V11H5a1.5 1.5 0 1 1 0-3h3.5V4.5A1.5 1.5 0 0 1 10 3Z" />
    </svg>
  ),
  recherche: (
    <svg viewBox="0 0 20 20" className="h-6 w-6" fill="currentColor" aria-hidden="true">
      <path d="M9 3a6 6 0 1 1 0 12A6 6 0 0 1 9 3Zm0 2a4 4 0 1 0 0 8 4 4 0 0 0 0-8Zm8.7 10.3-3.4-3.4a1 1 0 1 0-1.4 1.4l3.4 3.4a1 1 0 0 0 1.4-1.4Z" />
    </svg>
  ),
  validation: (
    <svg viewBox="0 0 20 20" className="h-6 w-6" fill="currentColor" aria-hidden="true">
      <path d="M10 2a1 1 0 0 1 1 1v1.05A5.5 5.5 0 0 1 15.5 9.5v3l1.2 2.1a1 1 0 0 1-.87 1.5H4.17a1 1 0 0 1-.87-1.5L4.5 12.5v-3A5.5 5.5 0 0 1 9 4.05V3a1 1 0 0 1 1-1Zm-2.4 15h4.8a2.4 2.4 0 0 1-4.8 0Z" />
    </svg>
  ),
  plus: (
    <svg viewBox="0 0 20 20" className="h-6 w-6" fill="currentColor" aria-hidden="true">
      <path d="M4 4h5v5H4V4Zm7 0h5v5h-5V4Zm-7 7h5v5H4v-5Zm7 0h5v5h-5v-5Z" />
    </svg>
  ),
  notifications: (
    <svg viewBox="0 0 20 20" className="h-5 w-5" fill="currentColor" aria-hidden="true">
      <path d="M10 2a1 1 0 0 1 1 1v1.05A5.5 5.5 0 0 1 15.5 9.5v3l1.2 2.1a1 1 0 0 1-.87 1.5H4.17a1 1 0 0 1-.87-1.5L4.5 12.5v-3A5.5 5.5 0 0 1 9 4.05V3a1 1 0 0 1 1-1Zm-2.4 15h4.8a2.4 2.4 0 0 1-4.8 0Z" />
    </svg>
  ),
  annonces: (
    <svg viewBox="0 0 20 20" className="h-5 w-5" fill="currentColor" aria-hidden="true">
      <path d="M17 4 3 8.5v3L7 12.8l.9 3.6a1 1 0 0 0 1.94-.48l-.75-3 7.91 2.55A1 1 0 0 0 18.3 15V5a1 1 0 0 0-1.3-.95Z" />
    </svg>
  ),
  administration: (
    <svg viewBox="0 0 20 20" className="h-5 w-5" fill="currentColor" aria-hidden="true">
      <path d="M10 2 3 5v5c0 4 3 6.8 7 8 4-1.2 7-4 7-8V5l-7-3Zm0 2.1 5 2.1v3.9c0 3-2.1 5.2-5 6.2-2.9-1-5-3.2-5-6.2V6.2l5-2.1Z" />
    </svg>
  ),
  parametres: (
    <svg viewBox="0 0 20 20" className="h-5 w-5" fill="currentColor" aria-hidden="true">
      <path d="M4 5h3.6a2.5 2.5 0 0 1 4.8 0H16a1 1 0 1 1 0 2h-3.6a2.5 2.5 0 0 1-4.8 0H4a1 1 0 1 1 0-2Zm0 8h1a2.5 2.5 0 0 1 4.8 0H16a1 1 0 1 1 0 2h-6.2a2.5 2.5 0 0 1-4.8 0H4a1 1 0 1 1 0-2Z" />
    </svg>
  ),
  deconnexion: (
    <svg viewBox="0 0 20 20" className="h-5 w-5" fill="currentColor" aria-hidden="true">
      <path d="M7 3H4a1 1 0 0 0-1 1v12a1 1 0 0 0 1 1h3a1 1 0 1 0 0-2H5V5h2a1 1 0 0 0 0-2Zm7.7 4.3a1 1 0 0 0-1.4 1.4L15.6 11H8a1 1 0 1 0 0 2h7.6l-2.3 2.3a1 1 0 1 0 1.4 1.4l4-4a1 1 0 0 0 0-1.4l-4-4Z" />
    </svg>
  ),
};

/** Feuille « Plus » : dialogue modal du bas listant les destinations secondaires. */
function FeuillePlus({ ouvert, destinations, deconnexion, fermer }) {
  const refFeuille = useRef(null);
  useEffect(() => {
    if (ouvert) refFeuille.current?.focus();
  }, [ouvert]);

  if (!ouvert) return null;
  return (
    <div className="fixed inset-0 z-40 md:hidden" data-testid="feuille-plus">
      <div className="absolute inset-0 bg-slate-900/50" aria-hidden="true" onClick={fermer} />
      <div
        ref={refFeuille}
        role="dialog"
        aria-modal="true"
        aria-label="Autres sections"
        tabIndex={-1}
        className="apparition absolute inset-x-0 bottom-0 rounded-t-2xl border-t border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] shadow-2xl outline-none"
      >
        <div className="flex items-center justify-between px-5 pt-4">
          <p className="text-sm font-semibold text-slate-800">Autres sections</p>
          <button
            type="button"
            onClick={fermer}
            className="rounded-lg p-1.5 text-slate-500 transition hover:bg-slate-100"
            aria-label="Fermer le menu"
          >
            <svg viewBox="0 0 20 20" className="h-5 w-5" fill="currentColor" aria-hidden="true">
              <path d="M5.3 4.3a1 1 0 0 0-1.4 1.4L8.6 10l-4.7 4.3a1 1 0 1 0 1.4 1.4L10 11.4l4.3 4.3a1 1 0 0 0 1.4-1.4L11.4 10l4.3-4.3a1 1 0 0 0-1.4-1.4L10 8.6 5.3 4.3Z" />
            </svg>
          </button>
        </div>
        <nav className="px-3 py-2" aria-label="Sections secondaires">
          <ul>
            {destinations.map((destination) => (
              <li key={destination.cle}>
                {destination.deconnexion ? (
                  <button
                    type="button"
                    onClick={() => {
                      fermer();
                      deconnexion();
                    }}
                    className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-slate-700 transition hover:bg-slate-100"
                  >
                    {ICONES[destination.cle]}
                    <span className="flex-1 text-left">{destination.label}</span>
                  </button>
                ) : (
                  <NavLink
                    to={destination.to}
                    onClick={fermer}
                    end={destination.end}
                    className={({ isActive }) =>
                      `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
                        isActive ? 'bg-primaire/10 text-primaire' : 'text-slate-700 hover:bg-slate-100'
                      }`
                    }
                  >
                    {ICONES[destination.cle]}
                    <span className="flex-1">{destination.label}</span>
                    {destination.badge > 0 ? (
                      <span
                        className="rounded-full bg-accent px-1.5 py-0.5 text-[10px] font-bold text-sur-accent"
                        aria-label={`${destination.badge} notification${destination.badge > 1 ? 's' : ''} non lue${destination.badge > 1 ? 's' : ''}`}
                      >
                        {destination.badge > 9 ? '9+' : destination.badge}
                      </span>
                    ) : null}
                  </NavLink>
                )}
              </li>
            ))}
          </ul>
        </nav>
      </div>
    </div>
  );
}

export default function BottomNav() {
  const { role, deconnexion } = useAuth();
  const { nonLues } = useNotifications();
  const location = useLocation();
  const [feuilleOuverte, poserFeuilleOuverte] = useState(false);
  const refBoutonPlus = useRef(null);

  const onglets = ongletsDirects({ role });
  const destinations = destinationsPlus({ role, nonLues });
  const cheminDansFeuille = plusActif({ destinations, chemin: location.pathname });

  const fermerFeuille = useCallback(() => {
    poserFeuilleOuverte(false);
    refBoutonPlus.current?.focus();
  }, []);

  // Échap ferme la feuille (dialogue modal).
  useEffect(() => {
    if (!feuilleOuverte) return undefined;
    const surTouche = (evenement) => {
      if (evenement.key === 'Escape') fermerFeuille();
    };
    window.addEventListener('keydown', surTouche);
    return () => window.removeEventListener('keydown', surTouche);
  }, [feuilleOuverte, fermerFeuille]);

  return (
    <>
      <nav
        className="fixed inset-x-0 bottom-0 z-30 border-t border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] md:hidden"
        aria-label="Navigation mobile"
      >
        <ul className="grid grid-cols-5">
          {onglets.map((onglet) => (
            <li key={onglet.cle}>
              <NavLink to={onglet.to} end={onglet.end} className={CLASSES_ONGLET}>
                {ICONES[onglet.cle]}
                {onglet.label}
              </NavLink>
            </li>
          ))}
          <li>
            <button
              type="button"
              ref={refBoutonPlus}
              onClick={() => poserFeuilleOuverte(true)}
              aria-haspopup="dialog"
              aria-expanded={feuilleOuverte}
              className={`relative flex w-full flex-col items-center gap-0.5 py-2 text-[11px] font-medium transition ${
                feuilleOuverte || cheminDansFeuille ? 'text-primaire' : 'text-slate-500'
              }`}
            >
              {ICONES.plus}
              Plus
              {nonLues > 0 ? (
                <span
                  className="absolute right-[calc(50%-14px)] top-1.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-600 px-1 text-[9px] font-bold leading-none text-white"
                  aria-hidden="true"
                >
                  {nonLues > 9 ? '9+' : nonLues}
                </span>
              ) : null}
            </button>
          </li>
        </ul>
      </nav>

      <FeuillePlus
        ouvert={feuilleOuverte}
        destinations={destinations}
        deconnexion={deconnexion}
        fermer={fermerFeuille}
      />
    </>
  );
}
