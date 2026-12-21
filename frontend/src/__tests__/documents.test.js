/* Tests unitaires (Vitest) des validations client du Jalon 2 :
 * taille ≤ 20 Mo, extension autorisée pour le type choisi, images du scan (1-10,
 * MIME image/*), valeur d'attribut accept calculée depuis le référentiel.
 */

import { describe, expect, it } from 'vitest';
import {
  MAX_IMAGES_SCAN,
  TAILLE_MAX_OCTETS,
  acceptDepuisTypes,
  extensionDe,
  tailleLisible,
  validerFichier,
  validerImagesScan,
} from '../utils/documents.js';
import { libelleErreur } from '../utils/erreurs.js';

describe('extensionDe', () => {
  it('extrait l\'extension en minuscules', () => {
    expect(extensionDe('Cours_Chapitre_1.PDF')).toBe('pdf');
    expect(extensionDe('notes.md')).toBe('md');
  });
  it("renvoie '' sans extension", () => {
    expect(extensionDe('sans_extension')).toBe('');
    expect(extensionDe('')).toBe('');
  });
});

describe('validerFichier (taille puis extension)', () => {
  const EXTENSIONS_PDF = ['pdf'];

  it('accepte un PDF sous la limite', () => {
    const resultat = validerFichier({ name: 'cours.pdf', size: 1024 }, EXTENSIONS_PDF);
    expect(resultat.ok).toBe(true);
    expect(resultat.message).toBeNull();
  });

  it('refuse un fichier de 21 Mo avec le message exact du contrat', () => {
    const resultat = validerFichier(
      { name: 'gros.pdf', size: TAILLE_MAX_OCTETS + 1024 * 1024 },
      EXTENSIONS_PDF
    );
    expect(resultat.ok).toBe(false);
    expect(resultat.message).toBe('Fichier trop volumineux — 20 Mo maximum.');
  });

  it("laisse passer une extension .pdf déclarée (le MIME réel est contrôlé SERVEUR : 415 affiché via libelleErreur)", () => {
    // un JPEG renommé en .pdf passe la validation client d'extension ; c'est le
    // back qui détecte le MIME réel et renvoie 415 TYPE_NON_AUTORISE (cas d).
    const resultat = validerFichier({ name: 'image_renommee.pdf', size: 500 }, EXTENSIONS_PDF);
    expect(resultat.ok).toBe(true);
  });

  it('refuse une extension hors liste du référentiel', () => {
    const resultat = validerFichier({ name: 'archive.exe', size: 500 }, ['pdf', 'docx']);
    expect(resultat.ok).toBe(false);
    expect(resultat.message).toContain('.pdf, .docx');
  });
});

describe('libelleErreur — codes Jalon 2 (413 / 415 / 404 / 403)', () => {
  it('413 FICHIER_TROP_VOLUMINEUX : message exact du contrat', () => {
    const libelle = libelleErreur({
      status: 413, code: 'FICHIER_TROP_VOLUMINEUX', message: 'taille', details: {},
    });
    expect(libelle).toBe('Fichier trop volumineux — 20 Mo maximum.');
  });

  it('415 TYPE_NON_AUTORISE : message complété du couple type <-> extension (details)', () => {
    const libelle = libelleErreur({
      status: 415, code: 'TYPE_NON_AUTORISE',
      message: 'Cette extension n\'est pas autorisee pour ce type de document.',
      details: { extension: 'pdf', extensions_autorisees: ['pdf', 'docx'] },
    });
    expect(libelle).toContain('Type de fichier non autorisé pour ce type de document.');
    expect(libelle).toContain('.pdf, .docx');
  });

  it('404 INTROUVABLE : référence inconnue', () => {
    const libelle = libelleErreur({ status: 404, code: 'INTROUVABLE', message: 'x', details: {} });
    expect(libelle).toBe('Référence inconnue — rechargez la page.');
  });

  it('403 ACCES_REFUSE : accès refusé', () => {
    const libelle = libelleErreur({ status: 403, code: 'ACCES_REFUSE', message: 'x', details: {} });
    expect(libelle).toBe('Accès refusé.');
  });
});

describe('validerImagesScan (1 à 10 images, MIME image/*, taille)', () => {
  it('refuse zéro image', () => {
    expect(validerImagesScan([]).ok).toBe(false);
  });

  it(`refuse plus de ${MAX_IMAGES_SCAN} images`, () => {
    const trop = Array.from({ length: MAX_IMAGES_SCAN + 1 }, (_, i) => ({
      name: `page_${i}.jpg`,
      size: 100,
      type: 'image/jpeg',
    }));
    expect(validerImagesScan(trop).ok).toBe(false);
    expect(validerImagesScan(trop).message).toContain('images maximum');
  });

  it('refuse un fichier non image/*', () => {
    const resultat = validerImagesScan([
      { name: 'faux.png', size: 100, type: 'application/pdf' },
    ]);
    expect(resultat.ok).toBe(false);
    expect(resultat.message).toContain("n'est pas une image");
  });

  it('accepte 2 images valides', () => {
    const resultat = validerImagesScan([
      { name: 'page_1.jpg', size: 100, type: 'image/jpeg' },
      { name: 'page_2.png', size: 200, type: 'image/png' },
    ]);
    expect(resultat.ok).toBe(true);
  });
});

describe('affichage', () => {
  it('taille lisible en Ko et Mo', () => {
    expect(tailleLisible(512)).toBe('512 o');
    expect(tailleLisible(2048)).toBe('2.0 Ko');
    expect(tailleLisible(21 * 1024 * 1024)).toBe('21.0 Mo');
  });

  it('accept calculé depuis les extensions du type choisi', () => {
    const types = [
      { id: 1, extensions: ['pdf', 'docx'] },
      { id: 4, extensions: ['pdf'] },
    ];
    expect(acceptDepuisTypes(types, 1)).toBe('.pdf,.docx');
    expect(acceptDepuisTypes(types, 4)).toBe('.pdf');
    expect(acceptDepuisTypes(types, null)).toBe('.pdf,.docx');
  });
});
