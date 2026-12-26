/* Tests unitaires (Vitest) du LOT 3 (refonte-ui) — barre mobile COMPLÈTE.
 *
 * Couverture des exigences du lot (logique pure de utils/navigationMobile.js —
 * même technique que camera.js du lot 2 : environnement node, rien à mocker) :
 *   1. onglets directs par rôle : Accueil, Explorateur, Dépôt, Recherche pour
 *      ETUDIANT/ENSEIGNANT ; « Validation » remplace « Dépôt » pour
 *      MODERATEUR/ADMINISTRATEUR (fonction principale du staff) ;
 *   2. feuille « Plus » par rôle : Notifications partout ; Annonces pour
 *      ENSEIGNANT/staff ; Dépôt & Indexation pour staff (perdu sur mobile
 *      avant ce lot) ; Administration pour ADMINISTRATEUR ; Paramètres pour
 *      TOUS les rôles (lot 5, juste avant la déconnexion) ; Se déconnecter
 *      partout — soit TOUTES les destinations du rôle, accessibles sur mobile ;
 *   3. badge notifications : absent à 0, compteur exact jusqu'à 9, « 9+ »
 *      (cap 10) au-delà — le composant affiche cap(badge, 10) via '9+' ;
 *   4. état actif de « Plus » : page courante = destination de la feuille
 *      (exacte ou sous-chemin), jamais sur l'accueil, jamais si la destination
 *      n'est pas dans la feuille du rôle ;
 *   5. limite d'ergonomie : 4 onglets directs + 1 bouton « Plus » = 5 onglets
 *      pour TOUS les rôles ; destination 'deconnexion' sans `to` (bouton, pas
 *      de route) ; aucune destination dupliquée.
 */

import { describe, expect, it } from 'vitest';
import { destinationsPlus, ongletsDirects, plusActif } from '../utils/navigationMobile.js';

describe('ongletsDirects — 4 onglets directs par rôle', () => {
  it('étudiant : Accueil, Explorateur, Dépôt, Recherche (pas de Validation)', () => {
    const onglets = ongletsDirects({ role: 'ETUDIANT' });
    expect(onglets.map((o) => o.cle)).toEqual(['accueil', 'explorateur', 'depot', 'recherche']);
    expect(onglets.find((o) => o.cle === 'accueil').to).toBe('/');
    expect(onglets.find((o) => o.cle === 'accueil').end).toBe(true);
  });

  it('enseignant : mêmes onglets que l\u2019étudiant (Dépôt direct conservé)', () => {
    expect(ongletsDirects({ role: 'ENSEIGNANT' }).map((o) => o.cle)).toEqual([
      'accueil',
      'explorateur',
      'depot',
      'recherche',
    ]);
  });

  it('modérateur : « Validation » remplace « Dépôt » (vers /moderation)', () => {
    const onglets = ongletsDirects({ role: 'MODERATEUR' });
    expect(onglets.map((o) => o.cle)).toEqual(['accueil', 'explorateur', 'validation', 'recherche']);
    expect(onglets.find((o) => o.cle === 'validation').to).toBe('/moderation');
  });

  it('administrateur : « Validation » également en direct', () => {
    expect(ongletsDirects({ role: 'ADMINISTRATEUR' }).map((o) => o.cle)).toEqual([
      'accueil',
      'explorateur',
      'validation',
      'recherche',
    ]);
  });

  it('limite d\u2019ergonomie : toujours 4 onglets directs (5e = bouton Plus)', () => {
    for (const role of ['ETUDIANT', 'ENSEIGNANT', 'MODERATEUR', 'ADMINISTRATEUR']) {
      expect(ongletsDirects({ role }).length).toBe(4);
    }
  });

  it('rôle absent -> repli prudent étudiant (Dépôt direct)', () => {
    expect(ongletsDirects({}).map((o) => o.cle)).toEqual(['accueil', 'explorateur', 'depot', 'recherche']);
  });
});

