/* Tests unitaires (Vitest) — lot B M5 « durcissement auth » (revue 2026-12-24) :
 *
 *   a. renvoyerLienVerification (api/auth.js) — POST /auth/renvoi-verif corps
 *      EXACT {matricule} (extra="forbid" du back) ;
 *   b. motDePasseOublie — POST /auth/mot-de-passe-oublie corps EXACT {email} ;
 *   c. reinitialiserMotDePasse — POST /auth/reinitialisation-mot-de-passe corps
 *      EXACT {token, nouveau_mot_de_passe} ;
 *   d. 429 TROP_DE_TENTATIVES -> libellé dédié « Trop de tentatives de connexion »
 *      (anti-bruteforce M5d).
 *
 * Mock axios (vi.mock client.js) comme les jalons précédents.
 */

import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../api/client.js', () => ({
  client: {
    get: vi.fn(() => Promise.resolve({ data: {} })),
    post: vi.fn(() => Promise.resolve({ data: {} })),
    patch: vi.fn(() => Promise.resolve({ data: {} })),
    delete: vi.fn(() => Promise.resolve({ data: {} })),
  },
}));

import { client } from '../api/client.js';
import { motDePasseOublie, reinitialiserMotDePasse, renvoyerLienVerification } from '../api/auth.js';
import { libelleErreur } from '../utils/erreurs.js';

beforeEach(() => {
  client.post.mockClear();
  client.post.mockImplementation(() => Promise.resolve({ data: {} }));
});

describe('renvoyerLienVerification (M5b)', () => {
  it('POST /auth/renvoi-verif avec le corps EXACT {matricule}', async () => {
    client.post.mockResolvedValueOnce({ data: { message: 'ok générique' } });
    const retour = await renvoyerLienVerification('24G00333');
    expect(client.post).toHaveBeenCalledWith('/auth/renvoi-verif', { matricule: '24G00333' });
    expect(retour.message).toBe('ok générique');
  });

  it("la réponse générique est affichée telle quelle (pas d'énumération)", async () => {
    client.post.mockResolvedValueOnce({
      data: { message: 'Si votre compte est en attente de verification, un nouveau lien vient de partir.' },
    });
    const retour = await renvoyerLienVerification('G133656');
    expect(retour.message).toContain('un nouveau lien vient de partir');
  });
});

describe('motDePasseOublie (M5c)', () => {
  it('POST /auth/mot-de-passe-oublie avec le corps EXACT {email}', async () => {
    client.post.mockResolvedValueOnce({ data: { message: 'lien parti' } });
    const retour = await motDePasseOublie('Prof.Test@enspd-udo.cm');
    expect(client.post).toHaveBeenCalledWith('/auth/mot-de-passe-oublie', {
      email: 'Prof.Test@enspd-udo.cm',
    });
    expect(retour.message).toBe('lien parti');
  });
});

describe('reinitialiserMotDePasse (M5c)', () => {
  it('POST /auth/reinitialisation-mot-de-passe corps EXACT {token, nouveau_mot_de_passe}', async () => {
    client.post.mockResolvedValueOnce({ data: { message: 'réinitialisé' } });
    const retour = await reinitialiserMotDePasse({
      token: 'a.b.c',
      nouveau_mot_de_passe: 'NouveauMotDePasse#2027',
    });
    expect(client.post).toHaveBeenCalledWith('/auth/reinitialisation-mot-de-passe', {
      token: 'a.b.c',
      nouveau_mot_de_passe: 'NouveauMotDePasse#2027',
    });
    expect(retour.message).toBe('réinitialisé');
  });

  it('401 TOKEN_EXPIRE -> libellé dédié (lien expiré, redemander)', () => {
    expect(
      libelleErreur({ status: 401, code: 'TOKEN_EXPIRE', message: 'expiré', details: {} })
    ).toContain('invalide ou expiré');
  });
});

describe('anti-bruteforce M5d : libellé 429', () => {
  it('429 TROP_DE_TENTATIVES -> message dédié avec la durée du blocage', () => {
    expect(
      libelleErreur({
        status: 429,
        code: 'TROP_DE_TENTATIVES',
        message: 'Trop de tentatives de connexion. Reessayez dans 15 minutes.',
        details: {},
      })
    ).toBe('Trop de tentatives de connexion : réessayez dans 15 minutes.');
  });

  it('429 sans code connu -> libellé générique « Trop de requêtes »', () => {
    expect(libelleErreur({ status: 429, code: 'AUTRE', message: '', details: {} })).toBe(
      'Trop de requêtes. Réessayez dans un instant.'
    );
  });
});

/* ------------------------------------------------------------------ C4 */
import { activerEnseignant } from '../api/admin.js';

describe("validation d'un compte enseignant (C4)", () => {
  beforeEach(() => {
    client.post.mockClear();
    client.post.mockImplementation(() => Promise.resolve({ data: {} }));
  });

  it('POST /admin/utilisateurs/{id}/activer-enseignant conforme (corps vide)', async () => {
    client.post.mockResolvedValueOnce({
      data: { id: 7, matricule: 'G133700', role: 'ENSEIGNANT', id_promotion: null, id_departement: null },
    });
    const retour = await activerEnseignant(7);
    expect(client.post).toHaveBeenCalledWith(
      '/admin/utilisateurs/7/activer-enseignant',
      {},
      { timeout: 30000 }
    );
    expect(retour.role).toBe('ENSEIGNANT');
  });

  it('409 STATUT_INCOMPATIBLE -> libellé dédié (cible non enseignante en validation)', () => {
    expect(
      libelleErreur({ status: 409, code: 'STATUT_INCOMPATIBLE', message: '', details: {} })
    ).toContain("n'est pas un enseignant en attente de validation");
  });

  it('403 COMPTE_EN_VALIDATION -> libellé dédié (login enseignant non validé)', () => {
    expect(
      libelleErreur({ status: 403, code: 'COMPTE_EN_VALIDATION', message: '', details: {} })
    ).toContain("en attente de validation par l'administration");
  });

  it('422 DOMAINE_NON_INSTITUTIONNEL (code historique) : restriction supprimée, repli générique', () => {
    // Reforme 2026-12-26 : le backend ne produit plus ce code (toute adresse e-mail
    // normale est acceptée) — s'il apparaissait, le libellé 422 générique s'applique.
    expect(
      libelleErreur({ status: 422, code: 'DOMAINE_NON_INSTITUTIONNEL', message: '', details: {} })
    ).toContain('Formulaire invalide');
  });
});
