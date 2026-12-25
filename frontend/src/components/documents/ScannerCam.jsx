/* Scanner caméra intégré (LOT 2, refonte-ui) — « Prendre des photos » de l'onglet
 * Scanner (OCR) de la page Dépôt.
 *
 * Principe : modale PLEIN ÉCRAN (fond noir permanent, comme l'appareil photo du
 * téléphone — indépendant du thème clair/sombre), flux getUserMedia caméra
 * arrière par défaut, cadre guide A4, capture pleine frame vers un JPEG au nom
 * renuméroté (scan-page-NN.jpg), liste de pages avec miniatures et suppression,
 * bouton « Terminer » qui TRANSMET les pages au formulaire (POST /ocr/scan via
 * le flux existant de DepotIndexation). Fermer sans « Terminer » jette le lot
 * en cours (comportement explicite à l'écran).
 *
 * Fiabilité :
 *   - diagnostic AVANT d'ouvrir la caméra (contexte sécurisé HTTPS/localhost,
 *     getUserMedia présent) avec messages de repli vers « Choisir des fichiers » ;
 *   - erreurs getUserMedia traduites (messageErreurCamera) + bouton Réessayer ;
 *   - pivot caméra arrière <-> selfie (le flux redémarre proprement) ;
 *   - arrêt de TOUTES les tracks à la fermeture, au pivot et au démontage
 *     (la caméra est relâchée dès la sortie — vérifié en E2E) ;
 *   - plafond du contrat : 10 pages maximum par scan ;
 *   - miroir d'affichage UNIQUEMENT pour la caméra selfie (la capture n'est
 *     jamais inversée) ;
 *   - Échap = fermer ; animations réduites automatiquement par la double garde
 *     prefers-reduced-motion / ged-reduire-animations du lot 1.
 */

import { useEffect, useRef, useState } from 'react';
import {
  arreterFlux,
  capturerPage,
  demarrerFlux,
  diagnosticCamera,
  messageErreurCamera,
} from '../../utils/camera.js';
import { MAX_IMAGES_SCAN } from '../../utils/documents.js';

const MESSAGES_DIAGNOSTIC = {
  HTTPS_REQUIS:
    "La caméra n'est disponible qu'en contexte sécurisé (HTTPS ou localhost). Sur téléphone, ouvrez la GED via le lien https préparé pour la démo — ou utilisez « Choisir des fichiers ».",
  INDISPONIBLE:
    "Ce navigateur n'expose pas d'API caméra (getUserMedia) — utilisez « Choisir des fichiers ».",
};

