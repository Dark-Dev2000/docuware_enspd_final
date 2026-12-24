/* Appels API « Admin » — corps EXACTS du contrat ARCHITECTURE.md section 6 (Jalon 4
 * « Admin, Alertes & Finitions ») et des schémas Pydantic du back (extra="forbid",
 * snake_case strict) :
 *
 *   GET    /api/admin/users              query : q (recherche insensible à la casse sur
 *                                        matricule/nom/prénom/email), role, page,
 *                                        page_size -> UtilisateursResponse {items, total,
 *                                        page, page_size} (v1.1 : annuaire LECTURE SEULE)
 *   GET    /api/admin/moderateurs        query : actifs_seulement (défaut true), page,
 *                                        page_size -> ModerateursResponse {items (avec
 *                                        perimetres[] et nombre_avertissements_recus),
 *                                        quota_par_niveau[] (actifs/quota_max), total}
 *   POST   /api/admin/moderateurs        JSON : {id_utilisateur, type_perimetre
 *                                        ("TRONC_COMMUN"|"DEPARTEMENT"|"FILIERE"|"AXE"),
 *                                        id_cible, niveau?, id_axe?, date_fin_mandat?}
 *                                        -> 201 NominationResponse ; 409 QUOTA_EXCEEDED
 *                                        (details.libelle), 409 ROLE_INCOMPATIBLE,
 *                                        404 INTROUVABLE, 422 VALIDATION_ERROR
 *                                        (niveau requis sur TRONC_COMMUN, mandat non futur)
 *   PATCH  /api/admin/moderateurs/{id}/perimetre    JSON : {id_perimetre, type_perimetre,
 *                                        id_cible, niveau?, id_axe?, actif,
 *                                        date_fin_mandat?} — {id} du chemin = id
 *                                        UTILISATEUR ; 409 QUOTA_EXCEEDED (compté HORS
 *                                        périmètre modifié) ; sémantique PATCH (revue
 *                                        2026-12-23) : date_fin_mandat omise = inchangée
 *                                        côté back, null explicite = effacement volontaire
 *   DELETE /api/admin/moderateurs/{id}   -> 200 RevocationResponse {id_utilisateur, role,
 *                                        perimetres_desactives} ; 409 PAS_MODERATEUR
 *   GET    /api/admin/journal            query : action (préfixe), id_utilisateur, depuis,
 *                                        jusqua, page, page_size -> JournalResponse
 *   GET    /api/admin/requetes           query : statut (EN_ATTENTE|ACCEPTEE|REJETEE),
 *                                        cible?, page, page_size -> RequetesResponse
 *                                        (tri date_creation ASC côté back)
 *   POST   /api/admin/requetes/{id}/traiter   JSON : {decision: "ACCEPTEE"|"REJETEE",
 *                                        commentaire_admin?} -> 200 TraitementResponse
 *                                        {id, statut, effet} ; 409 DEJA_TRAITEE
 *
 * Routes réservées ADMINISTRATEUR (RBAC serveur ; garde de rôle client sur /admin).
 * Les champs optionnels sont OMIS du corps JSON (jamais envoyés en null : le back est
 * en extra="forbid"). Le Bearer est ajouté par l'interceptor de client.js.
 *
 * En cas d'échec, la promesse est rejetée avec l'objet uniforme
 * {status, code, message, details} produit par src/api/client.js.
 */

import { client } from './client.js';

/** N'envoie que les clés définies (Query optionnels du back / corps extra="forbid").
 *
 *  Les clés listées dans clesNulConserves sont envoyées même à null : le back
 *  distingue « champ omis = valeur inchangée » de « null explicite = effacement
 *  volontaire » (sémantique PATCH de date_fin_mandat, revue 2026-12-23). */
function nettoyer(objet, clesNulConserves = []) {
  const propre = {};
  for (const [cle, valeur] of Object.entries(objet)) {
    if (valeur === null && clesNulConserves.includes(cle)) {
      propre[cle] = null; // null EXPLICITE conservé (effacement volontaire côté back)
    } else if (valeur !== undefined && valeur !== null && valeur !== '') {
      propre[cle] = valeur;
    }
  }
  return propre;
}

/** Annuaire paginé v1.1 : recherche serveur q sur matricule/nom/prénom/email + filtre rôle. */
export function listerUtilisateurs(params = {}) {
  return client
    .get('/admin/users', { params: nettoyer(params) })
    .then((reponse) => reponse.data); // -> UtilisateursResponse
}

/** Modérateurs + périmètres + mandats + nombre d'avertissements + occupation des quotas. */
export function listerModerateurs(params = {}) {
  return client
    .get('/admin/moderateurs', { params: nettoyer(params) })
    .then((reponse) => reponse.data); // -> ModerateursResponse
}

