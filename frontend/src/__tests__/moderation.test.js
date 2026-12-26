/* Tests unitaires (Vitest) des règles client du Jalon 3 « Modération, Versions & Recherche » :
 * décision de modération (motif OBLIGATOIRE non vide si REJETE — la règle serveur reste
 * le contrôle final), libellés français des nouveaux codes d'erreur back
 * (409 DEJA_TRAITEE, 409 DOUBLON_VERSION, 403 HORS_PERIMETRE, 422 champ q de la
 * recherche), état lisible d'un item de la bannette et badges de statut.
 */

import { describe, expect, it } from 'vitest';
import { estDecisionPossible, validerDecision } from '../utils/moderation.js';
import { libelleErreur } from '../utils/erreurs.js';
import { LIBELLES_STATUTS } from '../utils/documents.js';

describe('validerDecision (motif obligatoire si REJETE)', () => {
  it('refuse un rejet sans motif', () => {
    const resultat = validerDecision('REJETE', '');
    expect(resultat.ok).toBe(false);
    expect(resultat.message).toBe('Le motif est obligatoire pour un rejet.');
  });

  it('refuse un rejet avec un motif uniquement composé d\'espaces', () => {
    const resultat = validerDecision('REJETE', '   \n\t  ');
    expect(resultat.ok).toBe(false);
    expect(resultat.message).toBe('Le motif est obligatoire pour un rejet.');
  });

  it('accepte un rejet avec un motif renseigné', () => {
    const resultat = validerDecision('REJETE', 'Figure 3 illisible, merci de resscanner.');
    expect(resultat.ok).toBe(true);
    expect(resultat.message).toBeNull();
  });

  it('accepte une validation sans motif (facultatif)', () => {
    const resultat = validerDecision('VALIDE', '');
    expect(resultat.ok).toBe(true);
    expect(resultat.message).toBeNull();
  });

  it('accepte une validation avec un motif complémentaire', () => {
    expect(validerDecision('VALIDE', 'Bien documenté.').ok).toBe(true);
  });

  it('refuse une décision inconnue (le corps du back est en Literal["VALIDE","REJETE"])', () => {
    const resultat = validerDecision('ARCHIVE', 'x');
    expect(resultat.ok).toBe(false);
    expect(resultat.message).toBe('Choisissez une décision (valider ou rejeter).');
  });
});

describe('estDecisionPossible (item de la bannette)', () => {
  it('accepte un item EN_ATTENTE avec une version cible', () => {
    expect(estDecisionPossible({ statut: 'EN_ATTENTE', id_version: 42 })).toBe(true);
  });

  it('refuse un item au statut autre que EN_ATTENTE', () => {
    expect(estDecisionPossible({ statut: 'VALIDE', id_version: 42 })).toBe(false);
    expect(estDecisionPossible({ statut: 'TRAITEMENT_OCR', id_version: 42 })).toBe(false);
  });

  it('refuse un item sans identifiant de version', () => {
    expect(estDecisionPossible({ statut: 'EN_ATTENTE' })).toBe(false);
    expect(estDecisionPossible(null)).toBe(false);
  });
});

describe('libellés des erreurs Jalon 3 (format uniforme {status, code, message, details})', () => {
  it('409 DEJA_TRAITEE : dépôt déjà traité par un autre modérateur', () => {
    expect(
      libelleErreur({ status: 409, code: 'DEJA_TRAITEE', message: '…', details: {} })
    ).toBe('Ce dépôt a déjà été traité par un autre modérateur.');
  });

  it('409 VERSION_NON_COURANTE : version courante seulement (revue C2)', () => {
    expect(
      libelleErreur({ status: 409, code: 'VERSION_NON_COURANTE', message: '…', details: {} })
    ).toBe('Une nouvelle version a été déposée entre-temps : seule la version courante peut être traitée.');
  });

  it('409 DOUBLON_VERSION : fichier déjà version existante du document', () => {
    expect(
      libelleErreur({ status: 409, code: 'DOUBLON_VERSION', message: '…', details: {} })
    ).toBe('Ce fichier est déjà la version actuelle de ce document.');
  });

  it('403 HORS_PERIMETRE : hors périmètre de modération', () => {
    expect(
      libelleErreur({
        status: 403,
        code: 'HORS_PERIMETRE',
        message: 'Ce document est hors de votre perimetre de moderation.',
        details: {},
      })
    ).toBe('Document hors de votre périmètre de modération.');
  });

  it('422 avec le champ q (recherche) : libellé dédié', () => {
    expect(
      libelleErreur({
        status: 422,
        code: 'VALIDATION_ERROR',
        message: 'Corps de requête invalide…',
        details: [{ champ: 'q', message: 'String should have at least 1 character', type: 'too_short' }],
      })
    ).toBe('Saisissez un terme de recherche (1 à 200 caractères).');
  });

  it('409 MATRICULE_DEJA_UTILISE : message dédié au matricule (reforme 2026-12-26)', () => {
    expect(
      libelleErreur({ status: 409, code: 'MATRICULE_DEJA_UTILISE', message: '…', details: {} })
    ).toBe(
      'Ce matricule est déjà utilisé par un compte existant et vérifié — connectez-vous directement ou utilisez « Mot de passe oublié ».'
    );
  });

  it('409 EMAIL_DEJA_UTILISE : message dédié à l\'e-mail (fin du message fusionné)', () => {
    expect(
      libelleErreur({ status: 409, code: 'EMAIL_DEJA_UTILISE', message: '…', details: {} })
    ).toBe(
      'Cette adresse e-mail est déjà utilisée par un compte existant et vérifié — connectez-vous directement ou utilisez « Mot de passe oublié ».'
    );
  });

  it('403 ACCES_REFUSE (RBAC queue/decision hors rôle) : accès refusé', () => {
    expect(
      libelleErreur({ status: 403, code: 'ACCES_REFUSE', message: 'Role insuffisant…', details: {} })
    ).toBe('Accès refusé.');
  });
});

describe('badges et libellés (Jalon 3)', () => {
  it('REJETE dispose d\'un libellé français (BadgeStatut l\'affiche en rouge)', () => {
    expect(LIBELLES_STATUTS.REJETE).toBe('Rejeté');
    expect(LIBELLES_STATUTS.EN_ATTENTE).toBe('En attente');
    expect(LIBELLES_STATUTS.TRAITEMENT_OCR).toBe('Traitement OCR');
  });
});
