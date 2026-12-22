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
 * Jalon 3 « Modération, Versions & Recherche » :
 *   GET  /api/documents/search      query : q (1-200), id_filiere, id_axe, niveau,
 *                                   id_type, annee, include_archived, tri
 *                                   (PERTINENCE|DATE), page, page_size
 *                                   -> RechercheResponse {resultats: {items (fiche résumée
 *                                      PLUS extrait : TEXTE BRUT surligné entre [crochets]),
 *                                      total, page, page_size}, tri}
 *   POST /api/documents/{id}/versions   multipart : fichier, commentaire? — AUCUN autre
 *                                   champ (les métadonnées ne changent pas)
 *                                   -> 201 DocumentDepotResponse ; 409 DOUBLON_VERSION si
 *                                      le SHA-256 existe déjà pour CE document
 *   POST /api/documents/{id}/rollback/{version_id}   -> RollbackResponse {id_document,
 *                                   id_version_courante, numero_version, statut_document}
 *                                   (réservé à l'auteur du document ou à un administrateur)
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

/* ------------------------------------------------------------------ *
 *  Jalon 3 — recherche plein texte, versions et rollback              *
 * ------------------------------------------------------------------ */

/** Recherche plein texte : q + filtres référentiels + tri + pagination. */
export function rechercher(params = {}) {
  // on n'envoie que les filtres réellement définis (Query optionnels du back)
  const requete = {};
  for (const [cle, valeur] of Object.entries(params)) {
    if (valeur !== undefined && valeur !== null && valeur !== '') {
      requete[cle] = valeur;
    }
  }
  return client
    .get('/documents/search', { params: requete })
    .then((reponse) => reponse.data); // -> RechercheResponse
}

/**
 * Ajoute une nouvelle version du contenu d'un document (auteur ou administrateur).
 * FormData multipart EXACT : fichier + commentaire? — les métadonnées ne changent pas.
 */
export function ajouterVersion(idDocument, formData, onUploadProgress) {
  return client
    .post(`/documents/${idDocument}/versions`, formData, {
      timeout: 120000,
      onUploadProgress: (evenement) => {
        if (typeof onUploadProgress === 'function' && evenement.total) {
          onUploadProgress(Math.round((evenement.loaded / evenement.total) * 100));
        }
      },
    })
    .then((reponse) => reponse.data); // 201 -> DocumentDepotResponse
}

/** Restaure une version antérieure comme version courante (aucun fichier supprimé). */
export function restaurer(idDocument, idVersion) {
  return client
    .post(`/documents/${idDocument}/rollback/${idVersion}`, undefined, { timeout: 30000 })
    .then((reponse) => reponse.data); // -> RollbackResponse
}

/* ------------------------------------------------------------------ *
 *  Jalon 4 — archivage logique et partage WhatsApp                     *
 * ------------------------------------------------------------------ */

/**
 * Archive logiquement un document (contrat Jalon 4 : POST /documents/{id}/archive).
 * Corps optionnel : {motif?} — omis si vide (extra="forbid" côté back).
 * Aucune version modifiée, aucun fichier supprimé ; le statut passe à ARCHIVE.
 * Accès : MODERATEUR (dans le périmètre) / ADMINISTRATEUR ; 409 DEJA_ARCHIVEE si le
 * statut est déjà ARCHIVE, 403 HORS_PERIMETRE pour un modérateur hors mandat.
 */
export function archiverDocument(idDocument, motif) {
  const motifNettoye = typeof motif === 'string' ? motif.trim() : '';
  const corps = motifNettoye !== '' ? { motif: motifNettoye } : undefined;
  return client
    .post(`/documents/${idDocument}/archive`, corps, { timeout: 30000 })
    .then((reponse) => reponse.data); // 200 -> ArchiveResponse {id, statut, date_archive}
}
/* NOTE Jalon 4 — la fiche (GET /documents/{id} -> DocumentFicheResponse) expose
 * désormais le champ `lien_whatsapp` : lien wa.me pré-rempli avec le titre du
 * document, servi par le back (extension de contrat validée). La page AperçuVersions
 * l'ouvre dans un nouvel onglet (window.open, noopener) pour « Partager sur WhatsApp ». */
