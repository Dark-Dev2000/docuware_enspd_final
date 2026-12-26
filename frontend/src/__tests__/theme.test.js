/* Tests unitaires (Vitest) du LOT 1 (refonte-ui) — design system clair/sombre.
 *
 * Couverture des exigences du lot :
 *   1. préférence stockée « clair | sombre | systeme », valeur absente/invalide
 *      => « systeme » (suit prefers-color-scheme) ;
 *   2. résolution clair/sombre selon la préférence ET le système ;
 *   3. application AVANT rendu : [data-theme] sur <html> + barre du navigateur
 *      (meta theme-color #F8F7F2 clair / #0E1411 sombre) ;
 *   4. préférence applicative « réduire les animations » posée en attribut
 *      html[data-reduire-animations] (double garde CSS avec prefers-reduced-motion) ;
 *   5. le SCRIPT INLINE de index.html (posé avant le premier affichage) est
 *      ré-évalué TEL QUEL sur des faux DOM : toute divergence entre la logique
 *      pré-rendu et src/utils/theme.js casse le test.
 *
 * Environnement node : faux DOM minimaux (document/localStorage/matchMedia).
 */

import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import {
  CLE_REDUIRE_ANIMATIONS,
  CLE_THEME,
  appliquerReduireAnimations,
  appliquerTheme,
  initialiserTheme,
  preferenceDepuisStockage,
  themeReel,
} from '../utils/theme.js';

/* ---------- faux DOM minimaux ---------- */

function fauxDocument({ avecMeta = true } = {}) {
  const attributes = {};
  const meta = {
    setAttribute: (nom, valeur) => {
      attributes[nom] = valeur;
    },
    getAttribute: (nom) => attributes[nom] ?? null,
  };
  return {
    documentElement: { dataset: {} },
    querySelector: (selecteur) =>
      avecMeta && selecteur === 'meta[name="theme-color"]' ? meta : null,
  };
}

function fauxStorage(initial = {}) {
  const donnees = { ...initial };
  return {
    getItem: (cle) => (cle in donnees ? donnees[cle] : null),
    setItem: (cle, valeur) => {
      donnees[cle] = String(valeur);
    },
    removeItem: (cle) => delete donnees[cle],
    addEventListener: () => {},
  };
}

function fauxMedia(sombre = false) {
  return { matches: sombre, addEventListener: () => {}, removeEventListener: () => {} };
}

describe('préférence de thème', () => {
  it('accepte clair / sombre / systeme', () => {
    expect(preferenceDepuisStockage('clair')).toBe('clair');
    expect(preferenceDepuisStockage('sombre')).toBe('sombre');
    expect(preferenceDepuisStockage('systeme')).toBe('systeme');
  });

  it('toute valeur absente ou invalide => systeme (suit le système)', () => {
    expect(preferenceDepuisStockage(null)).toBe('systeme');
    expect(preferenceDepuisStockage('bleu')).toBe('systeme');
    expect(preferenceDepuisStockage('')).toBe('systeme');
    expect(preferenceDepuisStockage('DARK')).toBe('systeme');
  });
});

describe('résolution du thème réellement appliqué', () => {
  it('la préférence explicite prime sur le système', () => {
    expect(themeReel('clair', true)).toBe('clair');
    expect(themeReel('sombre', false)).toBe('sombre');
  });

  it('« systeme » suit prefers-color-scheme', () => {
    expect(themeReel('systeme', true)).toBe('sombre');
    expect(themeReel('systeme', false)).toBe('clair');
  });
});

describe('application du thème sur le document', () => {
  it('pose [data-theme] et met à jour la barre du navigateur (clair)', () => {
    const doc = fauxDocument();
    const theme = appliquerTheme(doc, 'clair', true); // préférence prime
    expect(theme).toBe('clair');
    expect(doc.documentElement.dataset.theme).toBe('clair');
    expect(doc.querySelector('meta[name="theme-color"]').getAttribute('content')).toBe('#F8F7F2');
  });

  it('pose [data-theme] et met à jour la barre du navigateur (sombre)', () => {
    const doc = fauxDocument();
    const theme = appliquerTheme(doc, 'systeme', true);
    expect(theme).toBe('sombre');
    expect(doc.documentElement.dataset.theme).toBe('sombre');
    expect(doc.querySelector('meta[name="theme-color"]').getAttribute('content')).toBe('#0E1411');
  });
});

