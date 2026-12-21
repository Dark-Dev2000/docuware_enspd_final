/* Appels API « Référentiels » — contrat ARCHITECTURE.md section 6 (Jalon 2).
 *
 *   GET /api/referentiels   Bearer access_token
 *
 * Réponse (UNE requête, arborescence complète) :
 *   {
 *     departements: [{id, code, nom, filieres: [{id, code, nom, niveau_debut_division,
 *                    axes: [{id, code, nom, niveau_debut_division}]}]}],
 *     filieres_tronc_commun: [{id, code, nom}],
 *     promotions: [{id, code, libelle, niveau, annee_academique}],
 *     modules: [{id, code, nom, id_filiere, id_axe}],
 *     types_documents: [{id, code, libelle, extensions: [".pdf", ...]}],
 *     extensions: [{id, extension, mime}],
 *   }
 *
 * En cas d'échec, la promesse est rejetée avec l'objet uniforme
 * {status, code, message, details} produit par src/api/client.js.
 */

import { client } from './client.js';

/** Arborescence complète des référentiels (une seule réponse, contrats Jalon 2). */
export function getReferentiels() {
  return client.get('/referentiels').then((reponse) => reponse.data);
}
