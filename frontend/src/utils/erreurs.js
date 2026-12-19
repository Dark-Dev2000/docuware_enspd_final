/* Conversion d'une erreur uniforme {status, code, message, details}
 * en libellé UI clair, en français, adapté au contexte (contrat section 6).
 *
 * Garanties :
 *  - jamais undefined, [object Object] ni stack trace à l'écran ;
 *  - le `message` du back reste consultable via details/message si pertinent ;
 *  - tout cas imprévu retombe sur un libellé générique.
 */

const EXEMPLES =
  'Étudiant : 24G00333 ; Enseignant : G133656 ou 1234567.';

export function libelleErreur(erreur) {
  const status = Number(erreur?.status ?? 0);
  const code = typeof erreur?.code === 'string' ? erreur.code : '';
  const messageBack =
    typeof erreur?.message === 'string' ? erreur.message.trim() : '';

  // ---- Backend indisponible / réseau coupé / passerelle 5xx sans JSON uniforme ----
  if (code === 'SERVICE_INDISPONIBLE') {
    return 'Service indisponible, réessayez.';
  }

  switch (status) {
    case 422:
      if (code === 'MATRICULE_INVALIDE') {
        return `Matricule invalide — vérifiez le format. ${EXEMPLES}`;
      }
      return 'Formulaire invalide : vérifiez les champs saisis (mot de passe : 8 caractères minimum).';

    case 409:
      return 'Ce matricule ou cet e-mail est déjà utilisé.';

    case 403:
      if (code === 'EMAIL_NON_VERIFIE') {
        return "Votre e-mail n'a pas encore été vérifié — consultez votre boîte de réception (ou Mailpit en dev).";
      }
      if (code === 'COMPTE_SUSPENDU') {
        return "Votre compte est suspendu. Contactez l'administration de la plateforme.";
      }
      return messageBack || 'Accès refusé.';

    case 401:
      if (code === 'IDENTIFIANTS_INVALIDE' || code === 'IDENTIFIANTS_INVALIDES') {
        return 'Matricule ou mot de passe incorrect.';
      }
      if (code === 'TOKEN_EXPIRE' || code === 'TOKEN_INVALIDE') {
        return 'Lien de vérification invalide ou expiré. Redemandez un lien ou collez le jeton reçu par e-mail.';
      }
      return 'Session expirée, reconnectez-vous.';

    default:
      // Dernier filet : le message du back s'il est exploitable, sinon libellé générique.
      if (messageBack && !messageBack.includes('[object') && messageBack.length <= 300) {
        return messageBack;
      }
      return 'Une erreur est survenue. Réessayez.';
  }
}

/** Le code d'erreur permet-il de proposer une action dédiée à l'écran ? */
export function estErreurDoublon(erreur) {
  return (
    Number(erreur?.status) === 409 ||
    ['MATRICULE_DEJA_UTILISE', 'EMAIL_DEJA_UTILISE', 'CONFLIT_DOUBLON'].includes(erreur?.code)
  );
}

export function estErreurEmailNonVerifie(erreur) {
  return Number(erreur?.status) === 403 && erreur?.code === 'EMAIL_NON_VERIFIE';
}

export function estErreurJetonVerification(erreur) {
  return (
    Number(erreur?.status) === 401 &&
    ['TOKEN_EXPIRE', 'TOKEN_INVALIDE'].includes(erreur?.code)
  );
}
