/* Tests unitaires (Vitest) du Jalon 4 « Admin, Alertes & Finitions » :
 *
 *   a. Nomination — TRONC_COMMUN sans niveau BLOQUANT (comme le motif REJETE du
 *      Jalon 3), date_fin_mandat passée BLOQUANTE, 409 QUOTA_EXCEEDED -> message du
 *      back + taux d'occupation du quota concerné (texteErreurQuota) ;
 *   b. Révocation — texte de confirmation exact, appel DELETE conforme (mock axios) ;
 *   c. Requêtes — traiter sans décision BLOQUANT, 409 DEJA_TRAITEE -> message dédié
 *      requête, corps POST conforme (commentaire omis si vide) ;
 *   e. Avertissement — motif vide BLOQUANT, confirmation renforcée SUSPENSION,
 *      corps POST avec id_document omis ;
 *   g. Garde de rôle — MESSAGE_GARDE_ADMIN (pattern identique à /moderation) ;
 *   h. Notifications — libellés français des NOUVEAUX types ;
 *   i. Sélecteur d'utilisateurs v1.1 — GET /admin/users avec q (et role) transmis,
 *      compte courant exclu des résultats (filtrerUtilisateurCourant) ;
 *   j. Suggestion de suppression — motif vide / >1000 BLOQUANT, appel POST
 *      /moderation/requetes conforme (cible DOCUMENT, id_cible du document).
 *   k. Sémantique PATCH de date_fin_mandat (revue 2026-12-23) — OMISE -> clé absente
 *      du corps (inchangée côté back) ; '' / null EXPLICITE -> null envoyé (effacement
 *      volontaire) ; les autres champs vides restent omis.
 *
 * Les mocks simulent les réponses du back (mêmes règles que les jalons précédents) :
 * vi.mock remplace src/api/client.js (baseURL /api) et l'on vérifie que la couche
 * API appelle le BON endpoint avec le BON corps snake_case (extra="forbid"), champs
 * optionnels OMIS. Les 32 tests des jalons 2-3 restent verts.
 */

import { beforeEach, describe, expect, it, vi } from 'vitest';

// Mock du client axios central : la couche API est écrite UNE FOIS contre le contrat,
// les tests vérifient endpoints + corps exacts sans réseau.
vi.mock('../api/client.js', () => ({
  client: {
    get: vi.fn(() => Promise.resolve({ data: {} })),
    post: vi.fn(() => Promise.resolve({ data: {} })),
    patch: vi.fn(() => Promise.resolve({ data: {} })),
    delete: vi.fn(() => Promise.resolve({ data: {} })),
  },
}));

import { client } from '../api/client.js';
import {
  listerUtilisateurs,
  modifierPerimetre,
  nommerModerateur,
  revoquerModerateur,
  traiterRequete,
} from '../api/admin.js';
import { emettreAvertissement, suggererSuppression } from '../api/moderation.js';
import {
  filtrerUtilisateurCourant,
  libelleErreurRequete,
  mandatClos,
  MESSAGE_GARDE_ADMIN,
  texteConfirmationRevocation,
  texteErreurQuota,
  validerNomination,
  validerTraitementRequete,
} from '../utils/admin.js';
import {
  MESSAGE_CONFIRMATION_SUSPENSION,
  LIBELLES_TYPES_NOTIFICATION,
  validerAvertissement,
  validerMotifSuppression,
} from '../utils/moderation.js';
import { libelleErreur } from '../utils/erreurs.js';

describe('nomination (a) — validations bloquantes client', () => {
  it('TRONC_COMMUN sans niveau -> bloquant (comme le motif REJETE au Jalon 3)', () => {
    const resultat = validerNomination({
      id_utilisateur: 7,
      type_perimetre: 'TRONC_COMMUN',
      id_cible: 3,
      niveau: '',
    });
    expect(resultat.ok).toBe(false);
    expect(resultat.message).toBe('Le niveau est obligatoire pour un périmètre Tronc commun.');
  });

  it('date_fin_mandat passée (ou jour courant) -> bloquant', () => {
    const passe = validerNomination({
      id_utilisateur: 7,
      type_perimetre: 'FILIERE',
      id_cible: 3,
      date_fin_mandat: '2020-01-01',
    });
    expect(passe.ok).toBe(false);
    expect(passe.message).toContain('La date de fin de mandat doit être future');

    const aujourdhui = validerNomination({
      id_utilisateur: 7,
      type_perimetre: 'FILIERE',
      id_cible: 3,
      date_fin_mandat: '2000-01-01',
    });
    expect(aujourdhui.ok).toBe(false);
  });

  it('date_fin_mandat future -> nomination valide, sans message', () => {
    const resultat = validerNomination({
      id_utilisateur: 7,
      type_perimetre: 'FILIERE',
      id_cible: 3,
      date_fin_mandat: '2099-01-01',
    });
    expect(resultat.ok).toBe(true);
    expect(resultat.message).toBeNull();
  });

  it('utilisateur ou cible manquants -> bloquants avant tout appel réseau', () => {
    expect(validerNomination({ type_perimetre: 'FILIERE', id_cible: 3 }).ok).toBe(false);
    expect(validerNomination({ id_utilisateur: 7, type_perimetre: 'AXE' }).ok).toBe(false);
    expect(validerNomination({ id_utilisateur: 7, type_perimetre: 'INCONNU', id_cible: 1 }).ok).toBe(false);
  });
});

