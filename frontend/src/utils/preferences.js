/* LOT 5 (refonte-ui) — préférences applicatives d'affichage, découplées du rendu.
 *
 * Même technique que navigationMobile.js (lot 3) et theme.js (lot 1) : fonctions
 * pures avec dépendances injectées (storage), testables sans navigateur.
 *
 * La page /parametres écrit LES MÊMES clés que le script inline de index.html
 * et le module theme.js (lot 1) — aucune nouvelle clé :
 *   « ged-theme »               = clair | sombre | systeme
 *   « ged-reduire-animations »  = « true » (clé ABSENTE quand désactivé :
 *     même convention que l'attribut html[data-reduire-animations])
 *
 * L'APPLICATION immédiate (attribut html + barre du navigateur) reste portée
 * par appliquerTheme()/appliquerReduireAnimations() de theme.js — appelées par
 * le hook usePreferences. La synchronisation inter-onglets (storage event) et
 * le suivi « systeme » de prefers-color-scheme restent portés par
 * initialiserTheme() installé au démarrage (main.jsx) : ce module n'écrit QUE.
 */

import {
  CLE_REDUIRE_ANIMATIONS,
  CLE_THEME,
  PREFERENCES_THEME,
  preferenceDepuisStockage,
} from './theme.js';

/** Options du choix de thème, dans l'ordre d'affichage de la page Paramètres. */
export const OPTIONS_THEME = [
  {
    valeur: 'clair',
    label: 'Clair',
    description: 'Papier chaud, lisible en plein jour.',
  },
  {
    valeur: 'sombre',
    label: 'Sombre',
    description: 'Contraste reposant en faible luminosité.',
  },
  {
    valeur: 'systeme',
    label: 'Système',
    description: 'Suit le réglage clair/sombre de votre appareil.',
  },
];

/** Lit les préférences stockées (valeurs normalisées, jamais d'exception). */
export function lirePreferences(storage) {
  return {
    theme: preferenceDepuisStockage(storage.getItem(CLE_THEME)),
    reduireAnimations: storage.getItem(CLE_REDUIRE_ANIMATIONS) === 'true',
  };
}

/** Écrit la préférence de thème ; toute valeur hors liste est rejetée. */
export function ecrireTheme(storage, prefere) {
  if (!PREFERENCES_THEME.includes(prefere)) {
    throw new Error(`Préférence de thème inconnue : ${String(prefere)}`);
  }
  storage.setItem(CLE_THEME, prefere);
  return prefere;
}

/** Écrit (ou retire — clé absente) la préférence « réduire les animations ». */
export function ecrireReduireAnimations(storage, actif) {
  if (actif) {
    storage.setItem(CLE_REDUIRE_ANIMATIONS, 'true');
  } else {
    storage.removeItem(CLE_REDUIRE_ANIMATIONS);
  }
  return Boolean(actif);
}
