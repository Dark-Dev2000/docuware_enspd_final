/* Tests unitaires (Vitest) du domaine Annonces & archivage (Jalon 4) :
 *
 *   d. Annonce — CLASSE sans promotion BLOQUANT (contrat : une classe = un module
 *      enseigné à une promotion), contenu vide / > 5000 BLOQUANT, titre > 200
 *      BLOQUANT, cas complet valide, POST /annonces conforme (id_promotion envoyé
 *      UNIQUEMENT pour CLASSE), confirmation « Annonce diffusée à N destinataires » ;
 *   f. Archivage — succès -> badge ARCHIVE (ArchiveResponse.statut), 409
 *      DEJA_ARCHIVEE -> « Ce document est déjà archivé. », corps {motif} omis si vide.
 *
 * Les mocks simulent les réponses du back (mêmes règles que les jalons précédents) :
 * vi.mock remplace src/api/client.js et l'on vérifie endpoints + corps exacts.
 */

import { describe, expect, it, vi } from 'vitest';

vi.mock('../api/client.js', () => ({
  client: {
    get: vi.fn(() => Promise.resolve({ data: {} })),
    post: vi.fn(() => Promise.resolve({ data: {} })),
    patch: vi.fn(() => Promise.resolve({ data: {} })),
    delete: vi.fn(() => Promise.resolve({ data: {} })),
  },
}));

import { client } from '../api/client.js';
import { publierAnnonce } from '../api/annonces.js';
import { archiverDocument } from '../api/documents.js';
import { confirmationPublication, validerAnnonce } from '../utils/annonces.js';
import { libelleErreur } from '../utils/erreurs.js';

describe('annonce (d) — validations bloquantes client', () => {
  it('CLASSE sans promotion -> bloquant avec le message du contrat', () => {
    const resultat = validerAnnonce({
      titre: 'Soutenances',
      contenu: 'Les soutenances démarrent lundi.',
      cible: 'CLASSE',
      id_cible: 12, // module
      id_promotion: null,
    });
    expect(resultat.ok).toBe(false);
    expect(resultat.message).toBe(
      'Pour une classe, la promotion est obligatoire (une classe = un module enseigné à une promotion).'
    );
  });

  it('contenu vide -> bloquant ; contenu de 5001 caractères -> bloquant', () => {
    const vide = validerAnnonce({ titre: 'Titre', contenu: '   ', cible: 'PROMOTION', id_cible: 1 });
    expect(vide.ok).toBe(false);
    expect(vide.message).toBe('Le contenu de l\u2019annonce est obligatoire.');

    const tropLong = validerAnnonce({
      titre: 'Titre',
      contenu: 'x'.repeat(5001),
      cible: 'PROMOTION',
      id_cible: 1,
    });
    expect(tropLong.ok).toBe(false);
    expect(tropLong.message).toBe('Le contenu ne peut pas dépasser 5000 caractères.');
  });

  it('titre vide ou de 201 caractères -> bloquant', () => {
    const vide = validerAnnonce({ titre: '', contenu: 'ok', cible: 'AXE', id_cible: 1 });
    expect(vide.ok).toBe(false);
    expect(vide.message).toBe('Le titre de l\u2019annonce est obligatoire.');

    const tropLong = validerAnnonce({ titre: 'x'.repeat(201), contenu: 'ok', cible: 'AXE', id_cible: 1 });
    expect(tropLong.ok).toBe(false);
    expect(tropLong.message).toBe('Le titre ne peut pas dépasser 200 caractères.');
  });

  it('cible inconnue ou cible référentielle non choisie -> bloquant', () => {
    expect(validerAnnonce({ titre: 'T', contenu: 'C', cible: 'TELEPATHIE', id_cible: 1 }).ok).toBe(false);
    expect(validerAnnonce({ titre: 'T', contenu: 'C', cible: 'PROMOTION' }).ok).toBe(false);
  });

  it('annonce complète PROMOTION et CLASSE -> valide', () => {
    expect(
      validerAnnonce({ titre: 'Rentrée', contenu: 'Bienvenue !', cible: 'PROMOTION', id_cible: 3 }).ok
    ).toBe(true);
    expect(
      validerAnnonce({
        titre: 'Examen GI405',
        contenu: 'Examen jeudi 8h, amphi B.',
        cible: 'CLASSE',
        id_cible: 12,
        id_promotion: 3,
      }).ok
    ).toBe(true);
  });
});