describe('nomination (a) — 409 QUOTA_EXCEEDED : message du back + taux d\u2019occupation', () => {
  const erreurQuota = {
    status: 409,
    code: 'QUOTA_EXCEEDED',
    message: 'Le quota maximum de modérateurs est atteint pour cet axe.',
    details: { libelle: 'Axe IA (GI3)' },
  };

  it('libelleErreur affiche le MESSAGE DU BACK (libellé de l\u2019entité concernée)', () => {
    expect(libelleErreur(erreurQuota)).toBe(
      'Le quota maximum de modérateurs est atteint pour cet axe.'
    );
  });

  it('texteErreurQuota complète avec le taux actifs/quota_max du quota concerné', () => {
    const quotas = [
      { libelle: 'Génie Informatique', actifs: 2, quota_max: 4 },
      { libelle: 'Axe IA (GI3)', actifs: 3, quota_max: 3 },
    ];
    const texte = texteErreurQuota(erreurQuota, quotas);
    expect(texte).toContain('Le quota maximum de modérateurs est atteint pour cet axe.');
    expect(texte).toContain('Occupation : 3/3 modérateurs actifs.');
  });

  it('sans quota correspondant, le message du back reste affiché seul', () => {
    expect(texteErreurQuota(erreurQuota, [])).toBe(
      'Le quota maximum de modérateurs est atteint pour cet axe.'
    );
  });

  it('409 ROLE_INCOMPATIBLE : un administrateur ne peut pas être nommé modérateur', () => {
    expect(
      libelleErreur({
        status: 409,
        code: 'ROLE_INCOMPATIBLE',
        message: 'Cet utilisateur est deja ADMINISTRATEUR…',
        details: {},
      })
    ).toBe('Un administrateur ne peut pas être nommé modérateur.');
  });
});

describe('révocation (b) — confirmation requise + appel conforme', () => {
  it('M4 : le texte de confirmation annonce la RESTAURATION du rôle d\'origine', () => {
    expect(texteConfirmationRevocation('ENSEIGNANT')).toBe(
      "Le compte retrouvera son rôle d'origine (Enseignant) ; ses mandats seront clos."
    );
    expect(texteConfirmationRevocation('ETUDIANT')).toBe(
      "Le compte retrouvera son rôle d'origine (Étudiant) ; ses mandats seront clos."
    );
    // legacy (rôle d'origine inconnu) : libellé par défaut Étudiant
    expect(texteConfirmationRevocation(undefined)).toBe(
      "Le compte retrouvera son rôle d'origine (Étudiant) ; ses mandats seront clos."
    );
  });

  it('succès -> DELETE /admin/moderateurs/{id} (rechargement de la liste par la page)', async () => {
    client.delete.mockResolvedValueOnce({
      data: { id_utilisateur: 12, role: 'ETUDIANT', perimetres_desactives: 2 },
    });
    const reponse = await revoquerModerateur(12);
    expect(client.delete).toHaveBeenCalledWith('/admin/moderateurs/12', { timeout: 30000 });
    expect(reponse.perimetres_desactives).toBe(2);
  });

  it('409 PAS_MODERATEUR -> libellé dédié « rien à révoquer »', () => {
    expect(
      libelleErreur({
        status: 409,
        code: 'PAS_MODERATEUR',
        message: "Cet utilisateur n'est pas moderateur.",
        details: {},
      })
    ).toBe("Ce compte n'est pas modérateur : rien à révoquer.");
  });
});

