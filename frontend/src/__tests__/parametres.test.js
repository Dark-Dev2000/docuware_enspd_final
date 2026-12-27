/* Tests unitaires (Vitest) du LOT 5 (refonte-ui) — page Paramètres.
 *
 * Réalise les hooks réservés par le lot 1 : theme.js (« La page /parametres
 * (lot 5) réutilisera appliquerTheme()/appliquerReduireAnimations() pour
 * écrire la préférence ») et index.css (garde html[data-reduire-animations]
 * posée « par la future page /parametres du lot 5 »).
 *
 * Couverture des exigences du lot :
 *   1. lirePreferences : défaut « systeme » + animations normales ; valeurs
 *      stockées lues ; valeur de thème invalide => « systeme » (jamais de crash) ;
 *   2. ecrireTheme : écrit clair/sombre/systeme ; rejette toute valeur hors
 *      liste (garde : l'UI ne peut écrire que les 3 préférences valides) ;
 *   3. ecrireReduireAnimations : « true » écrit ; false RETIRE la clé (même
 *      convention que l'attribut html, et le script inline teste === 'true') ;
 *   4. OPTIONS_THEME : les 3 valeurs du lot 1, libellés français distincts,
 *      description pour chacune ;
 *   5. navigationMobile : « Paramètres » dans la feuille « Plus » pour LES
 *      QUATRE rôles, toujours AVANT « Se déconnecter » (jamais un onglet
 *      direct), et plusActif() marque la feuille active sur /parametres ;
 *   6. câblage (lecture du source — convention du projet) : route déclarée
 *      dans App.jsx, lien dans la Sidebar, icône dans la BottomNav, page
 *      a11y (radios natifs + role="switch" aria-checked + fieldset/legend),
 *      hook appliquant IMMÉDIATEMENT via theme.js, zéro libellé anglais.
 *
 * Environnement node : faux storage/document (pas de rendu React).
 */

import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import {
  CLE_REDUIRE_ANIMATIONS,
  CLE_THEME,
  PREFERENCES_THEME,
} from '../utils/theme.js';
import {
  OPTIONS_THEME,
  ecrireReduireAnimations,
  ecrireTheme,
  lirePreferences,
} from '../utils/preferences.js';
import { destinationsPlus, ongletsDirects, plusActif } from '../utils/navigationMobile.js';

const chemin = (relatif) =>
  fileURLToPath(new URL(relatif, import.meta.url));

const sourcePreferences = readFileSync(chemin('../utils/preferences.js'), 'utf8');
const sourceHook = readFileSync(chemin('../hooks/usePreferences.js'), 'utf8');
const sourcePage = readFileSync(chemin('../pages/Parametres.jsx'), 'utf8');
const sourceApp = readFileSync(chemin('../App.jsx'), 'utf8');
const sourceSidebar = readFileSync(chemin('../components/layout/Sidebar.jsx'), 'utf8');
const sourceBottomNav = readFileSync(chemin('../components/layout/BottomNav.jsx'), 'utf8');

function fauxStorage(initial = {}) {
  const donnees = { ...initial };
  return {
    getItem: (cle) => (cle in donnees ? donnees[cle] : null),
    setItem: (cle, valeur) => {
      donnees[cle] = String(valeur);
    },
    removeItem: (cle) => delete donnees[cle],
  };
}

/* ---------- 1. lecture des préférences ---------- */

describe('lirePreferences (état initial de la page)', () => {
  it('sans rien stocké : thème « systeme », animations normales', () => {
    expect(lirePreferences(fauxStorage())).toEqual({
      theme: 'systeme',
      reduireAnimations: false,
    });
  });

  it('lit les préférences stockées (les clés sont celles du lot 1)', () => {
    const storage = fauxStorage({ [CLE_THEME]: 'sombre', [CLE_REDUIRE_ANIMATIONS]: 'true' });
    expect(lirePreferences(storage)).toEqual({
      theme: 'sombre',
      reduireAnimations: true,
    });
  });

  it('valeur de thème invalide => « systeme » (aucune exception)', () => {
    expect(lirePreferences(fauxStorage({ [CLE_THEME]: 'bleu' })).theme).toBe('systeme');
    expect(lirePreferences(fauxStorage({ [CLE_REDUIRE_ANIMATIONS]: 'oui' })).reduireAnimations).toBe(false);
  });
});

/* ---------- 2-3. écriture des préférences ---------- */

describe('ecrireTheme (choix de la page Paramètres)', () => {
  it.each(['clair', 'sombre', 'systeme'])('écrit la préférence « %s »', (valeur) => {
    const storage = fauxStorage();
    expect(ecrireTheme(storage, valeur)).toBe(valeur);
    expect(storage.getItem(CLE_THEME)).toBe(valeur);
  });

  it('rejette toute valeur hors liste (l\'UI ne peut écrire que les 3 valides)', () => {
    const storage = fauxStorage({ [CLE_THEME]: 'clair' });
    for (const invalide of ['bleu', 'DARK', '', null, undefined]) {
      expect(() => ecrireTheme(storage, invalide)).toThrow();
    }
    expect(storage.getItem(CLE_THEME)).toBe('clair'); // inchangé
  });
});

describe('ecrireReduireAnimations (interrupteur de la page)', () => {
  it('actif : écrit « true »', () => {
    const storage = fauxStorage();
    expect(ecrireReduireAnimations(storage, true)).toBe(true);
    expect(storage.getItem(CLE_REDUIRE_ANIMATIONS)).toBe('true');
  });

  it('désactivé : RETIRE la clé (convention « clé absente » du script inline)', () => {
    const storage = fauxStorage({ [CLE_REDUIRE_ANIMATIONS]: 'true' });
    expect(ecrireReduireAnimations(storage, false)).toBe(false);
    expect(storage.getItem(CLE_REDUIRE_ANIMATIONS)).toBeNull();
  });
});

