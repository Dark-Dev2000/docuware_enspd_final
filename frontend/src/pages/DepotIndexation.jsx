/* Page « Dépôt & Indexation » (Jalon 2) — TROIS onglets sous AppLayout :
 *
 *   1. « Importer un fichier » : POST /documents (multipart, onUploadProgress ->
 *      barre de progression %) ;
 *   2. « Scanner (OCR) » : 1 à 10 images — caméra INTÉGRÉE getUserMedia (lot 2,
 *      modale plein écran ScannerCam, caméra arrière, pages renumérotées) avec
 *      repli « Choisir des fichiers » (capture="environment" sur mobile),
 *      POST /ocr/scan -> 202 TRAITEMENT_OCR -> progression pilotée par
 *      useOcrStatus (2 s puis 5 s, stop sur PRET/ECHEC, timeout 5 min) ;
 *   3. « Créer un document » : Markdown -> aperçu rendu (marked + DOMPurify),
 *      POST /documents/create -> 201 avec version PDF générée.
 *
 * Formulaire d'indexation commun (FormulaireIndexation), validations client AVANT
 * envoi (taille ≤ 20 Mo, extension autorisée du type choisi, MIME image/*), erreurs
 * uniformes 413/415/404/403/422/SERVICE_INDISPONIBLE via libelleErreur, alerte
 * doublon distincte si alerte_doublon=true, feedback de statut selon le rôle.
 */

import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import DOMPurify from 'dompurify';
import { marked } from 'marked';

import Alerte from '../components/common/Alerte.jsx';
import BadgeStatut from '../components/documents/BadgeStatut.jsx';
import BarreProgression from '../components/documents/BarreProgression.jsx';
import FormulaireIndexation, {
  VALEURS_INITIALES,
} from '../components/documents/FormulaireIndexation.jsx';
import ScannerCam from '../components/documents/ScannerCam.jsx';
import useOcrStatus from '../hooks/useOcrStatus.js';
import useReferentiels from '../hooks/useReferentiels.js';
import { creer, deposer } from '../api/documents.js';
import { scanner as apiScanner } from '../api/ocr.js';
import { useAuth } from '../context/AuthContext.jsx';
import { libelleErreur, erreursChamps } from '../utils/erreurs.js';
import { diagnosticCamera, fusionnerPages } from '../utils/camera.js';
import {
  MAX_IMAGES_SCAN,
  acceptDepuisTypes,
  dateCourte,
  tailleLisible,
  validerFichier,
  validerImagesScan,
} from '../utils/documents.js';
import { lancerTelechargement, preparerApercu, mimeApercuRendu } from '../utils/telechargements.js';

const ONGLETS = [
  { cle: 'fichier', label: 'Importer un fichier' },
  { cle: 'scan', label: 'Scanner (OCR)' },
  { cle: 'creation', label: 'Créer un document' },
];

/* Validation des champs d'indexation communs, AVANT envoi (le back reste le
 * contrôle final : une 422 renvoie les erreurs champ par champ). */
function validerChampsIndexation(valeurs) {
  const erreurs = [];
  if (!String(valeurs.titre || '').trim()) {
    erreurs.push({ champ: 'titre', message: 'Le titre est requis.' });
  }
  if (!valeurs.id_type) {
    erreurs.push({ champ: 'id_type', message: 'Choisissez un type de document.' });
  }
  if (!valeurs.id_promotion) {
    erreurs.push({ champ: 'id_promotion', message: 'Choisissez une promotion.' });
  }
  if (!valeurs.id_module) {
    erreurs.push({ champ: 'id_module', message: 'Choisissez un module.' });
  }
  if (!valeurs.visibilite) {
    erreurs.push({ champ: 'visibilite', message: 'Choisissez une visibilité.' });
  }
  return erreurs;
}

