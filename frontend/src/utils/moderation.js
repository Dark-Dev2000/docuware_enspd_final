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