describe('préférence « réduire les animations » (double garde CSS)', () => {
  it('active puis retire l’attribut html[data-reduire-animations]', () => {
    const doc = fauxDocument();
    appliquerReduireAnimations(doc, true);
    expect(doc.documentElement.dataset.reduireAnimations).toBe('true');
    appliquerReduireAnimations(doc, false);
    expect(doc.documentElement.dataset.reduireAnimations).toBeUndefined();
  });
});

describe('initialiserTheme (main.jsx) : lecture + application + suivi', () => {
  it('applique la préférence stockée et l’attribut animations avant le rendu', () => {
    const doc = fauxDocument();
    const storage = fauxStorage({ [CLE_THEME]: 'sombre', [CLE_REDUIRE_ANIMATIONS]: 'true' });
    const prefere = initialiserTheme(doc, storage, fauxMedia(false));
    expect(prefere).toBe('sombre');
    expect(doc.documentElement.dataset.theme).toBe('sombre');
    expect(doc.documentElement.dataset.reduireAnimations).toBe('true');
  });

  it('sans préférence : suit le système (sombre si le système est sombre)', () => {
    const doc = fauxDocument();
    const prefere = initialiserTheme(doc, fauxStorage(), fauxMedia(true));
    expect(prefere).toBe('systeme');
    expect(doc.documentElement.dataset.theme).toBe('sombre');
  });
});

describe('synchronisation inter-onglets (CORRECTIF LOT 5 : écoute sur le WINDOW)', () => {
  // LOT 5 : l'événement « storage » est émis sur le WINDOW dans le navigateur
  // réel (l'objet localStorage n'est même pas EventTarget) — l'écoute est
  // posée sur la cible injectée (4e paramètre, window en production).
  function fauxCible() {
    const ecouteurs = {};
    return {
      addEventListener: (nom, cb) => {
        (ecouteurs[nom] ??= []).push(cb);
      },
      emettre(evenement) {
        for (const cb of ecouteurs[evenement.type] ?? []) cb(evenement);
      },
    };
  }

  it('un changement de thème depuis un AUTRE onglet est appliqué immédiatement', () => {
    const doc = fauxDocument();
    const storage = fauxStorage({ [CLE_THEME]: 'clair' });
    const cible = fauxCible();
    initialiserTheme(doc, storage, fauxMedia(false), cible);
    expect(doc.documentElement.dataset.theme).toBe('clair');
    // l'autre onglet écrit « sombre » : l'événement storage traverse
    cible.emettre({ type: 'storage', key: CLE_THEME, newValue: 'sombre' });
    expect(doc.documentElement.dataset.theme).toBe('sombre');
    // l'attribut de la barre du navigateur suit aussi
    expect(doc.querySelector('meta[name="theme-color"]').getAttribute('content')).toBe('#0E1411');
  });

  it('« réduire les animations » posé depuis un autre onglet est appliqué (et retiré)', () => {
    const doc = fauxDocument();
    const cible = fauxCible();
    initialiserTheme(doc, fauxStorage(), fauxMedia(false), cible);
    cible.emettre({ type: 'storage', key: CLE_REDUIRE_ANIMATIONS, newValue: 'true' });
    expect(doc.documentElement.dataset.reduireAnimations).toBe('true');
    cible.emettre({ type: 'storage', key: CLE_REDUIRE_ANIMATIONS, newValue: null });
    expect(doc.documentElement.dataset.reduireAnimations).toBeUndefined();
  });

  it('une clé étrangère est ignorée ; sans cible (tests node) aucune écoute, aucun crash', () => {
    const doc = fauxDocument();
    const storage = fauxStorage({ [CLE_THEME]: 'clair' });
    const cible = fauxCible();
    initialiserTheme(doc, storage, fauxMedia(false), cible);
    cible.emettre({ type: 'storage', key: 'autre-cle', newValue: 'sombre' });
    expect(doc.documentElement.dataset.theme).toBe('clair');
    expect(() => initialiserTheme(fauxDocument(), storage, fauxMedia(false))).not.toThrow();
  });
});