export default function DepotIndexation() {
  const { role } = useAuth();
  const { referentiels, chargement: referentielsEnCours, erreur: erreurReferentiels, recharge } =
    useReferentiels();

  const [onglet, setOnglet] = useState('fichier');
  const [valeurs, setValeurs] = useState(VALEURS_INITIALES);
  const [erreursLocales, setErreursLocales] = useState([]); // [{champ, message}] client
  const [erreursBack, setErreursBack] = useState([]); // 422 details[] du back
  const [erreur, setErreur] = useState(null); // objet uniforme {status, code, message, details}
  const [envoiEnCours, setEnvoiEnCours] = useState(false);
  const [progressEnvoi, setProgressEnvoi] = useState(null); // % pendant l'upload
  const [resultat, setResultat] = useState(null); // DocumentDepotResponse (fichier / création)
  const [alerteDoublon, setAlerteDoublon] = useState(false);

  // --- onglet Scanner (OCR) --------------------------------------------------
  const [images, setImages] = useState([]);
  const [documentOcr, setDocumentOcr] = useState(null); // {document_id, titre}
  const ocr = useOcrStatus(documentOcr?.document_id ?? null);

  // Scanner caméra intégré (lot 2) : modale getUserMedia plein écran.
  const [scanneurOuvert, setScanneurOuvert] = useState(false);
  // Diagnostic caméra (contexte sécurisé + getUserMedia) : stable pour la session.
  const diagnosticCam = useMemo(
    () =>
      diagnosticCamera({
        fenetre: typeof window !== 'undefined' ? window : undefined,
        navigateur: typeof navigator !== 'undefined' ? navigator : undefined,
      }),
    []
  );
  // Object URLs des miniatures des images choisies : créés à chaque changement,
  // révoqués au nettoyage (aucune fuite mémoire).
  const [apercusImages, setApercusImages] = useState([]);
  useEffect(() => {
    const urls = images.map((fichier) => URL.createObjectURL(fichier));
    setApercusImages(urls);
    return () => urls.forEach((url) => URL.revokeObjectURL(url));
  }, [images]);

  // --- onglet Créer un document ----------------------------------------------
  const [contenuMarkdown, setContenuMarkdown] = useState('');
  const [messageFichier, setMessageFichier] = useState(null); // validation dès la sélection
  const htmlApercu = useMemo(() => {
    if (!contenuMarkdown.trim()) return '';
    return DOMPurify.sanitize(marked.parse(contenuMarkdown, { async: false }));
  }, [contenuMarkdown]);

  const [apercuCree, setApercuCree] = useState(null); // {url, mime, nomFichier} du PDF créé
  const [erreurApercu, setErreurApercu] = useState(null);

  const erreursChampsFusionnees = [...erreursLocales, ...erreursBack];

  const typeChoisi = (referentiels?.types_documents ?? []).find((t) => t.id === valeurs.id_type);
  const acceptFichier = acceptDepuisTypes(referentiels?.types_documents, valeurs.id_type);

  const reinitialiser = () => {
    setValeurs(VALEURS_INITIALES);
    setErreursLocales([]);
    setErreursBack([]);
    setErreur(null);
    setResultat(null);
    setAlerteDoublon(false);
    setProgressEnvoi(null);
    setImages([]);
    setDocumentOcr(null);
    setContenuMarkdown('');
    setApercuCree(null);
    setErreurApercu(null);
    setMessageFichier(null);
  };

  const changerOnglet = (cle) => {
    setOnglet(cle);
    // on garde l'indexation en cours ; on efface seulement le résultat/erreurs
    setResultat(null);
    setErreur(null);
    setAlerteDoublon(false);
    setErreursLocales([]);
    setErreursBack([]);
    setProgressEnvoi(null);
    setDocumentOcr(null);
    setApercuCree(null);
    setErreurApercu(null);
    setMessageFichier(null);
  };

  /** Vérifie l'indexation commune ; pose les erreurs locales et renvoie ok/non. */
  function verifierIndexation() {
    const erreurs = validerChampsIndexation(valeurs);
    setErreursLocales(erreurs);
    setErreursBack([]);
    setErreur(null);
    return erreurs.length === 0;
  }

  /** FormData multipart EXACT : fichier OU images + champs du formulaire. */
  function construireFormData(champFichier, fichiers) {
    const formData = new FormData();
    for (const fichier of fichiers) {
      formData.append(champFichier, fichier, fichier.name);
    }
    formData.append('titre', valeurs.titre.trim());
    if (valeurs.description.trim()) {
      formData.append('description', valeurs.description.trim());
    }
    formData.append('id_type', String(valeurs.id_type));
    formData.append('id_module', String(valeurs.id_module));
    formData.append('id_promotion', String(valeurs.id_promotion));
    if (valeurs.id_axe) {
      formData.append('id_axe', String(valeurs.id_axe));
    }
    formData.append('visibilite', valeurs.visibilite);
    if (valeurs.commentaire.trim()) {
      formData.append('commentaire', valeurs.commentaire.trim());
    }
    return formData;
  }

  /** Sélection du fichier : validation IMMÉDIATE (taille puis extension du type choisi). */
  function verifierFichierSelectionne(evenement) {
    const fichier = evenement.target.files?.[0];
    setMessageFichier(null);
    if (!fichier) return;
    const validation = validerFichier(fichier, typeChoisi?.extensions ?? []);
    if (!validation.ok) setMessageFichier(validation.message);
  }

  /* ---------------------------------------------------------------- onglet 1 */
  async function soumettreFichier(evenement) {
    evenement.preventDefault();
    const fichier = evenement.target.elements.fichier?.files?.[0];
    setAlerteDoublon(false);
    if (!fichier) {
      setErreur({
        status: 0, code: 'FICHIER_REQUIS',
        message: 'Sélectionnez un fichier à déposer.',
        details: {},
      });
      return;
    }
    if (!verifierIndexation()) return;
    // validation client (taille puis extension du type choisi) — sans doubler le serveur
    const validation = validerFichier(fichier, typeChoisi?.extensions ?? []);
    if (!validation.ok) {
      setErreur({ status: 0, code: 'VALIDATION_CLIENT', message: validation.message, details: {} });
      return;
    }
    setEnvoiEnCours(true);
    setProgressEnvoi(0);
    setResultat(null);
    setAlerteDoublon(false);
    try {
      const reponse = await deposer(
        construireFormData('fichier', [fichier]),
        (pourcentage) => setProgressEnvoi(pourcentage)
      );
      setResultat(reponse);
      setAlerteDoublon(Boolean(reponse.alerte_doublon));
      setValeurs(VALEURS_INITIALES);
      setErreursLocales([]);
    } catch (erreurApi) {
      setErreur(erreurApi); // objet uniforme {status, code, message, details}
      setErreursBack(erreursChamps(erreurApi)); // 422 champ par champ
    } finally {
      setEnvoiEnCours(false);
      setProgressEnvoi(null);
    }
  }

  /* ---------------------------------------------------------------- onglet 2 */
  async function soumettreScan(evenement) {
    evenement.preventDefault();
    setAlerteDoublon(false);
    if (!verifierIndexation()) return;
    const validation = validerImagesScan(images);
    if (!validation.ok) {
      setErreur({ status: 0, code: 'VALIDATION_CLIENT', message: validation.message, details: {} });
      return;
    }
    setEnvoiEnCours(true);
    setProgressEnvoi(0);
    setResultat(null);
    try {
      const reponse = await apiScanner(
        construireFormData('images', images),
        (pourcentage) => setProgressEnvoi(pourcentage)
      );
      // 202 : document créé côté back, statut TRAITEMENT_OCR -> écran de progression
      setDocumentOcr({ document_id: reponse.document_id, titre: valeurs.titre.trim() });
      setValeurs((precedentes) => ({ ...precedentes }));
      setImages([]);
      setErreursLocales([]);
    } catch (erreurApi) {
      setErreur(erreurApi);
      setErreursBack(erreursChamps(erreurApi));
    } finally {
      setEnvoiEnCours(false);
      setProgressEnvoi(null);
    }
  }

  /* ---------------------------------------------------------------- onglet 3 */
  async function soumettreCreation(evenement) {
    evenement.preventDefault();
    setAlerteDoublon(false);
    if (!verifierIndexation()) return;
    if (!contenuMarkdown.trim()) {
      setErreur({
        status: 0, code: 'CONTENU_REQUIS',
        message: 'Le contenu du document est requis (Markdown ou HTML).',
        details: {},
      });
      return;
    }
    setEnvoiEnCours(true);
    setResultat(null);
    try {
      // corps JSON EXACT de POST /documents/create (extra="forbid" côté back)
      const corps = {
        titre: valeurs.titre.trim(),
        contenu: contenuMarkdown,
        id_type: valeurs.id_type,
        id_module: valeurs.id_module,
        id_promotion: valeurs.id_promotion,
        visibilite: valeurs.visibilite,
      };
      if (valeurs.description.trim()) corps.description = valeurs.description.trim();
      if (valeurs.id_axe) corps.id_axe = valeurs.id_axe;
      if (valeurs.commentaire.trim()) corps.commentaire = valeurs.commentaire.trim();
      const reponse = await creer(corps); // 201 -> DocumentDepotResponse (PDF généré)
      setResultat(reponse);
      setAlerteDoublon(Boolean(reponse.alerte_doublon));
      setValeurs(VALEURS_INITIALES);
      setContenuMarkdown('');
      setErreursLocales([]);
    } catch (erreurApi) {
      setErreur(erreurApi);
      setErreursBack(erreursChamps(erreurApi));
    } finally {
      setEnvoiEnCours(false);
    }
  }

  /* Aperçu inline du PDF créé (POST /documents/create renvoie une version PDF). */
  async function ouvrirApercuCree(idVersion) {
    setErreurApercu(null);
    try {
      const apercu = await preparerApercu(idVersion);
      setApercuCree(apercu);
    } catch (erreurApi) {
      setErreurApercu(libelleErreur(erreurApi));
    }
  }

  const estEtudiant = role === 'ETUDIANT';

  if (referentielsEnCours) {
    return (
      <div className="mx-auto max-w-3xl" role="status" aria-live="polite">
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
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-800">Dépôt &amp; Indexation</h1>
        <p className="mt-1 text-sm text-slate-500">
          Importez un fichier, scannez un document papier (OCR) ou rédigez un document —
          tout est indexé par type, module, promotion et visibilité.
        </p>
      </div>

      {/* Onglets */}
      <div className="flex gap-1 rounded-xl border border-slate-200 bg-white p-1" role="tablist" aria-label="Mode de dépôt">
        {ONGLETS.map((entree) => (
          <button
            key={entree.cle}
            type="button"
            role="tab"
            aria-selected={onglet === entree.cle}
            onClick={() => changerOnglet(entree.cle)}
            className={`flex-1 rounded-lg px-3 py-2 text-sm font-semibold transition ${
              onglet === entree.cle
                ? 'bg-primaire text-white'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            {entree.label}
          </button>
        ))}
      </div>

      {/* Alerte doublon (non bloquante, distincte) */}
      {alerteDoublon ? (
        <Alerte type="info" titre="⚠ Document similaire détecté">
          Un document identique (même empreinte SHA-256) existe déjà dans la GED. Votre
          dépôt a bien été enregistré — vérifiez qu'il n'est pas redondant.
        </Alerte>
      ) : null}

      {/* Erreur uniforme (jamais de stack trace, jamais undefined) */}
      {erreur ? (
        <Alerte type="erreur" titre="Dépôt impossible">
          {libelleErreur(erreur)}
        </Alerte>
      ) : null}

      {/* Résultat de dépôt (fichier / création) */}
      {resultat ? (
        <div className="carte space-y-3 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="font-semibold text-slate-800">{resultat.titre}</p>
            <BadgeStatut statut={resultat.statut} />
          </div>
          {estEtudiant ? (
            <Alerte type="info" titre="Dépôt soumis">
              Dépôt soumis — en attente de validation par un modérateur.
            </Alerte>
          ) : (
            <Alerte type="succes" titre="Document publié">
              Votre document est publié avec le statut VALIDE — visible immédiatement dans
              l'Explorateur selon sa visibilité.
            </Alerte>
          )}
          <dl className="grid grid-cols-1 gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-slate-500">Type</dt>
              <dd className="font-medium text-slate-800">{resultat.type?.libelle}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Module</dt>
              <dd className="font-medium text-slate-800">{resultat.module?.code}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Promotion</dt>
              <dd className="font-medium text-slate-800">
                {resultat.promotion?.libelle} ({resultat.annee_academique})
              </dd>
            </div>
            <div>
              <dt className="text-slate-500">Taille</dt>
              <dd className="font-medium text-slate-800">
                {tailleLisible(resultat.version?.taille_octets)}
              </dd>
            </div>
            <div>
              <dt className="text-slate-500">Déposé le</dt>
              <dd className="font-medium text-slate-800">{dateCourte(resultat.date_depot)}</dd>
            </div>
          </dl>

          {/* PDF généré par POST /documents/create : aperçu + téléchargement */}
          {onglet === 'creation' && resultat.version?.id ? (
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className="btn-accent !w-auto"
                onClick={() => ouvrirApercuCree(resultat.version.id)}
              >
                Aperçu du PDF
              </button>
              <button
                type="button"
                className="rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-600 transition hover:bg-slate-50"
                onClick={() => lancerTelechargement(resultat.version.id)}
              >
                Télécharger
              </button>
            </div>
          ) : null}

          {erreurApercu ? (
            <Alerte type="erreur" titre="Aperçu indisponible">{erreurApercu}</Alerte>
          ) : null}

          {apercuCree ? (
            mimeApercuRendu(apercuCree.mime) ? (
              <iframe
                src={apercuCree.url}
                title={`Aperçu — ${resultat.titre}`}
                className="h-96 w-full rounded-lg border border-slate-200"
              />
            ) : (
              <Alerte type="info" titre="Aperçu non rendu">
                Ce format ne s'affiche pas dans le navigateur — utilisez « Télécharger ».
              </Alerte>
            )
          ) : null}

          <div className="flex flex-wrap gap-2 pt-1">
            <Link to="/explorateur" className="btn-primaire !w-auto">
              Voir dans l'Explorateur
            </Link>
            <button
              type="button"
              className="rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-600 transition hover:bg-slate-50"
              onClick={reinitialiser}
            >
              Nouveau dépôt
            </button>
          </div>
        </div>
      ) : null}

      {/* Écran de progression OCR (onglet scan après 202) */}
      {documentOcr && onglet === 'scan' ? (
        <div className="carte space-y-4 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="font-semibold text-slate-800">{documentOcr.titre}</p>
            <BadgeStatut statut={ocr.statut ?? 'TRAITEMENT_OCR'} progression={ocr.progression} />
          </div>

          {!ocr.fini ? (
            <>
              <BarreProgression
                valeur={ocr.progression}
                label={`Traitement OCR en cours… ${ocr.progression} %`}
              />
              <p className="text-xs text-slate-500">
                Les pages sont reconnues puis assemblées en un PDF recherchable. Vous pouvez
                quitter cette page : le traitement continue côté serveur.
              </p>
            </>
          ) : ocr.statut === 'PRET' ? (
            <Alerte type="succes" titre="Scan terminé">
              Votre document a été créé et est prêt. Rendez-vous dans l'Explorateur pour le
              consulter.
            </Alerte>
          ) : (
            <Alerte type="erreur" titre="Échec du traitement OCR">
              {ocr.messageErreur || 'Le traitement OCR a échoué — réessayez.'}
            </Alerte>
          )}

          {ocr.fini ? (
            <div className="flex flex-wrap gap-2">
              {ocr.statut === 'PRET' ? (
                <Link to="/explorateur" className="btn-primaire !w-auto">
                  Voir dans l'Explorateur
                </Link>
              ) : null}
              <button
                type="button"
                className="rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-600 transition hover:bg-slate-50"
                onClick={reinitialiser}
              >
                Scanner un autre document
              </button>
            </div>
          ) : null}
        </div>
      ) : null}

      {/* Formulaire + zone d'envoi de l'onglet actif */}
      {!(documentOcr && onglet === 'scan') ? (
        <form
          className="carte space-y-5 p-5"
          onSubmit={
            onglet === 'fichier'
              ? soumettreFichier
              : onglet === 'scan'
                ? soumettreScan
                : soumettreCreation
          }
        >
          {onglet === 'fichier' ? (
            <div>
              <label className="etiquette" htmlFor="fichier-depot">
                Fichier à déposer <span className="text-red-600">*</span>
              </label>
              <input
                id="fichier-depot"
                name="fichier"
                type="file"
                accept={acceptFichier}
                disabled={envoiEnCours}
                onChange={verifierFichierSelectionne}
                className="champ file:mr-3 file:rounded-md file:border-0 file:bg-primaire-pale file:px-3 file:py-1.5 file:text-sm file:font-semibold file:text-primaire"
              />
              <p className="mt-1 text-xs text-slate-500">
                20 Mo maximum
                {typeChoisi?.extensions?.length
                  ? ` — extensions autorisées pour « ${typeChoisi.libelle} » : ${typeChoisi.extensions.map((e) => `.${e}`).join(', ')}`
                  : ' — choisissez un type de document pour voir les extensions autorisées'}
                .
              </p>
              {messageFichier ? (
                <p className="mt-2 text-sm font-semibold text-red-600" role="alert">
                  {messageFichier}
                </p>
              ) : null}
            </div>
          ) : null}

          {onglet === 'scan' ? (
            <div>
              <span className="etiquette">
                Images à scanner <span className="text-red-600">*</span> (1 à {MAX_IMAGES_SCAN})
              </span>
              <div className="mt-2 flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={() => setScanneurOuvert(true)}
                  disabled={envoiEnCours}
                  className="btn-primaire !w-auto inline-flex items-center gap-2"
                >
                  <svg
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    className="h-4 w-4"
                    aria-hidden="true"
                  >
                    <path d="M3 8a2 2 0 0 1 2-2h2.2a2 2 0 0 0 1.7-.9l.6-1a1.6 1.6 0 0 1 1.4-.8h4.2a1.6 1.6 0 0 1 1.4.8l.6 1a2 2 0 0 0 1.7.9H19a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8Z" />
                    <circle cx="12" cy="12.5" r="3.5" />
                  </svg>
                  Prendre des photos
                </button>
                <span className="text-xs text-slate-500">ou</span>
                <label
                  htmlFor="images-scan"
                  className="cursor-pointer rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-600 transition hover:bg-slate-50"
                >
                  Choisir des fichiers
                </label>
                <input
                  id="images-scan"
                  name="images"
                  type="file"
                  accept="image/*"
                  capture="environment"
                  multiple
                  disabled={envoiEnCours}
                  onChange={(e) => setImages(Array.from(e.target.files ?? []))}
                  className="sr-only"
                />
              </div>
              <p className="mt-2 text-xs text-slate-500">
                Photographiez chaque page du document papier — la caméra s'ouvre dans
                l'application (caméra arrière par défaut, 10 pages maximum). En repli,
                « Choisir des fichiers » ouvre l'appareil photo du téléphone. Chaque image
                doit faire 20 Mo maximum — MIME image/*.
                {images.length ? ` ${images.length} image(s) prête(s) pour le scan.` : ''}
              </p>
              {diagnosticCam !== 'OK' ? (
                <div className="mt-3">
                  <Alerte
                    type="info"
                    titre={
                      diagnosticCam === 'HTTPS_REQUIS'
                        ? 'Caméra disponible uniquement en HTTPS'
                        : 'Caméra indisponible dans ce navigateur'
                    }
                  >
                    {diagnosticCam === 'HTTPS_REQUIS'
                      ? "Sur téléphone, ouvrez la GED via le lien HTTPS préparé pour la démo (harnais TLS) pour utiliser la caméra intégrée — ou utilisez « Choisir des fichiers »."
                      : "Ce navigateur n'expose pas d'API caméra (getUserMedia) — utilisez « Choisir des fichiers »."}
                  </Alerte>
                </div>
              ) : null}
              {images.length ? (
                <ul className="mt-3 flex flex-wrap gap-3" aria-label="Images choisies pour le scan">
                  {images.map((fichier, index) => (
                    <li key={`${fichier.name}-${index}`} className="relative">
                      <img
                        src={apercusImages[index]}
                        alt={`Page ${index + 1}`}
                        className="h-20 w-16 rounded-lg border border-slate-200 object-cover"
                      />
                      <button
                        type="button"
                        onClick={() => setImages(images.filter((_, j) => j !== index))}
                        aria-label={`Retirer la page ${index + 1}`}
                        className="absolute -right-2 -top-2 rounded-full bg-danger p-1 text-white shadow"
                      >
                        <svg
                          viewBox="0 0 20 20"
                          fill="currentColor"
                          className="h-3 w-3"
                          aria-hidden="true"
                        >
                          <path d="M4.3 4.3a1 1 0 0 1 1.4 0L10 8.6l4.3-4.3a1 1 0 1 1 1.4 1.4L11.4 10l4.3 4.3a1 1 0 0 1-1.4 1.4L10 11.4l-4.3 4.3a1 1 0 0 1-1.4-1.4L8.6 10 4.3 5.7a1 1 0 0 1 0-1.4Z" />
                        </svg>
                      </button>
                      <p
                        className="mt-1 max-w-[4rem] truncate text-[11px] font-medium text-slate-500"
                        title={fichier.name}
                      >
                        {index + 1}. {fichier.name}
                      </p>
                    </li>
                  ))}
                </ul>
              ) : null}
              <ScannerCam
                ouvert={scanneurOuvert}
                onFermer={() => setScanneurOuvert(false)}
                onCaptures={(captures) => setImages((precedentes) => fusionnerPages(precedentes, captures))}
              />
            </div>
          ) : null}

          {onglet === 'creation' ? (
            <div>
              <label className="etiquette" htmlFor="contenu-markdown">
                Contenu du document (Markdown ou HTML) <span className="text-red-600">*</span>
              </label>
              <textarea
                id="contenu-markdown"
                rows={10}
                className="champ font-mono text-[13px]"
                value={contenuMarkdown}
                onChange={(e) => setContenuMarkdown(e.target.value)}
                disabled={envoiEnCours}
                placeholder={'# Titre\n\n## Section 1\n\nParagraphes, **gras**, listes…'}
              />
              <p className="mt-1 text-xs text-slate-500">
                Le back génère un PDF A4 à partir de ce contenu (version v1 du document).
              </p>
              {htmlApercu ? (
                <div className="mt-3">
                  <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Aperçu rendu
                  </p>
                  <div
                    className="prose-sm max-h-72 overflow-auto rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm leading-relaxed [&_h1]:text-lg [&_h1]:font-bold [&_h2]:text-base [&_h2]:font-bold [&_h3]:font-semibold [&_li]:ml-4 [&_li]:list-disc [&_p]:my-2"
                    dangerouslySetInnerHTML={{ __html: htmlApercu }}
                  />
                </div>
              ) : null}
            </div>
          ) : null}

          <hr className="border-slate-200" />

          <FormulaireIndexation
            referentiels={referentiels}
            valeurs={valeurs}
            onChange={(suivantes) => setValeurs(suivantes)}
            erreursChamps={erreursChampsFusionnees}
            desactive={envoiEnCours}
          />

          {progressEnvoi !== null ? (
            <BarreProgression
              valeur={progressEnvoi}
              label={`Envoi en cours… ${progressEnvoi} %`}
            />
          ) : null}

          <button type="submit" className="btn-primaire" disabled={envoiEnCours}>
            {envoiEnCours
              ? 'Envoi en cours…'
              : onglet === 'fichier'
                ? 'Déposer le fichier'
                : onglet === 'scan'
                  ? 'Lancer le scan OCR'
                  : 'Créer le document'}
          </button>
        </form>
      ) : null}
    </div>
  );
}
