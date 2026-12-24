/* Appels API « Auth » — corps JSON EXACTS du contrat (ARCHITECTURE.md section 6,
 * schémas Pydantic du back avec extra="forbid") :
 *
 *   POST /api/auth/register      {matricule, email, nom, prenom, mot_de_passe}
 *                                — 5 champs EXACTEMENT, rien d'autre. Les champs
 *                                  id_promotion / id_departement sont OPTIONNELS côté
 *                                  back au Jalon 1 : ils ne sont PAS envoyés.
 *   POST /api/auth/verify-email  {token}
 *   POST /api/auth/login         {matricule, mot_de_passe} — 2 champs EXACTEMENT.
 *   POST /api/auth/refresh       {refresh_token}
 *   GET  /api/auth/me            Bearer access_token
 *
 * En cas d'échec, la promesse est rejetée avec l'objet uniforme
 * {status, code, message, details} produit par src/api/client.js : les composants
 * n'ont jamais à fouiller la réponse brute.
 */

import { client } from './client.js';

/** Inscription publique. Profil (ETUDIANT / ENSEIGNANT) détecté côté back via le matricule. */
export function register({ matricule, email, nom, prenom, mot_de_passe, id_promotion, id_departement }) {
  // B3 (revue 2026-12-24) : l'inscription ETUDIANT exige le rattachement promotion +
  // département (contrôle back 422 CHAMP_REQUIS) — l'ENSEIGNANT reste sans promotion.
  const corps = { matricule, email, nom, prenom, mot_de_passe };
  if (id_promotion != null) corps.id_promotion = id_promotion;
  if (id_departement != null) corps.id_departement = id_departement;
  return client
    .post('/auth/register', corps)
    .then((reponse) => reponse.data); // 201 -> UtilisateurPublic
}

/** B3 : promotions + départements du formulaire d'inscription (route PUBLIQUE du back,
 *  lecture seule — la route /referentiels du contrat reste authentifiée). */
export function referentielsInscription() {
  return client
    .get('/referentiels/inscription')
    .then((reponse) => reponse.data); // -> {departements, promotions}
}

/** Vérification de l'e-mail institutionnel (active le compte). */
export function verifyEmail(token) {
  return client
    .post('/auth/verify-email', { token })
    .then((reponse) => reponse.data); // -> {message}
}

/** Connexion. Renvoie {access_token, refresh_token, token_type, utilisateur}. */
export function login({ matricule, mot_de_passe }) {
  return client
    .post('/auth/login', { matricule, mot_de_passe })
    .then((reponse) => reponse.data);
}

/** Rafraîchissement des jetons (rotation). Renvoie {access_token, refresh_token, token_type}. */
export function refreshToken(refresh_token) {
  return client
    .post('/auth/refresh', { refresh_token })
    .then((reponse) => reponse.data);
}

/** M5b (revue 2026-12-24) : renvoi du lien de vérification d'un compte en attente.
 * La réponse est TOUJOURS générique côté back (pas d'énumération de matricules). */
export function renvoyerLienVerification(matricule) {
  return client
    .post('/auth/renvoi-verif', { matricule })
    .then((reponse) => reponse.data); // -> {message}
}

/** M5c (revue 2026-12-24) : mot de passe oublié — demande d'un lien de réinitialisation.
 * La réponse est TOUJOURS générique côté back (pas de fuite d'existence d'e-mail). */
export function motDePasseOublie(email) {
  return client
    .post('/auth/mot-de-passe-oublie', { email })
    .then((reponse) => reponse.data); // -> {message}
}

/** M5c : consommateur du jeton de réinitialisation (valable 30 minutes). */
export function reinitialiserMotDePasse({ token, nouveau_mot_de_passe }) {
  return client
    .post('/auth/reinitialisation-mot-de-passe', { token, nouveau_mot_de_passe })
    .then((reponse) => reponse.data); // -> {message}
}

/** Profil courant (rôle + périmètres actifs si MODERATEUR). */
export function me() {
  return client.get('/auth/me').then((reponse) => reponse.data); // -> UtilisateurPublic
}
