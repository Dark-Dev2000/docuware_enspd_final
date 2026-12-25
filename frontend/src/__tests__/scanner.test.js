/* Tests unitaires (Vitest) du LOT 2 (refonte-ui) — scanner caméra intégré.
 *
 * Couverture des exigences du lot :
 *   1. diagnostic caméra AVANT ouverture : contexte sécurisé (HTTPS/localhost)
 *      requis, getUserMedia présent ; replis HTTPS_REQUIS / INDISPONIBLE ;
 *   2. échecs getUserMedia traduits en messages français lisibles avec repli
 *      « Choisir des fichiers » (permission refusée, aucune caméra, caméra
 *      occupée, contraintes incompatibles, erreur inconnue — jamais undefined) ;
 *   3. démarrage du flux : contraintes caméra arrière 1080p sans audio, repli
 *      générique {video:true} sur OverconstrainedError, propagation des autres
 *      erreurs (le composant affichera le message traduit) ;
 *   4. arrêt du flux : TOUTES les tracks stoppées (la caméra est relâchée dès
 *      la fermeture / le pivot), sans crash sur flux absent ou malformé ;
 *   5. capture d'une page : canvas à la résolution INTRINSÈQUE du flux,
 *      JPEG 0,92, nom renuméroté scan-page-NN.jpg, refus d'un flux non prêt ;
 *   6. fusion des pages : plafond des 10 images du contrat POST /ocr/scan.
 *
 * Environnement node : canvas et fabrique de fichier injectés — même technique
 * que les faux DOM de theme.test.js.
 */

import { describe, expect, it } from 'vitest';
import {
  arreterFlux,
  capturerPage,
  demarrerFlux,
  diagnosticCamera,
  fusionnerPages,
  messageErreurCamera,
  nomPageScan,
} from '../utils/camera.js';

describe('diagnosticCamera (avertissements AVANT d\u2019ouvrir la caméra)', () => {
  const navigateurComplet = { mediaDevices: { getUserMedia: async () => {} } };

  it('contexte sécurisé + getUserMedia -> OK', () => {
    expect(
      diagnosticCamera({ fenetre: { isSecureContext: true }, navigateur: navigateurComplet })
    ).toBe('OK');
  });

  it('contexte NON sécurisé (http://IP) -> HTTPS_REQUIS même si getUserMedia existe', () => {
    expect(
      diagnosticCamera({ fenetre: { isSecureContext: false }, navigateur: navigateurComplet })
    ).toBe('HTTPS_REQUIS');
  });

  it('sans fenêtre connue -> HTTPS_REQUIS (défaut prudent)', () => {
    expect(
      diagnosticCamera({ fenetre: undefined, navigateur: navigateurComplet })
    ).toBe('HTTPS_REQUIS');
  });

  it('contexte sécurisé mais getUserMedia absent -> INDISPONIBLE', () => {
    expect(diagnosticCamera({ fenetre: { isSecureContext: true }, navigateur: {} })).toBe(
      'INDISPONIBLE'
    );
    expect(
      diagnosticCamera({ fenetre: { isSecureContext: true }, navigateur: undefined })
    ).toBe('INDISPONIBLE');
  });
});

describe('messageErreurCamera (échecs getUserMedia traduits)', () => {
  it('permission refusée : message explicite + repli « Choisir des fichiers »', () => {
    const message = messageErreurCamera({ name: 'NotAllowedError' });
    expect(message).toContain('Accès à la caméra refusé');
    expect(message).toContain('Choisir des fichiers');
  });

  it('SecurityError traité comme un refus de permission', () => {
    expect(messageErreurCamera({ name: 'SecurityError' })).toBe(
      messageErreurCamera({ name: 'NotAllowedError' })
    );
  });

  it('aucune caméra détectée', () => {
    expect(messageErreurCamera({ name: 'NotFoundError' })).toContain('Aucune caméra');
  });

  it('caméra déjà utilisée par une autre application', () => {
    expect(messageErreurCamera({ name: 'NotReadableError' })).toContain('déjà utilisée');
  });

  it('erreur inconnue : message générique, jamais undefined ni stack trace', () => {
    const message = messageErreurCamera(new Error('boom'));
    expect(typeof message).toBe('string');
    expect(message.length).toBeGreaterThan(5);
    expect(messageErreurCamera(null)).toBe(messageErreurCamera(undefined));
  });
});

describe('demarrerFlux (contraintes + repli)', () => {
  it('demande la caméra arrière en 1080p, jamais d\u2019audio', async () => {
    const demandes = [];
    const mediaDevices = {
      getUserMedia: async (contraintes) => {
        demandes.push(contraintes);
        return 'FLUX';
      },
    };
    const flux = await demarrerFlux(mediaDevices, 'environment');
    expect(flux).toBe('FLUX');
    expect(demandes).toHaveLength(1);
    expect(demandes[0].audio).toBe(false);
    expect(demandes[0].video.facingMode).toEqual({ ideal: 'environment' });
    expect(demandes[0].video.width).toEqual({ ideal: 1920 });
    expect(demandes[0].video.height).toEqual({ ideal: 1080 });
  });

  it('OverconstrainedError -> repli générique {video:true}', async () => {
    const demandes = [];
    const mediaDevices = {
      getUserMedia: async (contraintes) => {
        demandes.push(contraintes);
        if (demandes.length === 1) {
          const erreur = new Error('contraintes refusées');
          erreur.name = 'OverconstrainedError';
          throw erreur;
        }
        return 'FLUX_REPLI';
      },
    };
    const flux = await demarrerFlux(mediaDevices, 'environment');
    expect(flux).toBe('FLUX_REPLI');
    expect(demandes[1]).toEqual({ video: true, audio: false });
  });

  it('propage les autres échecs (permission refusée) : le composant les traduira', async () => {
    const refus = new Error('refus');
    refus.name = 'NotAllowedError';
    const mediaDevices = {
      getUserMedia: async () => {
        throw refus;
      },
    };
    await expect(demarrerFlux(mediaDevices, 'environment')).rejects.toBe(refus);
  });
});

