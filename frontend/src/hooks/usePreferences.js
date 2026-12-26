/* LOT 5 (refonte-ui) — hook des préférences d'affichage de la page Paramètres.
 *
 * Lit les préférences au montage (lirePreferences) et expose deux changements
 * qui écrivent localStorage PUIS appliquent IMMÉDIATEMENT dans l'onglet courant
 * via theme.js (lot 1) — le réglage est visible sans rechargement :
 *   - changerTheme(prefere)      : appliquerTheme() avec l'état courant de
 *     prefers-color-scheme (préférence explicite prime, « systeme » résout) ;
 *   - changerReduireAnimations() : appliquerReduireAnimations() — la double
 *     garde CSS (index.css) neutralise instantanément transitions/animations.
 *
 * Le suivi à chaud ULTÉRIEUR (« systeme » qui suit l'OS, préférences changées
 * depuis un AUTRE onglet) reste porté par initialiserTheme() (main.jsx, lot 1) :
 * ce hook n'écrit que la préférence — aucune double écoute.
 */

import { useCallback, useState } from 'react';
import { appliquerReduireAnimations, appliquerTheme } from '../utils/theme.js';
import {
  ecrireReduireAnimations,
  ecrireTheme,
  lirePreferences,
} from '../utils/preferences.js';

export default function usePreferences() {
  const [preferences, setPreferences] = useState(() =>
    lirePreferences(window.localStorage),
  );

  const changerTheme = useCallback((prefere) => {
    const theme = ecrireTheme(window.localStorage, prefere);
    appliquerTheme(
      document,
      theme,
      window.matchMedia('(prefers-color-scheme: dark)').matches,
    );
    setPreferences((precedentes) => ({ ...precedentes, theme }));
    return theme;
  }, []);

  const changerReduireAnimations = useCallback((actif) => {
    const valeur = ecrireReduireAnimations(window.localStorage, actif);
    appliquerReduireAnimations(document, valeur);
    setPreferences((precedentes) => ({
      ...precedentes,
      reduireAnimations: valeur,
    }));
    return valeur;
  }, []);

  return { ...preferences, changerTheme, changerReduireAnimations };
}