describe('destinationsPlus — le RESTE du rôle est atteignable sur mobile', () => {
  it('étudiant : Notifications + Paramètres (lot 5) + Se déconnecter (Dépôt déjà direct)', () => {
    const dest = destinationsPlus({ role: 'ETUDIANT', nonLues: 0 });
    expect(dest.map((d) => d.cle)).toEqual(['notifications', 'parametres', 'deconnexion']);
  });

  it('enseignant : Annonces ajoutée (perdue sur mobile avant ce lot)', () => {
    const dest = destinationsPlus({ role: 'ENSEIGNANT' });
    expect(dest.map((d) => d.cle)).toEqual(['notifications', 'annonces', 'parametres', 'deconnexion']);
    expect(dest.find((d) => d.cle === 'annonces').to).toBe('/annonces');
  });

  it('modérateur : Annonces + Dépôt & Indexation (Dépôt passe dans la feuille), PAS Administration', () => {
    const dest = destinationsPlus({ role: 'MODERATEUR' });
    expect(dest.map((d) => d.cle)).toEqual(['notifications', 'annonces', 'depot', 'parametres', 'deconnexion']);
    expect(dest.find((d) => d.cle === 'depot').to).toBe('/depot');
    expect(dest.some((d) => d.cle === 'administration')).toBe(false);
  });

  it('administrateur : Annonces + Dépôt + Administration (perdues sur mobile avant ce lot)', () => {
    const dest = destinationsPlus({ role: 'ADMINISTRATEUR' });
    expect(dest.map((d) => d.cle)).toEqual(['notifications', 'annonces', 'depot', 'administration', 'parametres', 'deconnexion']);
    expect(dest.find((d) => d.cle === 'administration').to).toBe('/admin');
  });

  it('« Se déconnecter » est un bouton (pas de route) et ne duplique aucune destination', () => {
    for (const role of ['ETUDIANT', 'ENSEIGNANT', 'MODERATEUR', 'ADMINISTRATEUR']) {
      const dest = destinationsPlus({ role });
      const deconnexion = dest.find((d) => d.cle === 'deconnexion');
      expect(deconnexion.deconnexion).toBe(true);
      expect(deconnexion.to).toBeUndefined();
      const cles = dest.map((d) => d.cle);
      expect(new Set(cles).size).toBe(cles.length);
    }
  });
});

describe('badge notifications (compteur partagé useNotifications)', () => {
  it('0 non lue -> badge 0 (le composant n\u2019affiche aucune pastille)', () => {
    expect(destinationsPlus({ role: 'ETUDIANT', nonLues: 0 }).find((d) => d.cle === 'notifications').badge).toBe(0);
  });

  it('compteur exact jusqu\u2019à 9', () => {
    expect(destinationsPlus({ role: 'ETUDIANT', nonLues: 3 }).find((d) => d.cle === 'notifications').badge).toBe(3);
    expect(destinationsPlus({ role: 'ETUDIANT', nonLues: 9 }).find((d) => d.cle === 'notifications').badge).toBe(9);
  });

  it('au-delà de 9 le composant affiche « 9+ » (badge transmis brut, cap au rendu)', () => {
    expect(destinationsPlus({ role: 'ENSEIGNANT', nonLues: 15 }).find((d) => d.cle === 'notifications').badge).toBe(15);
  });

  it('défaut prudent sans compteur : badge 0', () => {
    expect(destinationsPlus({ role: 'MODERATEUR' }).find((d) => d.cle === 'notifications').badge).toBe(0);
  });
});

describe('plusActif — l\u2019onglet « Plus » suit la page courante', () => {
  const destAdmin = destinationsPlus({ role: 'ADMINISTRATEUR' });
  const destEtudiant = destinationsPlus({ role: 'ETUDIANT' });

  it('page courante = destination de la feuille -> actif', () => {
    expect(plusActif({ destinations: destAdmin, chemin: '/notifications' })).toBe(true);
    expect(plusActif({ destinations: destAdmin, chemin: '/annonces' })).toBe(true);
    expect(plusActif({ destinations: destAdmin, chemin: '/admin' })).toBe(true);
    expect(plusActif({ destinations: destAdmin, chemin: '/depot' })).toBe(true);
  });

  it('sous-chemin d\u2019une destination (ex. /annonces/12) -> actif', () => {
    expect(plusActif({ destinations: destAdmin, chemin: '/annonces/12' })).toBe(true);
    expect(plusActif({ destinations: destEtudiant, chemin: '/notifications/parametres' })).toBe(true);
  });

  it('page hors feuille du rôle -> inactif (ex. /depot pour l\u2019étudiant : onglet direct)', () => {
    expect(plusActif({ destinations: destEtudiant, chemin: '/depot' })).toBe(false);
    expect(plusActif({ destinations: destEtudiant, chemin: '/explorateur' })).toBe(false);
  });

  it('accueil et chemins sans destination -> inactif ; chemin vide -> repli prudent', () => {
    expect(plusActif({ destinations: destAdmin, chemin: '/' })).toBe(false);
    expect(plusActif({ destinations: destAdmin, chemin: '/inconnu' })).toBe(false);
    expect(plusActif({ destinations: destAdmin, chemin: '' })).toBe(false);
    expect(plusActif({ destinations: destAdmin, chemin: undefined })).toBe(false);
  });
});
