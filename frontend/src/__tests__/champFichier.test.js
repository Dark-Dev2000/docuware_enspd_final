/* Tests unitaires (Vitest) du LOT 4 (refonte-ui) — champ fichier francisé.
 *
 * Défaut visé : l'input `type="file"` natif du navigateur rend « Choose File » /
 * « No file chosen » dans la LOCALE du navigateur (Chromium en-US d'un jury) au
 * cœur de l'interface française. Correction : composant ChampFichier qui masque
 * l'input natif (sr-only) et rend le « chrome » du champ lui-même.
 *
 * Couverture des exigences du lot :
 *   1. état par défaut « Aucun fichier choisi », texte personnalisable ;
 *   2. fichier choisi : « nom — taille » via tailleLisible (o / Ko / Mo) ;
 *   3. le nom utilisateur est conservé TEL QUEL (aucune normalisation) ;
 *   4. cohérence stricte avec tailleLisible (même formatage que l'application) ;
 *   5. AUCUN libellé navigateur anglais dans le composant ni les deux pages
 *      intégratrices (DepotIndexation, ApercuVersions) ;
 *   6. contrat préservé : input natif masqué sr-only, name="fichier" exposé au
 *      formulaire englobant (form.elements.fichier), aria-live polite, anneau
 *      focus-within, comportement NON CONTRÔLÉ (onChange reçoit l'événement tel
 *      quel) — lecture du source, convention du projet (logique découplée du
 *      rendu).
 *
 * Environnement node : pas de rendu React — fonctions pures + lecture du source.
 */

import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { libelleSelection } from '../components/documents/ChampFichier.jsx';
import { tailleLisible } from '../utils/documents.js';

const source = readFileSync(
  fileURLToPath(new URL('../components/documents/ChampFichier.jsx', import.meta.url)),
  'utf8'
);
const depot = readFileSync(
  fileURLToPath(new URL('../pages/DepotIndexation.jsx', import.meta.url)),
  'utf8'
);
const versions = readFileSync(
  fileURLToPath(new URL('../pages/ApercuVersions.jsx', import.meta.url)),
  'utf8'
);

describe('libelleSelection (état du champ francisé)', () => {
  it('état par défaut : « Aucun fichier choisi »', () => {
    expect(libelleSelection(null)).toBe('Aucun fichier choisi');
    expect(libelleSelection(undefined)).toBe('Aucun fichier choisi');
  });

  it('texte « aucun fichier » personnalisable', () => {
    expect(libelleSelection(null, 'Pièce jointe')).toBe('Pièce jointe');
  });

  it('fichier choisi : « nom — taille » en octets', () => {
    expect(libelleSelection({ name: 'rapport-lot4.pdf', size: 512 })).toBe(
      'rapport-lot4.pdf — 512 o'
    );
  });

  it('fichier choisi : « nom — taille » en Ko', () => {
    expect(libelleSelection({ name: 'rapport-lot4.pdf', size: 2048 })).toBe(
      'rapport-lot4.pdf — 2.0 Ko'
    );
  });

  it('fichier choisi : « nom — taille » en Mo', () => {
    expect(libelleSelection({ name: 'rapport-lot4.pdf', size: 21 * 1024 * 1024 })).toBe(
      'rapport-lot4.pdf — 21.0 Mo'
    );
  });

  it('le nom choisi par l\'utilisateur est conservé TEL QUEL (aucune normalisation)', () => {
    const nom = 'Rapport Final (v2) — Copie.PDF';
    expect(libelleSelection({ name: nom, size: 1024 })).toBe(`${nom} — 1.0 Ko`);
  });

  it('cohérence stricte avec tailleLisible (même formatage que le reste de l\'application)', () => {
    for (const taille of [0, 999, 1024, 2048, 1048576, 5 * 1024 * 1024]) {
      const fichier = { name: 'fichier.pdf', size: taille };
      expect(libelleSelection(fichier)).toBe(`${fichier.name} — ${tailleLisible(taille)}`);
    }
  });
});

describe('contrat du composant (lecture du source — convention du projet)', () => {
  it('aucun libellé navigateur anglais dans le composant ni les pages intégratrices', () => {
    for (const texte of [source, depot, versions]) {
      expect(texte.includes('Choose File')).toBe(false);
      expect(texte.includes('No file chosen')).toBe(false);
    }
    expect(source.includes('Choisir un fichier…')).toBe(true);
    expect(source.includes('Aucun fichier choisi')).toBe(true);
  });

  it('contrat natif préservé : sr-only, name fichier, aria-live, focus-within, NON CONTRÔLÉ', () => {
    // l'input natif reste le vrai sélecteur, masqué visuellement seulement
    expect(source.includes('className="sr-only"')).toBe(true);
    // name="fichier" par défaut : form.elements.fichier (soumettreFichier)
    expect(source.includes("name = 'fichier'")).toBe(true);
    // état lisible par les lecteurs d'écran
    expect(source.includes('aria-live="polite"')).toBe(true);
    // anneau de focus design system sur le conteneur
    expect(source.includes('focus-within:ring-2')).toBe(true);
    // comportement NON CONTRÔLÉ : l'événement traverse TEL QUEL, aucune value React
    expect(source.includes('onChange(evenement)')).toBe(true);
    expect(source.includes('value=')).toBe(false);
  });
});
