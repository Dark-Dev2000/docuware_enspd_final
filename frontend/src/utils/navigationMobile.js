/* LOT 3 (refonte-ui) — logique de la barre mobile COMPLÈTE, découplée du rendu.
 *
 * Même technique que src/utils/camera.js (lot 2) : fonctions pures avec
 * dépendances injectées, testables sans navigateur (vitest, environnement node).
 *
 * Contenu de la barre (limite d'ergonomie : 5 onglets) :
 * - ongletsDirects : 4 destinations directes ; pour MODERATEUR/ADMINISTRATEUR,
 *   « Validation » remplace « Dépôt » (fonction principale du staff) ;
 * - destinationsPlus : le RESTE du rôle, listé dans la feuille « Plus » —
 *   Notifications (badge = compteur non lues), Annonces (enseignant/staff),
 *   Dépôt & Indexation (staff), Administration (admin), Paramètres (lot 5,
 *   TOUS les rôles, juste avant la déconnexion), Se déconnecter.
 * Les entrées portent une CLE (cle) : le composant mappe cle -> icône SVG.
 */

const ONGLETS_BASE = [
  { cle: 'accueil', label: 'Accueil', to: '/', end: true },
  { cle: 'explorateur', label: 'Explorateur', to: '/explorateur' },
  { cle: 'recherche', label: 'Recherche', to: '/recherche' },
];

/** Les 4 onglets directs du rôle (5e onglet = bouton « Plus », géré par le composant). */
export function ongletsDirects({ role } = {}) {
  const depotOuValidation =
    role === 'MODERATEUR' || role === 'ADMINISTRATEUR'
      ? { cle: 'validation', label: 'Validation', to: '/moderation' }
      : { cle: 'depot', label: 'Dépôt', to: '/depot' };
  // ordre d'affichage : Accueil, Explorateur, Dépôt|Validation, Recherche
  return [ONGLETS_BASE[0], ONGLETS_BASE[1], depotOuValidation, ONGLETS_BASE[2]];
}

/** Destinations de la feuille « Plus » selon le rôle (badge = notifications non lues). */
export function destinationsPlus({ role, nonLues = 0 } = {}) {
  const estStaff = role === 'MODERATEUR' || role === 'ADMINISTRATEUR';
  const destinations = [
    { cle: 'notifications', label: 'Notifications', to: '/notifications', badge: nonLues },
  ];
  if (role === 'ENSEIGNANT' || estStaff) {
    destinations.push({ cle: 'annonces', label: 'Annonces', to: '/annonces' });
  }
  if (estStaff) {
    destinations.push({ cle: 'depot', label: 'Dépôt & Indexation', to: '/depot' });
  }
  if (role === 'ADMINISTRATEUR') {
    destinations.push({ cle: 'administration', label: 'Administration', to: '/admin' });
  }
  // LOT 5 : la page Paramètres concerne TOUS les rôles — juste avant la
  // déconnexion (convention des menus réglages), jamais un onglet direct :
  // les 4 onglets directs restent ceux du lot 3.
  destinations.push({ cle: 'parametres', label: 'Paramètres', to: '/parametres' });
  destinations.push({ cle: 'deconnexion', label: 'Se déconnecter', deconnexion: true });
  return destinations;
}

/** « Plus » est actif si la page courante est une destination de la feuille. */
export function plusActif({ destinations, chemin }) {
  if (!chemin) return false;
  return destinations.some(
    (d) =>
      !d.deconnexion &&
      (d.to === chemin || (d.to !== '/' && chemin.startsWith(`${d.to}/`))),
  );
}
