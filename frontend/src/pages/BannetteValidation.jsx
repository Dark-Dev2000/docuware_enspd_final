/* Page « Bannette de validation » (Jalon 3) — la file du modérateur :
 *
 *   GET  /moderation/queue            -> QueueResponse {items (+id_version, +commentaire),
 *                                        total, page, page_size} — tri le plus ancien
 *                                        d'abord (serveur) ; périmètres en mandat (UNION)
 *                                        ; ADMINISTRATEUR : tout ; modérateur sans
 *                                        périmètre actif : 200 liste vide (pas une erreur).
 *   POST /versions/{id}/decision      -> DecisionResponse ; 409 DEJA_TRAITEE, 403
 *                                        HORS_PERIMETRE, 422 motif requis sur REJETE.
 *
 * Sélection d'un item -> panneau d'examen : aperçu PDF inline (telecharger blob +
 * URL objet — Authorization impossible en <a href>/iframe) + métadonnées complètes
 * + FormulaireDecision. Après décision : file rafraîchie + badge notifications.
 */

import { useCallback, useEffect, useMemo, useState } from 'react';
import Alerte from '../components/common/Alerte.jsx';
import FormulaireDecision from '../components/moderation/FormulaireDecision.jsx';
import ItemBannette from '../components/moderation/ItemBannette.jsx';
import BadgeSource from '../components/documents/BadgeSource.jsx';
import BadgeStatut from '../components/documents/BadgeStatut.jsx';
import useReferentiels, { indexReferentiels } from '../hooks/useReferentiels.js';
import useNotifications from '../hooks/useNotifications.js';
import { decider, file as fileModeration } from '../api/moderation.js';
import { useAuth } from '../context/AuthContext.jsx';
import { libelleErreur } from '../utils/erreurs.js';
import { dateSeule, tailleLisible, LIBELLES_VISIBILITE, LIBELLES_ORIGINES } from '../utils/documents.js';
import { libererApercu, mimeApercuRendu, preparerApercu } from '../utils/telechargements.js';

const PAGE_SIZE = 20;

const LIBELLES_TYPES_PERIMETRE = {
  TRONC_COMMUN: 'Tronc commun',
  DEPARTEMENT: 'Département',
  FILIERE: 'Filière',
  AXE: 'Axe',
};

