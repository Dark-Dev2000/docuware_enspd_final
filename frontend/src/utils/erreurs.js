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
    case 413:
      // JSON uniforme FICHIER_TROP_VOLUMINEUX (dépôt / scan)
      return 'Fichier trop volumineux — 20 Mo maximum.';

    case 415: {
      // JSON uniforme TYPE_NON_AUTORISE : complété par le couple type <-> extension
      // - extension hors type : details.extensions_autorisees (liste du back) ;
      // - MIME réel != extension (ex. JPEG renommé .pdf) : details.mime_detecte /
      //   details.extension_declaree — le contrôle MIME est serveur (libmagic).
      const autorisees = Array.isArray(erreur?.details?.extensions_autorisees)
        ? erreur.details.extensions_autorisees
        : [];
      const liste = autorisees.length
        ? ` Extensions autorisées pour ce type de document : ${autorisees.map((e) => `.${String(e).toLowerCase()}`).join(', ')}.`
        : '';
      const mimeDetecte = erreur?.details?.mime_detecte;
      const extensionDeclaree = erreur?.details?.extension_declaree;
      const incoherence =
        mimeDetecte && extensionDeclaree
          ? ` Le type réel du fichier est ${mimeDetecte} alors que l'extension déclarée est .${String(extensionDeclaree).toLowerCase()} — renommez le fichier avec sa vraie extension.`
          : '';
      return `Type de fichier non autorisé pour ce type de document.${liste}${incoherence}`;
    }

    case 404:
      // JSON uniforme INTROUVABLE (référentiel, document, version, fichier manquant)
      return 'Référence inconnue — rechargez la page.';

    case 422:
      if (code === 'MATRICULE_INVALIDE') {
        return `Matricule invalide — vérifiez le format. ${EXEMPLES}`;
      }
      // Reforme 2026-12-26 : restriction de domaine institutionnel supprimée
      // (toute adresse e-mail normale est acceptée pour tous les profils).
      // M9 (revue 2026-12-24) : module <-> axe <-> promotion incohérents au dépôt/scan
      if (code === 'COHERENCE_REFERENTIEL') {
        return messageBack && messageBack.length <= 300
          ? messageBack
          : 'Le module, l\'axe et la promotion choisis ne sont pas cohérents entre eux.';
      }
      // 422 de GET /documents/search (q manquant ou trop long) : details = [{champ: "q", ...}]
      if (
        Array.isArray(erreur?.details) &&
        erreur.details.some((item) => item?.champ === 'q')
      ) {
        return 'Saisissez un terme de recherche (1 à 200 caractères).';
      }
      if (code === 'CHAMP_REQUIS') {
        const champ = erreur?.details?.champ;
        return champ
          ? `Champ obligatoire manquant : ${champ}.`
          : 'Un champ obligatoire est manquant.';
      }
      return 'Formulaire invalide : vérifiez les champs saisis (mot de passe : 8 caractères minimum).';

    case 409:
      // Codes métier Jalon 4, puis Jalon 3, puis libellé Jalon 1 (inscription) en repli
      if (code === 'QUOTA_EXCEEDED') {
        // Le message du back porte le libellé de l'entité concernée (« … pour cet axe. ») ;
        // le taux d'occupation est complété à l'écran via texteErreurQuota (utils/admin.js)
        return messageBack && messageBack.length <= 300
          ? messageBack
          : 'Le quota maximum de modérateurs est atteint pour cette entité.';
      }
      if (code === 'ROLE_INCOMPATIBLE') {
        return 'Un administrateur ne peut pas être nommé modérateur.';
      }
      if (code === 'PAS_MODERATEUR') {
        return "Ce compte n'est pas modérateur : rien à révoquer.";
      }
      if (code === 'STATUT_INCOMPATIBLE') {
        // C4 (revue 2026-12-24) : la validation ne s'applique qu'à un enseignant en validation
        return "Ce compte n'est pas un enseignant en attente de validation : rien à activer.";
      }
      if (code === 'REQUETE_EXISTANTE') {
        return 'Une requête est déjà en attente pour cette cible.';
      }
      if (code === 'DEJA_ARCHIVEE') {
        return 'Ce document est déjà archivé.';
      }
      if (code === 'DEJA_TRAITEE') {
        return 'Ce dépôt a déjà été traité par un autre modérateur.';
      }
      if (code === 'VERSION_NON_COURANTE') {
        return 'Une nouvelle version a été déposée entre-temps : seule la version courante peut être traitée.';
      }
      if (code === 'DOUBLON_VERSION') {
        return 'Ce fichier est déjà la version actuelle de ce document.';
      }
      // Reforme 2026-12-26 : messages DISTINCTS par champ en conflit — le message
      // fusionné « Ce matricule ou cet e-mail est déjà utilisé » faisait croire à un
      // problème de matricule alors que c'était l'e-mail déjà inscrit (compte jamais
      // vérifié qui squattait l'adresse).
      if (code === 'MATRICULE_DEJA_UTILISE') {
        return 'Ce matricule est déjà utilisé par un compte existant et vérifié — connectez-vous directement ou utilisez « Mot de passe oublié ».';
      }
      if (code === 'EMAIL_DEJA_UTILISE') {
        return 'Cette adresse e-mail est déjà utilisée par un compte existant et vérifié — connectez-vous directement ou utilisez « Mot de passe oublié ».';
      }
      return 'Matricule ou e-mail déjà utilisé (inscription concurrente) — réessayez.';

    case 403:
      if (code === 'HORS_PERIMETRE') {
        return 'Document hors de votre périmètre de modération.';
      }
      if (code === 'EMAIL_NON_VERIFIE') {
        return "Votre e-mail n'a pas encore été vérifié — consultez votre boîte de réception (en local sans SMTP : le lien figure dans les logs du backend).";
      }
      if (code === 'COMPTE_SUSPENDU') {
        return "Votre compte est suspendu. Contactez l'administration de la plateforme.";
      }
      if (code === 'COMPTE_EN_VALIDATION') {
        // C4 (revue 2026-12-24) : enseignant vérifié mais pas encore validé par l'admin
        return "Votre compte est vérifié mais en attente de validation par l'administration de la plateforme.";
      }
      if (code === 'ACCES_REFUSE' || !messageBack) {
        return 'Accès refusé.';
      }
      return messageBack;

    case 429:
      // M5d (revue 2026-12-24) : anti-bruteforce — 10 échecs de connexion en 15 min
      if (code === 'TROP_DE_TENTATIVES') {
        return 'Trop de tentatives de connexion : réessayez dans 15 minutes.';
      }
      return 'Trop de requêtes. Réessayez dans un instant.';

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

/**
 * 422 VALIDATION_ERROR : erreurs champ par champ à partir de details[]
 * (le back renvoie details = [{champ, message}, ...]).
 * @returns {Array<{champ: string, message: string}>} vide si rien d'exploitable
 */
export function erreursChamps(erreur) {
  const details = erreur?.details;
  if (!Array.isArray(details)) return [];
  return details
    .filter(
      (item) =>
        item && typeof item === 'object' && item.message && String(item.message).trim() !== ''
    )
    .map((item) => ({
      champ: typeof item.champ === 'string' ? item.champ : '',
      message: String(item.message),
    }));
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
