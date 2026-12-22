/* Validation client de la décision de modération (Jalon 3).
 *
 * Contrat : POST /versions/{id_version}/decision — corps {decision: "VALIDE"|"REJETE",
 * motif?} ; le back (DecisionBody) exige un motif OBLIGATOIRE non vide si REJETE
 * (sinon 422) et le facultatif si VALIDE. Cette règle est DOUBLÉE côté client de
 * façon BLOQUANTE (le bouton Rejeter reste désactivé tant que le motif est vide)
 * sans jamais se substituer au contrôle serveur, qui reste le contrôle final.
 */

export const DECISIONS = ['VALIDE', 'REJETE'];

/**
 * Valide une décision avant envoi.
 * @param {string} decision "VALIDE" | "REJETE"
 * @param {string|null|undefined} motif motif saisi (peut contenir des espaces)
 * @returns {{ok: boolean, message: string|null}} message = libellé UI si invalide
 */
export function validerDecision(decision, motif) {
  if (!DECISIONS.includes(decision)) {
    return { ok: false, message: 'Choisissez une décision (valider ou rejeter).' };
  }
  const motifNettoye = typeof motif === 'string' ? motif.trim() : '';
  if (decision === 'REJETE' && motifNettoye === '') {
    return { ok: false, message: 'Le motif est obligatoire pour un rejet.' };
  }
  return { ok: true, message: null };
}

/** Un dépôt EN_ATTENTE est-il une décision encore possible ? (verrou serveur : 409). */
export function estDecisionPossible(item) {
  return item?.statut === 'EN_ATTENTE' && Number.isFinite(Number(item?.id_version));
}

/* ------------------------------------------------------------------ *
 *  Jalon 4 — suggestion de suppression et avertissements               *
 * ------------------------------------------------------------------ */

export const NATURES_MESURE = ['AVERTISSEMENT', 'SUSPENSION'];

/** Confirmation renforcée affichée avant l'envoi d'une SUSPENSION (contrat écran). */
export const MESSAGE_CONFIRMATION_SUSPENSION = 'La cible ne pourra plus se connecter.';

const MOTIF_MAX = 1000;

/**
 * Valide le motif d'une suggestion de suppression (POST /moderation/requetes,
 * cible DOCUMENT|COMPTE) : OBLIGATOIRE, 1 à 1000 caractères — même pattern que le
 * motif REJETE du Jalon 3 (bouton désactivé tant que le motif est vide).
 */
export function validerMotifSuppression(motif) {
  const motifNettoye = typeof motif === 'string' ? motif.trim() : '';
  if (motifNettoye === '') {
    return { ok: false, message: 'Le motif est obligatoire (1000 caractères maximum).' };
  }
  if (motifNettoye.length > MOTIF_MAX) {
    return { ok: false, message: `Le motif ne peut pas dépasser ${MOTIF_MAX} caractères.` };
  }
  return { ok: true, message: null };
}

/**
 * Valide un avertissement / une suspension (POST /moderation/avertissements) :
 * nature AVERTISSEMENT|SUSPENSION et motif OBLIGATOIRE (1-1000).
 */
export function validerAvertissement({ nature, motif } = {}) {
  if (!NATURES_MESURE.includes(nature)) {
    return {
      ok: false,
      message: 'Choisissez la nature de la mesure (avertissement ou suspension).',
    };
  }
  const motifNettoye = typeof motif === 'string' ? motif.trim() : '';
  if (motifNettoye === '') {
    return { ok: false, message: 'Le motif est obligatoire (1000 caractères maximum).' };
  }
  if (motifNettoye.length > MOTIF_MAX) {
    return { ok: false, message: `Le motif ne peut pas dépasser ${MOTIF_MAX} caractères.` };
  }
  return { ok: true, message: null };
}

/* ------------------------------------------------------------------ *
 *  Jalon 4 — libellés français des types de notification               *
 * ------------------------------------------------------------------ */

/** Badge de type des cartes de notifications (type String extensible côté back ;
 * tout type imprévu reste affiché brut). Les types Jalon 3 restent couverts. */
export const LIBELLES_TYPES_NOTIFICATION = {
  DECISION_MODERATION: 'Décision de modération',
  ALERTE_REJETS: 'Alerte : rejets cumulés',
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