describe('arreterFlux (relâche la caméra)', () => {
  it('stoppe TOUTES les tracks du flux', () => {
    const stoppees = [];
    arreterFlux({
      getTracks: () => [
        { stop: () => stoppees.push(1) },
        { stop: () => stoppees.push(2) },
      ],
    });
    expect(stoppees).toEqual([1, 2]);
  });

  it('flux absent ou malformé : aucun crash', () => {
    expect(() => arreterFlux(null)).not.toThrow();
    expect(() => arreterFlux(undefined)).not.toThrow();
    expect(() => arreterFlux({})).not.toThrow();
  });
});

describe('capturerPage (frame -> fichier JPEG renuméroté)', () => {
  /* Faux canvas : enregistre les dimensions posées, les drawImage et les
   * appels toBlob ; renvoie le blob configuré. */
  function fauxCanvas({ blob = null } = {}) {
    const canvas = {
      largeurPosee: 0,
      hauteurPosee: 0,
      contextes: [],
      appelations: [],
      set width(valeur) {
        this.largeurPosee = valeur;
      },
      get width() {
        return this.largeurPosee;
      },
      set height(valeur) {
        this.hauteurPosee = valeur;
      },
      get height() {
        return this.hauteurPosee;
      },
      getContext() {
        const contexte = { dessins: [] };
        contexte.drawImage = (...args) => contexte.dessins.push(args);
        this.contextes.push(contexte);
        return contexte;
      },
      toBlob(retour, type, qualite) {
        this.appelations.push({ type, qualite });
        setTimeout(() => retour(blob), 0);
      },
    };
    return canvas;
  }

  const videoPrete = { videoWidth: 1280, videoHeight: 720 };
  const fabriqueFichier = (parts, nom, options) => ({
    contenu: parts[0],
    name: nom,
    type: options?.type,
  });

  it('capture à la résolution INTRINSÈQUE du flux, JPEG 0,92, nom renuméroté', async () => {
    const canvas = fauxCanvas({ blob: { taille: 4321 } });
    const fichier = await capturerPage(videoPrete, {
      numero: 2,
      fabriqueCanvas: () => canvas,
      fabriqueFichier,
    });
    expect(canvas.width).toBe(1280);
    expect(canvas.height).toBe(720);
    expect(canvas.contextes[0].dessins[0][0]).toBe(videoPrete);
    expect(canvas.appelations[0].type).toBe('image/jpeg');
    expect(canvas.appelations[0].qualite).toBeCloseTo(0.92);
    expect(fichier.name).toBe('scan-page-02.jpg');
    expect(fichier.type).toBe('image/jpeg');
    expect(fichier.contenu).toEqual({ taille: 4321 });
  });

  it('refuse de capturer un flux non prêt (videoWidth = 0)', async () => {
    await expect(
      capturerPage(
        { videoWidth: 0, videoHeight: 0 },
        { numero: 1, fabriqueCanvas: () => fauxCanvas(), fabriqueFichier }
      )
    ).rejects.toThrow(/pas prêt/);
  });

  it('toBlob sans blob -> erreur lisible (« Capture vide »)', async () => {
    const canvas = fauxCanvas({ blob: null });
    await expect(
      capturerPage(videoPrete, {
        numero: 1,
        fabriqueCanvas: () => canvas,
        fabriqueFichier,
      })
    ).rejects.toThrow(/Capture vide/);
  });
});

describe('noms et fusion des pages (contrat : 1 à 10 images)', () => {
  it('nomPageScan pose le numéro sur deux chiffres', () => {
    expect(nomPageScan(1)).toBe('scan-page-01.jpg');
    expect(nomPageScan(10)).toBe('scan-page-10.jpg');
  });

  it('fusionnerPages ajoute à la suite et plafonne à 10 images', () => {
    const existantes = [{ name: 'choisie.jpg' }];
    const nouvelles = Array.from({ length: 12 }, (_, i) => ({ name: `p${i}.jpg` }));
    const fusion = fusionnerPages(existantes, nouvelles);
    expect(fusion).toHaveLength(10);
    expect(fusion[0]).toEqual({ name: 'choisie.jpg' });
    expect(fusion[1]).toEqual({ name: 'p0.jpg' });
  });

  it('fusionnerPages tolère des listes vides ou absentes', () => {
    expect(fusionnerPages([], [])).toEqual([]);
    expect(fusionnerPages(undefined, [{ name: 'a.jpg' }])).toEqual([{ name: 'a.jpg' }]);
  });
});
