/* LOT 5 (refonte-ui) — page Paramètres (tous rôles).
 *
 * RÉALISE LES HOOKS RÉSERVÉS PAR LE LOT 1 : theme.js (clés « ged-theme » et
 * « ged-reduire-animations » + « La page /parametres (lot 5) réutilisera
 * appliquerTheme()/appliquerReduireAnimations() ») et index.css (garde CSS
 * html[data-reduire-animations] posée « par la future page /parametres »).
 * AVANT ce lot, ces préférences n'étaient réglables QUE via les devtools :
 * aucun sélecteur de thème n'existait dans l'interface.
 *
 * Contenu (changements appliqués IMMÉDIATEMENT, mémorisés sur l'appareil) :
 *   - Apparence : choix de thème Clair / Sombre / Système — les pastilles de
 *     chaque option sont les VALEURS DOCUMENTÉES de la palette « université »
 *     (#F2F4F8/#FFFFFF/#1F386B/#C2B45F clair, #0B1226/#131C33/#9CB8EC/#DCC884
 *     sombre) : des données fixes, pas des couleurs thème-dépendantes ;
 *   - Accessibilité : interrupteur « Réduire les animations » (role="switch")
 *     — doublonne prefers-reduced-motion sans le remplacer ;
 *   - Session : rappel en lecture seule du compte connecté (useAuth).
 *
 * A11y : fieldset+legend et radios natifs sr-only (clavier, lecteurs d'écran),
 * anneau focus-within (convention ChampFichier, lot 4), cible tactile ≥44 px
 * (lot 3), libellés 100 % français (règle du lot 4).
 */

import { useAuth } from '../context/AuthContext.jsx';
import usePreferences from '../hooks/usePreferences.js';
import { OPTIONS_THEME } from '../utils/preferences.js';

const LIBELLES_ROLES = {
  ETUDIANT: 'Étudiant',
  ENSEIGNANT: 'Enseignant',
  MODERATEUR: 'Modérateur',
  ADMINISTRATEUR: 'Administrateur',
};

/** Palette « université » : valeurs documentées (données fixes, pas du CSS thème). */
const PASTILLES = {
  clair: ['#F2F4F8', '#FFFFFF', '#1F386B', '#C2B45F'],
  sombre: ['#0B1226', '#131C33', '#9CB8EC', '#DCC884'],
  systeme: ['#0B1226', '#F2F4F8', '#9CB8EC', '#1F386B'],
};

