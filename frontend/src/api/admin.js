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
 *                                        périmètre modifié)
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

/** N'envoie que les clés définies (Query optionnels du back / corps extra="forbid"). */
function nettoyer(objet) {
  const propre = {};
  for (const [cle, valeur] of Object.entries(objet)) {
    if (valeur !== undefined && valeur !== null && valeur !== '') {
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
 * Le corps reprend type_perimetre/id_cible/niveau du périmètre visé (le contrôle
 * QUOTA du back compte hors le périmètre modifié).
 */
export function modifierPerimetre(idUtilisateur, corps) {
  return client
    .patch(`/admin/moderateurs/${idUtilisateur}/perimetre`, nettoyer(corps), {
      timeout: 30000,
    })
    .then((reponse) => reponse.data); // 200 -> PerimetrePatchResponse
}

/** Révoque le rôle MODERATEUR (remet le compte en ETUDIANT, clôt ses mandats). */
export function revoquerModerateur(idUtilisateur) {
  return client
    .delete(`/admin/moderateurs/${idUtilisateur}`, { timeout: 30000 })
    .then((reponse) => reponse.data); // 200 -> RevocationResponse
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
