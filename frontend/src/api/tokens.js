/* Stockage des jetons (access_token / refresh_token) + notification des changements.
 * Module isolé pour éviter toute dépendance circulaire entre client.js et AuthContext.jsx.
 * Les composants ne lisent JAMAIS ce module directement : ils passent par useAuth().
 */

const CLE_ACCESS = 'ged_enspd_access_token';
const CLE_REFRESH = 'ged_enspd_refresh_token';
const NOM_EVENEMENT = 'ged-enspd-session';

export function lireTokens() {
  try {
    return {
      access_token: window.localStorage.getItem(CLE_ACCESS) || null,
      refresh_token: window.localStorage.getItem(CLE_REFRESH) || null,
    };
  } catch {
    return { access_token: null, refresh_token: null };
  }
}

export function ecrireTokens({ access_token, refresh_token }) {
  try {
    if (access_token) window.localStorage.setItem(CLE_ACCESS, access_token);
    if (refresh_token) window.localStorage.setItem(CLE_REFRESH, refresh_token);
  } catch {
    /* stockage indisponible (navigation privée stricte) : session mémoire uniquement */
  }
}

export function effacerTokens() {
  try {
    window.localStorage.removeItem(CLE_ACCESS);
    window.localStorage.removeItem(CLE_REFRESH);
  } catch {
    /* rien à faire */
  }
}

/** Prévient AuthContext qu'un composant bas niveau (interceptor) a modifié la session. */
export function notifierChangementSession() {
  try {
    window.dispatchEvent(new Event(NOM_EVENEMENT));
  } catch {
    /* rien à faire */
  }
}

/** Abonnement aux changements de session ; renvoie la fonction de désabonnement. */
export function abonnerChangementSession(callback) {
  window.addEventListener(NOM_EVENEMENT, callback);
  return () => window.removeEventListener(NOM_EVENEMENT, callback);
}