describe('script inline de index.html (posé avant le PREMIER affichage)', () => {
  // Le bloc <script> inline est extrait du vrai index.html et évalué sur des
  // faux globaux : garantit l'absence de flash (logique pré-rendu == utils).
  const chemin = fileURLToPath(new URL('../../index.html', import.meta.url));
  const html = readFileSync(chemin, 'utf-8');
  const correspondance = html.match(/<script>\n((?:(?!<\/script>)[\s\S])*)<\/script>/);
  expect(correspondance).not.toBeNull();
  // Le bloc est une IIFE : on retire son ouverture/fermeture (espaces inclus)
  // puis on la ré-enveloppe dans une fonction recevant les faux globaux.
  const corps = correspondance[1]
    .replace(/\(function \(\) \{/, '')
    .replace(/\}\)\(\);\s*$/, '');
  const executerCorps = new Function(
    'document', 'localStorage', 'window',
    `return (function () { ${corps} })();`,
  );

  function executerInline({ stocke = {}, sombre = false, avecMeta = true, jette = false } = {}) {
    const doc = fauxDocument({ avecMeta });
    const storage = jette
      ? { getItem: () => { throw new Error('localStorage interdit'); } }
      : fauxStorage(stocke);
    const fenetre = { matchMedia: () => ({ matches: sombre }) };
    executerCorps(doc, storage, fenetre);
    return doc;
  }

  it('sans préférence stockée : suit prefers-color-scheme', () => {
    expect(executerInline({ sombre: false }).documentElement.dataset.theme).toBe('clair');
    expect(executerInline({ sombre: true }).documentElement.dataset.theme).toBe('sombre');
  });

  it('préférence sombre : appliquée même si le système est clair', () => {
    const doc = executerInline({ stocke: { [CLE_THEME]: 'sombre' }, sombre: false });
    expect(doc.documentElement.dataset.theme).toBe('sombre');
  });

  it('préférence clair : appliquée même si le système est sombre', () => {
    const doc = executerInline({ stocke: { [CLE_THEME]: 'clair' }, sombre: true });
    expect(doc.documentElement.dataset.theme).toBe('clair');
  });

  it('« systeme » explicite suit le système', () => {
    expect(
      executerInline({ stocke: { [CLE_THEME]: 'systeme' }, sombre: true }).documentElement.dataset.theme,
    ).toBe('sombre');
    expect(
      executerInline({ stocke: { [CLE_THEME]: 'systeme' }, sombre: false }).documentElement.dataset.theme,
    ).toBe('clair');
  });

  it('préférence « réduire les animations » posée avant le rendu', () => {
    const doc = executerInline({ stocke: { [CLE_REDUIRE_ANIMATIONS]: 'true' } });
    expect(doc.documentElement.dataset.reduireAnimations).toBe('true');
    expect(executerInline().documentElement.dataset.reduireAnimations).toBeUndefined();
  });

  it('stockage indisponible (exception) : thème clair, aucun crash', () => {
    const doc = executerInline({ jette: true, sombre: true });
    expect(doc.documentElement.dataset.theme).toBe('clair');
    expect(doc.documentElement.dataset.reduireAnimations).toBeUndefined();
  });

  it('barre du navigateur : meta theme-color selon le thème, sans meta aucun crash', () => {
    expect(
      executerInline({ sombre: true }).querySelector('meta[name="theme-color"]').getAttribute('content'),
    ).toBe('#0E1411');
    expect(
      executerInline({ sombre: false }).querySelector('meta[name="theme-color"]').getAttribute('content'),
    ).toBe('#F8F7F2');
    expect(() => executerInline({ avecMeta: false })).not.toThrow();
  });
});
