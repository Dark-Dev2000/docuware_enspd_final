/* Validation client du domaine Admin (Jalon 4 « Admin, Alertes & Finitions »).
 *
 * Ces règles DOUBLENT sans jamais se substituer aux contrôles serveur (422 / 409 JSON
 * uniforme affichés via libelleErreur) : elles donnent un retour immédiat et lisible
 * avant tout appel réseau — nomination (niveau requis sur TRONC_COMMUN, mandat futur),
 * modification de périmètre, traitement des requêtes, révocation (confirmation).
 */

import { libelleErreur } from './erreurs.js';

export const TYPES_PERIMETRE = ['TRONC_COMMUN', 'DEPARTEMENT', 'FILIERE', 'AXE'];

export const LIBELLES_TYPES_PERIMETRE = {
  TRONC_COMMUN: 'Tronc commun',
  DEPARTEMENT: 'Département',
  FILIERE: 'Filière',
  AXE: 'Axe',
};

export const STATUTS_REQUETE = ['EN_ATTENTE', 'ACCEPTEE', 'REJETEE'];

export const LIBELLES_STATUTS_REQUETE = {
  EN_ATTENTE: 'En attente',
  ACCEPTEE: 'Acceptée',
  REJETEE: 'Rejetée',
};

export const DECISIONS_REQUETE = ['ACCEPTEE', 'REJETEE'];

/**
 * M4 (revue 2026-12-24) : message exact de la confirmation native de révocation.
 * La révocation RESTAURE le rôle d'origine du compte (Enseignant / Étudiant — le
 * back mémorise role_avant_nomination à la nomination) au lieu de remettre
 * systématiquement Étudiant ; ses mandats seront clos dans tous les cas.
 */
export function texteConfirmationRevocation(roleAvantNomination) {
  const libelle = roleAvantNomination === 'ENSEIGNANT' ? 'Enseignant' : 'Étudiant';
  return `Le compte retrouvera son rôle d'origine (${libelle}) ; ses mandats seront clos.`;
}

/** Message de la garde de route /admin (ADMINISTRATEUR uniquement). */
export const MESSAGE_GARDE_ADMIN = 'Accès réservé aux administrateurs.';

/**
 * Une date ISO 'YYYY-MM-DD' (ou datetime) est-elle STRICTEMENT future (postérieure
 * à aujourd'hui, heure locale) ? Le back exige un mandat futur (422 sinon).
 */
export function estDateFuture(iso) {
  if (!iso) return false;
  const date = new Date(iso.length <= 10 ? `${iso}T00:00:00` : iso);
  if (Number.isNaN(date.getTime())) return false;
  const aujourdHui = new Date();
  const borne = new Date(
    aujourdHui.getFullYear(),
    aujourdHui.getMonth(),
    aujourdHui.getDate()
  );
  return date.getTime() > borne.getTime();
}

/** Un périmètre est-il clos ? (actif=false OU date_fin_mandat échue) -> badge « mandat clos ». */
export function mandatClos(perimetre) {
  if (!perimetre) return false;
  if (!perimetre.actif) return true;
  if (perimetre.date_fin_mandat) {
    return !estDateFuture(perimetre.date_fin_mandat);
  }
  return false;
}

/**
 * Valide une nomination AVANT envoi (POST /admin/moderateurs).
 * @param {{id_utilisateur?: number|null, type_perimetre?: string, id_cible?: number|null,
 *          niveau?: number|null, date_fin_mandat?: string|null}} formulaire
 * @returns {{ok: boolean, message: string|null}} message = libellé UI si invalide
 */