/**
 * Nomme un modérateur avec son premier périmètre (contrôle QUOTA en transaction).
 * @param {{id_utilisateur: number, type_perimetre: string, id_cible: number,
 *          niveau?: number, date_fin_mandat?: string}} corps
 *   niveau : OBLIGATOIRE pour TRONC_COMMUN (validation client bloquante, 422 sinon) ;
 *   date_fin_mandat : 'YYYY-MM-DD', DOIT être future (422 sinon) ; omis si non défini.
 */
export function nommerModerateur(corps) {
  return client
    .post('/admin/moderateurs', nettoyer(corps), { timeout: 30000 })
    .then((reponse) => reponse.data); // 201 -> NominationResponse
}

/**
 * Modifie un périmètre (actif / date_fin_mandat) — {id} du chemin = id UTILISATEUR.
 * Le corps reprend type_perimetre/id_cible/niveau/id_axe du périmètre visé (le contrôle
 * QUOTA du back compte hors le périmètre modifié).
 *
 * date_fin_mandat suit la sémantique PATCH du back (revue 2026-12-23) : OMISE = valeur
 * inchangée côté back ; '' ou null EXPLICITE = effacement volontaire du mandat — la
 * chaîne vide du champ date est donc convertie en null et le null est conservé par
 * nettoyer() au lieu d'être retiré comme les autres champs vides.
 */
export function modifierPerimetre(idUtilisateur, corps) {
  const corpsFinal = { ...corps };
  if (corpsFinal.date_fin_mandat === '') corpsFinal.date_fin_mandat = null;
  return client
    .patch(
      `/admin/moderateurs/${idUtilisateur}/perimetre`,
      nettoyer(corpsFinal, ['date_fin_mandat']),
      {
        timeout: 30000,
      }
    )
    .then((reponse) => reponse.data); // 200 -> PerimetrePatchResponse
}

/** Révoque le rôle MODERATEUR (remet le compte en ETUDIANT, clôt ses mandats). */
export function revoquerModerateur(idUtilisateur) {
  return client
    .delete(`/admin/moderateurs/${idUtilisateur}`, { timeout: 30000 })
    .then((reponse) => reponse.data); // 200 -> RevocationResponse
}

/**
 * B3 (revue 2026-12-24) : rattache un compte à une promotion et/ou un département
 * (correction a posteriori des comptes inscrits sans rattachement).
 * @param {number} idUtilisateur
 * @param {{id_promotion?: number, id_departement?: number}} corps — au moins un champ.
 */
export function affecterUtilisateur(idUtilisateur, corps) {
  return client
    .patch(`/admin/utilisateurs/${idUtilisateur}/affectation`, nettoyer(corps), {
      timeout: 30000,
    })
    .then((reponse) => reponse.data); // 200 -> AffectationResponse ; 404 PROMOTION/DEPARTEMENT_INTROUVABLE
}

/** C4 (revue 2026-12-24) : valide un compte ENSEIGNANT vérifié resté
 * EN_ATTENTE_VALIDATION — le compte passe ACTIF (journal ACTIVATION_ENSEIGNANT).
 * 409 STATUT_INCOMPATIBLE si la cible n'est pas un enseignant en validation. */
export function activerEnseignant(idUtilisateur) {
  return client
    .post(`/admin/utilisateurs/${idUtilisateur}/activer-enseignant`, {}, { timeout: 30000 })
    .then((reponse) => reponse.data); // 200 -> AffectationResponse
}

/** Journal d'activité paginé (filtre action par préfixe, plage de dates optionnelle). */
export function journalAdmin(params = {}) {
  return client
    .get('/admin/journal', { params: nettoyer(params) })
    .then((reponse) => reponse.data); // -> JournalResponse
}

/** File des requêtes des modérateurs (tri la plus ancienne d'abord côté back). */
export function listerRequetes(params = {}) {
  return client
    .get('/admin/requetes', { params: nettoyer(params) })
    .then((reponse) => reponse.data); // -> RequetesResponse
}

/** Traite une requête : ACCEPTEE (archive le document / suspend le compte) ou REJETEE. */
export function traiterRequete(idRequete, { decision, commentaire_admin }) {
  const corps = { decision };
  const commentaire =
    typeof commentaire_admin === 'string' ? commentaire_admin.trim() : '';
  if (commentaire !== '') {
    corps.commentaire_admin = commentaire;
  }
  return client
    .post(`/admin/requetes/${idRequete}/traiter`, corps, { timeout: 30000 })
    .then((reponse) => reponse.data); // 200 -> TraitementResponse ; 409 DEJA_TRAITEE
}