export default function Parametres() {
  const { utilisateur } = useAuth();
  const { theme, reduireAnimations, changerTheme, changerReduireAnimations } =
    usePreferences();

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="carte p-6">
        <p className="text-sm font-medium text-slate-500">Préférences d'affichage</p>
        <h1 className="mt-1 font-display text-2xl font-bold text-slate-800">Paramètres</h1>
        <p className="mt-2 text-sm text-slate-500">
          Chaque choix s'applique immédiatement et reste mémorisé sur cet
          appareil — aucune donnée n'est envoyée au serveur.
        </p>
      </div>

      {/* ---- Apparence : choix du thème ---- */}
      <section className="carte p-6" aria-labelledby="titre-apparence">
        <h2 id="titre-apparence" className="text-lg font-semibold text-slate-800">
          Apparence
        </h2>
        <p className="mt-1 text-sm text-slate-500">
          Thème de l'interface — la barre du navigateur suit le choix.
        </p>
        <fieldset className="mt-4">
          <legend className="sr-only">Thème de l'interface</legend>
          <div className="grid gap-3 sm:grid-cols-3">
            {OPTIONS_THEME.map((option) => {
              const actif = theme === option.valeur;
              return (
                <label
                  key={option.valeur}
                  className={`flex cursor-pointer flex-col gap-2 rounded-xl border p-4 transition focus-within:ring-2 focus-within:ring-primaire/40 ${
                    actif
                      ? 'border-primaire bg-primaire/5 ring-2 ring-primaire/30'
                      : 'border-slate-200 bg-white hover:border-slate-300'
                  }`}
                >
                  <input
                    type="radio"
                    name="theme"
                    value={option.valeur}
                    checked={actif}
                    onChange={() => changerTheme(option.valeur)}
                    className="sr-only"
                  />
                  <span className="flex gap-1.5" aria-hidden="true">
                    {PASTILLES[option.valeur].map((hex) => (
                      <span
                        key={hex}
                        className="h-5 w-5 rounded-full border border-slate-200"
                        style={{ backgroundColor: hex }}
                      />
                    ))}
                  </span>
                  <span className="text-sm font-semibold text-slate-800">
                    {option.label}
                  </span>
                  <span className="text-xs text-slate-500">{option.description}</span>
                  {actif ? (
                    <span className="inline-flex items-center gap-1 text-xs font-semibold text-primaire">
                      <svg viewBox="0 0 20 20" className="h-3.5 w-3.5" fill="currentColor" aria-hidden="true">
                        <path d="M16.7 5.3a1 1 0 0 1 0 1.4l-7.5 7.5a1 1 0 0 1-1.4 0L3.3 9.7a1 1 0 1 1 1.4-1.4l3.8 3.8 6.8-6.8a1 1 0 0 1 1.4 0Z" />
                      </svg>
                      Actif
                    </span>
                  ) : null}
                </label>
              );
            })}
          </div>
        </fieldset>
        <p className="mt-3 text-xs text-slate-500" role="status">
          {theme === 'systeme'
            ? 'Le thème suit actuellement le réglage de votre appareil.'
            : `Thème appliqué : ${theme === 'clair' ? 'clair' : 'sombre'} (mémorisé).`}
        </p>
      </section>

      {/* ---- Accessibilité : réduire les animations ---- */}
      <section className="carte p-6" aria-labelledby="titre-animations">
        <h2 id="titre-animations" className="text-lg font-semibold text-slate-800">
          Accessibilité
        </h2>
        <div className="mt-3 flex items-start justify-between gap-4">
          <div>
            <p id="libelle-animations" className="text-sm font-medium text-slate-800">
              Réduire les animations
            </p>
            <p className="mt-1 text-sm text-slate-500">
              Neutralise transitions et animations de l'interface (utile en cas
              de sensibilité au mouvement ou sur machine modeste). Le réglage
              « moins d'animations » de votre système reste respecté.
            </p>
          </div>
          <button
            type="button"
            role="switch"
            aria-checked={reduireAnimations}
            aria-labelledby="libelle-animations"
            onClick={() => changerReduireAnimations(!reduireAnimations)}
            className={`inline-flex h-11 w-16 shrink-0 items-center justify-center rounded-full transition-colors ${
              reduireAnimations ? 'bg-primaire/10' : 'bg-slate-200'
            }`}
          >
            <span
              className={`relative h-6 w-11 rounded-full transition-colors ${
                reduireAnimations ? 'bg-primaire' : 'bg-slate-300'
              }`}
            >
              <span
                className={`absolute top-1 left-1 h-4 w-4 rounded-full bg-white shadow transition-transform ${
                  reduireAnimations ? 'translate-x-5' : 'translate-x-0'
                }`}
              />
            </span>
          </button>
        </div>
      </section>

      {/* ---- Session : rappel en lecture seule ---- */}
      <section className="carte p-6" aria-labelledby="titre-session">
        <h2 id="titre-session" className="text-lg font-semibold text-slate-800">
          Session
        </h2>
        {utilisateur ? (
          <>
            <dl className="mt-3 grid grid-cols-1 gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-slate-500">Compte connecté</dt>
                <dd className="font-medium text-slate-800">
                  {`${utilisateur.prenom} ${utilisateur.nom}`}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Matricule</dt>
                <dd className="font-medium text-slate-800">{utilisateur.matricule}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Profil</dt>
                <dd className="font-medium text-slate-800">
                  {LIBELLES_ROLES[utilisateur.role] ?? utilisateur.role}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Adresse e-mail</dt>
                <dd className="font-medium text-slate-800">{utilisateur.email}</dd>
              </div>
            </dl>
            <p className="mt-3 text-xs text-slate-500">
              Pour vous déconnecter, utilisez le bouton « Déconnexion » du
              bandeau supérieur ou la feuille « Plus » de la barre mobile.
            </p>
          </>
        ) : null}
      </section>
    </div>
  );
}
