/* Utilitaires caméra du LOT 2 (refonte-ui) — scanner intégré « Prendre des photos ».
 *
 * Objectif : photographier un document papier DANS l'application (getUserMedia,
 * caméra arrière par défaut) puis l'envoyer au contrat EXISTANT POST /ocr/scan
 * (multipart « images », 1 à 10, chacune ≤ 20 Mo, MIME image/*) — AUCUN changement
 * côté back (règle 2 de la refonte).
 *
 * Conception testable sans navigateur (vitest tourne en environnement node,
 * comme theme.test.js) : chaque fonction reçoit ses dépendances (fenêtre,
 * navigateur, canvas, fabrique de fichier) en paramètre, avec des défauts réels.
 * La gestion réelle du flux (départ, pivot, arrêt des tracks) est vérifiée en
 * E2E Playwright avec la caméra factice de Chromium (controles_lot2_scanner.mjs).
 */

import { MAX_IMAGES_SCAN } from './documents.js';

/** Contraintes getUserMedia : caméra arrière idéale (selfie en repli via le
 * pivot), 1080p idéale (le navigateur négocie), jamais d'audio.
 * OverconstrainedError => repli générique {video:true} dans demarrerFlux. */
export function contraintesCamera(facing = 'environment') {
  return {
    audio: false,
    video: {
      facingMode: { ideal: facing },
      width: { ideal: 1920 },
      height: { ideal: 1080 },
    },
  };
}

/** Contexte sécurisé ? getUserMedia est interdit hors HTTPS/localhost — sur
 * http://IP, les navigateurs masquent même navigator.mediaDevices (constat du
 * lot 0, harnais TLS). */
export function contexteSecurise(fenetre = typeof window !== 'undefined' ? window : undefined) {
  return Boolean(fenetre && fenetre.isSecureContext === true);
}

/** L'API caméra existe-t-elle dans ce navigateur ? */
export function cameraDisponible(
  navigateur = typeof navigator !== 'undefined' ? navigator : undefined
) {
  return Boolean(
    navigateur?.mediaDevices && typeof navigateur.mediaDevices.getUserMedia === 'function'
  );
}

/** Diagnostic AVANT d'ouvrir la caméra : 'OK' | 'HTTPS_REQUIS' | 'INDISPONIBLE'. */
export function diagnosticCamera({ fenetre, navigateur } = {}) {
  if (!contexteSecurise(fenetre)) return 'HTTPS_REQUIS';
  if (!cameraDisponible(navigateur)) return 'INDISPONIBLE';
  return 'OK';
}

/** Message lisible (FR) pour un échec getUserMedia ou de capture — toujours un
 * repli proposé, jamais une stack trace. */
export function messageErreurCamera(erreur) {
  const nom = erreur?.name ?? '';
  switch (nom) {
    case 'NotAllowedError':
    case 'SecurityError':
      return "Accès à la caméra refusé. Autorisez la caméra pour ce site (icône cadenas de la barre d'adresse), puis réessayez — ou utilisez « Choisir des fichiers ».";
    case 'NotFoundError':
    case 'DevicesNotFoundError':
      return "Aucune caméra n'a été détectée sur cet appareil — utilisez « Choisir des fichiers ».";
    case 'NotReadableError':
    case 'TrackStartError':
      return 'La caméra est déjà utilisée par une autre application — fermez-la puis réessayez.';
    case 'OverconstrainedError':
      return 'Les réglages de la caméra ne sont pas compatibles avec cet appareil.';
    default:
      return "Impossible d'accéder à la caméra — utilisez « Choisir des fichiers ».";
  }
}

/** Démarre le flux : contraintes idéales, repli générique sur
 * OverconstrainedError. L'erreur finale remonte à l'appelant (messageErreurCamera). */
export async function demarrerFlux(mediaDevices, facing = 'environment') {
  try {
    return await mediaDevices.getUserMedia(contraintesCamera(facing));
  } catch (erreur) {
    if (erreur?.name === 'OverconstrainedError') {
      return mediaDevices.getUserMedia({ video: true, audio: false });
    }
    throw erreur;
  }
}

/** Arrête TOUTES les tracks du flux (obligatoire : relâcher la caméra dès la
 * fermeture de la modale). */
export function arreterFlux(flux) {
  for (const track of flux?.getTracks?.() ?? []) track.stop();
}

/** Nom du fichier d'une page capturée : scan-page-01.jpg (numéro sur 2 chiffres). */
export function nomPageScan(numero) {
  return `scan-page-${String(numero).padStart(2, '0')}.jpg`;
}

/**
 * Capture la frame courante de la vidéo vers un fichier JPEG.
 * Canvas à la résolution INTRINSÈQUE du flux (videoWidth × videoHeight —
 * indépendante de l'affichage), pleine frame (le cadre A4 n'est qu'un guide
 * visuel), JPEG 0,92 (poids maîtrisé face à la limite 20 Mo du contrat).
 * Toutes les dépendances sont injectables pour les tests node.
 */
export async function capturerPage(
  video,
  {
    numero,
    fabriqueCanvas = () => document.createElement('canvas'),
    fabriqueFichier = undefined,
    qualite = 0.92,
  } = {}
) {
  const largeur = video?.videoWidth;
  const hauteur = video?.videoHeight;
  if (!largeur || !hauteur) {
    throw new Error("Le flux vidéo n'est pas prêt — patientez une seconde puis réessayez.");
  }
  const canvas = fabriqueCanvas();
  canvas.width = largeur;
  canvas.height = hauteur;
  const contexte = canvas.getContext('2d');
  contexte.drawImage(video, 0, 0, largeur, hauteur);
  const blob = await new Promise((resoudre, rejeter) => {
    canvas.toBlob(
      (blob) => (blob ? resoudre(blob) : rejeter(new Error('Capture vide — réessayez.'))),
      'image/jpeg',
      qualite
    );
  });
  const nom = nomPageScan(numero);
  if (fabriqueFichier) return fabriqueFichier([blob], nom, { type: 'image/jpeg' });
  return new File([blob], nom, { type: 'image/jpeg' });
}

/** Fusionne les pages capturées avec les images déjà choisies (repli fichiers),
 * plafonnées au maximum du contrat POST /ocr/scan (10). L'ordre est conservé. */
export function fusionnerPages(pagesActuelles, nouvelles, max = MAX_IMAGES_SCAN) {
  const fusion = [...(pagesActuelles ?? []), ...(nouvelles ?? [])];
  return fusion.slice(0, max);
}
