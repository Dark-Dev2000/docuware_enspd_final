/* Appels API « Modération » — corps EXACTS du contrat ARCHITECTURE.md section 6
 * (Jalon 3 « Modération, Versions & Recherche ») et des schémas Pydantic du back :
 *
 *   GET  /api/moderation/queue            query : page, page_size
 *                                         -> QueueResponse {items: DocumentQueueItem[],
 *                                           total, page, page_size}
 *                                         DocumentQueueItem = fiche résumée de l'explorateur
 *                                         PLUS id_version (version EN_ATTENTE visée par la
 *                                         décision) et commentaire (du dépôt).
 *   POST /api/versions/{id_version}/decision   JSON : {decision: "VALIDE"|"REJETE", motif?}
 *                                         -> 200 DecisionResponse {id_version, id_document,
 *                                           decision, statut_version, statut_document,
 *                                           nombre_rejets}
 *                                         Erreurs : 409 DEJA_TRAITEE (verrou anti-double
 *                                         décision), 403 HORS_PERIMETRE (modérateur hors
 *                                         mandat), 404 INTROUVABLE, 422 VALIDATION_ERROR
 *                                         (motif manquant sur REJETE).
 *
 * La décision est réservée au MODERATEUR et à l'ADMINISTRATEUR (RBAC serveur) ; la
 * validation client du motif (OBLIGATOIRE non vide si REJETE) est faite dans
 * utils/moderation.js (validerDecision) SANS jamais doubler le contrôle serveur.
 * Le Bearer est ajouté par l'interceptor de client.js (refresh 401 unique préservé).
 *
 * En cas d'échec, la promesse est rejetée avec l'objet uniforme
 * {status, code, message, details} produit par src/api/client.js.
 */

import { client } from './client.js';

/** File de modération : documents EN_ATTENTE du périmètre, le plus ancien d'abord. */
export function file(params = {}) {
  const requete = {};
  for (const [cle, valeur] of Object.entries(params)) {
    if (valeur !== undefined && valeur !== null && valeur !== '') {
      requete[cle] = valeur;
    }
  }
  return client
    .get('/moderation/queue', { params: requete })
    .then((reponse) => reponse.data); // -> QueueResponse
}

/**
 * Décision de modération sur la version EN_ATTENTE visée.
 * @param {number} idVersion identifiant de la version (DocumentQueueItem.id_version)
 * @param {{decision: 'VALIDE'|'REJETE', motif?: string}} decision
 *   Le motif est omis du corps JSON s'il est vide après nettoyage (le back est en
 *   extra="forbid" ; VALIDE ne porte jamais de motif vide).
 */
export function decider(idVersion, { decision, motif }) {
  const corps = { decision };
  const motifNettoye = typeof motif === 'string' ? motif.trim() : '';
  if (motifNettoye !== '') {
    corps.motif = motifNettoye;
  }
  return client
    .post(`/versions/${idVersion}/decision`, corps, { timeout: 30000 })
    .then((reponse) => reponse.data); // 200 -> DecisionResponse
}
