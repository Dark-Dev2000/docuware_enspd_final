/* Appels API « Notifications » — corps EXACTS du contrat ARCHITECTURE.md section 6
 * (Jalon 3 « Modération, Versions & Recherche ») et des schémas Pydantic du back :
 *
 *   GET   /api/notifications              query : lues (true|false, optionnel), page,
 *                                         page_size
 *                                         -> NotificationListResponse {items, total, page,
 *                                           page_size, non_lues}
 *                                         NotificationItem = {id, type, titre, contenu,
 *                                           id_document, lue, date_creation}
 *                                         IMPORTANT : non_lues est TOUJOURS global (compteur
 *                                           hors filtre lues) — c'est ce qui permet au hook
 *                                           useNotifications de charger le badge avec
 *                                           ?lues=false&page_size=1 (une requête minuscule).
 *   PATCH /api/notifications/{id}/read    -> 200 {id, lue: true}
 *                                         404 INTROUVABLE si inconnue ou appartenant à un
 *                                         autre utilisateur (pas de fuite d'existence).
 *
 * Le Bearer est ajouté par l'interceptor de client.js (refresh 401 unique préservé).
 * En cas d'échec, la promesse est rejetée avec l'objet uniforme
 * {status, code, message, details} produit par src/api/client.js.
 */

import { client } from './client.js';

/** Boîte de réception de l'utilisateur courant (tri date_creation DESC côté back). */
export function lister(params = {}) {
  const requete = {};
  for (const [cle, valeur] of Object.entries(params)) {
    if (valeur !== undefined && valeur !== null && valeur !== '') {
      requete[cle] = valeur;
    }
  }
  return client
    .get('/notifications', { params: requete })
    .then((reponse) => reponse.data); // -> NotificationListResponse
}

/** Marque une notification comme lue (200 {id, lue:true} ; 404 si autrui). */
export function marquerLue(id) {
  return client
    .patch(`/notifications/${id}/read`)
    .then((reponse) => reponse.data); // -> NotificationLueResponse
}