export default function ScannerCam({
  ouvert,
  maxImages = MAX_IMAGES_SCAN,
  onFermer,
  onCaptures,
}) {
  const videoRef = useRef(null);
  const fluxRef = useRef(null);
  const compteurRef = useRef(0);

  const [diagnostic, setDiagnostic] = useState(null); // null | 'OK' | 'HTTPS_REQUIS' | 'INDISPONIBLE'
  const [erreur, setErreur] = useState(null);
  const [face, setFace] = useState('environment');
  const [essai, setEssai] = useState(0); // incrémente au « Réessayer » : redémarre le flux
  const [prete, setPrete] = useState(false);
  const [pages, setPages] = useState([]);
  const [apercus, setApercus] = useState([]);
  const [flash, setFlash] = useState(false);

  /* Ouverture : diagnostic caméra immédiat, remise à zéro du lot en cours.
   * Fermeture : tout est jeté (la transmission ne se fait QUE par « Terminer »). */
  useEffect(() => {
    if (!ouvert) {
      setDiagnostic(null);
      setErreur(null);
      setFace('environment');
      setPages([]);
      compteurRef.current = 0;
      return undefined;
    }
    setDiagnostic(
      diagnosticCamera({
        fenetre: typeof window !== 'undefined' ? window : undefined,
        navigateur: typeof navigator !== 'undefined' ? navigator : undefined,
      })
    );
    return undefined;
  }, [ouvert]);

  /* Flux : démarré quand la modale est ouverte et le diagnostic OK ; redémarré
   * au pivot ou au « Réessayer » ; TOUJOURS stoppé au nettoyage (fermeture,
   * pivot, démontage) — la caméra n'est jamais laissée allumée. */
  useEffect(() => {
    if (!ouvert || diagnostic !== 'OK') return undefined;
    let annule = false;
    setPrete(false);
    (async () => {
      try {
        const flux = await demarrerFlux(navigator.mediaDevices, face);
        if (annule) {
          arreterFlux(flux);
          return;
        }
        fluxRef.current = flux;
        if (videoRef.current) {
          videoRef.current.srcObject = flux;
          try {
            await videoRef.current.play();
          } catch {
            /* lecture bloquée par le navigateur : la vidéo reste affichée en pause */
          }
        }
        if (!annule) setPrete(true);
      } catch (e) {
        if (!annule) {
          arreterFlux(fluxRef.current);
          fluxRef.current = null;
          setErreur(messageErreurCamera(e));
        }
      }
    })();
    return () => {
      annule = true;
      arreterFlux(fluxRef.current);
      fluxRef.current = null;
    };
  }, [ouvert, diagnostic, face, essai]);

  /* Miniatures : object URLs recréés à chaque changement de pages, révoqués au
   * nettoyage (aucune fuite mémoire). */
  useEffect(() => {
    const urls = pages.map((fichier) => URL.createObjectURL(fichier));
    setApercus(urls);
    return () => urls.forEach((url) => URL.revokeObjectURL(url));
  }, [pages]);

  /* Échap = fermer (le lot en cours est jeté, comme la croix). */
  useEffect(() => {
    if (!ouvert) return undefined;
    const surTouche = (evenement) => {
      if (evenement.key === 'Escape') onFermer?.();
    };
    window.addEventListener('keydown', surTouche);
    return () => window.removeEventListener('keydown', surTouche);
  }, [ouvert, onFermer]);

  if (!ouvert) return null;

  const plein = pages.length >= maxImages;
  const cameraEnCours = diagnostic === 'OK' && !erreur;

  async function photographier() {
    if (!prete || plein) return;
    try {
      compteurRef.current += 1;
      const fichier = await capturerPage(videoRef.current, { numero: compteurRef.current });
      setPages((precedentes) =>
        precedentes.length >= maxImages ? precedentes : [...precedentes, fichier]
      );
      setFlash(true);
      window.setTimeout(() => setFlash(false), 150);
    } catch (e) {
      setErreur(e?.message ?? 'La capture a échoué — réessayez.');
    }
  }

  function terminer() {
    if (!pages.length) return;
    onCaptures?.([...pages]);
    onFermer?.();
  }

  return (
    <div
      className="fixed inset-0 z-50 flex flex-col bg-black/90"
      role="dialog"
      aria-modal="true"
      aria-label="Scanner — caméra"
    >
      {/* Barre supérieure : titre + compteur + fermeture */}
      <div className="flex items-center justify-between gap-3 px-4 py-3 text-white">
        <div className="flex min-w-0 items-center gap-2">
          <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            className="h-5 w-5 shrink-0"
            aria-hidden="true"
          >
            <path d="M3 8a2 2 0 0 1 2-2h2.2a2 2 0 0 0 1.7-.9l.6-1a1.6 1.6 0 0 1 1.4-.8h4.2a1.6 1.6 0 0 1 1.4.8l.6 1a2 2 0 0 0 1.7.9H19a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8Z" />
            <circle cx="12" cy="12.5" r="3.5" />
          </svg>
          <h2 className="truncate text-sm font-bold sm:text-base">Scanner — caméra</h2>
          <span
            className="shrink-0 rounded-full bg-white/15 px-2.5 py-0.5 text-xs font-semibold"
            aria-live="polite"
          >
            {pages.length} / {maxImages} pages
          </span>
        </div>
        <button
          type="button"
          onClick={onFermer}
          aria-label="Fermer le scanner"
          title="Fermer sans « Terminer » : les pages non transmises sont abandonnées"
          className="rounded-lg p-2 text-white/80 transition hover:bg-white/10 hover:text-white"
        >
          <svg viewBox="0 0 20 20" className="h-5 w-5" fill="currentColor" aria-hidden="true">
            <path d="M4.3 4.3a1 1 0 0 1 1.4 0L10 8.6l4.3-4.3a1 1 0 1 1 1.4 1.4L11.4 10l4.3 4.3a1 1 0 0 1-1.4 1.4L10 11.4l-4.3 4.3a1 1 0 0 1-1.4-1.4L8.6 10 4.3 5.7a1 1 0 0 1 0-1.4Z" />
          </svg>
        </button>
      </div>

      {/* Zone centrale : vidéo + cadre guide, OU état de repli */}
      <div className="relative flex-1 overflow-hidden">
        {diagnostic !== 'OK' ? (
          <div className="flex h-full items-center justify-center p-6">
            <div className="max-w-sm rounded-xl bg-white p-5 text-center shadow-xl">
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                className="mx-auto h-8 w-8 text-slate-400"
                aria-hidden="true"
              >
                <path d="M3 8a2 2 0 0 1 2-2h2.2a2 2 0 0 0 1.7-.9l.6-1a1.6 1.6 0 0 1 1.4-.8h4.2a1.6 1.6 0 0 1 1.4.8l.6 1a2 2 0 0 0 1.7.9H19a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8Z" />
                <circle cx="12" cy="12.5" r="3.5" />
                <path d="M3 3l18 18" className="text-red-600" />
              </svg>
              <p className="mt-3 text-sm font-semibold text-slate-800">
                {MESSAGES_DIAGNOSTIC[diagnostic]}
              </p>
              <button type="button" onClick={onFermer} className="btn-primaire mt-4">
                Fermer
              </button>
            </div>
          </div>
        ) : erreur ? (
          <div className="flex h-full items-center justify-center p-6">
            <div className="max-w-sm rounded-xl bg-white p-5 text-center shadow-xl" role="alert">
              <p className="text-sm font-semibold text-slate-800">{erreur}</p>
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setErreur(null);
                    setEssai((precedent) => precedent + 1);
                  }}
                  className="btn-primaire !w-auto"
                >
                  Réessayer
                </button>
                <button
                  type="button"
                  onClick={onFermer}
                  className="rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-600 transition hover:bg-slate-50"
                >
                  Fermer
                </button>
              </div>
            </div>
          </div>
        ) : (
          <>
            <video
              ref={videoRef}
              playsInline
              muted
              autoPlay
              className={`h-full w-full object-cover ${face === 'user' ? 'scale-x-[-1]' : ''}`}
            />
            {/* Cadre guide (visuel uniquement : la capture est pleine frame) */}
            <div className="pointer-events-none absolute inset-5 sm:inset-10" aria-hidden="true">
              <div className="h-full w-full rounded-xl border-2 border-dashed border-white/70" />
            </div>
            <p className="pointer-events-none absolute left-1/2 top-3 -translate-x-1/2 rounded-full bg-black/60 px-3 py-1 text-xs font-semibold text-white sm:top-5">
              Placez la page entière dans le cadre
            </p>
            {!prete ? (
              <div
                className="absolute inset-0 flex items-center justify-center"
                role="status"
                aria-live="polite"
              >
                <div className="rounded-full bg-black/60 px-4 py-2 text-sm font-semibold text-white">
                  Démarrage de la caméra…
                </div>
              </div>
            ) : null}
            {flash ? (
              <div className="pointer-events-none absolute inset-0 bg-white/70" aria-hidden="true" />
            ) : null}
          </>
        )}
      </div>

      {/* Miniatures des pages capturées */}
      {pages.length ? (
        <div>
          <ul className="flex gap-3 overflow-x-auto px-4 py-2" aria-label="Pages capturées">
            {pages.map((fichier, index) => (
              <li key={`${fichier.name}-${index}`} className="relative shrink-0">
                <img
                  src={apercus[index]}
                  alt={`Page ${index + 1}`}
                  className="h-14 w-11 rounded border border-white/40 object-cover"
                />
                <button
                  type="button"
                  onClick={() => setPages((precedentes) => precedentes.filter((_, j) => j !== index))}
                  aria-label={`Supprimer la page ${index + 1}`}
                  className="absolute -right-1.5 -top-1.5 rounded-full bg-danger p-0.5 text-white"
                >
                  <svg viewBox="0 0 20 20" className="h-3 w-3" fill="currentColor" aria-hidden="true">
                    <path d="M4.3 4.3a1 1 0 0 1 1.4 0L10 8.6l4.3-4.3a1 1 0 1 1 1.4 1.4L11.4 10l4.3 4.3a1 1 0 0 1-1.4 1.4L10 11.4l-4.3 4.3a1 1 0 0 1-1.4-1.4L8.6 10 4.3 5.7a1 1 0 0 1 0-1.4Z" />
                  </svg>
                </button>
                <span className="absolute bottom-0 left-0 rounded-tr bg-black/60 px-1 text-[10px] font-bold text-white">
                  {index + 1}
                </span>
              </li>
            ))}
          </ul>
          <p className="px-4 pb-1 text-[11px] text-white/60">
            « Terminer » transfère les pages vers le formulaire — fermer sans terminer les
            abandonne.
          </p>
        </div>
      ) : null}

      {/* Barre d'actions (caméra seulement) */}
      {cameraEnCours ? (
        <div className="flex items-center justify-between gap-3 px-4 pb-5 pt-2">
          <button
            type="button"
            onClick={() => setFace((precedente) => (precedente === 'environment' ? 'user' : 'environment'))}
            className="inline-flex items-center gap-2 rounded-lg border border-white/30 px-3 py-2 text-sm font-semibold text-white transition hover:bg-white/10"
            aria-label="Pivoter la caméra (arrière / selfie)"
          >
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              className="h-4 w-4"
              aria-hidden="true"
            >
              <path d="M4 9a8 8 0 0 1 14.5-2.5M20 15a8 8 0 0 1-14.5 2.5" />
              <path d="M18.5 3v3.5H15M5.5 21v-3.5H9" />
            </svg>
            <span className="hidden sm:inline">Pivoter</span>
          </button>
          <button
            type="button"
            onClick={photographier}
            disabled={!prete || plein}
            aria-label={plein ? `${maxImages} pages maximum atteint` : 'Photographier la page'}
            className="flex h-16 w-16 items-center justify-center rounded-full border-2 border-white/60 transition active:scale-[0.97] disabled:opacity-40"
          >
            <span className="block h-12 w-12 rounded-full bg-white" aria-hidden="true" />
          </button>
          <button
            type="button"
            onClick={terminer}
            disabled={!pages.length}
            className="btn-accent !w-auto disabled:opacity-40"
          >
            Terminer{pages.length ? ` (${pages.length})` : ''}
          </button>
        </div>
      ) : null}
    </div>
  );
}
