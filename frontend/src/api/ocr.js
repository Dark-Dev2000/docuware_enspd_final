/* Appels API « OCR » — corps EXACTS du contrat ARCHITECTURE.md section 6 (Jalon 2) :
 *
 *   POST /api/ocr/scan              multipart : images (1 à 10 fichiers image), titre,
 *                                   description?, id_type, id_module, id_promotion,
 *                                   id_axe?, visibilite, commentaire?
 *                                   -> 202 {document_id, job_id, statut: "TRAITEMENT_OCR",
 *                                      progression}
 *   GET  /api/ocr/status/{document_id} -> {document_id, statut: "TRAITEMENT_OCR"|"PRET"|
 *                                   "ECHEC", progression, statut_document, message_erreur}
 *
 * Le champ multipart du scan est « images » (repeated) — jamais « fichier ».
 * Aucun autre champ : le back déduit annee_academique et badge_source.
 * Le Bearer est ajouté par l'interceptor de client.js (refresh 401 unique préservé).
 */

import { client } from './client.js';

/** Lance un scan OCR : 1 à 10 images + formulaire d'indexation (multipart). */
export function scanner(formData, onUploadProgress) {
  return client
    .post('/ocr/scan', formData, {
      timeout: 120000,
      onUploadProgress: (evenement) => {
        if (typeof onUploadProgress === 'function' && evenement.total) {
          onUploadProgress(Math.round((evenement.loaded / evenement.total) * 100));
        }
      },
    })
    .then((reponse) => reponse.data); // 202 -> OcrScanResponse
}

/** Statut du traitement OCR d'un document (dérivé du job côté back). */
export function statut(documentId) {
  return client
    .get(`/ocr/status/${documentId}`)
    .then((reponse) => reponse.data); // -> OcrStatutResponse
}
