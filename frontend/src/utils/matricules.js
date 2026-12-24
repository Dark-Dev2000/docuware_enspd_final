/* Validation client des matricules ENSPD (contrat ARCHITECTURE.md, section 4.1).
 * Les mêmes regex que le backend (app/core/security.py) :
 *   ETUDIANT              : ^[0-9]{2}G[0-9]{5}$   ex. 24G00333, 22G20075
 *   ENSEIGNANT SIGIPES    : ^[A-Z][0-9]{6}$       ex. G133656
 *   ENSEIGNANT AIGLES     : ^1[0-9]{6}$           ex. 1234567
 */

export const PROFILS = {
  ETUDIANT: 'ETUDIANT',
  ENSEIGNANT: 'ENSEIGNANT',
};

export const REGEX_ETUDIANT = /^[0-9]{2}G[0-9]{5}$/;
export const REGEX_ENSEIGNANT_SIGIPES = /^[A-Z][0-9]{6}$/;
export const REGEX_ENSEIGNANT_AIGLES = /^1[0-9]{6}$/;

export const EXEMPLES_MATRICULE = {
  ETUDIANT: '24G00333',
  ENSEIGNANT: 'G133656 ou 1234567',
};

export const AIDE_MATRICULE = {
  ETUDIANT: 'Format : 2 chiffres + G + 5 chiffres (ex. 24G00333).',
  ENSEIGNANT: 'Format : lettre + 6 chiffres (ex. G133656) ou 1 + 6 chiffres (ex. 1234567).',
};

/** Normalise la saisie : suppression des espaces et mise en majuscules du préfixe. */
export function normaliserMatricule(valeur) {
  return String(valeur ?? '').trim().toUpperCase();
}

/** Renvoie null si le matricule est valide pour le profil, sinon un message d'aide. */
export function validerMatricule(valeur, profil) {
  const matricule = normaliserMatricule(valeur);
  if (matricule === '') {
    return 'Le matricule est obligatoire.';
  }
  const valide =
    profil === PROFILS.ETUDIANT
      ? REGEX_ETUDIANT.test(matricule)
      : REGEX_ENSEIGNANT_SIGIPES.test(matricule) || REGEX_ENSEIGNANT_AIGLES.test(matricule);
  if (!valide) {
    return `Matricule invalide — vérifiez le format. Étudiant : ${EXEMPLES_MATRICULE.ETUDIANT} ; Enseignant : ${EXEMPLES_MATRICULE.ENSEIGNANT}.`;
  }
  return null;
}

/** Le matricule correspond-il à l'un des profils ENSPD (tous profils confondus) ? */
export function estMatriculeENSPD(valeur) {
  const matricule = normaliserMatricule(valeur);
  return (
    REGEX_ETUDIANT.test(matricule) ||
    REGEX_ENSEIGNANT_SIGIPES.test(matricule) ||
    REGEX_ENSEIGNANT_AIGLES.test(matricule)
  );
}

export const REGEX_EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

/**
 * B3 (revue 2026-12-24) : le rattachement promotion + département est OBLIGATOIRE
 * pour un compte Étudiant (une annonce ciblée PROMOTION/DEPARTEMENT n'aurait sinon
 * aucun destinataire). Retourne un message d'erreur ou null.
 */
export function validerRattachementEtudiant(idPromotion, idDepartement) {
  if (idPromotion == null && idDepartement == null) {
    return 'La promotion et le département sont obligatoires pour un compte Étudiant.';
  }
  if (idPromotion == null) {
    return 'La promotion est obligatoire pour un compte Étudiant.';
  }
  if (idDepartement == null) {
    return 'Le département est obligatoire pour un compte Étudiant.';
  }
  return null;
}
