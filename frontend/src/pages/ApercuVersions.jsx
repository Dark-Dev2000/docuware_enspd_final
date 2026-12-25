/* Page « Aperçu & versions » (Jalon 3 + Jalon 4) — fiche complète d'un document :
 *
 *   GET  /api/documents/{id}                       -> DocumentFicheResponse (versions triées,
 *                                      + lien_whatsapp servi par le back — Jalon 4)
 *   GET  /api/versions/{id}/download?inline=true   -> aperçu blob (URL objet)
 *   POST /api/documents/{id}/rollback/{version_id} -> RollbackResponse (auteur / admin)
 *   POST /api/documents/{id}/versions              -> 201 DocumentDepotResponse (auteur/admin)
 *                                        multipart : fichier, commentaire? — AUCUN autre champ
 *   GET  /api/notifications                        -> rappel du motif de rejet (notification
 *                                        DECISION_MODERATION liée au document, si présente)
 *
 * Jalon 4 « Admin, Alertes & Finitions » :
 *   — « Partager sur WhatsApp » (tous rôles) : ouvre doc.lien_whatsapp dans un nouvel
 *     onglet (window.open, noopener) ;
 *   — « Archiver » (MODERATEUR dans le périmètre / ADMINISTRATEUR) : confirmation native
 *     avec motif optionnel (window.prompt) -> POST /documents/{id}/archive ; 409
 *     DEJA_ARCHIVEE affiché comme « déjà archivé » ; succès -> badge ARCHIVE mis à jour
 *     immédiatement (rechargement) + annonce ;
 *   — « Suggérer la suppression » (MODERATEUR UNIQUEMENT — pas rendu pour l'ADMINISTRATEUR,
 *     qui archive directement et recevrait 403 sur cette route) : modale motif
 *     OBLIGATOIRE (1-1000, bouton désactivé tant que vide) + confirmation « Une requête
 *     sera transmise à l'administration. Continuer ? » -> POST /moderation/requetes
 *     (cible DOCUMENT, id_cible du document ouvert) ; 409 REQUETE_EXISTANTE -> message
 *     dédié ; 404 INTROUVABLE géré ;
 *   — « Avertir l'auteur » (MODERATEUR/ADMINISTRATEUR) : modale nature/motif (composant
 *     partagé FormulaireAvertissement), id_document pré-rempli ;
 *   — bandeau « Document archivé — consultation limitée » si statut === ARCHIVE.
 *
 * Layout PC >= 1024px : visionneuse large CÔTE À CÔTE avec les métadonnées (contrat
 * section 7) ; mobile : visionneuse pleine largeur puis blocs empilés. Version
 * courante affichée par défaut. Les documents REJETE restent visibles de leur
 * auteur (règle serveur) : badge rouge + motif rappelé si la notification existe.
 */

import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import Alerte from '../components/common/Alerte.jsx';
import Modale from '../components/common/Modale.jsx';
import BadgeStatut from '../components/documents/BadgeStatut.jsx';
import BarreProgression from '../components/documents/BarreProgression.jsx';
import FormulaireAvertissement from '../components/admin/FormulaireAvertissement.jsx';
import useReferentiels from '../hooks/useReferentiels.js';
import useNotifications from '../hooks/useNotifications.js';
import { ajouterVersion, archiverDocument, fiche, restaurer } from '../api/documents.js';
import {
  emettreAvertissement,
  suggererSuppression,
} from '../api/moderation.js';
import { lister as listerNotifications } from '../api/notifications.js';
import { useAuth } from '../context/AuthContext.jsx';
import { libelleErreur } from '../utils/erreurs.js';
import { validerMotifSuppression } from '../utils/moderation.js';
import {
  acceptDepuisTypes,
  dateSeule,
  LIBELLES_ORIGINES,
  LIBELLES_VISIBILITE,
  tailleLisible,
  validerFichier,
} from '../utils/documents.js';
import {
  libererApercu,
  lancerTelechargement,
  mimeApercuRendu,
  preparerApercu,
} from '../utils/telechargements.js';

