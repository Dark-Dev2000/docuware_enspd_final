/* Tests unitaires (Vitest) — B3 « rattachement promotion/département » (revue
 * 2026-12-24) :
 *
 *   a. validerRattachementEtudiant — promotion/département obligatoires pour un
 *      compte Étudiant (les deux, puis un à la fois) ; ok quand les deux sont fournis ;
 *   b. register (api/auth.js) — le payload étudiant PORTE id_promotion/id_departement,
 *      le payload enseignant les OMIT (champs optionnels, extra="forbid" du back) ;
 *   c. affecterUtilisateur (api/admin.js) — PATCH /admin/utilisateurs/{id}/affectation
 *      conforme, champs vides omis ; 404 PROMOTION_INTROUVABLE -> libellé dédié ;
 *   d. 422 CHAMP_REQUIS -> libellé « Champ obligatoire manquant ».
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
import { register, referentielsInscription } from '../api/auth.js';
import { affecterUtilisateur } from '../api/admin.js';
import { validerRattachementEtudiant } from '../utils/matricules.js';
import { libelleErreur } from '../utils/erreurs.js';

describe('validerRattachementEtudiant (B3 : inscription étudiant)', () => {
  it('refuse les deux champs absents', () => {
    const message = validerRattachementEtudiant(null, null);
    expect(message).toBe(
      'La promotion et le département sont obligatoires pour un compte Étudiant.'
    );
  });

  it('refuse la promotion seule manquante', () => {
    expect(validerRattachementEtudiant(null, 1)).toBe(
      'La promotion est obligatoire pour un compte Étudiant.'
    );
  });

  it('refuse le département seul manquant', () => {
    expect(validerRattachementEtudiant(1, null)).toBe(
      'Le département est obligatoire pour un compte Étudiant.'
    );
  });

  it('accepte le rattachement complet', () => {
    expect(validerRattachementEtudiant(1, 1)).toBeNull();
  });
});

describe('register (api/auth.js) — payload conforme au contrat B3', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("l'inscription étudiante porte id_promotion et id_departement", async () => {
    await register({
      matricule: '24G00333',
      email: '24g00333@enspd-udo.cm',
      nom: 'NDJANGO',
      prenom: 'Ulrich',
      mot_de_passe: 'MotDePasse#2026',
      id_promotion: 1,
      id_departement: 1,
    });
    expect(client.post).toHaveBeenCalledWith('/auth/register', {
      matricule: '24G00333',
      email: '24g00333@enspd-udo.cm',
      nom: 'NDJANGO',
      prenom: 'Ulrich',
      mot_de_passe: 'MotDePasse#2026',
      id_promotion: 1,
      id_departement: 1,
    });
  });

  it("l'inscription enseignante omet promotion et département (optionnels)", async () => {
    await register({
      matricule: 'G133656',
      email: 'g133656@enspd-udo.cm',
      nom: 'NDJANGO',
      prenom: 'Ulrich',
      mot_de_passe: 'MotDePasse#2026',
    });
    const corps = client.post.mock.calls[0][1];
    expect(corps).not.toHaveProperty('id_promotion');
    expect(corps).not.toHaveProperty('id_departement');
  });

  it('référentiels publics : GET /referentiels/inscription sans corps', async () => {
    await referentielsInscription();
    expect(client.get).toHaveBeenCalledWith('/referentiels/inscription');
  });
});

describe('affecterUtilisateur (api/admin.js, B3 : correction a posteriori)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    client.patch.mockResolvedValue({
      data: { id: 7, matricule: '24G90403', role: 'ETUDIANT', id_promotion: 1, id_departement: 1 },
    });
  });

  it('PATCH /admin/utilisateurs/{id}/affectation avec les deux ids', async () => {
    const reponse = await affecterUtilisateur(7, { id_promotion: 1, id_departement: 1 });
    expect(client.patch).toHaveBeenCalledWith(
      '/admin/utilisateurs/7/affectation',
      { id_promotion: 1, id_departement: 1 },
      { timeout: 30000 }
    );
    expect(reponse.matricule).toBe('24G90403');
  });

  it('les champs vides sont omis du corps (nettoyer)', async () => {
    await affecterUtilisateur(7, { id_promotion: 3, id_departement: '' });
    expect(client.patch.mock.calls[0][1]).toEqual({ id_promotion: 3 });
  });

  it('404 PROMOTION_INTROUVABLE -> libellé dédié', () => {
    expect(
      libelleErreur({
        status: 404,
        code: 'PROMOTION_INTROUVABLE',
        message: 'La promotion indiquée n\'existe pas.',
        details: {},
      })
    ).toBe('Référence inconnue — rechargez la page.');
  });
});

describe('libellé 422 CHAMP_REQUIS (B3)', () => {
  it('message avec le champ manquant en détail', () => {
    expect(
      libelleErreur({
        status: 422,
        code: 'CHAMP_REQUIS',
        message: "L'inscription étudiant exige la promotion et le département.",
        details: { champ: 'id_promotion' },
      })
    ).toBe('Champ obligatoire manquant : id_promotion.');
  });
});
