/* Page « Administration » (Jalon 4) — AdminDashboard.jsx, réservé ADMINISTRATEUR
 * (garde de rôle stricte sur la route /admin, même pattern que /moderation ; le RBAC
 * serveur reste le contrôle final : 403 ACCES_REFUSE hors rôle). Contrat section 8 :
 * « AdminDashboard.jsx (quotas, périmètres modifiables, date_fin_mandat, requêtes,
 * JournalActivite) ». Quatre onglets :
 *
 *   a. « Modérateurs » — GET /admin/moderateurs : tableau PC / cartes mobile des
 *      modérateurs actifs (identité, matricule, périmètres avec libellé + niveau +
 *      date_fin_mandat, badge « mandat clos » si échu ou inactif, nombre
 *      d'avertissements reçus). Actions : Nommer (POST /admin/moderateurs — sélecteur
 *      d'utilisateurs GET /admin/users v1.1, référentiels, date_fin_mandat future),
 *      Modifier le périmètre (PATCH /admin/moderateurs/{id}/perimetre : actif +
 *      date_fin_mandat), Révoquer (confirmation native, DELETE /admin/moderateurs/{id}).
 *      Encart « Occupation des quotas » : barres actifs/quota_max (quota_par_niveau).
 *   b. « Requêtes » — GET /admin/requetes (filtre statut, tri la plus ancienne
 *      d'abord côté back) + POST /admin/requetes/{id}/traiter (ACCEPTEE/REJETEE +
 *      commentaire optionnel ; 409 DEJA_TRAITEE -> message dédié + rafraîchissement).
 *   c. « Journal d'activité » — GET /admin/journal (filtre action par préfixe, plage
 *      de dates optionnelle) : date, utilisateur, action (badge), détails JSON lisible
 *      (aperçu repliable).
 *   d. « Avertissements & suspension » — POST /moderation/avertissements via le
 *      SelecteurUtilisateur RÉUTILISÉ (le compte courant est exclu des résultats,
 *      le 403 serveur reste géré) + FormulaireAvertissement partagé.
 *
 * Responsive : tableaux sur PC (>= 1024px), cartes empilées sous 768px.
 * En cas d'échec : objets uniformes {status, code, message, details} libellés par
 * libelleErreur / texteErreurQuota / libelleErreurRequete — jamais de page blanche.
 */

import { useCallback, useEffect, useState } from 'react';
import SelecteurUtilisateur from '../components/admin/SelecteurUtilisateur.jsx';
import FormulaireAvertissement from '../components/admin/FormulaireAvertissement.jsx';
import Alerte from '../components/common/Alerte.jsx';
import useReferentiels from '../hooks/useReferentiels.js';
import {
  journalAdmin,
  listerModerateurs,
  listerRequetes,
  modifierPerimetre,
  nommerModerateur,
  revoquerModerateur,
  traiterRequete,
} from '../api/admin.js';
import { emettreAvertissement } from '../api/moderation.js';
import { useAuth } from '../context/AuthContext.jsx';
import { dateCourte, dateSeule } from '../utils/documents.js';
import { libelleErreur } from '../utils/erreurs.js';
import OngletUtilisateurs from '../components/admin/OngletUtilisateurs.jsx';
import {
  LIBELLES_STATUTS_REQUETE,
  LIBELLES_TYPES_PERIMETRE,
  libelleErreurRequete,
  mandatClos,
  texteConfirmationRevocation,
  texteErreurQuota,
  validerNomination,
  validerPatchPerimetre,
  validerTraitementRequete,
} from '../utils/admin.js';

const PAGE_SIZE = 20;
const NIVEAUX = [1, 2, 3, 4, 5];

const ONGLETS = [
  { cle: 'moderateurs', label: 'Modérateurs' },
  { cle: 'requetes', label: 'Requêtes' },
  { cle: 'journal', label: 'Journal d\u2019activité' },
  { cle: 'avertissements', label: 'Avertissements' },
  { cle: 'utilisateurs', label: 'Utilisateurs' },
];

const LIBELLES_ROLES = {
  ETUDIANT: 'Étudiant',
  ENSEIGNANT: 'Enseignant',
  MODERATEUR: 'Modérateur',
  ADMINISTRATEUR: 'Administrateur',
};

/* ------------------------------------------------------------------ *
 * Onglet a — Modérateurs : liste + quotas + nomination + actions       *
 * ------------------------------------------------------------------ */
