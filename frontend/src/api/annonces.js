/* Appels API « Annonces » — corps EXACT du contrat ARCHITECTURE.md section 6 (Jalon 4)
 * et du schéma Pydantic AnnonceBody du back (extra="forbid", snake_case strict) :
 *
 *   POST /api/annonces   JSON : {titre (1-200), contenu (1-5000),
 *                                cible: "CLASSE"|"PROMOTION"|"AXE"|"FILIERE"|"DEPARTEMENT",
 *                                id_cible, id_promotion?}
 *                        -> 201 AnnonceResponse {id, cible, id_cible,
 *                           nombre_destinataires, date_creation}
 *
 * Cible CLASSE : id_cible = id du MODULE et id_promotion OBLIGATOIRE dans le corps
 * (une classe = un module enseigné à une promotion — validation client bloquante,
 * 422 sinon). Pour les autres cibles, id_promotion est OMIS du corps.
 * Accès : ENSEIGNANT / MODERATEUR / ADMINISTRATEUR (RBAC serveur, garde de rôle client).
 *
 * En cas d'échec, la promesse est rejetée avec l'objet uniforme
 * {status, code, message, details} produit par src/api/client.js.
 */

import { client } from './client.js';

/** Publie une annonce ciblée ; le back résout les destinataires ACTIF (fan-out 1
 * notification ANNONCE par destinataire, l'auteur ne la reçoit jamais). */
export function publierAnnonce(corps) {
  return client
    .post('/annonces', corps, { timeout: 30000 })
    .then((reponse) => reponse.data); // 201 -> AnnonceResponse
}