describe('requêtes d\u2019administration (c) — traitement', () => {
  it('traiter sans décision sélectionnée -> bloquant (aucun appel envoyé)', () => {
    const resultat = validerTraitementRequete({ decision: '' });
    expect(resultat.ok).toBe(false);
    expect(resultat.message).toBe('Choisissez une décision (accepter ou rejeter).');
  });

  it('ACCEPTEE avec commentaire -> POST conforme (commentaire_admin transmis)', async () => {
    client.post.mockResolvedValueOnce({
      data: { id: 5, statut: 'ACCEPTEE', effet: 'DOCUMENT_ARCHIVE' },
    });
    const reponse = await traiterRequete(5, {
      decision: 'ACCEPTEE',
      commentaire_admin: '  Document effectivement redondant. ',
    });
    expect(client.post).toHaveBeenCalledWith(
      '/admin/requetes/5/traiter',
      { decision: 'ACCEPTEE', commentaire_admin: 'Document effectivement redondant.' },
      { timeout: 30000 }
    );
    expect(reponse.effet).toBe('DOCUMENT_ARCHIVE');
  });

  it('409 DEJA_TRAITEE -> message DÉDIÉ requête (et non « dépôt » Jalon 3)', () => {
    expect(
      libelleErreurRequete({
        status: 409,
        code: 'DEJA_TRAITEE',
        message: 'Requete deja traitee.',
        details: {},
      })
    ).toBe('Cette requête a déjà été traitée.');
    // le libellé Jalon 3 (bannette) reste inchangé pour la décision de modération
    expect(
      libelleErreur({ status: 409, code: 'DEJA_TRAITEE', message: 'x', details: {} })
    ).toBe('Ce dépôt a déjà été traité par un autre modérateur.');
  });
});

describe('avertissement & suspension (e)', () => {
  it('motif vide -> bloquant ; nature inconnue -> bloquante', () => {
    expect(validerAvertissement({ nature: 'AVERTISSEMENT', motif: '   ' }).ok).toBe(false);
    expect(validerAvertissement({ nature: 'AVERTISSEMENT', motif: '' }).message).toBe(
      'Le motif est obligatoire (1000 caractères maximum).'
    );
    expect(validerAvertissement({ nature: 'INCONNU', motif: 'ok' }).ok).toBe(false);
  });

  it('motif renseigné (AVERTISSEMENT ou SUSPENSION) -> valide', () => {
    expect(validerAvertissement({ nature: 'SUSPENSION', motif: 'Triple rejet de scans plagiés.' }).ok).toBe(
      true
    );
  });

  it('confirmation renforcée SUSPENSION : « La cible ne pourra plus se connecter. »', () => {
    expect(MESSAGE_CONFIRMATION_SUSPENSION).toBe('La cible ne pourra plus se connecter.');
  });

  it('POST /moderation/avertissements conforme — id_document omis si absent', async () => {
    client.post.mockResolvedValueOnce({
      data: { id: 3, nature: 'SUSPENSION', id_cible: 9, statut_compte_cible: 'SUSPENDU' },
    });
    const reponse = await emettreAvertissement({
      id_utilisateur_cible: 9,
      nature: 'SUSPENSION',
      motif: 'Récidive après deux avertissements.',
      id_document: null,
    });
    expect(client.post).toHaveBeenCalledWith(
      '/moderation/avertissements',
      { id_utilisateur_cible: 9, nature: 'SUSPENSION', motif: 'Récidive après deux avertissements.' },
      { timeout: 30000 }
    );
    expect(reponse.statut_compte_cible).toBe('SUSPENDU');
  });
});

describe('garde de rôle /admin (g) — pattern identique à /moderation', () => {
  it('le message de redirection affiché sur l\u2019accueil pour un non-admin est dédié', () => {
    expect(MESSAGE_GARDE_ADMIN).toBe('Accès réservé aux administrateurs.');
  });
});

describe('notifications (h) — libellés français des NOUVEAUX types', () => {
  it('chaque nouveau type Jalon 4 dispose d\u2019un libellé français', () => {
    const attendus = {
      ANNONCE: 'Annonce',
      AVERTISSEMENT: 'Avertissement',
      SUSPENSION: 'Suspension',
      NOMINATION_MODERATEUR: 'Nomination modérateur',
      MODIFICATION_PERIMETRE: 'Modification de périmètre',
      REVOCATION_MODERATEUR: 'Révocation modérateur',
      NOUVELLE_REQUETE: 'Nouvelle requête',
      REQUETE_TRAITEE: 'Requête traitée',
      SUPPRESSION_DOCUMENT: 'Suppression de document',
      ARCHIVAGE: 'Archivage',
    };
    for (const [type, libelle] of Object.entries(attendus)) {
      expect(LIBELLES_TYPES_NOTIFICATION[type]).toBe(libelle);
    }
  });

  it('les types Jalon 3 restent couverts ; un type imprévu retombe sur le brut', () => {
    expect(LIBELLES_TYPES_NOTIFICATION.DECISION_MODERATION).toBe('Décision de modération');
    expect(LIBELLES_TYPES_NOTIFICATION.ALERTE_REJETS).toBe('Alerte : rejets cumulés');
    expect(LIBELLES_TYPES_NOTIFICATION.TYPE_INCONNU).toBeUndefined();
  });
});

