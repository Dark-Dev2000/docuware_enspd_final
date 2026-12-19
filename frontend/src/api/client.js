/* Client Axios central de la GED ENSPD (contrat ARCHITECTURE.md, section 6).
 *
 * - baseURL "/api" : en dev, le proxy Vite renvoie vers http://localhost:8000 ;
 *   en production, un reverse-proxy sert l'API sur le même domaine.
 * - Erreurs uniformes : tout échec backend est converti en objet
 *   {status, code, message, details} (format uniforme {"code","message","details"}).
 *   Les composants reçoivent TOUJOURS cet objet via la promesse rejetée :
 *   ils n'ont jamais à fouiller la réponse brute (error.response.data...).
 * - 401 : UNE SEULE tentative de POST /auth/refresh avec {refresh_token},
 *   puis effacement de la session et redirection vers Connexion.
 */

import axios from 'axios';
import {
  effacerTokens,
  ecrireTokens,
  lireTokens,
  notifierChangementSession,
} from './tokens.js';

const client = axios.create({
  baseURL: '/api',
  timeout: 15000,
});

/* ------------------------------------------------------------------ *
 * 1. Requêtes : ajout automatique de l'en-tête Authorization Bearer   *
 * ------------------------------------------------------------------ */
client.interceptors.request.use((config) => {
  const { access_token } = lireTokens();
  if (access_token) {
    config.headers.Authorization = `Bearer ${access_token}`;
  }
  return config;
});

/* ------------------------------------------------------------------ *
 * 2. Parseur d'erreurs uniforme                                      *
 *    {"code", "message", "details"} -> {status, code, message, details}
 * ------------------------------------------------------------------ */
export function parserErreur(erreur) {
  // Réponse HTTP du backend : extraire le JSON uniforme sans jamais throw
  if (erreur && erreur.response) {
    const { status, data } = erreur.response;
    const uniforme =
      data && typeof data === 'object' && 'code' in data && 'message' in data;
    // JSON uniforme exploitable -> on le propage tel quel
    if (
      uniforme &&
      typeof data.message === 'string' &&
      data.message.trim() !== ''
    ) {
      return {
        status,
        code: String(data.code),
        message: data.message,
        details:
          data.details && typeof data.details === 'object' ? data.details : {},
      };
    }
    // Réponse NON uniforme : 5xx sans JSON valide = backend (ou proxy) indisponible
    if (status >= 500) {
      return {
        status,
        code: 'SERVICE_INDISPONIBLE',
        message: 'Service indisponible, réessayez.',
        details: {},
      };
    }
    // Réponse non uniforme 4xx : libellé générique, jamais la réponse brute
    return {
      status,
      code: 'ERREUR_SERVEUR',
      message: 'Une erreur est survenue. Réessayez.',
      details: {},
    };
  }
  // Requête partie sans réponse : backend indisponible / réseau coupé
  if (erreur && erreur.request) {
    return {
      status: 0,
      code: 'SERVICE_INDISPONIBLE',
      message: 'Service indisponible, réessayez.',
      details: {},
    };
  }
  // Autre (configuration, annulation...)
  return {
    status: 0,
    code: 'ERREUR_INATTENDUE',
    message: 'Une erreur inattendue est survenue. Réessayez.',
    details: {},
  };
}

/* ------------------------------------------------------------------ *
 * 3. Réponses : refresh unique sur 401, sinon erreur uniforme        *
 * ------------------------------------------------------------------ */

// Endpoints publics : un 401 reçu ici est une vraie erreur d'authentification,
// il ne doit JAMAIS déclencher le mécanisme de refresh.
const ENDPOINTS_PUBLICS = [
  '/auth/login',
  '/auth/register',
  '/auth/verify-email',
  '/auth/refresh',
];

let refreshEnCours = null;

function redirigerVersConnexion() {
  if (!window.location.pathname.startsWith('/connexion')) {
    window.location.assign('/connexion?session=expiree');
  }
}

client.interceptors.response.use(
  (reponse) => reponse,
  async (erreur) => {
    const { response, config } = erreur;
    if (!response || !config) {
      return Promise.reject(parserErreur(erreur));
    }

    const chemin = config.url || '';
    const endpointPublic = ENDPOINTS_PUBLICS.some((e) => chemin.startsWith(e));

    if (response.status === 401 && !endpointPublic && !config._reapresRefresh) {
      config._reapresRefresh = true; // garde-fou : une seule reprise par requête
      const { refresh_token } = lireTokens();
      if (refresh_token) {
        try {
          // Un seul appel de refresh même si plusieurs requêtes échouent en parallèle
          refreshEnCours =
            refreshEnCours ||
            client
              .post('/auth/refresh', { refresh_token })
              .finally(() => {
                refreshEnCours = null;
              });
          const { data } = await refreshEnCours;
          // Rotation : le back émet un NOUVEAU couple de jetons (contrat section 6)
          ecrireTokens({
            access_token: data.access_token,
            refresh_token: data.refresh_token,
          });
          notifierChangementSession();
          return client(config); // reprise unique de la requête initiale
        } catch {
          /* refresh invalide/expiré : on purge et on redirige ci-dessous */
        }
      }
      effacerTokens();
      notifierChangementSession();
      redirigerVersConnexion();
    }

    return Promise.reject(parserErreur(erreur));
  }
);

export { client };
