/* Appels API « Documents » — corps EXACTS du contrat ARCHITECTURE.md section 6
 * (Jalon 2 « Dépôt, Scan OCR & Explorateur ») et des schémas Pydantic du back :
 *
 *   GET  /api/documents/explorer    query : id_departement, id_filiere, id_axe, niveau,
 *                                   id_promotion, id_module, id_type, annee_academique,
 *                                   page, page_size
 *   GET  /api/documents/{id}        fiche complète + versions
 *   POST /api/documents             multipart : fichier, titre, description?, id_type,
 *                                   id_module, id_promotion, id_axe?, visibilite,
 *                                   commentaire?  — 201 DocumentDepotResponse
 *   POST /api/documents/create      JSON : titre, contenu, description?, id_type,
 *                                   id_module, id_promotion, id_axe?, visibilite,
 *                                   commentaire?  — 201 DocumentDepotResponse
 *   GET  /api/versions/{id}/download?inline=true|false   Bearer + réponse blob
 *
 * AUCUN autre champ : annee_academique est déduite par le back de la promotion,
 * badge_source est déduit du rôle. Le Bearer est ajouté par l'interceptor de
 * client.js (refresh 401 unique préservé).
 *
 * IMPORTANT — aperçu & téléchargement : les liens <a href> et les iframes ne
 * peuvent PAS envoyer l'en-tête Authorization. telecharger() passe donc par
 * Axios en responseType: 'blob' (l'interceptor gère le refresh 401), et la page
 * crée une URL objet (URL.createObjectURL) pour l'aperçu iframe/window.open ou
 * le téléchargement <a download>, puis la révoque.
 *
 * En cas d'échec, la promesse est rejetée avec l'objet uniforme
 * {status, code, message, details} produit par src/api/client.js.
 */

import { client } from './client.js';

/** Explorer : compteurs (départements/filières/axes/promotions) + page de documents. */
export function explorer(params = {}) {
  // on n'envoie que les filtres réellement définis (le back traite les Query optionnels)
  const requete = {};
  for (const [cle, valeur] of Object.entries(params)) {
    if (valeur !== undefined && valeur !== null && valeur !== '') {
      requete[cle] = valeur;
    }
  }
  return client
    .get('/documents/explorer', { params: requete })
    .then((reponse) => reponse.data);
}

/** Fiche complète d'un document : métadonnées + liste des versions. */
export function fiche(id) {
  return client.get(`/documents/${id}`).then((reponse) => reponse.data);
}

/** Dépôt d'un fichier : FormData multipart (le Bearer est ajouté par l'interceptor). */
export function deposer(formData, onUploadProgress) {
  return client
    .post('/documents', formData, {
      // les gros envois ne doivent pas tomber dans le timeout global de 15 s
      timeout: 120000,
      onUploadProgress: (evenement) => {
        if (typeof onUploadProgress === 'function' && evenement.total) {
          onUploadProgress(Math.round((evenement.loaded / evenement.total) * 100));
        }
      },
    })
    .then((reponse) => reponse.data); // 201 -> DocumentDepotResponse
}

/** Création directe Markdown/HTML -> PDF côté serveur. */
export function creer(corps) {
  return client
    .post('/documents/create', corps, { timeout: 120000 })
    .then((reponse) => reponse.data); // 201 -> DocumentDepotResponse
}

/** Nom de fichier servi par le back (Content-Disposition), repli : nom générique. */
function nomDepuisContentDisposition(entete) {
  if (!entete || typeof entete !== 'string') return null;
  // filename*=UTF-8''... (RFC 5987) est prioritaire : il conserve les accents
  const etendu = entete.match(/filename\*=(?:UTF-8|utf-8)''([^;]+)/);
  if (etendu) {
    try {
      return decodeURIComponent(etendu[1].trim());
    } catch {
      /* nom mal formé : on tente le fallback ci-dessous */
    }
  }
  const simple = entete.match(/filename="?([^";]+)"?/);
  return simple ? simple[1].trim() : null;
}

/**
 * Télécharge le fichier d'une version en blob (Authorization via l'interceptor).
 * @param {number} idVersion identifiant de la version
 * @param {boolean} inline  true : aperçu inline (PDF navigateur) ; false : pièce jointe
 * @returns {Promise<{blob: Blob, nomFichier: string}>}
 */
export function telecharger(idVersion, inline = false) {
  return client
    .get(`/versions/${idVersion}/download`, {
      params: { inline: inline ? 'true' : 'false' },
      responseType: 'blob',
      timeout: 120000,
    })
    .then((reponse) => ({
      blob: reponse.data,
      nomFichier:
        nomDepuisContentDisposition(reponse.headers?.['content-disposition']) ||
        `document-${idVersion}.pdf`,
    }));
}
