/* Hook « Statut OCR » (Jalon 2) : polling de GET /ocr/status/{document_id}.
 *
 * - toutes les 2 s pendant 10 tours, puis backoff à 5 s ;
 * - stop IMMÉDIAT sur statut PRET ou ECHEC (plus aucune requête part) ;
 * - timeout global 5 min -> erreur dédiée code OCR_TIMEOUT (message clair) ;
 * - cleanup propre au démontage : minuteur annulé, plus aucune mise à jour d'état ;
 * - expose {statut, progression, messageErreur, fini}.
 *
 * `documentId` null -> hook au repos (aucun polling).
 */

import { useEffect, useRef, useState } from 'react';
import { statut as apiStatutOcr } from '../api/ocr.js';

const INTERVAL_DEBUT_MS = 2000;
const TOURS_AVANT_BACKOFF = 10;
const INTERVAL_BACKOFF_MS = 5000;
const TIMEOUT_GLOBAL_MS = 5 * 60 * 1000; // 5 minutes

export default function useOcrStatus(documentId) {
  const [etat, setEtat] = useState({
    statut: null, // "TRAITEMENT_OCR" | "PRET" | "ECHEC"
    progression: 0,
    messageErreur: null, // message back en cas d'ECHEC, ou OCR_TIMEOUT
    fini: false,
  });

  const minuteur = useRef(null);
  const monte = useRef(true);
  const arrete = useRef(false); // stop immédiat : plus aucun tour après PRET/ECHEC
  const demarrage = useRef(0);
  const tours = useRef(0);

  useEffect(() => {
    monte.current = true;
    arrete.current = false;
    tours.current = 0;
    demarrage.current = Date.now();

    if (!documentId) {
      setEtat({ statut: null, progression: 0, messageErreur: null, fini: false });
      return () => {};
    }

    setEtat({ statut: 'TRAITEMENT_OCR', progression: 0, messageErreur: null, fini: false });

    const planifier = (delaiMs) => {
      minuteur.current = window.setTimeout(tour, delaiMs);
    };

    function arreterTout() {
      if (minuteur.current) {
        window.clearTimeout(minuteur.current);
        minuteur.current = null;
      }
    }

    async function tour() {
      if (!monte.current || arrete.current) return;
      // timeout global 5 min -> erreur dédiée OCR_TIMEOUT (contrat du hook)
      if (Date.now() - demarrage.current > TIMEOUT_GLOBAL_MS) {
        arrete.current = true;
        if (monte.current) {
          setEtat((precedent) => ({
            ...precedent,
            statut: 'ECHEC',
            messageErreur:
              "Le traitement OCR prend trop de temps (plus de 5 minutes). Réessayez plus tard ou déposez directement le fichier PDF.",
            fini: true,
          }));
        }
        return;
      }
      try {
        const reponse = await apiStatutOcr(documentId);
        if (!monte.current || arrete.current) return;
        const termine = reponse.statut === 'PRET' || reponse.statut === 'ECHEC';
        tours.current += 1;
        setEtat({
          statut: reponse.statut,
          progression: Number(reponse.progression) || 0,
          // message_erreur du back (job ECHEC) : jamais undefined à l'écran
          messageErreur: reponse.message_erreur || null,
          fini: termine,
        });
        if (termine) {
          arrete.current = true; // stop immédiat sur PRET ou ECHEC
          return;
        }
        planifier(
          tours.current >= TOURS_AVANT_BACKOFF ? INTERVAL_BACKOFF_MS : INTERVAL_DEBUT_MS
        );
      } catch (erreur) {
        if (!monte.current || arrete.current) return;
        // erreur uniforme {status, code, message, details} venant de client.js
        arrete.current = true;
        setEtat((precedent) => ({
          ...precedent,
          statut: 'ECHEC',
          messageErreur:
            erreur?.message ||
            "Impossible de suivre le traitement OCR — vérifiez votre connexion.",
          fini: true,
        }));
      }
    }

    planifier(INTERVAL_DEBUT_MS);
    return () => {
      monte.current = false;
      arreterTout();
    };
  }, [documentId]);

  return etat;
}
