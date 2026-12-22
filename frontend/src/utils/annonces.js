/* Validation client du domaine Annonces (Jalon 4 « Admin, Alertes & Finitions »).
 *
 * Contrat POST /annonces : {titre (1-200), contenu (1-5000), cible
 * ("CLASSE"|"PROMOTION"|"AXE"|"FILIERE"|"DEPARTEMENT"), id_cible, id_promotion?}.
 * Règle clé : une CLASSE = un module enseigné à une promotion -> id_cible porte le
 * MODULE et id_promotion est OBLIGATOIRE (validation client bloquante, 422 sinon).
 * Ces règles doublent sans jamais se substituer aux contrôles serveur.
 */

export const CIBLES_ANNONCE = ['CLASSE', 'PROMOTION', 'AXE', 'FILIERE', 'DEPARTEMENT'];

export const LIBELLES_CIBLES_ANNONCE = {
  CLASSE: 'Classe (module × promotion)',
  PROMOTION: 'Promotion',
  AXE: 'Axe',
  FILIERE: 'Filière',
  DEPARTEMENT: 'Département',
};

/** Message de la garde de route /annonces (ENSEIGNANT / MODERATEUR / ADMINISTRATEUR). */
export const MESSAGE_GARDE_ANNONCES =
  'Accès réservé aux enseignants, modérateurs et administrateurs.';

const TITRE_MAX = 200;
const CONTENU_MAX = 5000;

/**
 * Valide une annonce AVANT envoi.
 * @param {{titre?: string, contenu?: string, cible?: string, id_cible?: number|null,
 *          id_promotion?: number|null}} formulaire
 * @returns {{ok: boolean, message: string|null}} message = libellé UI si invalide
 */
export function validerAnnonce({ titre, contenu, cible, id_cible, id_promotion } = {}) {
  const titreNettoye = typeof titre === 'string' ? titre.trim() : '';
  if (titreNettoye === '') {
    return { ok: false, message: 'Le titre de l\u2019annonce est obligatoire.' };
  }
  if (titreNettoye.length > TITRE_MAX) {
    return { ok: false, message: `Le titre ne peut pas dépasser ${TITRE_MAX} caractères.` };
  }
  const contenuNettoye = typeof contenu === 'string' ? contenu.trim() : '';
  if (contenuNettoye === '') {
    return { ok: false, message: 'Le contenu de l\u2019annonce est obligatoire.' };
  }
  if (contenuNettoye.length > CONTENU_MAX) {
    return {
      ok: false,
      message: `Le contenu ne peut pas dépasser ${CONTENU_MAX} caractères.`,
    };
  }
  if (!CIBLES_ANNONCE.includes(cible)) {
    return { ok: false, message: 'Choisissez la cible de diffusion.' };
  }
  if (!Number.isFinite(Number(id_cible)) || Number(id_cible) <= 0) {
    return { ok: false, message: 'Sélectionnez la cible dans les référentiels.' };
  }
  // CLASSE : le MODULE est visé (id_cible) et la PROMOTION est obligatoire
  if (cible === 'CLASSE') {
    if (!Number.isFinite(Number(id_promotion)) || Number(id_promotion) <= 0) {
      return {
        ok: false,
        message:
          'Pour une classe, la promotion est obligatoire (une classe = un module enseigné à une promotion).',
      };
    }
  }
  return { ok: true, message: null };
}

/** Nombre lisible de destinataires pour la confirmation de publication. */
export function confirmationPublication(reponse) {
  const nombre = Number(reponse?.nombre_destinataires) || 0;
  return `Annonce diffusée à ${nombre} destinataire${nombre > 1 ? 's' : ''}.`;
}