export default function BannetteValidation() {
  const { role, perimetresActifs } = useAuth();
  const { referentiels, chargement: referentielsEnCours, erreur: erreurReferentiels, recharge } =
    useReferentiels();
  const { charger: rafraichirNotifications } = useNotifications();

  const [file, setFile] = useState(null); // QueueResponse
  const [chargement, setChargement] = useState(true);
  const [erreur, setErreur] = useState(null);
  const [page, setPage] = useState(1);

  const [itemChoisi, setItemChoisi] = useState(null);
  const [apercu, setApercu] = useState(null); // {url, mime, nomFichier}
  const [apercuEnCours, setApercuEnCours] = useState(false);
  const [erreurApercu, setErreurApercu] = useState(null);

  const [decisionEnCours, setDecisionEnCours] = useState(false);
  const [erreurDecision, setErreurDecision] = useState(null);
  const [annonce, setAnnonce] = useState(null); // {type: 'succes'|'info', titre, texte}

  const index = useMemo(() => indexReferentiels(referentiels), [referentiels]);

  /* Chargement de la file (pagination serveur, tri le plus ancien d'abord).
   * Callback STABLE (aucune dépendance) : la page visée est toujours explicite.
   * Page devenue vide (items traités entre-temps) -> recul automatique. */
  const chargerFile = useCallback(async (pageDemandee = 1) => {
    setChargement(true);
    setErreur(null);
    try {
      const reponse = await fileModeration({ page: pageDemandee, page_size: PAGE_SIZE });
      if ((reponse?.items?.length ?? 0) === 0 && pageDemandee > 1) {
        return chargerFile(pageDemandee - 1);
      }
      setFile(reponse);
      setPage(reponse?.page ?? pageDemandee);
    } catch (erreurApi) {
      setErreur(erreurApi);
    } finally {
      setChargement(false);
    }
  }, []);

  useEffect(() => {
    chargerFile(1);
  }, [chargerFile]);

  /* Aperçu inline de la version EN_ATTENTE visée par la décision.
   * Ceinture de sécurité UI (reprise résiduel Jalon 2) : un item TRAITEMENT_OCR ne
   * donne lieu à AUCUN aperçu ni décision — le back ne propose jamais un scan non
   * terminé, mais si un tel item apparaissait, l'aperçu affiche « OCR en cours… »
   * et les boutons de décision sont désactivés. */
  useEffect(() => {
    if (!itemChoisi || itemChoisi.statut === 'TRAITEMENT_OCR') {
      setApercu(null);
      setErreurApercu(null);
      setApercuEnCours(false);
      return undefined;
    }
    let annule = false;
    setApercuEnCours(true);
    setErreurApercu(null);
    preparerApercu(itemChoisi.id_version)
      .then((apercuPrepare) => {
        if (!annule) setApercu(apercuPrepare);
        else libererApercu(apercuPrepare.url);
      })
      .catch((erreurApi) => {
        if (!annule) setErreurApercu(libelleErreur(erreurApi));
      })
      .finally(() => {
        if (!annule) setApercuEnCours(false);
      });
    return () => {
      annule = true;
    };
  }, [itemChoisi]);

  /* Libération de l'URL objet à la fermeture du panneau / démontage. */
  useEffect(() => {
    return () => {
      if (apercu?.url) libererApercu(apercu.url);
    };
  }, [apercu]);

  /* Sous-titre : rappel du périmètre actif (mandat en cours), libellés du référentiel. */
  const libellesPerimetres = useMemo(() => {
    if (role === 'ADMINISTRATEUR') {
      return ['Administration — tout le corpus'];
    }
    return perimetresActifs.map((perimetre) => {
      const type = LIBELLES_TYPES_PERIMETRE[perimetre.type_perimetre] ?? perimetre.type_perimetre;
      let cible = `cible #${perimetre.id_cible}`;
      if (perimetre.type_perimetre === 'TRONC_COMMUN') {
        const tronc = (referentiels?.filieres_tronc_commun ?? []).find(
          (f) => f.id === perimetre.id_cible
        );
        cible = tronc ? `${tronc.code} — ${tronc.nom}` : cible;
      } else if (perimetre.type_perimetre === 'FILIERE') {
        const filiere = index.filiereParId.get(perimetre.id_cible);
        cible = filiere ? `${filiere.code} — ${filiere.nom}` : cible;
      } else if (perimetre.type_perimetre === 'AXE') {
        const axe = index.axeParId.get(perimetre.id_cible);
        cible = axe ? `${axe.code} — ${axe.nom}` : cible;
      } else if (perimetre.type_perimetre === 'DEPARTEMENT') {
        const departement = index.departementParId.get(perimetre.id_cible);
        cible = departement ? departement.nom : cible;
      }
      return `${type} : ${cible}${perimetre.niveau ? ` (niveau ${perimetre.niveau})` : ''}`;
    });
  }, [role, perimetresActifs, referentiels, index]);

  /* Décision : 200 -> annonce + file rafraîchie + badge ; 409/403 -> libellé dédié
   * + retrait de l'item de la file (rechargement : le serveur l'exclut). */
  async function prendreDecision(decision, motif) {
    if (!itemChoisi) return;
    setDecisionEnCours(true);
    setErreurDecision(null);
    try {
      const reponse = await decider(itemChoisi.id_version, { decision, motif });
      setAnnonce({
        type: decision === 'VALIDE' ? 'succes' : 'info',
        titre: decision === 'VALIDE' ? 'Document validé' : 'Document rejeté',
        texte:
          decision === 'VALIDE'
            ? `« ${itemChoisi.titre} » est publié selon sa visibilité (statut ${reponse.statut_document}). L'auteur a été notifié.`
            : `« ${itemChoisi.titre} » a été rejeté avec le motif saisi (statut ${reponse.statut_document}, ${reponse.nombre_rejets} rejet(s) au total). L'auteur a été notifié et pourra soumettre une nouvelle version.`,
      });
      setItemChoisi(null);
      // l'URL objet est libérée par le cleanup de l'effet [apercu]
      setApercu(null);
      // retrait immédiat de la file + compteur de notifications rafraîchi
      await chargerFile(page);
      rafraichirNotifications();
    } catch (erreurApi) {
      const statut = Number(erreurApi?.status ?? 0);
      setErreurDecision(libelleErreur(erreurApi));
      if (statut === 409 || statut === 403) {
        // déjà traitée par un autre modérateur / hors périmètre : l'item quitte la file
        setItemChoisi(null);
        setApercu(null);
        await chargerFile(page);
      }
    } finally {
      setDecisionEnCours(false);
    }
  }

  function deselectionner() {
    setItemChoisi(null);
    setErreurDecision(null);
  }

  const totalPages =
    file && file.page_size > 0 ? Math.max(1, Math.ceil(file.total / file.page_size)) : 1;

  if (referentielsEnCours) {
    return (
      <div className="mx-auto max-w-5xl" role="status" aria-live="polite">
        <div className="carte flex items-center gap-3 p-6">
          <div className="h-6 w-6 animate-spin rounded-full border-4 border-primaire/20 border-t-primaire" />
          <p className="text-sm text-slate-500">Chargement des référentiels…</p>
        </div>
      </div>
    );
  }

  if (erreurReferentiels) {
    return (
      <div className="mx-auto max-w-3xl space-y-4">
        <Alerte type="erreur" titre="Référentiels indisponibles">
          {libelleErreur(erreurReferentiels)}
        </Alerte>
        <button type="button" onClick={recharge} className="btn-primaire max-w-xs">
          Réessayer
        </button>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-800">Bannette de validation</h1>
        <p className="mt-1 text-sm text-slate-500">
          Dépôts étudiants en attente de validation — le plus ancien d'abord.
        </p>
        <p className="mt-2 text-xs font-medium text-slate-600">
          Périmètre actif&nbsp;:
          {libellesPerimetres.length === 0 ? (
            <span className="text-amber-700"> aucun (contactez l'administration)</span>
          ) : (
            <span className="ml-1 rounded-full bg-primaire-pale px-2 py-0.5 text-primaire">
              {libellesPerimetres.join(' · ')}
            </span>
          )}
        </p>
      </div>

      {/* Annonce de décision (restée affichée jusqu'à la prochaine sélection/décision) */}
      {annonce ? (
        <Alerte type={annonce.type} titre={annonce.titre}>
          {annonce.texte}
        </Alerte>
      ) : null}

      {erreur ? (
        <Alerte type="erreur" titre="Bannette indisponible">
          {libelleErreur(erreur)}
        </Alerte>
      ) : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,26rem)]">
        {/* Colonne file */}
        <div className="space-y-3">
          {chargement ? (
            <div className="carte flex items-center gap-3 p-6" role="status" aria-live="polite">
              <div className="h-6 w-6 animate-spin rounded-full border-4 border-primaire/20 border-t-primaire" />
              <p className="text-sm text-slate-500">Chargement de la file…</p>
            </div>
          ) : null}

          {!chargement && file && file.items.length === 0 ? (
            <div className="carte border-dashed p-8 text-center">
              <p className="text-sm font-medium text-slate-600">
                Aucun dépôt en attente dans votre périmètre.
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Les nouveaux dépôts étudiants apparaîtront ici, du plus ancien au plus récent.
              </p>
            </div>
          ) : null}

          {!chargement && file && file.items.length > 0 ? (
            <>
              <p className="text-sm text-slate-500" role="status">
                {file.total} dépôt{file.total > 1 ? 's' : ''} en attente — page {file.page} sur {totalPages}
              </p>
              <div className="space-y-3">
                {file.items.map((item) => (
                  <ItemBannette
                    key={item.id}
                    item={item}
                    selectionne={itemChoisi?.id === item.id}
                    onSelectionner={(choisi) => {
                      setErreurDecision(null);
                      setAnnonce(null);
                      setItemChoisi(choisi.id === itemChoisi?.id ? null : choisi);
                    }}
                  />
                ))}
              </div>
              <div className="flex items-center justify-between gap-3">
                <button
                  type="button"
                  className="btn-primaire !w-auto"
                  onClick={() => chargerFile(page - 1)}
                  disabled={page <= 1 || chargement}
                >
                  ← Précédent
                </button>
                <span className="text-xs font-medium text-slate-500">
                  Page {file.page} / {totalPages}
                </span>
                <button
                  type="button"
                  className="btn-primaire !w-auto"
                  onClick={() => chargerFile(page + 1)}
                  disabled={page >= totalPages || chargement}
                >
                  Suivant →
                </button>
              </div>
            </>
          ) : null}
        </div>

        {/* Colonne examen (aperçu + décision) */}
        <div className="space-y-4">
          {!itemChoisi ? (
            <div className="carte border-dashed p-6 text-center lg:sticky lg:top-24">
              <p className="text-sm font-medium text-slate-600">
                Sélectionnez un dépôt dans la file pour l'examiner.
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Aperçu du fichier, métadonnées complètes, puis décision Valider / Rejeter.
              </p>
            </div>
          ) : (
            <div className="space-y-4 lg:sticky lg:top-24">
              <div className="carte space-y-3 p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <p className="font-semibold leading-snug text-slate-800">
                    {itemChoisi.titre}
                  </p>
                  <BadgeStatut statut={itemChoisi.statut} />
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <BadgeSource source={itemChoisi.badge_source} />
                  <span className="rounded-full border border-slate-200 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                    {itemChoisi.type?.libelle ?? '—'}
                  </span>
                  <span className="rounded-full border border-slate-200 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                    {itemChoisi.module?.code ?? '—'} · {itemChoisi.promotion?.libelle ?? '—'}
                  </span>
                  <span className="rounded-full border border-slate-200 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                    {LIBELLES_VISIBILITE[itemChoisi.visibilite] ?? itemChoisi.visibilite}
                  </span>
                  <span className="rounded-full border border-slate-200 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                    {LIBELLES_ORIGINES[itemChoisi.origine] ?? itemChoisi.origine}
                  </span>
                </div>
                <dl className="grid grid-cols-1 gap-x-4 gap-y-1.5 text-xs sm:grid-cols-2">
                  <div>
                    <dt className="text-slate-500">Auteur</dt>
                    <dd className="font-medium text-slate-800">
                      {`${itemChoisi.auteur?.prenom ?? ''} ${itemChoisi.auteur?.nom ?? ''}`.trim()}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Taille</dt>
                    <dd className="font-medium text-slate-800">{tailleLisible(itemChoisi.taille)}</dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Déposé le</dt>
                    <dd className="font-medium text-slate-800">{dateSeule(itemChoisi.date_depot)}</dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Version visée</dt>
                    <dd className="font-medium text-slate-800">n°&nbsp;{itemChoisi.id_version}</dd>
                  </div>
                </dl>
                {itemChoisi.commentaire ? (
                  <p className="rounded-md bg-slate-50 px-2 py-1.5 text-xs italic text-slate-600">
                    Commentaire du dépôt : « {itemChoisi.commentaire} »
                  </p>
                ) : null}
                <button
                  type="button"
                  onClick={deselectionner}
                  className="text-xs font-semibold text-slate-500 underline hover:text-slate-700"
                >
                  Fermer l'examen
                </button>
              </div>

              {/* Aperçu inline (blob + URL objet) — ceinture OCR : « OCR en cours… » */}
              {itemChoisi.statut === 'TRAITEMENT_OCR' ? (
                <Alerte type="info" titre="OCR en cours…">
                  Le scan de ce dépôt est encore en traitement OCR. Aucun aperçu ni décision
                  n'est possible tant qu'il n'est pas terminé.
                </Alerte>
              ) : null}
              {apercuEnCours ? (
                <div className="carte flex items-center gap-3 p-6" role="status">
                  <div className="h-6 w-6 animate-spin rounded-full border-4 border-primaire/20 border-t-primaire" />
                  <p className="text-sm text-slate-500">Préparation de l'aperçu…</p>
                </div>
              ) : null}
              {erreurApercu ? (
                <Alerte type="erreur" titre="Aperçu indisponible">{erreurApercu}</Alerte>
              ) : null}
              {apercu && !apercuEnCours && itemChoisi.statut !== 'TRAITEMENT_OCR' ? (
                mimeApercuRendu(apercu.mime) ? (
                  <iframe
                    src={apercu.url}
                    title={`Aperçu — ${itemChoisi.titre}`}
                    className="h-[60vh] w-full rounded-xl border border-slate-200 bg-white"
                  />
                ) : (
                  <Alerte type="info" titre="Aperçu non rendu">
                    Ce format ne s'affiche pas dans le navigateur — fiez-vous aux métadonnées.
                  </Alerte>
                )
              ) : null}

              <FormulaireDecision
                item={itemChoisi}
                enCours={decisionEnCours}
                erreur={erreurDecision}
                ocrEnCours={itemChoisi.statut === 'TRAITEMENT_OCR'}
                onDecider={prendreDecision}
              />
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
