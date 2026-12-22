/* Hook « Notifications » (Jalon 3) — badge de notifications non lues, partagé.
 *
 * Contrat API consommé (Jalon 3) :
 *   GET   /notifications?lues=false&page_size=5 -> NotificationListResponse
 *         (non_lues est TOUJOURS le compteur GLOBAL côté back, hors filtre :
 *         c'est ce qui permet de charger le badge avec une requête minuscule)
 *   PATCH /notifications/{id}/read              -> {id, lue: true}
 *
 * Discipline (même esprit que useReferentiels pour le partage et useOcrStatus
 * pour le cleanup) :
 * - état PARTAGÉ au niveau du module : Sidebar (PC), la cloche du header (mobile)
 *   et la page Notifications voient le MÊME compteur sans requête doublée ;
 * - UN SEUL intervalle global de 60 s tant qu'au moins un composant est monté,
 *   arrêté dès le démontage du dernier (cleanup propre, aucune fuite) ;
 * - premier chargement immédiat au premier abonné (guarde anti double-appel
 *   StrictMode via promesse partagée) ;
 * - rafraîchissement IMMÉDIAT après une décision de modération (charger appelé
 *   par BannetteValidation/ApercuVersions), un marquage lu (marquerLue) ou le
 *   retour d'un dépôt étudiant EN_ATTENTE (charger appelé par DepotIndexation).
 *
 * Expose {nonLues, notifications, chargement, erreur, charger, marquerLue} :
 * - notifications : les dernières non-lues (page_size=5) — jamais utilisé pour
 *   la liste complète de la page Notifications, qui appelle lister() elle-même.
 * - l'erreur uniforme {status, code, message, details} est posée sans throw :
 *   le badge ne casse jamais l'écran (repli : compteur inchangé, pastille absente).
 */

import { useCallback, useEffect, useState } from 'react';
import { lister as apiLister, marquerLue as apiMarquerLue } from '../api/notifications.js';

const INTERVALLE_MS = 60000;
const TAILLE_APERCU = 5;

// --- État partagé au niveau du module ----------------------------------------
let etatPartage = {
  nonLues: 0,
  notifications: [], // dernières non-lues (aperçu)
  chargement: false,
  erreur: null,
};
const abonnes = new Set();
let promesseEnCours = null;
let intervalle = null;

function notifierAbonnes() {
  for (const forcerMiseAJour of abonnes) {
    forcerMiseAJour(etatPartage);
  }
}

function poserEtat(partiel) {
  etatPartage = { ...etatPartage, ...partiel };
  notifierAbonnes();
}

/** Charge le compteur de non-lues (une seule requête à la fois, promesse partagée). */
function chargerMaintenant() {
  if (promesseEnCours) return promesseEnCours;
  poserEtat({ chargement: true });
  promesseEnCours = apiLister({ lues: false, page: 1, page_size: TAILLE_APERCU })
    .then((reponse) => {
      poserEtat({
        nonLues: Number(reponse?.non_lues) || 0,
        notifications: Array.isArray(reponse?.items) ? reponse.items : [],
        chargement: false,
        erreur: null,
      });
    })
    .catch((erreur) => {
      // erreur uniforme posée sans throw : le badge ne casse jamais l'écran
      poserEtat({ chargement: false, erreur });
    })
    .finally(() => {
      promesseEnCours = null;
    });
  return promesseEnCours;
}

function demarrerIntervalle() {
  if (intervalle) return;
  chargerMaintenant();
  intervalle = window.setInterval(chargerMaintenant, INTERVALLE_MS);
}

function arreterIntervalle() {
  if (intervalle && abonnes.size === 0) {
    window.clearInterval(intervalle);
    intervalle = null;
  }
}

export default function useNotifications() {
  const [etat, poserEtatLocal] = useState(etatPartage);

  useEffect(() => {
    const forcerMiseAJour = (nouvelEtat) => poserEtatLocal(nouvelEtat);
    abonnes.add(forcerMiseAJour);
    poserEtatLocal(etatPartage); // réalignement immédiat (double montage StrictMode)
    demarrerIntervalle();
    return () => {
      abonnes.delete(forcerMiseAJour);
      arreterIntervalle();
    };
  }, []);

  /** Rafraîchissement immédiat (décision de modération, dépôt étudiant, etc.). */
  const charger = useCallback(() => {
    chargerMaintenant();
  }, []);

  /** Marque une notification lue puis rafraîchit immédiatement le compteur. */
  const marquerLue = useCallback(async (id) => {
    await apiMarquerLue(id); // 404 (autrui) -> erreur uniforme rejetée à l'appelant
    await chargerMaintenant();
  }, []);

  return {
    nonLues: etat.nonLues,
    notifications: etat.notifications,
    chargement: etat.chargement,
    erreur: etat.erreur,
    charger,
    marquerLue,
  };
}
