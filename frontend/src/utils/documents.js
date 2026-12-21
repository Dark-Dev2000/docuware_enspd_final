/* Utilitaires documents du Jalon 2 : validations client (taille ≤ 20 Mo, extension
 * autorisée pour le type choisi, MIME image pour le scan) et formatages d'affichage.
 *
 * Les validations client ne DOUBlENT jamais le contrôle serveur : elles donnent un
 * retour immédiat et lisible ; le back reste la seule référence (413 / 415 JSON
 * uniforme affichés via libelleErreur).
 */

/** Limite du contrat section 4.3 : 20 Mo maximum par fichier (et par image). */
export const TAILLE_MAX_OCTETS = 20 * 1024 * 1024;
/** Nombre maximum d'images par scan OCR (contrat POST /ocr/scan). */
export const MAX_IMAGES_SCAN = 10;

/** Extension d'un nom de fichier, en minuscules, sans le point ('' si aucune). */
export function extensionDe(nomFichier) {
  const morceaux = String(nomFichier || '').split('.');
  return morceaux.length > 1 ? morceaux.pop().toLowerCase() : '';
}

/** Taille lisible en Ko / Mo (affichage des cartes et fiches). */
export function tailleLisible(octets) {
  const nombre = Number(octets);
  if (!Number.isFinite(nombre) || nombre < 0) return '—';
  if (nombre < 1024) return `${nombre} o`;
  if (nombre < 1024 * 1024) return `${(nombre / 1024).toFixed(1)} Ko`;
  return `${(nombre / (1024 * 1024)).toFixed(1)} Mo`;
}

/** Date ISO -> format court français (21/12/2025 à 14:30). */
export function dateCourte(iso) {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleString('fr-FR', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

/** Date ISO -> date seule française (21/12/2025). */
export function dateSeule(iso) {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleDateString('fr-FR', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  });
}

/**
 * Valide un fichier AVANT envoi : taille puis extension.
 * @param {{name: string, size: number}} fichier
 * @param {string[]} extensionsAutorisees ex. ["pdf", "docx"] (sans point)
 * @returns {{ok: boolean, message: string|null}}
 *   - « Fichier trop volumineux — 20 Mo maximum » si > 20 Mo ;
 *   - « Type de fichier non autorisé pour ce type de document. Extensions autorisées : … » sinon.
 */
export function validerFichier(fichier, extensionsAutorisees) {
  if (!fichier) return { ok: false, message: 'Aucun fichier sélectionné.' };
  if (Number(fichier.size) > TAILLE_MAX_OCTETS) {
    return { ok: false, message: 'Fichier trop volumineux — 20 Mo maximum.' };
  }
  const autorisees = (extensionsAutorisees || []).map((e) => String(e).toLowerCase());
  const extension = extensionDe(fichier.name);
  if (autorisees.length > 0 && !autorisees.includes(extension)) {
    const liste = autorisees.map((e) => `.${e}`).join(', ');
    return {
      ok: false,
      message: `Type de fichier non autorisé pour ce type de document. Extensions autorisées : ${liste}.`,
    };
  }
  return { ok: true, message: null };
}

/**
 * Valide les images d'un scan : 1 à MAX_IMAGES_SCAN, chacune ≤ 20 Mo, MIME image/*.
 * @param {FileList|File[]} fichiers
 * @returns {{ok: boolean, message: string|null}}
 */
export function validerImagesScan(fichiers) {
  const images = Array.from(fichiers || []);
  if (images.length === 0) {
    return { ok: false, message: 'Sélectionnez au moins une image à scanner.' };
  }
  if (images.length > MAX_IMAGES_SCAN) {
    return { ok: false, message: `${MAX_IMAGES_SCAN} images maximum par scan.` };
  }
  for (const image of images) {
    if (Number(image.size) > TAILLE_MAX_OCTETS) {
      return {
        ok: false,
        message: `« ${image.name} » : Fichier trop volumineux — 20 Mo maximum.`,
      };
    }
    if (image.type && !image.type.startsWith('image/')) {
      return {
        ok: false,
        message: `« ${image.name} » n'est pas une image (formats image/* uniquement).`,
      };
    }
  }
  return { ok: true, message: null };
}

/**
 * Valeur de l'attribut accept d'un input file, calculée depuis le référentiel :
 * extensions du type choisi, ou union de toutes les extensions si aucun type.
 * @param {Array<{extensions: string[]}>} typesDocuments
 * @param {number|null} idType
 * @returns {string} ex. ".pdf,.docx"
 */
export function acceptDepuisTypes(typesDocuments, idType) {
  const types = Array.isArray(typesDocuments) ? typesDocuments : [];
  const choisit = types.find((t) => t.id === idType);
  const extensions = choisit
    ? choisit.extensions
    : [...new Set(types.flatMap((t) => t.extensions || []))];
  return extensions.map((e) => `.${String(e).toLowerCase()}`).join(',');
}

/* Libellés français partagés (cartes, fiches, formulaires). */
export const LIBELLES_STATUTS = {
  TRAITEMENT_OCR: 'Traitement OCR',
  EN_ATTENTE: 'En attente',
  VALIDE: 'Validé',
  REJETE: 'Rejeté',
  ARCHIVE: 'Archivé',
};

export const LIBELLES_SOURCES = {
  ENSEIGNANT: 'Officiel — Enseignant',
  MODERATEUR: 'Modérateur',
  ADMIN: 'Admin',
  ETUDIANT: 'Étudiant',
};

export const LIBELLES_VISIBILITE = {
  PUBLIC: 'Public',
  FILIERE: 'Filière',
  PROMOTION: 'Promotion',
  DEPARTEMENT: 'Département',
  RESTREINT: 'Restreint',
};

export const LIBELLES_ORIGINES = {
  IMPORT: 'Import de fichier',
  CREATION: 'Création directe',
  SCAN: 'Scan OCR',
};