function OngletModerateurs({ onAnnuaireRafraichi }) {
  const [liste, setListe] = useState(null); // ModerateursResponse
  const [chargement, setChargement] = useState(true);
  const [erreur, setErreur] = useState(null);
  const [page, setPage] = useState(1);

  // nomination
  const [utilisateurChoisi, setUtilisateurChoisi] = useState(null);
  const [typePerimetre, setTypePerimetre] = useState('');
  const [idCible, setIdCible] = useState('');
  const [niveau, setNiveau] = useState('');
  const [dateFinMandat, setDateFinMandat] = useState('');
  const [erreurNomination, setErreurNomination] = useState(null);
  const [nominationEnCours, setNominationEnCours] = useState(false);
  const [annonceNomination, setAnnonceNomination] = useState(null);

  // modification de périmètre
  const [edition, setEdition] = useState(null); // {moderateur, perimetre}
  const [actifEdition, setActifEdition] = useState(true);
  const [dateEdition, setDateEdition] = useState('');
  const [erreurEdition, setErreurEdition] = useState(null);
  const [editionEnCours, setEditionEnCours] = useState(false);

  // révocation
  const [revocationEnCours, setRevocationEnCours] = useState(null); // id_utilisateur

  const { referentiels } = useReferentiels();

  const chargerListe = useCallback(async (pageDemandee = 1) => {
    setChargement(true);
    setErreur(null);
    try {
      const reponse = await listerModerateurs({ page: pageDemandee, page_size: PAGE_SIZE });
      setListe(reponse);
      setPage(Number(reponse?.page) || pageDemandee);
    } catch (erreurApi) {
      setErreur(erreurApi);
    } finally {
      setChargement(false);
    }
  }, []);

  useEffect(() => {
    chargerListe(1);
  }, [chargerListe]);

  /* Options de cible selon le type de périmètre (référentiels du Jalon 2). */
  function optionsCible(type) {
    if (type === 'TRONC_COMMUN') {
      return (referentiels?.filieres_tronc_commun ?? []).map((f) => ({
        id: f.id,
        label: `${f.code} — ${f.nom}`,
      }));
    }
    if (type === 'DEPARTEMENT') {
      return (referentiels?.departements ?? []).map((d) => ({ id: d.id, label: d.nom }));
    }
    if (type === 'FILIERE') {
      return (referentiels?.departements ?? []).flatMap((d) =>
        (d.filieres ?? []).map((f) => ({ id: f.id, label: `${f.code} — ${f.nom}` }))
      );
    }
    if (type === 'AXE') {
      return (referentiels?.departements ?? []).flatMap((d) =>
        (d.filieres ?? []).flatMap((f) =>
          (f.axes ?? []).map((a) => ({
            id: a.id,
            label: `${a.code} — ${a.nom} (${f.code})`,
          }))
        )
      );
    }
    return [];
  }

  async function nommer(evenement) {
    evenement.preventDefault();
    setAnnonceNomination(null);
    setErreurNomination(null);
    // garde bloquante client : TRONC_COMMUN sans niveau / mandat passé -> jamais envoyés
    const validation = validerNomination({
      id_utilisateur: utilisateurChoisi?.id,
      type_perimetre: typePerimetre,
      id_cible: idCible,
      niveau,
      date_fin_mandat: dateFinMandat,
    });
    if (!validation.ok) {
      setErreurNomination(validation.message);
      return;
    }
    setNominationEnCours(true);
    try {
      const reponse = await nommerModerateur({
        id_utilisateur: utilisateurChoisi.id,
        type_perimetre: typePerimetre,
        id_cible: Number(idCible),
        ...(Number.isInteger(Number(niveau)) && Number(niveau) > 0
          ? { niveau: Number(niveau) }
          : {}),
        ...(dateFinMandat ? { date_fin_mandat: dateFinMandat } : {}),
      });
      setAnnonceNomination({
        titre: 'Modérateur nommé',
        texte: `${utilisateurChoisi.prenom} ${utilisateurChoisi.nom} est modérateur sur « ${reponse.perimetre?.libelle_cible} »${reponse.perimetre?.niveau ? ` (niveau ${reponse.perimetre.niveau})` : ''}. Quota : ${reponse.quota?.actifs}/${reponse.quota?.quota_max}.`,
      });
      // formulaire remis à zéro
      setUtilisateurChoisi(null);
      setTypePerimetre('');
      setIdCible('');
      setNiveau('');
      setDateFinMandat('');
      await chargerListe(page);
      onAnnuaireRafraichi?.();
    } catch (erreurApi) {
      // 409 QUOTA_EXCEEDED : message du back + taux d'occupation du quota concerné
      setErreurNomination(
        texteErreurQuota(erreurApi, liste?.quota_par_niveau ?? [])
      );
      if (Number(erreurApi?.status) === 409) {
        chargerListe(page); // barres de quotas rafraîchies
      }
    } finally {
      setNominationEnCours(false);
    }
  }

  function ouvrirEdition(moderateur, perimetre) {
    setEdition({ moderateur, perimetre });
    setActifEdition(Boolean(perimetre.actif));
    setDateEdition(perimetre.date_fin_mandat ?? '');
    setErreurEdition(null);
  }

  async function enregistrerEdition(evenement) {
    evenement.preventDefault();
    if (!edition) return;
    setErreurEdition(null);
    const validation = validerPatchPerimetre({ actif: actifEdition, date_fin_mandat: dateEdition });
    if (!validation.ok) {
      setErreurEdition(validation.message);
      return;
    }
    setEditionEnCours(true);
    try {
      await modifierPerimetre(edition.moderateur.id_utilisateur, {
        id_perimetre: edition.perimetre.id,
        type_perimetre: edition.perimetre.type_perimetre,
        id_cible: edition.perimetre.id_cible,
        // Lot 0c (refonte-ui) : « niveau » envoyé SEULEMENT s'il existe et est > 0 —
        // Number(null) et Number('') valent 0 (Number.isFinite était donc vrai) et le
        // corps partait avec niveau 0 : le back applique les champs du PATCH en
        // REMPLACEMENT (schemas/admin.py), le périmètre AXE/FILIÈRE/DEPARTEMENT
        // (sans niveau) était écrasé vers un niveau 0 invalide.
        // Garde identique à celle de la nomination (ci-dessus).
        ...((Number.isInteger(Number(edition.perimetre.niveau)) &&
          Number(edition.perimetre.niveau) > 0)
          ? { niveau: Number(edition.perimetre.niveau) }
          : {}),
        // Lot 0c (refonte-ui) : « id_axe » renvoyé tel quel quand le périmètre en a
        // un (TRONC_COMMUN rattaché à un axe) — absent du corps aujourd'hui, le back
        // le REPLACAIT par null : le rattachement à l'axe était effacé à chaque édition.
        ...(edition.perimetre.id_axe ? { id_axe: edition.perimetre.id_axe } : {}),
        actif: actifEdition,
        // date_fin_mandat : sémantique PATCH du back (revue 2026-12-23) — une valeur
        // saisie est renvoyée telle quelle, une date VIDE alors que le périmètre en
        // avait une est un effacement VOLONTAIRE (null explicite, jamais un simple
        // champ omis qui laisserait la valeur inchangée) ;
        ...(dateEdition
          ? { date_fin_mandat: dateEdition }
          : edition.perimetre.date_fin_mandat
            ? { date_fin_mandat: null }
            : {}),
      });
      setEdition(null);
      await chargerListe(page);
      onAnnuaireRafraichi?.();
    } catch (erreurApi) {
      setErreurEdition(texteErreurQuota(erreurApi, liste?.quota_par_niveau ?? []));
    } finally {
      setEditionEnCours(false);
    }
  }

  async function revoquer(moderateur) {
    setErreur(null);
    // confirmation native (M4, revue 2026-12-24 : le rôle d'origine sera restauré)
    const ok = window.confirm(
      `Révoquer le rôle modérateur de ${moderateur.prenom} ${moderateur.nom} (${moderateur.matricule}) ?\n\n${texteConfirmationRevocation(moderateur.role_avant_nomination)}`
    );
    if (!ok) return;
    setRevocationEnCours(moderateur.id_utilisateur);
    try {
      const reponse = await revoquerModerateur(moderateur.id_utilisateur);
      setAnnonceNomination({
        titre: 'Modérateur révoqué',
        texte: `Le compte ${moderateur.matricule} est repassé au rôle ${LIBELLES_ROLES[reponse.role] ?? reponse.role} ; ${reponse.perimetres_desactives} périmètre(s) clôturé(s).`,
      });
      await chargerListe(page);
      onAnnuaireRafraichi?.();
    } catch (erreurApi) {
      setErreur(erreurApi);
    } finally {
      setRevocationEnCours(null);
    }
  }

  const quotas = liste?.quota_par_niveau ?? [];
  const totalPages =
    liste && liste.page_size > 0 ? Math.max(1, Math.ceil(liste.total / liste.page_size)) : 1;

  return (
    <div className="space-y-6">
      {erreur ? (
        <div className="space-y-3">
          <Alerte type="erreur" titre="Liste des modérateurs indisponible">
            {libelleErreur(erreur)}
          </Alerte>
          <button type="button" onClick={() => chargerListe(page)} className="btn-primaire max-w-xs">
            Réessayer
          </button>
        </div>
      ) : null}
      {annonceNomination ? (
        <Alerte type="succes" titre={annonceNomination.titre}>
          {annonceNomination.texte}
        </Alerte>
      ) : null}

      {/* Encart « Occupation des quotas » : barre actifs/quota_max par groupe actif */}
      {quotas.length > 0 ? (
        <div className="carte p-4">
          <h3 className="text-sm font-bold text-slate-800">Occupation des quotas</h3>
          <p className="mt-1 text-xs text-slate-500">
            Périmètres actifs par groupe (type, cible, niveau) contre le quota maximum de
            modérateurs de l'entité source.
          </p>
          <ul className="mt-3 space-y-3">
            {quotas.map((quota, indice) => {
              const pourcentage = quota.quota_max > 0
                ? Math.min(100, Math.round((quota.actifs / quota.quota_max) * 100))
                : 100;
              return (
                <li key={`${quota.type_perimetre}-${quota.libelle}-${quota.niveau ?? 'x'}-${indice}`}>
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="font-medium text-slate-700">
                      {quota.libelle}
                      {quota.niveau ? ` — niveau ${quota.niveau}` : ''}{' '}
                      <span className="text-slate-400">
                        ({LIBELLES_TYPES_PERIMETRE[quota.type_perimetre] ?? quota.type_perimetre})
                      </span>
                    </span>
                    <span
                      className={`font-semibold ${pourcentage >= 100 ? 'text-red-700' : 'text-slate-600'}`}
                    >
                      {quota.actifs}/{quota.quota_max}
                    </span>
                  </div>
                  <div className="mt-1 h-2 w-full overflow-hidden rounded-full bg-slate-200">
                    <div
                      className={`h-full rounded-full ${pourcentage >= 100 ? 'bg-red-600' : 'bg-accent'}`}
                      style={{ width: `${pourcentage}%` }}
                      role="progressbar"
                      aria-valuenow={quota.actifs}
                      aria-valuemin={0}
                      aria-valuemax={quota.quota_max}
                      aria-label={`Quota ${quota.libelle} : ${quota.actifs} sur ${quota.quota_max}`}
                    />
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}

      {/* Nommer un modérateur */}
      <form className="carte space-y-4 p-4" onSubmit={nommer} aria-label="Nommer un modérateur">
        <h3 className="text-sm font-bold text-slate-800">Nommer un modérateur</h3>
        {erreurNomination ? (
          <p
            className="rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-sm font-semibold text-red-800"
            role="alert"
          >
            {erreurNomination}
          </p>
        ) : null}
        <SelecteurUtilisateur
          valeur={utilisateurChoisi}
          onChoisir={(choisi) => setUtilisateurChoisi(choisi)}
          afficherFiltreRole
          libelle="Utilisateur à nommer"
          requis
        />
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label className="etiquette" htmlFor="nomination-type">
              Type de périmètre <span className="text-red-600">*</span>
            </label>
            <select
              id="nomination-type"
              value={typePerimetre}
              onChange={(evenement) => {
                setTypePerimetre(evenement.target.value);
                setIdCible('');
              }}
              disabled={nominationEnCours}
              className="champ"
            >
              <option value="">Choisir un type…</option>
              {Object.entries(LIBELLES_TYPES_PERIMETRE).map(([cle, libelle]) => (
                <option key={cle} value={cle}>
                  {libelle}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="etiquette" htmlFor="nomination-cible">
              Cible <span className="text-red-600">*</span>
            </label>
            <select
              id="nomination-cible"
              value={idCible}
              onChange={(evenement) => setIdCible(evenement.target.value)}
              disabled={nominationEnCours || !typePerimetre}
              className="champ"
            >
              <option value="">
                {typePerimetre ? 'Choisir la cible…' : 'Choisissez d\u2019abord un type'}
              </option>
              {optionsCible(typePerimetre).map((option) => (
                <option key={option.id} value={option.id}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="etiquette" htmlFor="nomination-niveau">
              Niveau{' '}
              <span className={typePerimetre === 'TRONC_COMMUN' ? 'text-red-600' : 'text-slate-400'}>
                {typePerimetre === 'TRONC_COMMUN' ? '* obligatoire pour Tronc commun' : 'optionnel selon le type'}
              </span>
            </label>
            <select
              id="nomination-niveau"
              value={niveau}
              onChange={(evenement) => setNiveau(evenement.target.value)}
              disabled={nominationEnCours}
              className="champ"
            >
              <option value="">Aucun niveau</option>
              {NIVEAUX.map((n) => (
                <option key={n} value={n}>
                  N{n}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="etiquette" htmlFor="nomination-mandat">
              Date de fin de mandat (optionnelle)
            </label>
            <input
              id="nomination-mandat"
              type="date"
              value={dateFinMandat}
              onChange={(evenement) => setDateFinMandat(evenement.target.value)}
              disabled={nominationEnCours}
              className="champ"
            />
            <p className="mt-1 text-xs text-slate-500">Doit être future (postérieure à aujourd'hui).</p>
          </div>
        </div>
        <button type="submit" className="btn-primaire !w-auto" disabled={nominationEnCours}>
          {nominationEnCours ? 'Nomination en cours…' : 'Nommer le modérateur'}
        </button>
      </form>

      {/* Modifier un périmètre (formulaire pré-rempli : actif + date_fin_mandat) */}
      {edition ? (
        <form className="carte space-y-4 border-primaire/40 p-4" onSubmit={enregistrerEdition} aria-label="Modifier le périmètre">
          <h3 className="text-sm font-bold text-slate-800">
            Modifier le périmètre de {edition.moderateur.prenom} {edition.moderateur.nom}
          </h3>
          {erreurEdition ? (
            <p
              className="rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-sm font-semibold text-red-800"
              role="alert"
            >
              {erreurEdition}
            </p>
          ) : null}
          <dl className="grid grid-cols-1 gap-x-4 gap-y-1.5 text-xs sm:grid-cols-3">
            <div>
              <dt className="text-slate-500">Type</dt>
              <dd className="font-medium text-slate-800">
                {LIBELLES_TYPES_PERIMETRE[edition.perimetre.type_perimetre] ?? edition.perimetre.type_perimetre}
              </dd>
            </div>
            <div>
              <dt className="text-slate-500">Cible</dt>
              <dd className="font-medium text-slate-800">{edition.perimetre.libelle_cible}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Niveau</dt>
              <dd className="font-medium text-slate-800">
                {edition.perimetre.niveau ? `N${edition.perimetre.niveau}` : '—'}
              </dd>
            </div>
          </dl>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <span className="etiquette">Périmètre actif</span>
              <button
                type="button"
                role="switch"
                aria-checked={actifEdition}
                onClick={() => setActifEdition((precedent) => !precedent)}
                disabled={editionEnCours}
                className={`flex w-full items-center justify-between rounded-lg border px-3 py-2.5 text-sm font-semibold transition ${
                  actifEdition
                    ? 'border-accent bg-accent-pale text-amber-800'
                    : 'border-slate-300 bg-white text-slate-500'
                }`}
              >
                {actifEdition ? 'Actif' : 'Inactif'}
                <span
                  className={`relative inline-flex h-5 w-9 items-center rounded-full transition ${
                    actifEdition ? 'bg-accent' : 'bg-slate-300'
                  }`}
                >
                  <span
                    className={`inline-block h-3.5 w-3.5 transform rounded-full bg-white transition ${
                      actifEdition ? 'translate-x-5' : 'translate-x-1'
                    }`}
                  />
                </span>
              </button>
            </div>
            <div>
              <label className="etiquette" htmlFor="edition-mandat">
                Date de fin de mandat
              </label>
              <input
                id="edition-mandat"
                type="date"
                value={dateEdition}
                onChange={(evenement) => setDateEdition(evenement.target.value)}
                disabled={editionEnCours}
                className="champ"
              />
            </div>
          </div>
          <div className="flex gap-2">
            <button type="submit" className="btn-primaire !w-auto" disabled={editionEnCours}>
              {editionEnCours ? 'Enregistrement…' : 'Enregistrer'}
            </button>
            <button
              type="button"
              onClick={() => setEdition(null)}
              className="rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-600 transition hover:bg-slate-50"
            >
              Annuler
            </button>
          </div>
        </form>
      ) : null}

      {/* Liste des modérateurs : tableau PC (lg) / cartes mobile */}
      {chargement ? (
        <div className="carte flex items-center gap-3 p-6" role="status" aria-live="polite">
          <div className="h-6 w-6 animate-spin rounded-full border-4 border-primaire/20 border-t-primaire" />
          <p className="text-sm text-slate-500">Chargement des modérateurs…</p>
        </div>
      ) : liste && (liste.items ?? []).length === 0 ? (
        <div className="carte border-dashed p-8 text-center">
          <p className="text-sm font-medium text-slate-600">Aucun modérateur actif pour le moment.</p>
          <p className="mt-1 text-xs text-slate-500">Nommez votre premier modérateur ci-dessus.</p>
        </div>
      ) : null}

      {liste && (liste.items ?? []).length > 0 ? (
        <>
          {/* Tableau PC (>= 1024px) */}
          <div className="hidden lg:block">
            <table className="w-full border-collapse text-sm">
              <caption className="sr-only">Modérateurs actifs, périmètres et mandats</caption>
              <thead>
                <tr className="border-b border-slate-200 text-left text-xs uppercase tracking-wide text-slate-500">
                  <th scope="col" className="py-2 pr-3">Modérateur</th>
                  <th scope="col" className="py-2 pr-3">Périmètres</th>
                  <th scope="col" className="py-2 pr-3 text-center">Avertissements</th>
                  <th scope="col" className="py-2">Actions</th>
                </tr>
              </thead>
              <tbody>
                {liste.items.map((moderateur) => (
                  <tr key={moderateur.id_utilisateur} className="border-b border-slate-100 align-top">
                    <td className="py-3 pr-3">
                      <p className="font-semibold text-slate-800">
                        {`${moderateur.prenom} ${moderateur.nom}`}
                      </p>
                      <p className="text-xs text-slate-500">
                        {moderateur.matricule} · {moderateur.email}
                      </p>
                    </td>
                    <td className="py-3 pr-3">
                      <ul className="space-y-1.5">
                        {(moderateur.perimetres ?? []).map((perimetre) => (
                          <li key={perimetre.id} className="text-xs">
                            <span className="font-medium text-slate-700">
                              {perimetre.libelle_cible}
                              {perimetre.niveau ? ` — N${perimetre.niveau}` : ''}
                            </span>{' '}
                            <span className="text-slate-400">
                              ({LIBELLES_TYPES_PERIMETRE[perimetre.type_perimetre] ?? perimetre.type_perimetre})
                            </span>
                            {mandatClos(perimetre) ? (
                              <span className="ml-1 rounded-full bg-red-100 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-red-700">
                                mandat clos
                              </span>
                            ) : (
                              <span className="ml-1 text-slate-500">
                                {perimetre.date_fin_mandat
                                  ? `jusqu'au ${dateSeule(perimetre.date_fin_mandat)}`
                                  : 'sans date de fin'}
                              </span>
                            )}
                            <button
                              type="button"
                              onClick={() => ouvrirEdition(moderateur, perimetre)}
                              className="ml-2 font-semibold text-primaire underline hover:text-primaire/80"
                            >
                              Modifier
                            </button>
                          </li>
                        ))}
                        {(moderateur.perimetres ?? []).length === 0 ? (
                          <li className="text-xs italic text-slate-500">Aucun périmètre</li>
                        ) : null}
                      </ul>
                    </td>
                    <td className="py-3 pr-3 text-center">
                      <span
                        className={`rounded-full px-2 py-0.5 text-xs font-semibold ${
                          moderateur.nombre_avertissements_recus > 0
                            ? 'bg-amber-100 text-amber-800'
                            : 'bg-slate-100 text-slate-500'
                        }`}
                      >
                        {moderateur.nombre_avertissements_recus}
                      </span>
                    </td>
                    <td className="py-3">
                      <button
                        type="button"
                        onClick={() => revoquer(moderateur)}
                        disabled={revocationEnCours === moderateur.id_utilisateur}
                        className="rounded-lg border border-red-300 bg-red-50 px-2.5 py-1.5 text-xs font-semibold text-red-800 transition enabled:hover:bg-red-100 disabled:opacity-50"
                      >
                        {revocationEnCours === moderateur.id_utilisateur ? 'Révocation…' : 'Révoquer'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Cartes mobile (< 1024px) */}
          <ul className="space-y-3 lg:hidden">
            {liste.items.map((moderateur) => (
              <li key={moderateur.id_utilisateur} className="carte p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <p className="font-semibold text-slate-800">
                      {`${moderateur.prenom} ${moderateur.nom}`}
                    </p>
                    <p className="text-xs text-slate-500">
                      {moderateur.matricule} · {moderateur.email}
                    </p>
                  </div>
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-600">
                    {moderateur.nombre_avertissements_recus} avertissement
                    {moderateur.nombre_avertissements_recus > 1 ? 's' : ''}
                  </span>
                </div>
                <ul className="mt-3 space-y-2">
                  {(moderateur.perimetres ?? []).map((perimetre) => (
                    <li
                      key={perimetre.id}
                      className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
                    >
                      <p className="font-medium text-slate-700">
                        {perimetre.libelle_cible}
                        {perimetre.niveau ? ` — N${perimetre.niveau}` : ''}{' '}
                        <span className="text-slate-400">
                          ({LIBELLES_TYPES_PERIMETRE[perimetre.type_perimetre] ?? perimetre.type_perimetre})
                        </span>
                      </p>
                      <p className="mt-1 flex flex-wrap items-center gap-2">
                        {mandatClos(perimetre) ? (
                          <span className="rounded-full bg-red-100 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-red-700">
                            mandat clos
                          </span>
                        ) : (
                          <span className="text-slate-500">
                            {perimetre.date_fin_mandat
                              ? `jusqu'au ${dateSeule(perimetre.date_fin_mandat)}`
                              : 'sans date de fin'}
                          </span>
                        )}
                        <button
                          type="button"
                          onClick={() => ouvrirEdition(moderateur, perimetre)}
                          className="font-semibold text-primaire underline hover:text-primaire/80"
                        >
                          Modifier
                        </button>
                      </p>
                    </li>
                  ))}
                  {(moderateur.perimetres ?? []).length === 0 ? (
                    <li className="text-xs italic text-slate-500">Aucun périmètre</li>
                  ) : null}
                </ul>
                <div className="mt-3">
                  <button
                    type="button"
                    onClick={() => revoquer(moderateur)}
                    disabled={revocationEnCours === moderateur.id_utilisateur}
                    className="rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-xs font-semibold text-red-800 transition enabled:hover:bg-red-100 disabled:opacity-50"
                  >
                    {revocationEnCours === moderateur.id_utilisateur ? 'Révocation…' : 'Révoquer'}
                  </button>
                </div>
              </li>
            ))}
          </ul>

          {/* Pagination */}
          <div className="flex items-center justify-between gap-3">
            <button
              type="button"
              className="btn-primaire !w-auto"
              onClick={() => chargerListe(page - 1)}
              disabled={page <= 1 || chargement}
            >
              ← Précédent
            </button>
            <span className="text-xs font-medium text-slate-500">
              Page {liste.page} / {totalPages} — {liste.total} modérateur{liste.total > 1 ? 's' : ''}
            </span>
            <button
              type="button"
              className="btn-primaire !w-auto"
              onClick={() => chargerListe(page + 1)}
              disabled={page >= totalPages || chargement}
            >
              Suivant →
            </button>
          </div>
        </>
      ) : null}
    </div>
  );
}

/* ------------------------------------------------------------------ *
 * Onglet b — Requêtes des modérateurs                                  *
 * ------------------------------------------------------------------ */
function OngletRequetes() {
  const [statut, setStatut] = useState('EN_ATTENTE');
  const [liste, setListe] = useState(null); // RequetesResponse
  const [chargement, setChargement] = useState(true);
  const [erreur, setErreur] = useState(null);
  const [page, setPage] = useState(1);

  // traitement
  const [requeteChoisie, setRequeteChoisie] = useState(null); // RequeteItem
  const [decision, setDecision] = useState('');
  const [commentaire, setCommentaire] = useState('');
  const [erreurTraitement, setErreurTraitement] = useState(null);
  const [traitementEnCours, setTraitementEnCours] = useState(false);
  const [annonce, setAnnonce] = useState(null);

  const chargerRequetes = useCallback(async (statutDemande = 'EN_ATTENTE', pageDemandee = 1) => {
    setChargement(true);
    setErreur(null);
    try {
      const reponse = await listerRequetes({
        statut: statutDemande,
        page: pageDemandee,
        page_size: PAGE_SIZE,
      });
      setListe(reponse);
      setPage(Number(reponse?.page) || pageDemandee);
    } catch (erreurApi) {
      setErreur(erreurApi);
    } finally {
      setChargement(false);
    }
  }, []);

  useEffect(() => {
    chargerRequetes('EN_ATTENTE', 1);
  }, [chargerRequetes]);

  function choisirStatut(nouveauStatut) {
    setStatut(nouveauStatut);
    setRequeteChoisie(null);
    setAnnonce(null);
    setErreurTraitement(null);
    chargerRequetes(nouveauStatut, 1);
  }

  function ouvrirTraitement(requete) {
    setRequeteChoisie(requete);
    setDecision('');
    setCommentaire('');
    setErreurTraitement(null);
    setAnnonce(null);
  }

  async function traiter(evenement) {
    evenement.preventDefault();
    if (!requeteChoisie) return;
    setErreurTraitement(null);
    // garde bloquante : aucune décision choisie -> appel jamais envoyé
    const validation = validerTraitementRequete({ decision });
    if (!validation.ok) {
      setErreurTraitement(validation.message);
      return;
    }
    setTraitementEnCours(true);
    try {
      const reponse = await traiterRequete(requeteChoisie.id, {
        decision,
        commentaire_admin: commentaire,
      });
      setAnnonce({
        titre: 'Requête traitée',
        texte: `Requête n° ${reponse.id} : décision ${LIBELLES_STATUTS_REQUETE[reponse.statut] ?? reponse.statut}${
          reponse.effet === 'DOCUMENT_ARCHIVE'
            ? ' — le document visé a été archivé.'
            : reponse.effet === 'COMPTE_SUSPENDU'
              ? ' — le compte visé a été suspendu.'
              : '.'
        }`,
      });
      setRequeteChoisie(null);
      setDecision('');
      setCommentaire('');
      await chargerRequetes(statut, page);
    } catch (erreurApi) {
      // 409 DEJA_TRAITEE : message dédié + rafraîchissement de la liste
      setErreurTraitement(libelleErreurRequete(erreurApi));
      await chargerRequetes(statut, page);
    } finally {
      setTraitementEnCours(false);
    }
  }

  const totalPages =
    liste && liste.page_size > 0 ? Math.max(1, Math.ceil(liste.total / liste.page_size)) : 1;

  return (
    <div className="space-y-6">
      {annonce ? (
        <Alerte type="succes" titre={annonce.titre}>
          {annonce.texte}
        </Alerte>
      ) : null}
      {erreur ? (
        <div className="space-y-3">
          <Alerte type="erreur" titre="Requêtes indisponibles">
            {libelleErreur(erreur)}
          </Alerte>
          <button
            type="button"
            onClick={() => chargerRequetes(statut, page)}
            className="btn-primaire max-w-xs"
          >
            Réessayer
          </button>
        </div>
      ) : null}

      {/* Filtre de statut */}
      <div className="flex gap-1 rounded-xl border border-slate-200 bg-white p-1" role="tablist" aria-label="Filtre de statut des requêtes">
        {['EN_ATTENTE', 'ACCEPTEE', 'REJETEE'].map((cle) => (
          <button
            key={cle}
            type="button"
            role="tab"
            aria-selected={statut === cle}
            onClick={() => choisirStatut(cle)}
            className={`flex-1 rounded-lg px-3 py-2 text-sm font-semibold transition ${
              statut === cle ? 'bg-primaire text-white' : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            {LIBELLES_STATUTS_REQUETE[cle]}
          </button>
        ))}
      </div>

      {/* Traitement d'une requête */}
      {requeteChoisie ? (
        <form
          className="carte space-y-3 border-primaire/40 p-4"
          onSubmit={traiter}
          aria-label="Traiter la requête"
        >
          <h3 className="text-sm font-bold text-slate-800">
            Traiter la requête n° {requeteChoisie.id}
          </h3>
          {erreurTraitement ? (
            <p
              className="rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-sm font-semibold text-red-800"
              role="alert"
            >
              {erreurTraitement}
            </p>
          ) : null}
          <p className="text-sm text-slate-600">
            <span className="font-semibold">{requeteChoisie.resume_cible}</span> —{' '}
            {requeteChoisie.motif}
          </p>
          <div className="flex gap-2">
            {['ACCEPTEE', 'REJETEE'].map((choix) => (
              <button
                key={choix}
                type="button"
                onClick={() => setDecision(choix)}
                aria-pressed={decision === choix}
                disabled={traitementEnCours}
                className={`flex-1 rounded-lg border px-3 py-2 text-sm font-semibold transition disabled:opacity-50 ${
                  decision === choix
                    ? choix === 'ACCEPTEE'
                      ? 'border-accent bg-accent-pale text-amber-800'
                      : 'border-red-400 bg-red-50 text-red-800'
                    : 'border-slate-300 bg-white text-slate-600 hover:bg-slate-50'
                }`}
              >
                {choix === 'ACCEPTEE' ? 'Accepter la requête' : 'Rejeter la requête'}
              </button>
            ))}
          </div>
          <div>
            <label className="etiquette" htmlFor="traitement-commentaire">
              Commentaire (optionnel)
            </label>
            <textarea
              id="traitement-commentaire"
              rows={2}
              value={commentaire}
              onChange={(evenement) => setCommentaire(evenement.target.value)}
              disabled={traitementEnCours}
              placeholder="Commentaire visible par le modérateur requérant…"
              className="champ"
            />
          </div>
          <div className="flex gap-2">
            <button type="submit" className="btn-primaire !w-auto" disabled={traitementEnCours}>
              {traitementEnCours ? 'Traitement…' : 'Enregistrer la décision'}
            </button>
            <button
              type="button"
              onClick={() => {
                setRequeteChoisie(null);
                setErreurTraitement(null);
              }}
              className="rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-600 transition hover:bg-slate-50"
            >
              Annuler
            </button>
          </div>
        </form>
      ) : null}

      {chargement ? (
        <div className="carte flex items-center gap-3 p-6" role="status" aria-live="polite">
          <div className="h-6 w-6 animate-spin rounded-full border-4 border-primaire/20 border-t-primaire" />
          <p className="text-sm text-slate-500">Chargement des requêtes…</p>
        </div>
      ) : liste && (liste.items ?? []).length === 0 ? (
        <div className="carte border-dashed p-8 text-center">
          <p className="text-sm font-medium text-slate-600">
            Aucune requête {LIBELLES_STATUTS_REQUETE[statut]?.toLowerCase()}.
          </p>
        </div>
      ) : null}

      {liste && (liste.items ?? []).length > 0 ? (
        <>
          <p className="text-sm text-slate-500" role="status">
            {liste.total} requête{liste.total > 1 ? 's' : ''} — la plus ancienne d'abord.
          </p>
          <ul className="space-y-3">
            {liste.items.map((requete) => (
              <li key={requete.id} className="carte p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="font-semibold text-slate-800">{requete.resume_cible}</p>
                    <p className="mt-1 text-xs text-slate-500">
                      Requérant : {`${requete.requerant?.prenom ?? ''} ${requete.requerant?.nom ?? ''}`.trim()} ·
                      {' '}cible {requete.cible === 'DOCUMENT' ? 'document' : 'compte'} #{requete.id_cible} ·
                      {' '}le {dateCourte(requete.date_creation)}
                    </p>
                  </div>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${
                      requete.statut === 'EN_ATTENTE'
                        ? 'bg-amber-100 text-amber-800'
                        : requete.statut === 'ACCEPTEE'
                          ? 'bg-accent-pale text-amber-800'
                          : 'bg-red-100 text-red-700'
                    }`}
                  >
                    {LIBELLES_STATUTS_REQUETE[requete.statut] ?? requete.statut}
                  </span>
                </div>
                <p className="mt-2 rounded-md bg-slate-50 px-3 py-2 text-sm italic text-slate-600">
                  « {requete.motif} »
                </p>
                {requete.commentaire_admin ? (
                  <p className="mt-1 text-xs text-slate-500">
                    Commentaire admin : « {requete.commentaire_admin} »
                  </p>
                ) : null}
                {requete.statut === 'EN_ATTENTE' ? (
                  <button
                    type="button"
                    onClick={() => ouvrirTraitement(requete)}
                    className="btn-accent mt-3 !w-auto"
                  >
                    Traiter
                  </button>
                ) : null}
              </li>
            ))}
          </ul>
          <div className="flex items-center justify-between gap-3">
            <button
              type="button"
              className="btn-primaire !w-auto"
              onClick={() => chargerRequetes(statut, page - 1)}
              disabled={page <= 1 || chargement}
            >
              ← Précédent
            </button>
            <span className="text-xs font-medium text-slate-500">
              Page {liste.page} / {totalPages}
            </span>
            <button
              type="button"
              className="btn-primaire !w-auto"
              onClick={() => chargerRequetes(statut, page + 1)}
              disabled={page >= totalPages || chargement}
            >
              Suivant →
            </button>
          </div>
        </>
      ) : null}
    </div>
  );
}

/* ------------------------------------------------------------------ *
 * Onglet c — Journal d'activité                                        *
 * ------------------------------------------------------------------ */
function OngletJournal() {
  const [action, setAction] = useState('');
  const [depuis, setDepuis] = useState('');
  const [jusqua, setJusqua] = useState('');
  const [liste, setListe] = useState(null); // JournalResponse
  const [chargement, setChargement] = useState(true);
  const [erreur, setErreur] = useState(null);
  const [page, setPage] = useState(1);

  const chargerJournal = useCallback(async ({ action: prefixe = '', depuis: du = '', jusqua: au = '', page: pageDemandee = 1 } = {}) => {
    setChargement(true);
    setErreur(null);
    try {
      const reponse = await journalAdmin({
        action: prefixe || undefined,
        depuis: du || undefined,
        jusqua: au || undefined,
        page: pageDemandee,
        page_size: PAGE_SIZE,
      });
      setListe(reponse);
      setPage(Number(reponse?.page) || pageDemandee);
    } catch (erreurApi) {
      setErreur(erreurApi);
    } finally {
      setChargement(false);
    }
  }, []);

  useEffect(() => {
    chargerJournal({});
  }, [chargerJournal]);

  function rechercher(evenement) {
    evenement.preventDefault();
    chargerJournal({ action, depuis, jusqua, page: 1 });
  }

  const totalPages =
    liste && liste.page_size > 0 ? Math.max(1, Math.ceil(liste.total / liste.page_size)) : 1;

  return (
    <div className="space-y-6">
      {erreur ? (
        <div className="space-y-3">
          <Alerte type="erreur" titre="Journal indisponible">
            {libelleErreur(erreur)}
          </Alerte>
          <button type="button" onClick={() => chargerJournal({ action, depuis, jusqua, page })} className="btn-primaire max-w-xs">
            Réessayer
          </button>
        </div>
      ) : null}

      <form className="carte grid grid-cols-1 gap-3 p-4 sm:grid-cols-4 items-end" onSubmit={rechercher} aria-label="Filtrer le journal">
        <div className="sm:col-span-2">
          <label className="etiquette" htmlFor="journal-action">
            Action (préfixe, ex. NOMINATION, ARCHIVAGE)
          </label>
          <input
            id="journal-action"
            type="search"
            value={action}
            onChange={(evenement) => setAction(evenement.target.value)}
            placeholder="Ex. DECISION, ANNOUNCE…"
            className="champ"
          />
        </div>
        <div>
          <label className="etiquette" htmlFor="journal-depuis">Depuis</label>
          <input
            id="journal-depuis"
            type="date"
            value={depuis}
            onChange={(evenement) => setDepuis(evenement.target.value)}
            className="champ"
          />
        </div>
        <div>
          <label className="etiquette" htmlFor="journal-jusqua">Jusqu'à</label>
          <input
            id="journal-jusqua"
            type="date"
            value={jusqua}
            onChange={(evenement) => setJusqua(evenement.target.value)}
            className="champ"
          />
        </div>
        <button type="submit" className="btn-primaire !w-auto">
          Filtrer
        </button>
      </form>

      {chargement ? (
        <div className="carte flex items-center gap-3 p-6" role="status" aria-live="polite">
          <div className="h-6 w-6 animate-spin rounded-full border-4 border-primaire/20 border-t-primaire" />
          <p className="text-sm text-slate-500">Chargement du journal…</p>
        </div>
      ) : liste && (liste.items ?? []).length === 0 ? (
        <div className="carte border-dashed p-8 text-center">
          <p className="text-sm font-medium text-slate-600">Aucune entrée pour ces filtres.</p>
        </div>
      ) : null}

      {liste && (liste.items ?? []).length > 0 ? (
        <>
          {/* Tableau PC */}
          <div className="hidden lg:block">
            <table className="w-full border-collapse text-sm">
              <caption className="sr-only">Journal d'activité</caption>
              <thead>
                <tr className="border-b border-slate-200 text-left text-xs uppercase tracking-wide text-slate-500">
                  <th scope="col" className="py-2 pr-3">Date</th>
                  <th scope="col" className="py-2 pr-3">Utilisateur</th>
                  <th scope="col" className="py-2 pr-3">Action</th>
                  <th scope="col" className="py-2">Détails</th>
                </tr>
              </thead>
              <tbody>
                {liste.items.map((entree) => (
                  <tr key={entree.id} className="border-b border-slate-100 align-top">
                    <td className="whitespace-nowrap py-2.5 pr-3 text-xs text-slate-600">
                      {dateCourte(entree.date_action)}
                    </td>
                    <td className="py-2.5 pr-3 text-xs">
                      {entree.utilisateur
                        ? `${entree.utilisateur.prenom} ${entree.utilisateur.nom}`
                        : '—'}
                    </td>
                    <td className="py-2.5 pr-3">
                      <span className="rounded-full bg-primaire-pale px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-primaire">
                        {entree.action}
                      </span>
                    </td>
                    <td className="py-2.5">
                      <details className="text-xs">
                        <summary className="cursor-pointer font-semibold text-slate-600 hover:text-slate-800">
                          Aperçu des détails
                        </summary>
                        <pre className="mt-1 max-w-md overflow-x-auto rounded-lg bg-slate-50 p-2 text-[11px] leading-relaxed text-slate-700">
{JSON.stringify(entree.details ?? {}, null, 2)}
                        </pre>
                      </details>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Cartes mobile */}
          <ul className="space-y-3 lg:hidden">
            {liste.items.map((entree) => (
              <li key={entree.id} className="carte p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="rounded-full bg-primaire-pale px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-primaire">
                    {entree.action}
                  </span>
                  <span className="text-xs text-slate-500">{dateCourte(entree.date_action)}</span>
                </div>
                <p className="mt-1 text-sm font-medium text-slate-700">
                  {entree.utilisateur
                    ? `${entree.utilisateur.prenom} ${entree.utilisateur.nom}`
                    : '—'}
                </p>
                <details className="mt-2 text-xs">
                  <summary className="cursor-pointer font-semibold text-slate-600">
                    Aperçu des détails
                  </summary>
                  <pre className="mt-1 overflow-x-auto rounded-lg bg-slate-50 p-2 text-[11px] text-slate-700">
{JSON.stringify(entree.details ?? {}, null, 2)}
                  </pre>
                </details>
              </li>
            ))}
          </ul>

          <div className="flex items-center justify-between gap-3">
            <button
              type="button"
              className="btn-primaire !w-auto"
              onClick={() => chargerJournal({ action, depuis, jusqua, page: page - 1 })}
              disabled={page <= 1 || chargement}
            >
              ← Précédent
            </button>
            <span className="text-xs font-medium text-slate-500">
              Page {liste.page} / {totalPages} — {liste.total} entrée{liste.total > 1 ? 's' : ''}
            </span>
            <button
              type="button"
              className="btn-primaire !w-auto"
              onClick={() => chargerJournal({ action, depuis, jusqua, page: page + 1 })}
              disabled={page >= totalPages || chargement}
            >
              Suivant →
            </button>
          </div>
        </>
      ) : null}
    </div>
  );
}

/* ------------------------------------------------------------------ *
 * Onglet d — Avertissements & suspension                               *
 * ------------------------------------------------------------------ */
function OngletAvertissements({ idUtilisateurCourant, onMesureEmise }) {
  const [utilisateurCible, setUtilisateurCible] = useState(null);
  const [envoiEnCours, setEnvoiEnCours] = useState(false);
  const [erreur, setErreur] = useState(null);
  const [annonce, setAnnonce] = useState(null);

  async function soumettre({ nature, motif, id_document }) {
    if (!utilisateurCible) return;
    setErreur(null);
    setAnnonce(null);
    setEnvoiEnCours(true);
    try {
      const reponse = await emettreAvertissement({
        id_utilisateur_cible: utilisateurCible.id,
        nature,
        motif,
        id_document,
      });
      setAnnonce({
        titre: nature === 'SUSPENSION' ? 'Compte suspendu' : 'Avertissement émis',
        texte:
          nature === 'SUSPENSION'
            ? `Le compte ${utilisateurCible.matricule} est suspendu : sa connexion est immédiatement bloquée.`
            : `Avertissement enregistré pour ${utilisateurCible.matricule} ; l'intéressé a été notifié.`,
        statut: reponse?.statut_compte_cible ?? null,
      });
      setUtilisateurCible(null);
      // le compteur d'avertissements des lignes modérateurs sera rafraîchi à l'ouverture
      onMesureEmise?.();
    } catch (erreurApi) {
      // 403 ACCES_REFUSE (auto-ciblage / rôle non ciblable), 404 INTROUVABLE…
      setErreur(erreurApi);
    } finally {
      setEnvoiEnCours(false);
    }
  }

  return (
    <div className="space-y-6">
      {annonce ? (
        <Alerte type="succes" titre={annonce.titre}>
          {annonce.texte}
        </Alerte>
      ) : null}
      {erreur ? (
        <Alerte type="erreur" titre="Mesure impossible">
          {libelleErreur(erreur)}
        </Alerte>
      ) : null}

      <div className="carte space-y-4 p-4">
        <div>
          <h3 className="text-sm font-bold text-slate-800">Émettre un avertissement / suspendre</h3>
          <p className="mt-1 text-xs text-slate-500">
            Une suspension empêche immédiatement la connexion du compte. L'historique des
            avertissements est visible dans les lignes modérateurs et le journal d'activité.
          </p>
        </div>
        <SelecteurUtilisateur
          valeur={utilisateurCible}
          onChoisir={(choisi) => setUtilisateurCible(choisi)}
          idExclu={idUtilisateurCourant}
          afficherFiltreRole
          libelle="Utilisateur ciblé"
          requis
        />
        {utilisateurCible ? (
          <FormulaireAvertissement
            nomCible={`${utilisateurCible.prenom} ${utilisateurCible.nom}`}
            enCours={envoiEnCours}
            erreur={null}
            onSoumettre={soumettre}
          />
        ) : (
          <p className="rounded-lg border border-dashed border-slate-300 px-3 py-3 text-sm text-slate-500">
            Sélectionnez un utilisateur ciblé ci-dessus pour composer la mesure.
          </p>
        )}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ *
 * Page : en-tête + onglets                                             *
 * ------------------------------------------------------------------ */
export default function AdminDashboard() {
  const { utilisateur } = useAuth();
  const [onglet, setOnglet] = useState('moderateurs');
  // compteur partagé pour rafraîchir l'onglet Modérateurs après une nomination/révocation
  const [annuaireVersion, setAnnuaireVersion] = useState(0);
  const rafraichirAnnuaire = () => setAnnuaireVersion((v) => v + 1);

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-800">Administration</h1>
        <p className="mt-1 text-sm text-slate-500">
          Modérateurs et quotas, requêtes des modérateurs, journal d'activité, avertissements
          et suspensions, rattachement promotion/département des comptes.
        </p>
      </div>

      {/* Barre d'onglets */}
      <div className="grid grid-cols-2 gap-1 rounded-xl border border-slate-200 bg-white p-1 sm:grid-cols-5" role="tablist" aria-label="Sections d'administration">
        {ONGLETS.map((entree) => (
          <button
            key={entree.cle}
            type="button"
            role="tab"
            aria-selected={onglet === entree.cle}
            onClick={() => setOnglet(entree.cle)}
            className={`rounded-lg px-3 py-2 text-sm font-semibold transition ${
              onglet === entree.cle ? 'bg-primaire text-white' : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            {entree.label}
          </button>
        ))}
      </div>

      {onglet === 'moderateurs' ? (
        <OngletModerateurs key={annuaireVersion} onAnnuaireRafraichi={rafraichirAnnuaire} />
      ) : null}
      {onglet === 'requetes' ? <OngletRequetes /> : null}
      {onglet === 'journal' ? <OngletJournal /> : null}
      {onglet === 'avertissements' ? (
        <OngletAvertissements
          idUtilisateurCourant={utilisateur?.id ?? null}
          onMesureEmise={rafraichirAnnuaire}
        />
      ) : null}
      {onglet === 'utilisateurs' ? <OngletUtilisateurs /> : null}
    </div>
  );
}
