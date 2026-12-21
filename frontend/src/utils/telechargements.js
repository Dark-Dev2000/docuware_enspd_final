/* Aperçu et téléchargement de versions via Axios blob (Jalon 2).
 *
 * Les liens <a href> et les iframes ne peuvent PAS envoyer l'en-tête Authorization :
 * TOUT passage par le back passe donc par telecharger() (Axios, responseType blob,
 * interceptor de refresh 401 préservé), puis par une URL objet temporaire :
 *   - aperçu      : URL objet rendue dans une iframe / <img> en page (rendu PDF
 *                   et images), avec window.open en repli ;
 *   - télécharger : <a download> déclenché programmatiquement, URL objet révoquée.
 */

import { telecharger } from '../api/documents.js';

/**
 * Prépare l'aperçu d'une version : blob téléchargé -> URL objet.
 * @returns {Promise<{url: string, mime: string, nomFichier: string}>}
 */
export async function preparerApercu(idVersion) {
  const { blob, nomFichier } = await telecharger(idVersion, true);
  return {
    url: URL.createObjectURL(blob),
    mime: blob.type || 'application/octet-stream',
    nomFichier,
  };
}

/** Libère une URL objet créée par preparerApercu. */
export function libererApercu(url) {
  if (url) URL.revokeObjectURL(url);
}

/** Le navigateur sait-il afficher ce MIME en aperçu direct ? */
export function mimeApercuRendu(mime) {
  return (
    mime === 'application/pdf' ||
    mime.startsWith('image/') ||
    mime.startsWith('text/')
  );
}

/** Déclenche le téléchargement d'une version (<a download> + URL objet révoquée). */
export async function lancerTelechargement(idVersion) {
  const { blob, nomFichier } = await telecharger(idVersion, false);
  const url = URL.createObjectURL(blob);
  const lien = document.createElement('a');
  lien.href = url;
  lien.download = nomFichier || `document-${idVersion}`;
  document.body.appendChild(lien);
  lien.click();
  lien.remove();
  // laisse au navigateur le temps de démarrer le téléchargement avant la révocation
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