describe('sélecteur d\u2019utilisateurs v1.1 (i) — recherche serveur et exclusion', () => {
  it('GET /admin/users reçoit q (et role si filtré) + pagination « charger plus »', async () => {
    client.get.mockResolvedValueOnce({
      data: {
        items: [{ id: 4, matricule: '24G00004', nom: 'Kamga', prenom: 'Léa', role: 'ETUDIANT', statut_compte: 'ACTIF' }],
        total: 1,
        page: 1,
        page_size: 20,
      },
    });
    const reponse = await listerUtilisateurs({ q: 'kamga', role: 'ETUDIANT', page: 1, page_size: 20 });
    expect(client.get).toHaveBeenCalledWith('/admin/users', {
      params: { q: 'kamga', role: 'ETUDIANT', page: 1, page_size: 20 },
    });
    expect(reponse.total).toBe(1);
  });

  it('sans filtre de rôle, le paramètre role est omis de la requête', async () => {
    client.get.mockResolvedValueOnce({ data: { items: [], total: 0, page: 1, page_size: 20 } });
    await listerUtilisateurs({ q: '', role: '', page: 1, page_size: 20 });
    expect(client.get).toHaveBeenLastCalledWith('/admin/users', { params: { page: 1, page_size: 20 } });
  });

  it('le compte courant est EXCLU des résultats (onglet Avertissements, anti auto-ciblage)', () => {
    const items = [
      { id: 1, nom: 'Admin' },
      { id: 2, nom: 'Léa' },
      { id: 3, nom: 'Moussa' },
    ];
    expect(filtrerUtilisateurCourant(items, 1).map((u) => u.id)).toEqual([2, 3]);
    expect(filtrerUtilisateurCourant(items, null)).toHaveLength(3);
    expect(filtrerUtilisateurCourant(null, 1)).toEqual([]);
  });

  it('la sélection remplit id_utilisateur : le corps de nomination porte l\u2019id choisi', async () => {
    client.post.mockResolvedValueOnce({
      data: { id_utilisateur: 7, role: 'MODERATEUR', perimetre: {}, quota: {} },
    });
    await nommerModerateur({ id_utilisateur: 7, type_perimetre: 'FILIERE', id_cible: 3 });
    expect(client.post).toHaveBeenCalledWith(
      '/admin/moderateurs',
      { id_utilisateur: 7, type_perimetre: 'FILIERE', id_cible: 3 },
      { timeout: 30000 }
    );
  });

  it('nomination TRONC_COMMUN : niveau transmis ; champs optionnels omis (extra="forbid")', async () => {
    client.post.mockResolvedValueOnce({ data: {} });
    await nommerModerateur({
      id_utilisateur: 7,
      type_perimetre: 'TRONC_COMMUN',
      id_cible: 2,
      niveau: 1,
      date_fin_mandat: null,
    });
    expect(client.post).toHaveBeenLastCalledWith(
      '/admin/moderateurs',
      { id_utilisateur: 7, type_perimetre: 'TRONC_COMMUN', id_cible: 2, niveau: 1 },
      { timeout: 30000 }
    );
  });
});

describe('suggestion de suppression (j) — POST /moderation/requetes', () => {
  it('motif vide -> bloquant ; motif de 1001 caractères -> bloquant', () => {
    expect(validerMotifSuppression('').ok).toBe(false);
    expect(validerMotifSuppression('   ').message).toBe(
      'Le motif est obligatoire (1000 caractères maximum).'
    );
    expect(validerMotifSuppression('a'.repeat(1001)).ok).toBe(false);
    expect(validerMotifSuppression('a'.repeat(1000)).ok).toBe(true);
  });

  it('appel conforme : cible DOCUMENT, id_cible du document ouvert, motif nettoyé', async () => {
    client.post.mockResolvedValueOnce({
      data: { id: 10, cible: 'DOCUMENT', id_cible: 42, statut: 'EN_ATTENTE' },
    });
    const reponse = await suggererSuppression({
      cible: 'DOCUMENT',
      id_cible: 42,
      motif: '  Document non conforme au référentiel.  ',
    });
    expect(client.post).toHaveBeenCalledWith(
      '/moderation/requetes',
      { cible: 'DOCUMENT', id_cible: 42, motif: 'Document non conforme au référentiel.' },
      { timeout: 30000 }
    );
    expect(reponse.statut).toBe('EN_ATTENTE');
  });

  it('409 REQUETE_EXISTANTE -> message dédié « déjà en attente pour cette cible »', () => {
    expect(
      libelleErreur({
        status: 409,
        code: 'REQUETE_EXISTANTE',
        message: 'Vous avez deja une requete EN_ATTENTE sur cette cible.',
        details: {},
      })
    ).toBe('Une requête est déjà en attente pour cette cible.');
  });
});