export function validerNomination({
  id_utilisateur,
  type_perimetre,
  id_cible,
  niveau,
  date_fin_mandat,
} = {}) {
  if (!Number.isFinite(Number(id_utilisateur)) || Number(id_utilisateur) <= 0) {
    return { ok: false, message: 'Sélectionnez un utilisateur à nommer.' };
  }
  if (!TYPES_PERIMETRE.includes(type_perimetre)) {
    return { ok: false, message: 'Choisissez le type de périmètre.' };
  }
  if (!Number.isFinite(Number(id_cible)) || Number(id_cible) <= 0) {
    return { ok: false, message: 'Choisissez la cible du périmètre (référentiel).' };
  }
  // Le niveau est obligatoire pour TRONC_COMMUN (même règle que le back : 422 sinon)
  if (type_perimetre === 'TRONC_COMMUN') {
    const niveauNombre = Number(niveau);
    if (!Number.isInteger(niveauNombre) || niveauNombre < 1) {
      return {
        ok: false,
        message: 'Le niveau est obligatoire pour un périmètre Tronc commun.',
      };
    }
  }
  // date_fin_mandat, si renseignée, doit être FUTURE (le back renvoie 422 sinon)
  if (date_fin_mandat && !estDateFuture(date_fin_mandat)) {
    return {
      ok: false,
      message: 'La date de fin de mandat doit être future (postérieure à aujourd\u2019hui).',
    };
  }
  return { ok: true, message: null };
}

/**
 * Valide la modification d'un périmètre (PATCH /admin/moderateurs/{id}/perimetre) :
 * actif est un booléen imposé par le toggle ; la date, si renseignée, reste future.
 */
export function validerPatchPerimetre({ actif, date_fin_mandat } = {}) {
  if (typeof actif !== 'boolean') {
    return { ok: false, message: "L'état du périmètre (actif/inactif) est obligatoire." };
  }
  if (date_fin_mandat && !estDateFuture(date_fin_mandat)) {
    return {
      ok: false,
      message: 'La date de fin de mandat doit être future (postérieure à aujourd\u2019hui).',
    };
  }
  return { ok: true, message: null };
}

/**
 * Valide le traitement d'une requête (POST /admin/requetes/{id}/traiter) :
 * la décision ACCEPTEE|REJETEE est OBLIGATOIRE ; le commentaire reste optionnel.
 */
export function validerTraitementRequete({ decision } = {}) {
  if (!DECISIONS_REQUETE.includes(decision)) {
    return { ok: false, message: 'Choisissez une décision (accepter ou rejeter).' };
  }
  return { ok: true, message: null };
}

/**
 * Libellé d'erreur DÉDIÉ aux requêtes d'administration : un 409 DEJA_TRAITEE y
 * désigne la requête (et non le dépôt de la bannette, message Jalon 3). */
export function libelleErreurRequete(erreur) {
  if (Number(erreur?.status) === 409 && erreur?.code === 'DEJA_TRAITEE') {
    return 'Cette requête a déjà été traitée.';
  }
  return libelleErreur(erreur);
}

/**
 * Exclut le compte courant des résultats du sélecteur d'utilisateurs (anti
 * auto-ciblage de l'onglet Avertissements côté UI ; le 403 serveur ACCES_REFUSE
 * reste le contrôle final). Fonction PURE, testée dans admin.test.js.
 * @param {Array<{id: number}>} items UtilisateurItem[] du back
 * @param {number|null} idExclu identifiant du compte connecté
 * @returns {Array} items sans le compte courant
 */
export function filtrerUtilisateurCourant(items, idExclu) {
  if (!Array.isArray(items)) return [];
  if (idExclu === null || idExclu === undefined) return items;
  return items.filter((item) => Number(item?.id) !== Number(idExclu));
}

/**
 * Libellé d'erreur d'une nomination / modification de périmètre : pour le
 * 409 QUOTA_EXCEEDED, complete le message du back avec le taux d'occupation du
 * quota concerné (retrouvé par details.libelle dans quota_par_niveau).
 * @param {object} erreur objet uniforme {status, code, message, details}
 * @param {Array<{libelle: string, actifs: number, quota_max: number}>} quotas
 * @returns {string} libellé affichable
 */
export function texteErreurQuota(erreur, quotas = []) {
  const base = libelleErreur(erreur);
  if (Number(erreur?.status) !== 409 || erreur?.code !== 'QUOTA_EXCEEDED') {
    return base;
  }
  const libelle = typeof erreur?.details?.libelle === 'string' ? erreur.details.libelle : '';
  const quota = quotas.find((q) => q.libelle === libelle);
  if (quota && Number.isFinite(Number(quota.quota_max))) {
    return `${base} Occupation : ${Number(quota.actifs) || 0}/${Number(quota.quota_max)} modérateurs actifs.`;
  }
  return base;
}