/* ---------- 4. options affichées ---------- */

describe('OPTIONS_THEME (les 3 cartes de la page)', () => {
  it('propose exactement les 3 valeurs du lot 1, dans l\'ordre clair/sombre/systeme', () => {
    expect(OPTIONS_THEME.map((o) => o.valeur)).toEqual(PREFERENCES_THEME);
    expect(OPTIONS_THEME.map((o) => o.valeur)).toEqual(['clair', 'sombre', 'systeme']);
  });

  it('libellés français distincts + description pour chacune', () => {
    const labels = OPTIONS_THEME.map((o) => o.label);
    expect(new Set(labels).size).toBe(3);
    for (const option of OPTIONS_THEME) {
      expect(option.label.length).toBeGreaterThan(0);
      expect(option.description.length).toBeGreaterThan(0);
    }
  });
});

/* ---------- 5. feuille « Plus » mobile ---------- */

describe('destination « Paramètres » de la barre mobile (tous les rôles)', () => {
  for (const role of ['ETUDIANT', 'ENSEIGNANT', 'MODERATEUR', 'ADMINISTRATEUR']) {
    it(`${role} : présente, jamais onglet direct, juste avant la déconnexion`, () => {
      const destinations = destinationsPlus({ role, nonLues: 0 });
      const parametres = destinations.filter((d) => d.cle === 'parametres');
      expect(parametres).toEqual([{ cle: 'parametres', label: 'Paramètres', to: '/parametres' }]);
      // toujours l'avant-dernière entrée (dernière = Se déconnecter)
      expect(destinations[destinations.length - 2].cle).toBe('parametres');
      expect(destinations[destinations.length - 1].cle).toBe('deconnexion');
      // jamais un onglet direct (les 4 onglets du lot 3 sont inchangés)
      expect(ongletsDirects({ role }).map((o) => o.cle)).not.toContain('parametres');
    });

    it(`${role} : plusActif() marque la feuille active sur /parametres`, () => {
      const destinations = destinationsPlus({ role });
      expect(plusActif({ destinations, chemin: '/parametres' })).toBe(true);
      expect(plusActif({ destinations, chemin: '/' })).toBe(false);
    });
  }
});

/* ---------- 6. câblage (lecture du source) ---------- */

describe('câblage de la page /parametres (contrat par lecture du source)', () => {
  it('route déclarée pour tous les rôles dans App.jsx (aucune garde de rôle)', () => {
    expect(sourceApp).toContain('path="parametres"');
    expect(sourceApp).toContain("import Parametres from './pages/Parametres.jsx'");
  });

  it('entrée « Paramètres » dans la Sidebar', () => {
    expect(sourceSidebar).toContain('to="/parametres"');
    expect(sourceSidebar).toContain('Paramètres');
  });

  it('icône « parametres » dans la BottomNav (feuille « Plus »)', () => {
    expect(sourceBottomNav).toContain('parametres:');
  });

  it('page a11y : radios natifs + fieldset/legend + interrupteur role="switch"', () => {
    expect(sourcePage).toContain('<fieldset');
    expect(sourcePage).toContain('<legend className="sr-only">');
    expect(sourcePage).toContain('type="radio"');
    expect(sourcePage).toContain('name="theme"');
    expect(sourcePage).toContain('role="switch"');
    expect(sourcePage).toContain('aria-checked={reduireAnimations}');
    expect(sourcePage).toContain('focus-within:ring-2'); // convention focus (lot 4)
    expect(sourcePage).toContain('className="sr-only"'); // input natif masqué
  });

  it('le hook applique IMMÉDIATEMENT via theme.js (aucune re-déclaration de clés)', () => {
    expect(sourceHook).toContain('appliquerTheme(');
    expect(sourceHook).toContain('appliquerReduireAnimations(');
    expect(sourceHook).toContain('lirePreferences(window.localStorage)');
    // aucune clé codée en dur : les constantes viennent de theme.js/preferences.js
    expect(sourceHook).toContain('ecrireTheme(');
    expect(sourceHook).toContain('ecrireReduireAnimations(');
    expect(sourcePreferences).toContain("from './theme.js'");
    expect(sourcePreferences.includes("'ged-theme'")).toBe(false);
    expect(sourcePreferences.includes("'ged-reduire-animations'")).toBe(false);
  });

  it('libellés 100 % français (aucun libellé d\'interface anglais)', () => {
    for (const interdit of ['Settings', 'Appearance', 'Accessibility', 'Dark mode', 'Light mode', 'Choose File']) {
      expect(sourcePage.includes(interdit)).toBe(false);
    }
    expect(sourcePage).toContain('Paramètres');
    expect(sourcePage).toContain('Apparence');
    expect(sourcePage).toContain('Accessibilité');
    expect(sourcePage).toContain('Réduire les animations');
  });

  it('pastilles = palette « université » documentée (données fixes), zéro ressource externe', () => {
    for (const hex of ['#F2F4F8', '#FFFFFF', '#1F386B', '#C2B45F', '#0B1226', '#131C33', '#9CB8EC', '#DCC884']) {
      expect(sourcePage).toContain(hex);
    }
    expect(sourcePage.includes('http://')).toBe(false);
    expect(sourcePage.includes('https://')).toBe(false);
  });
});
