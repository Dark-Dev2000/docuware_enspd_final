/* LOT 1 (refonte-ui) — thème clair/sombre/système.
 *
 * Le thème est posé AVANT le premier affichage par le script inline de
 * index.html (aucun flash). Ce module porte la MÊME logique sous forme
 * testable (Vitest) et assure le suivi À CHAUD de prefers-color-scheme quand
 * la préférence vaut « systeme ». La page /parametres (lot 5) réutilisera
 * appliquerTheme() / appliquerReduireAnimations() pour écrire la préférence.
 *
 * Valeurs persistées :
 *   « ged-theme »               = clair | sombre | systeme (défaut)
 *   « ged-reduire-animations »  = « true » (préférence applicative, lot 5)
 */

export const CLE_THEME = 'ged-theme';
export const CLE_REDUIRE_ANIMATIONS = 'ged-reduire-animations';

/** Valeurs acceptées pour la préférence de thème. */
export const PREFERENCES_THEME = ['clair', 'sombre', 'systeme'];

/** Lit la préférence stockée ; toute valeur absente/invalide => « systeme ». */
export function preferenceDepuisStockage(brut) {
  return PREFERENCES_THEME.includes(brut) ? brut : 'systeme';
}

/** Résout le thème réellement appliqué. */
export function themeReel(prefere, systemeSombre) {
  if (prefere === 'clair' || prefere === 'sombre') return prefere;
  return systemeSombre ? 'sombre' : 'clair';
}

/** Pose [data-theme] sur <html> et met à jour la barre du navigateur. */
export function appliquerTheme(document, prefere, systemeSombre) {
  const theme = themeReel(prefere, systemeSombre);
  document.documentElement.dataset.theme = theme;
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute('content', theme === 'sombre' ? '#0E1411' : '#F8F7F2');
  return theme;
}

/** Pose/retire [data-reduire-animations] sur <html> (garde CSS associée). */
export function appliquerReduireAnimations(document, actif) {
  if (actif) {
    document.documentElement.dataset.reduireAnimations = 'true';
  } else {
    delete document.documentElement.dataset.reduireAnimations;
  }
}

/**
 * Initialisation côté application (main.jsx) : lit localStorage, applique le
 * thème et la préférence d'animations, puis suit les changements de
 * prefers-color-scheme tant que la préférence reste « systeme ». Idempotent
 * avec le script inline (mêmes résultats).
 */
export function initialiserTheme(document, storage, mediaSombre) {
  let prefere = preferenceDepuisStockage(storage.getItem(CLE_THEME));

  const appliquer = () => {
    appliquerTheme(document, prefere, mediaSombre.matches);
    appliquerReduireAnimations(
      document,
      storage.getItem(CLE_REDUIRE_ANIMATIONS) === 'true',
    );
    return prefere;
  };

  const resultat = appliquer();

  // Suivi à chaud du système (mode « systeme » uniquement).
  if (mediaSombre.addEventListener) {
    mediaSombre.addEventListener('change', (evenement) => {
      // Re-lit la préférence : elle peut avoir changé depuis (lot 5).
      prefere = preferenceDepuisStockage(storage.getItem(CLE_THEME));
      if (prefere === 'systeme') {
        appliquerTheme(document, prefere, evenement.matches);
      }
    });
  }

  // Suivi à chaud des préférences posées par un autre onglet (lot 5).
  if (storage.addEventListener) {
    storage.addEventListener('storage', (evenement) => {
      if (evenement.key === CLE_THEME) {
        prefere = preferenceDepuisStockage(evenement.newValue);
        appliquerTheme(document, prefere, mediaSombre.matches);
      }
      if (evenement.key === CLE_REDUIRE_ANIMATIONS) {
        appliquerReduireAnimations(document, evenement.newValue === 'true');
      }
    });
  }

  return resultat;
}