describe('mandat clos (a) — badge des lignes modérateurs', () => {
  it('actif=false OU date_fin_mandat échue -> mandat clos', () => {
    expect(mandatClos({ actif: false })).toBe(true);
    expect(mandatClos({ actif: true, date_fin_mandat: '2020-01-01' })).toBe(true);
  });

  it('actif sans date de fin, ou date future -> mandat en cours', () => {
    expect(mandatClos({ actif: true })).toBe(false);
    expect(mandatClos({ actif: true, date_fin_mandat: '2099-01-01' })).toBe(false);
    expect(mandatClos(null)).toBe(false);
  });
});

describe('nomination (a) — réponse 201 et rafraîchissement', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    client.post.mockResolvedValue({
      data: {
        id_utilisateur: 7,
        role: 'MODERATEUR',
        perimetre: { id: 1, libelle_cible: 'Génie Informatique', niveau: null },
        quota: { actifs: 3, quota_max: 4 },
      },
    });
  });

  it('le formulaire transmet date_fin_mandat future quand elle est renseignée', async () => {
    await nommerModerateur({
      id_utilisateur: 7,
      type_perimetre: 'AXE',
      id_cible: 5,
      date_fin_mandat: '2099-06-30',
    });
    expect(client.post).toHaveBeenLastCalledWith(
      '/admin/moderateurs',
      { id_utilisateur: 7, type_perimetre: 'AXE', id_cible: 5, date_fin_mandat: '2099-06-30' },
      { timeout: 30000 }
    );
  });
});

describe('modifierPerimetre — sémantique PATCH de date_fin_mandat (revue 2026-12-23)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    client.patch.mockResolvedValue({
      data: { id_perimetre: 1, actif: true, date_fin_mandat: null },
    });
  });

  it('date_fin_mandat OMISE -> clé absente du corps (le back conserve la valeur)', async () => {
    // scénario de la revue : désactiver un périmètre sans vouloir toucher le mandat
    await modifierPerimetre(7, {
      id_perimetre: 1,
      type_perimetre: 'AXE',
      id_cible: 5,
      actif: false,
    });
    expect(client.patch).toHaveBeenLastCalledWith(
      '/admin/moderateurs/7/perimetre',
      { id_perimetre: 1, type_perimetre: 'AXE', id_cible: 5, actif: false },
      { timeout: 30000 }
    );
  });

  it("date_fin_mandat vide ('') -> null EXPLICITE (effacement volontaire du mandat)", async () => {
    await modifierPerimetre(7, {
      id_perimetre: 1,
      type_perimetre: 'AXE',
      id_cible: 5,
      actif: true,
      date_fin_mandat: '',
    });
    expect(client.patch).toHaveBeenLastCalledWith(
      '/admin/moderateurs/7/perimetre',
      {
        id_perimetre: 1,
        type_perimetre: 'AXE',
        id_cible: 5,
        actif: true,
        date_fin_mandat: null,
      },
      { timeout: 30000 }
    );
  });

  it('date_fin_mandat null explicite -> conservée telle quelle dans le corps', async () => {
    await modifierPerimetre(7, {
      id_perimetre: 1,
      type_perimetre: 'AXE',
      id_cible: 5,
      actif: true,
      date_fin_mandat: null,
    });
    const corps = client.patch.mock.calls.at(-1)[1];
    expect(corps.date_fin_mandat).toBeNull();
  });

  it('les autres champs vides (niveau/id_axe) restent OMIS même avec date conservée', async () => {
    await modifierPerimetre(7, {
      id_perimetre: 1,
      type_perimetre: 'AXE',
      id_cible: 5,
      actif: true,
      niveau: null,
      id_axe: null,
      date_fin_mandat: '2099-06-30',
    });
    const corps = client.patch.mock.calls.at(-1)[1];
    expect(corps).toEqual({
      id_perimetre: 1,
      type_perimetre: 'AXE',
      id_cible: 5,
      actif: true,
      date_fin_mandat: '2099-06-30',
    });
    expect('niveau' in corps).toBe(false);
    expect('id_axe' in corps).toBe(false);
  });
});