export default function ApercuVersions() {
  const { id } = useParams();
  const idDocument = Number(id);
  const { utilisateur, role } = useAuth();
  const { referentiels } = useReferentiels();
  const { charger: rafraichirNotifications } = useNotifications();

  const [ficheDoc, setFicheDoc] = useState(null); // DocumentFicheResponse
  const [chargement, setChargement] = useState(true);
  const [erreur, setErreur] = useState(null);

  const [idVersionVisionnee, setIdVersionVisionnee] = useState(null);
  const [apercu, setApercu] = useState(null); // {url, mime, nomFichier}
  const [apercuEnCours, setApercuEnCours] = useState(false);
  const [erreurApercu, setErreurApercu] = useState(null);

  const [rollbackEnCours, setRollbackEnCours] = useState(false);
  const [annonceRollback, setAnnonceRollback] = useState(null); // {type, titre, texte}
  const [erreurRollback, setErreurRollback] = useState(null);

  const [motifRejet, setMotifRejet] = useState(null); // contenu de la notification si REJETE

  // --- Jalon 4 : WhatsApp, archivage, suggestion de suppression, avertissement ---
  const [archivageEnCours, setArchivageEnCours] = useState(false);
  const [annonceArchivage, setAnnonceArchivage] = useState(null); // {type, titre, texte}
  const [erreurArchivage, setErreurArchivage] = useState(null);

  const [suggestionOuverte, setSuggestionOuverte] = useState(false);
  const [motifSuggestion, setMotifSuggestion] = useState('');
  const [erreurSuggestion, setErreurSuggestion] = useState(null);
  const [suggestionEnCours, setSuggestionEnCours] = useState(false);
  const [annonceSuggestion, setAnnonceSuggestion] = useState(null); // toast succès

  const [avertissementOuvert, setAvertissementOuvert] = useState(false);
  const [erreurAvertissement, setErreurAvertissement] = useState(null);
  const [avertissementEnCours, setAvertissementEnCours] = useState(false);
  const [annonceAvertissement, setAnnonceAvertissement] = useState(null);

  // --- ajout de version --------------------------------------------------------
  const [fichierVersion, setFichierVersion] = useState(null);
  const [commentaireVersion, setCommentaireVersion] = useState('');
  const [messageFichier, setMessageFichier] = useState(null);
  const [envoiVersion, setEnvoiVersion] = useState(false);
  const [progressionVersion, setProgressionVersion] = useState(null);
  const [annonceVersion, setAnnonceVersion] = useState(null); // {type, titre, texte}
  const [alerteDoublonVersion, setAlerteDoublonVersion] = useState(false);
  const [erreurVersion, setErreurVersion] = useState(null);

  const chargerFiche = useCallback(
    async (pageDemandee = 1) => {
      setChargement(true);
      setErreur(null);
      try {
        const reponse = await fiche(idDocument);
        setFicheDoc(reponse);
        // version courante affichée par défaut (une seule fois ; sinon version visionnée conservée)
        setIdVersionVisionnee((precedente) =>
          precedente ?? reponse.id_version_courante ?? reponse.versions?.[0]?.id ?? null
        );
        // documents REJETE : rappel du motif via la notification DECISION_MODERATION
        if (reponse.statut === 'REJETE') {
          listerNotifications({ page: pageDemandee, page_size: 50 })
            .then((boite) => {
              const notification = (boite?.items ?? []).find(
                (n) => n.id_document === reponse.id && n.type === 'DECISION_MODERATION'
              );
              setMotifRejet(notification?.contenu ?? null);
            })
            .catch(() => setMotifRejet(null)); // non bloquant
        } else {
          setMotifRejet(null);
        }
      } catch (erreurApi) {
        setErreur(erreurApi);
      } finally {
        setChargement(false);
      }
    },
    [idDocument]
  );

  useEffect(() => {
    chargerFiche();
  }, [chargerFiche]);

  /* Visionneuse : blob -> URL objet, libérée à chaque changement / démontage. */
  useEffect(() => {
    if (!idVersionVisionnee) {
      setApercu(null);
      return undefined;
    }
    let annule = false;
    setApercuEnCours(true);
    setErreurApercu(null);
    preparerApercu(idVersionVisionnee)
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
  }, [idVersionVisionnee]);

  useEffect(() => {
    return () => {
      if (apercu?.url) libererApercu(apercu.url);
    };
  }, [apercu]);

  const estAuteur =
    utilisateur?.id != null && ficheDoc?.auteur?.id != null && utilisateur.id === ficheDoc.auteur.id;
  const peutGerer = estAuteur || role === 'ADMINISTRATEUR';

  // --- droits des actions Jalon 4 (le RBAC serveur reste le contrôle final) ---
  // Archivage : MODERATEUR (403 HORS_PERIMETRE si hors mandat) ou ADMINISTRATEUR.
  const peutArchiver = role === 'MODERATEUR' || role === 'ADMINISTRATEUR';
  // Suggestion de suppression : MODERATEUR UNIQUEMENT — l'ADMINISTRATEUR archive
  // directement et recevrait 403 sur POST /moderation/requetes (réservé MODERATEUR).
  const peutSuggerer = role === 'MODERATEUR';
  // Avertir l'auteur : MODERATEUR/ADMINISTRATEUR (l'auteur lui-même ne se cible pas).
  const peutAvertir =
    (role === 'MODERATEUR' || role === 'ADMINISTRATEUR') && !estAuteur;
  const lienWhatsapp = typeof ficheDoc?.lien_whatsapp === 'string' ? ficheDoc.lien_whatsapp : '';

  const extensionsDuType = useMemo(() => {
    const type = (referentiels?.types_documents ?? []).find(
      (t) => t.id === ficheDoc?.type?.id
    );
    return type?.extensions ?? [];
  }, [referentiels, ficheDoc]);

  /* Version visionnée : ligne de l'historique correspondant (pour l'entête visionneuse). */
  const versionVisionnee = useMemo(
    () => (ficheDoc?.versions ?? []).find((v) => v.id === idVersionVisionnee) ?? null,
    [ficheDoc, idVersionVisionnee]
  );

  function selectionnerFichierVersion(evenement) {
    const fichier = evenement.target.files?.[0];
    setMessageFichier(null);
    setFichierVersion(fichier ?? null);
    if (!fichier) return;
    const validation = validerFichier(fichier, extensionsDuType);
    if (!validation.ok) setMessageFichier(validation.message);
  }

  async function soumettreVersion(evenement) {
    evenement.preventDefault();
    setAlerteDoublonVersion(false);
    setAnnonceVersion(null);
    setErreurVersion(null);
    if (!fichierVersion) {
      setErreurVersion('Sélectionnez un fichier pour la nouvelle version.');
      return;
    }
    const validation = validerFichier(fichierVersion, extensionsDuType);
    if (!validation.ok) {
      setErreurVersion(validation.message);
      return;
    }
    const formData = new FormData();
    formData.append('fichier', fichierVersion, fichierVersion.name);
    if (commentaireVersion.trim()) {
      formData.append('commentaire', commentaireVersion.trim());
    }
    setEnvoiVersion(true);
    setProgressionVersion(0);
    try {
      const reponse = await ajouterVersion(idDocument, formData, (pourcentage) =>
        setProgressionVersion(pourcentage)
      );
      setAnnonceVersion({
        titre:
          reponse.statut === 'EN_ATTENTE'
            ? 'Dépôt resoumis — en attente de validation'
            : 'Version ajoutée',
        texte:
          reponse.statut === 'EN_ATTENTE'
            ? `Version n° ${reponse.version?.numero_version} ajoutée : le document repasse en attente de validation par la modération.`
            : `Version n° ${reponse.version?.numero_version} ajoutée et publiée (statut ${reponse.statut}).`,
      });
      if (reponse.statut === 'EN_ATTENTE') rafraichirNotifications();
      setAlerteDoublonVersion(Boolean(reponse.alerte_doublon));
      setFichierVersion(null);
      setCommentaireVersion('');
      setProgressionVersion(null);
      // rechargement complet : historique + version courante mise à jour
      setIdVersionVisionnee(null); // la NOUVELLE version courante sera affichée par défaut
      await chargerFiche();
    } catch (erreurApi) {
      setErreurVersion(libelleErreur(erreurApi));
      setProgressionVersion(null);
    } finally {
      setEnvoiVersion(false);
    }
  }

  async function restaurerVersion(version) {
    setErreurRollback(null);
    const ok = window.confirm(
      `Restaurer la version n° ${version.numero_version} comme version courante ?\n\nAucun fichier n'est supprimé : la version visée devient simplement la version courante.`
    );
    if (!ok) return;
    setRollbackEnCours(true);
    try {
      const reponse = await restaurer(idDocument, version.id);
      setAnnonceRollback({
        titre: 'Version restaurée',
        texte: `Version ${reponse.numero_version} restaurée : c'est désormais la version courante (statut du document : ${reponse.statut_document}).`,
      });
      setIdVersionVisionnee(null); // la version courante restaurée sera affichée par défaut
      await chargerFiche();
    } catch (erreurApi) {
      setErreurRollback(libelleErreur(erreurApi));
    } finally {
      setRollbackEnCours(false);
    }
  }

  /* ---------------- Jalon 4 : WhatsApp, archivage, suggestion, avertissement ---------------- */

  /** Partage WhatsApp : ouvre le lien wa.me servi par le back dans un NOUVEL onglet. */
  function partagerWhatsApp() {
    if (!lienWhatsapp) return;
    // noopener : le nouvel onglet ne peut pas manipuler la page d'origine
    window.open(lienWhatsapp, '_blank', 'noopener');
  }

  /** Archivage logique : confirmation native avec motif optionnel (window.prompt —
   * Annuler abandonne), succès -> badge ARCHIVE mis à jour immédiatement. */
  async function archiver() {
    setAnnonceArchivage(null);
    setErreurArchivage(null);
    const motif = window.prompt(
      `Archiver « ${ficheDoc?.titre ?? 'ce document'} » ?\n\nSaisissez un motif d'archivage (optionnel) — Annuler pour abandonner.`
    );
    if (motif === null) return; // abandon
    setArchivageEnCours(true);
    try {
      const reponse = await archiverDocument(idDocument, motif);
      setAnnonceArchivage({
        titre: 'Document archivé',
        texte: `« ${ficheDoc?.titre ?? 'Document'} » est désormais ARCHIVE (consultation limitée)${motif.trim() ? ` — motif : « ${motif.trim()} »` : ''}. Aucune version modifiée, aucun fichier supprimé.`,
        statut: reponse?.statut ?? 'ARCHIVE',
      });
      // rechargement complet : badge statut ARCHIVE + bandeau immédiats
      await chargerFiche();
    } catch (erreurApi) {
      // 409 DEJA_ARCHIVEE -> « Ce document est déjà archivé. » ; 403 HORS_PERIMETRE…
      setErreurArchivage(libelleErreur(erreurApi));
    } finally {
      setArchivageEnCours(false);
    }
  }

  /** Suggestion de suppression (MODERATEUR) : motif obligatoire + confirmation avant
   * POST /moderation/requetes {cible: 'DOCUMENT', id_cible, motif}. */
  async function soumettreSuggestion(evenement) {
    evenement.preventDefault();
    setErreurSuggestion(null);
    // garde bloquante client : motif OBLIGATOIRE 1-1000 (bouton désactivé tant que vide)
    const validation = validerMotifSuppression(motifSuggestion);
    if (!validation.ok) {
      setErreurSuggestion(validation.message);
      return;
    }
    // confirmation exacte du contrat écran
    const ok = window.confirm(
      'Une requête sera transmise à l\u2019administration. Continuer ?'
    );
    if (!ok) return;
    setSuggestionEnCours(true);
    try {
      await suggererSuppression({
        cible: 'DOCUMENT',
        id_cible: idDocument,
        motif: motifSuggestion,
      });
      // succès 201 : toast + fermeture de la modale
      setAnnonceSuggestion({
        titre: 'Requête envoyée à l\u2019administration',
        texte: `Votre suggestion de suppression du document n° ${idDocument} est en attente de traitement.`,
      });
      setSuggestionOuverte(false);
      setMotifSuggestion('');
    } catch (erreurApi) {
      // 409 REQUETE_EXISTANTE -> message dédié (reste dans la modale) ; 404 INTROUVABLE…
      setErreurSuggestion(libelleErreur(erreurApi));
    } finally {
      setSuggestionEnCours(false);
    }
  }

  /** Avertir l'auteur du document (MODERATEUR/ADMINISTRATEUR) : id_document pré-rempli. */
  async function soumettreAvertissement({ nature, motif, id_document }) {
    setErreurAvertissement(null);
    setAvertissementEnCours(true);
    try {
      await emettreAvertissement({
        id_utilisateur_cible: ficheDoc.auteur.id,
        nature,
        motif,
        id_document,
      });
      setAnnonceAvertissement({
        titre: nature === 'SUSPENSION' ? 'Compte suspendu' : 'Avertissement émis',
        texte:
          nature === 'SUSPENSION'
            ? `L'auteur (${ficheDoc.auteur?.matricule ?? 'compte visé'}) est suspendu : sa connexion est immédiatement bloquée.`
            : `Avertissement envoyé à l'auteur (${ficheDoc.auteur?.matricule ?? 'compte visé'}) ; l'intéressé a été notifié.`,
      });
      setAvertissementOuvert(false);
    } catch (erreurApi) {
      // 403 ACCES_REFUSE (rôle non ciblable), 404 INTROUVABLE… : reste dans la modale
      setErreurAvertissement(libelleErreur(erreurApi));
    } finally {
      setAvertissementEnCours(false);
    }
  }

  if (Number.isFinite(idDocument) === false || idDocument <= 0) {
    return (
      <div className="mx-auto max-w-3xl">
        <Alerte type="erreur" titre="Document introuvable">
          La référence du document est invalide.
        </Alerte>
      </div>
    );
  }

  if (chargement) {
    return (
      <div className="mx-auto max-w-6xl" role="status" aria-live="polite">
        <div className="carte flex items-center gap-3 p-6">
          <div className="h-6 w-6 animate-spin rounded-full border-4 border-primaire/20 border-t-primaire" />
          <p className="text-sm text-slate-500">Chargement du document…</p>
        </div>
      </div>
    );
  }

  if (erreur) {
    return (
      <div className="mx-auto max-w-3xl space-y-4">
        <Alerte type="erreur" titre="Document inaccessible">
          {libelleErreur(erreur)}
        </Alerte>
        <Link to="/explorateur" className="btn-primaire max-w-xs">
          Retour à l'Explorateur
        </Link>
      </div>
    );
  }

  const doc = ficheDoc;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      {/* Bandeaux (version ajoutée / rollback / doublon / rejet) */}
      {annonceVersion ? (
        <Alerte
          type={doc.statut === 'EN_ATTENTE' ? 'info' : 'succes'}
          titre={annonceVersion.titre}
        >
          {annonceVersion.texte}
        </Alerte>
      ) : null}
      {annonceRollback ? (
        <Alerte type="succes" titre={annonceRollback.titre}>
          {annonceRollback.texte}
        </Alerte>
      ) : null}
      {erreurRollback ? (
        <Alerte type="erreur" titre="Restauration impossible">
          {erreurRollback}
        </Alerte>
      ) : null}
      {alerteDoublonVersion ? (
        <Alerte type="info" titre="⚠ Document similaire détecté">
          Un fichier identique (même empreinte SHA-256) existe déjà pour un autre document.
          Votre nouvelle version a bien été enregistrée — vérifiez qu'elle n'est pas redondante.
        </Alerte>
      ) : null}

      {/* Document rejeté : visible de l'auteur (règle serveur) + motif rappelé */}
      {doc.statut === 'REJETE' ? (
        <Alerte type="erreur" titre="Document rejeté par la modération">
          {motifRejet
            ? `Motif communiqué par le modérateur : « ${motifRejet} ». Corrigez le document puis ajoutez une nouvelle version ci-dessous.`
            : 'Corrigez le document puis ajoutez une nouvelle version ci-dessous pour le resoumettre à la validation.'}
        </Alerte>
      ) : null}

      {/* Jalon 4 : annonces d'archivage / suggestion / avertissement (toasts de succès) */}
      {annonceArchivage ? (
        <Alerte type="succes" titre={annonceArchivage.titre}>
          {annonceArchivage.texte}
        </Alerte>
      ) : null}
      {erreurArchivage ? (
        <Alerte type="erreur" titre="Archivage impossible">
          {erreurArchivage}
        </Alerte>
      ) : null}
      {annonceSuggestion ? (
        <Alerte type="succes" titre={annonceSuggestion.titre}>
          {annonceSuggestion.texte}
        </Alerte>
      ) : null}
      {annonceAvertissement ? (
        <Alerte type={annonceAvertissement.titre === 'Compte suspendu' ? 'erreur' : 'succes'} titre={annonceAvertissement.titre}>
          {annonceAvertissement.texte}
        </Alerte>
      ) : null}

      {/* Jalon 4 : bandeau discret au-dessus de la visionneuse si document ARCHIVE */}
      {doc.statut === 'ARCHIVE' ? (
        <Alerte type="info" titre="Document archivé — consultation limitée">
          Ce document est archivé : il reste consultable, mais aucune nouvelle version ni
          modification n'est attendue.
        </Alerte>
      ) : null}

      <div>
        <div className="flex flex-wrap items-start justify-between gap-2">
          <h1 className="text-xl font-bold text-slate-800">{doc.titre}</h1>
          <BadgeStatut statut={doc.statut} />
        </div>
        {doc.description ? (
          <p className="mt-1 text-sm text-slate-600">{doc.description}</p>
        ) : null}

        {/* Jalon 4 : actions de partage et de modération (selon le rôle) */}
        {(peutArchiver || peutSuggerer || peutAvertir || lienWhatsapp) ? (
          <div className="mt-3 flex flex-wrap gap-2">
            {lienWhatsapp ? (
              <button
                type="button"
                onClick={partagerWhatsApp}
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-600 transition hover:bg-slate-50"
                title="Ouvre le lien de partage WhatsApp dans un nouvel onglet"
              >
                <span className="flex items-center gap-2">
                  <svg viewBox="0 0 20 20" className="h-4 w-4 text-amber-800" fill="currentColor" aria-hidden="true">
                    <path d="M10 2a8 8 0 0 0-6.9 12L2 18l4.1-1.1A8 8 0 1 0 10 2Zm0 1.6a6.4 6.4 0 1 1-3.3 11.9l-.3-.2-2.4.7.7-2.3-.2-.3A6.4 6.4 0 0 1 10 3.6Zm-2.9 3c-.2 0-.5.1-.7.3-.3.3-.7.8-.7 1.5 0 .7.4 1.5 1.2 2.5 1 1.3 2.3 2.2 3.7 2.6.6.2 1.2.1 1.6-.2.4-.3.6-.8.7-1.1.1-.3 0-.5-.2-.6l-1.1-.6c-.2-.1-.4-.1-.6.1l-.4.5c-.1.2-.3.2-.5.1a5.4 5.4 0 0 1-2.6-2.5c-.1-.2-.1-.4.1-.6l.4-.4c.2-.2.2-.4.1-.6l-.6-1.1c-.1-.2-.3-.3-.5-.3h-.6Z" />
                  </svg>
                  Partager sur WhatsApp
                </span>
              </button>
            ) : null}
            {peutArchiver && doc.statut !== 'ARCHIVE' ? (
              <button
                type="button"
                onClick={archiver}
                disabled={archivageEnCours}
                className="rounded-lg border border-amber-400 bg-amber-50 px-3 py-2 text-sm font-semibold text-amber-800 transition enabled:hover:bg-amber-100 disabled:opacity-50"
                title="Archive le document (consultation limitée)"
              >
                {archivageEnCours ? 'Archivage…' : 'Archiver'}
              </button>
            ) : null}
            {peutSuggerer ? (
              <button
                type="button"
                onClick={() => {
                  setErreurSuggestion(null);
                  setSuggestionOuverte(true);
                }}
                className="rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-sm font-semibold text-red-800 transition hover:bg-red-100"
                title="Propose à l'administration la suppression de ce document"
              >
                Suggérer la suppression
              </button>
            ) : null}
            {peutAvertir ? (
              <button
                type="button"
                onClick={() => {
                  setErreurAvertissement(null);
                  setAvertissementOuvert(true);
                }}
                className="rounded-lg border border-primaire/40 bg-primaire-pale px-3 py-2 text-sm font-semibold text-primaire transition hover:bg-primaire/10"
                title="Émet un avertissement ou une suspension à l'auteur"
              >
                Avertir l'auteur
              </button>
            ) : null}
          </div>
        ) : null}
      </div>

      {/* PC >= 1024px : visionneuse à gauche, métadonnées + historique à droite */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,24rem)] xl:grid-cols-[minmax(0,1fr)_minmax(0,26rem)]">
        {/* Visionneuse */}
        <div className="space-y-3">
          <div className="carte p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm font-semibold text-slate-700">
                Visionneuse — version n°&nbsp;{versionVisionnee?.numero_version ?? '—'}
                {doc.id_version_courante === versionVisionnee?.id ? (
                  <span className="ml-2 rounded-full bg-accent-pale px-2 py-0.5 text-[10px] font-semibold text-amber-800">
                    version courante
                  </span>
                ) : null}
              </p>
              {versionVisionnee ? (
                <button
                  type="button"
                  onClick={() => lancerTelechargement(versionVisionnee.id)}
                  className="text-xs font-semibold text-primaire underline hover:text-primaire/80"
                >
                  Télécharger cette version
                </button>
              ) : null}
            </div>
          </div>

          {apercuEnCours ? (
            <div className="carte flex items-center gap-3 p-6" role="status">
              <div className="h-6 w-6 animate-spin rounded-full border-4 border-primaire/20 border-t-primaire" />
              <p className="text-sm text-slate-500">Préparation de la visionneuse…</p>
            </div>
          ) : null}
          {erreurApercu ? (
            <Alerte type="erreur" titre="Aperçu indisponible">{erreurApercu}</Alerte>
          ) : null}
          {apercu && !apercuEnCours ? (
            mimeApercuRendu(apercu.mime) ? (
              <iframe
                src={apercu.url}
                title={`Visionneuse — ${doc.titre} (version n° ${versionVisionnee?.numero_version ?? '?'})`}
                className="h-[75vh] w-full rounded-xl border border-slate-200 bg-white"
              />
            ) : (
              <Alerte type="info" titre="Aperçu non rendu">
                Ce format ne s'affiche pas dans le navigateur — utilisez « Télécharger ».
              </Alerte>
            )
          ) : null}
        </div>

        {/* Métadonnées + historique + ajout de version */}
        <div className="space-y-4">
          <div className="carte space-y-3 p-4">
            <h2 className="text-sm font-bold text-slate-800">Métadonnées</h2>
            <dl className="grid grid-cols-1 gap-x-4 gap-y-2 text-xs sm:grid-cols-2 lg:grid-cols-1">
              <div className="flex justify-between gap-2">
                <dt className="text-slate-500">Type</dt>
                <dd className="font-medium text-slate-800">{doc.type?.libelle ?? '—'}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-500">Module</dt>
                <dd className="font-medium text-slate-800">
                  {doc.module ? `${doc.module.code} — ${doc.module.nom}` : '—'}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-500">Promotion</dt>
                <dd className="font-medium text-slate-800">
                  {doc.promotion ? `${doc.promotion.libelle} (${doc.annee_academique})` : '—'}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-500">Axe</dt>
                <dd className="font-medium text-slate-800">{doc.axe?.code ?? '—'}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-500">Auteur</dt>
                <dd className="font-medium text-slate-800">
                  {`${doc.auteur?.prenom ?? ''} ${doc.auteur?.nom ?? ''}`.trim() || '—'}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-500">Visibilité</dt>
                <dd className="font-medium text-slate-800">
                  {LIBELLES_VISIBILITE[doc.visibilite] ?? doc.visibilite}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-500">Origine</dt>
                <dd className="font-medium text-slate-800">
                  {LIBELLES_ORIGINES[doc.origine] ?? doc.origine}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-500">Version courante</dt>
                <dd className="font-medium text-slate-800">
                  {(doc.versions ?? []).find((v) => v.id === doc.id_version_courante)
                    ?.numero_version ?? '—'}
                </dd>
              </div>
              {doc.nombre_rejets > 0 ? (
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500">Rejets cumulés</dt>
                  <dd className="font-semibold text-red-700">{doc.nombre_rejets}</dd>
                </div>
              ) : null}
              <div className="flex justify-between gap-2">
                <dt className="text-slate-500">Créé le</dt>
                <dd className="font-medium text-slate-800">{dateSeule(doc.date_creation)}</dd>
              </div>
            </dl>
          </div>

          {/* Historique des versions */}
          <div className="carte p-4">
            <h2 className="text-sm font-bold text-slate-800">
              Historique des versions ({(doc.versions ?? []).length})
            </h2>
            <div className="mt-3 space-y-3">
              {(doc.versions ?? []).map((version) => (
                <div
                  key={version.id}
                  className={`rounded-lg border p-3 text-xs ${
                    version.id === doc.id_version_courante
                      ? 'border-accent/40 bg-accent-pale/50'
                      : 'border-slate-200 bg-white'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-sm font-semibold text-slate-800">
                      Version {version.numero_version}
                      {version.id === doc.id_version_courante ? (
                        <span className="ml-2 text-[10px] font-semibold uppercase tracking-wide text-amber-800">
                          courante
                        </span>
                      ) : null}
                    </p>
                    <BadgeStatut statut={version.statut} />
                  </div>
                  <p className="mt-1 text-slate-500">
                    {tailleLisible(version.taille_octets)} · déposée le{' '}
                    {dateSeule(version.date_depot)}
                  </p>
                  {version.nom_original ? (
                    <p className="mt-0.5 truncate text-slate-500" title={version.nom_original}>
                      Fichier : {version.nom_original}
                    </p>
                  ) : null}
                  {version.commentaire ? (
                    <p className="mt-1 rounded-md bg-slate-50 px-2 py-1 italic text-slate-600">
                      « {version.commentaire} »
                    </p>
                  ) : null}
                  <div className="mt-2 flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => setIdVersionVisionnee(version.id)}
                      disabled={version.id === idVersionVisionnee || apercuEnCours}
                      className="rounded-lg border border-slate-300 px-2.5 py-1.5 font-semibold text-slate-600 transition enabled:hover:bg-slate-50 disabled:opacity-50"
                    >
                      {version.id === idVersionVisionnee ? 'Affichée' : 'Aperçu'}
                    </button>
                    <button
                      type="button"
                      onClick={() => lancerTelechargement(version.id)}
                      className="rounded-lg border border-slate-300 px-2.5 py-1.5 font-semibold text-slate-600 transition hover:bg-slate-50"
                    >
                      Télécharger
                    </button>
                    {peutGerer && doc.statut !== 'ARCHIVE' && version.id !== doc.id_version_courante ? (
                      <button
                        type="button"
                        onClick={() => restaurerVersion(version)}
                        disabled={rollbackEnCours}
                        className="rounded-lg border border-primaire/40 bg-primaire-pale px-2.5 py-1.5 font-semibold text-primaire transition enabled:hover:bg-primaire/10 disabled:opacity-50"
                      >
                        {rollbackEnCours ? 'Restauration…' : 'Restaurer cette version'}
                      </button>
                    ) : null}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Ajouter une version (auteur du document ou administrateur) — jamais sur un
              document ARCHIVE : l'archivage logique est collant (revue 2026-12-24, C3) */}
          {peutGerer && doc.statut !== 'ARCHIVE' ? (
            <form
              className="carte space-y-3 p-4"
              onSubmit={soumettreVersion}
              aria-label="Ajouter une version"
            >
              <h2 className="text-sm font-bold text-slate-800">Ajouter une version</h2>
              {erreurVersion ? (
                <p
                  className="rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-sm font-semibold text-red-800"
                  role="alert"
                >
                  {erreurVersion}
                </p>
              ) : null}
              <div>
                <label className="etiquette" htmlFor="fichier-version">
                  Nouveau fichier <span className="text-red-600">*</span>
                </label>
                <input
                  id="fichier-version"
                  name="fichier"
                  type="file"
                  accept={acceptDepuisTypes(referentiels?.types_documents, doc.type?.id)}
                  disabled={envoiVersion}
                  onChange={selectionnerFichierVersion}
                  className="champ file:mr-3 file:rounded-md file:border-0 file:bg-primaire-pale file:px-3 file:py-1.5 file:text-sm file:font-semibold file:text-primaire"
                />
                <p className="mt-1 text-xs text-slate-500">
                  20 Mo maximum
                  {extensionsDuType.length
                    ? ` — extensions autorisées pour « ${doc.type?.libelle} » : ${extensionsDuType.map((e) => `.${e}`).join(', ')}`
                    : ''}
                  . Les métadonnées (titre, type, module, promotion, visibilité) ne changent pas.
                </p>
                {messageFichier ? (
                  <p className="mt-2 text-sm font-semibold text-red-600" role="alert">
                    {messageFichier}
                  </p>
                ) : null}
              </div>
              <div>
                <label className="etiquette" htmlFor="commentaire-version">
                  Commentaire de la version
                </label>
                <textarea
                  id="commentaire-version"
                  rows={2}
                  value={commentaireVersion}
                  onChange={(evenement) => setCommentaireVersion(evenement.target.value)}
                  disabled={envoiVersion}
                  placeholder="Ex. : correction du chapitre 2 suite au rejet…"
                  className="champ"
                />
              </div>
              {progressionVersion !== null ? (
                <BarreProgression
                  valeur={progressionVersion}
                  label={`Envoi en cours… ${progressionVersion} %`}
                />
              ) : null}
              <button type="submit" className="btn-primaire" disabled={envoiVersion}>
                {envoiVersion ? 'Envoi en cours…' : 'Ajouter la version'}
              </button>
            </form>
          ) : null}
        </div>
      </div>

      {/* Jalon 4 : modale « Suggérer la suppression » (MODERATEUR uniquement) */}
      <Modale
        ouvert={suggestionOuverte}
        titre="Suggérer la suppression du document"
        onFermer={() => {
          setSuggestionOuverte(false);
          setErreurSuggestion(null);
        }}
      >
        <form onSubmit={soumettreSuggestion} className="space-y-3" aria-label="Suggestion de suppression">
          {erreurSuggestion ? (
            <p
              className="rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-sm font-semibold text-red-800"
              role="alert"
            >
              {erreurSuggestion}
            </p>
          ) : null}
          <p className="text-sm text-slate-600">
            Une requête sera transmise à l'administration pour le document{' '}
            <span className="font-semibold">« {doc.titre} »</span> (n° {idDocument}). Le
            motif est obligatoire et transmis tel quel.
          </p>
          <div>
            <label className="etiquette" htmlFor="motif-suggestion">
              Motif <span className="text-red-600">*</span>
            </label>
            <textarea
              id="motif-suggestion"
              rows={4}
              value={motifSuggestion}
              onChange={(evenement) => {
                setMotifSuggestion(evenement.target.value);
                if (erreurSuggestion) setErreurSuggestion(null);
              }}
              disabled={suggestionEnCours}
              placeholder="Obligatoire : expliquez pourquoi ce document devrait être supprimé (1000 caractères maximum)…"
              className="champ"
            />
          </div>
          <button
            type="submit"
            // même pattern que le motif REJETE du Jalon 3 : désactivé tant que vide
            disabled={motifSuggestion.trim() === '' || suggestionEnCours}
            title={motifSuggestion.trim() === '' ? 'Saisissez un motif obligatoire' : undefined}
            className="btn-primaire !w-auto"
          >
            {suggestionEnCours ? 'Envoi en cours…' : 'Transmettre la requête'}
          </button>
        </form>
      </Modale>

      {/* Jalon 4 : modale « Avertir l'auteur » (MODERATEUR / ADMINISTRATEUR) */}
      <Modale
        ouvert={avertissementOuvert}
        titre={`Avertir l'auteur — ${doc.auteur?.prenom ?? ''} ${doc.auteur?.nom ?? ''}`.trim()}
        onFermer={() => {
          setAvertissementOuvert(false);
          setErreurAvertissement(null);
        }}
      >
        <FormulaireAvertissement
          nomCible={`${doc.auteur?.prenom ?? ''} ${doc.auteur?.nom ?? ''}`.trim() || 'l\u2019auteur'}
          idDocumentInitial={idDocument}
          enCours={avertissementEnCours}
          erreur={erreurAvertissement}
          onSoumettre={soumettreAvertissement}
        />
      </Modale>
    </div>
  );
}