describe('annonce (d) — POST /annonces conforme et confirmation', () => {
  it('succès -> corps EXACT : id_promotion envoyé UNIQUEMENT pour CLASSE', async () => {
    client.post.mockResolvedValueOnce({
      data: { id: 9, cible: 'CLASSE', id_cible: 12, nombre_destinataires: 28 },
    });
    const reponse = await publierAnnonce({
      titre: 'Examen GI405',
      contenu: 'Examen jeudi 8h, amphi B.',
      cible: 'CLASSE',
      id_cible: 12,
      id_promotion: 3,
    });
    expect(client.post).toHaveBeenCalledWith(
      '/annonces',
      { titre: 'Examen GI405', contenu: 'Examen jeudi 8h, amphi B.', cible: 'CLASSE', id_cible: 12, id_promotion: 3 },
      { timeout: 30000 }
    );
    expect(reponse.nombre_destinataires).toBe(28);
  });

  it('cible PROMOTION : AUCUN id_promotion dans le corps (extra="forbid")', async () => {
    client.post.mockResolvedValueOnce({ data: { id: 10, cible: 'PROMOTION', id_cible: 3, nombre_destinataires: 41 } });
    await publierAnnonce({ titre: 'Rentrée', contenu: 'Bienvenue !', cible: 'PROMOTION', id_cible: 3 });
    expect(client.post).toHaveBeenLastCalledWith(
      '/annonces',
      { titre: 'Rentrée', contenu: 'Bienvenue !', cible: 'PROMOTION', id_cible: 3 },
      { timeout: 30000 }
    );
  });

  it('confirmation de publication : « Annonce diffusée à N destinataires »', () => {
    expect(confirmationPublication({ nombre_destinataires: 1 })).toBe(
      'Annonce diffusée à 1 destinataire.'
    );
    expect(confirmationPublication({ nombre_destinataires: 28 })).toBe(
      'Annonce diffusée à 28 destinataires.'
    );
    expect(confirmationPublication(undefined)).toBe('Annonce diffusée à 0 destinataire.');
  });
});

describe('archivage (f) — POST /documents/{id}/archive', () => {
  it('succès -> ArchiveResponse (statut ARCHIVE mis à jour immédiatement par la page)', async () => {
    client.post.mockResolvedValueOnce({
      data: { id: 42, statut: 'ARCHIVE', date_archive: '2026-01-05T10:00:00Z' },
    });
    const reponse = await archiverDocument(42, 'Contenu obsolète remplacé par la version officielle');
    expect(client.post).toHaveBeenCalledWith(
      '/documents/42/archive',
      { motif: 'Contenu obsolète remplacé par la version officielle' },
      { timeout: 30000 }
    );
    expect(reponse.statut).toBe('ARCHIVE');
  });

  it('motif vide -> corps ABSENT du POST (extra="forbid" côté back)', async () => {
    client.post.mockResolvedValueOnce({ data: { id: 42, statut: 'ARCHIVE' } });
    await archiverDocument(42, '   ');
    expect(client.post).toHaveBeenLastCalledWith('/documents/42/archive', undefined, {
      timeout: 30000,
    });
  });

  it('409 DEJA_ARCHIVEE -> message dédié « Ce document est déjà archivé. »', () => {
    expect(
      libelleErreur({
        status: 409,
        code: 'DEJA_ARCHIVEE',
        message: 'Ce document est deja archive.',
        details: {},
      })
    ).toBe('Ce document est déjà archivé.');
  });
});
