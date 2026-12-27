/* Page « Connexion » (contrat ARCHITECTURE.md section 7) :
 * - 2 onglets publics : Connexion / Inscription ;
 * - à l'inscription, 2 profils publics uniquement : Étudiant / Enseignant
 *   (jamais « Modérateur » — rôle attribué par l'administration) ;
 * - validation client des regex matricules ENSPD (section 4.1) ;
 * - B3 (revue 2026-12-24) : l'inscription ÉTUDIANT exige la promotion et le
 *   département (selects alimentés par la route PUBLIQUE /referentiels/inscription) —
 *   une annonce ciblée n'a sinon aucun destinataire ; l'Enseignant reste sans promotion ;
 * - gestion des erreurs uniformes {"code","message","details"} avec libellés UI dédiés :
 *   422 matricule invalide / champ requis, 409 doublon, 403 e-mail non vérifié,
 *   401 identifiants, réseau indisponible. Jamais undefined, [object Object] ni stack trace.
 */

import { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import {
  motDePasseOublie,
  register as apiRegister,
  referentielsInscription,
  renvoyerLienVerification,
} from '../api/auth.js';
import Alerte from '../components/common/Alerte.jsx';
import Logo from '../components/common/Logo.jsx';
import { useAuth } from '../context/AuthContext.jsx';
import {
  AIDE_MATRICULE,
  PROFILS,
  REGEX_EMAIL,
  normaliserMatricule,
  validerMatricule,
  validerRattachementEtudiant,
} from '../utils/matricules.js';
import {
  estErreurDoublon,
  estErreurEmailNonVerifie,
  libelleErreur,
} from '../utils/erreurs.js';

const LIBELLES_PROFILES = {
  ETUDIANT: 'Étudiant',
  ENSEIGNANT: 'Enseignant',
};

const ICONE_ETUDIANT = (
  <svg viewBox="0 0 24 24" className="h-5 w-5" fill="currentColor" aria-hidden="true">
    <path d="M12 3 1.5 8.25 12 13.5l8.25-4.125v5.625h2.25V8.25L12 3Zm-6.75 9.72v3.53c0 1.55 3.02 2.81 6.75 2.81s6.75-1.26 6.75-2.81v-3.53L12 16.2l-6.75-3.48Z" />
  </svg>
);

const ICONE_ENSEIGNANT = (
  <svg viewBox="0 0 24 24" className="h-5 w-5" fill="currentColor" aria-hidden="true">
    <path d="M6 3.75c-1.86 0-3.75.94-3.75 2.81v12c0 1.87 1.89 2.81 3.75 2.81h14.25v-2.25H6.09c-.94 0-1.84-.35-1.84-1.12s.9-1.12 1.84-1.12h14.16v-13.2H6V3.75Z" />
  </svg>
);

export default function Connexion() {
  const navigate = useNavigate();
  const { connexion } = useAuth();
  const [params] = useSearchParams();
  const sessionExpiree = params.get('session') === 'expiree';

  // Onglets : mode (Connexion / Inscription / Oubli M5c) puis profil d'inscription
  const [mode, setMode] = useState('connexion');
  const [profil, setProfil] = useState(PROFILS.ETUDIANT);

  const [matricule, setMatricule] = useState('');
  const [email, setEmail] = useState('');
  const [nom, setNom] = useState('');
  const [prenom, setPrenom] = useState('');
  const [motDePasse, setMotDePasse] = useState('');
  // M5c : e-mail du formulaire « mot de passe oublié » + retour générique
  const [emailOubli, setEmailOubli] = useState('');
  const [messageOubli, setMessageOubli] = useState(null); // {type:'succes'|'erreur', texte}
  // M5b : renvoi du lien de vérification depuis l'erreur 403 EMAIL_NON_VERIFIE
  const [messageRenvoi, setMessageRenvoi] = useState(null); // {type, texte}
  // B3 : rattachement promotion + département (obligatoire pour le profil Étudiant)
  const [referentielsInscriptionDonnees, setReferentielsInscriptionDonnees] = useState(null);
  const [idPromotion, setIdPromotion] = useState('');
  const [idDepartement, setIdDepartement] = useState('');

  useEffect(() => {
    // Route PUBLIQUE du back (B3) : le formulaire d'inscription n'est pas authentifié.
    referentielsInscription()
      .then(setReferentielsInscriptionDonnees)
      .catch(() => setReferentielsInscriptionDonnees(null)); // selects vides : le back revalide
  }, []);

  const [erreursChamps, setErreursChamps] = useState({});
  const [erreurGlobale, setErreurGlobale] = useState(null); // {libelle, doublon, emailNonVerifie}
  const [succesInscription, setSuccesInscription] = useState(null); // {role, message}
  const [enCours, setEnCours] = useState(false);

  const reinitialiserMessages = () => {
    setErreursChamps({});
    setErreurGlobale(null);
    setMessageOubli(null);
    setMessageRenvoi(null);
  };

  const changerMode = (nouveauMode) => {
    setMode(nouveauMode);
    reinitialiserMessages();
  };

  /* M5c : demande de réinitialisation (réponse générique du back, aucun indice) */
  async function soumettreOubli(evenement) {
    evenement.preventDefault();
    setMessageOubli(null);
    const adresse = emailOubli.trim().toLowerCase();
    if (!adresse || !REGEX_EMAIL.test(adresse)) {
      setMessageOubli({ type: 'erreur', texte: "Adresse e-mail invalide (ex. prenom.nom@gmail.com)." });
      return;
    }
    setEnCours(true);
    try {
      const retour = await motDePasseOublie(adresse);
      setMessageOubli({
        type: 'succes',
        texte: retour?.message ??
          'Si cette adresse correspond à un compte actif, un lien de réinitialisation vient de partir.',
      });
      setEmailOubli('');
    } catch (erreurApi) {
      setMessageOubli({ type: 'erreur', texte: libelleErreur(erreurApi) });
    } finally {
      setEnCours(false);
    }
  }

  /* M5b : renvoi du lien de vérification (depuis l'erreur 403 EMAIL_NON_VERIFIE) */
  async function renvoyerLien() {
    const matriculeNormalise = normaliserMatricule(matricule);
    if (!matriculeNormalise) {
      setMessageRenvoi({ type: 'erreur', texte: 'Saisissez votre matricule puis réessayez.' });
      return;
    }
    setMessageRenvoi(null);
    setEnCours(true);
    try {
      const retour = await renvoyerLienVerification(matriculeNormalise);
      setMessageRenvoi({
        type: 'succes',
        texte: retour?.message ?? 'Si votre compte est en attente, un nouveau lien vient de partir.',
      });
    } catch (erreurApi) {
      setMessageRenvoi({ type: 'erreur', texte: libelleErreur(erreurApi) });
    } finally {
      setEnCours(false);
    }
  }

  const changerProfil = (nouveauProfil) => {
    setProfil(nouveauProfil);
    setMatricule('');
    reinitialiserMessages();
  };

  /* ----------------------------- Connexion ----------------------------- */
  async function soumettreConnexion(evenement) {
    evenement.preventDefault();
    reinitialiserMessages();
    const matriculeNormalise = normaliserMatricule(matricule);
    const champs = {};
    if (!matriculeNormalise) champs.matricule = 'Le matricule est obligatoire.';
    if (!motDePasse) champs.motDePasse = 'Le mot de passe est obligatoire.';
    if (Object.keys(champs).length > 0) {
      setErreursChamps(champs);
      return;
    }
    setEnCours(true);
    try {
      await connexion({ matricule: matriculeNormalise, mot_de_passe: motDePasse });
      navigate('/', { replace: true });
    } catch (erreur) {
      setErreurGlobale({
        libelle: libelleErreur(erreur),
        doublon: false,
        emailNonVerifie: estErreurEmailNonVerifie(erreur),
      });
    } finally {
      setEnCours(false);
    }
  }

  /* ---------------------------- Inscription ---------------------------- */
  async function soumettreInscription(evenement) {
    evenement.preventDefault();
    reinitialiserMessages();
    const matriculeNormalise = normaliserMatricule(matricule);
    const champs = {};

    const erreurMatricule = validerMatricule(matriculeNormalise, profil);
    if (erreurMatricule) champs.matricule = erreurMatricule;

    if (!email.trim()) {
      champs.email = "L'adresse e-mail est obligatoire.";
    } else if (!REGEX_EMAIL.test(email.trim())) {
      champs.email = "Adresse e-mail invalide (ex. prenom.nom@gmail.com).";
    }
    if (!nom.trim()) champs.nom = 'Le nom est obligatoire.';
    if (!prenom.trim()) champs.prenom = 'Le prénom est obligatoire.';
    if (motDePasse.length < 8) {
      champs.motDePasse = 'Mot de passe : 8 caractères minimum.';
    }
    // B3 : promotion + département OBLIGATOIRES pour un compte Étudiant
    if (profil === PROFILS.ETUDIANT) {
      const erreurRattachement = validerRattachementEtudiant(
        idPromotion === '' ? null : Number(idPromotion),
        idDepartement === '' ? null : Number(idDepartement),
      );
      if (erreurRattachement) {
        champs.rattachement = erreurRattachement;
      }
    }

    if (Object.keys(champs).length > 0) {
      setErreursChamps(champs);
      if (champs.matricule) {
        setErreurGlobale({ libelle: champs.matricule, doublon: false, emailNonVerifie: false });
      }
      return;
    }

    setEnCours(true);
    try {
      // B3 : le payload étudiant porte id_promotion + id_departement (contrôle back 422) ;
      // le payload enseignant reste {matricule, email, nom, prenom, mot_de_passe}.
      const payload = {
        matricule: matriculeNormalise,
        email: email.trim().toLowerCase(),
        nom: nom.trim(),
        prenom: prenom.trim(),
        mot_de_passe: motDePasse,
      };
      if (profil === PROFILS.ETUDIANT) {
        payload.id_promotion = Number(idPromotion);
        payload.id_departement = Number(idDepartement);
      }
      const utilisateurCree = await apiRegister(payload);
      setSuccesInscription({
        role: utilisateurCree?.role ?? profil,
        message:
          'Compte créé avec succès. Un e-mail de vérification vous a été envoyé : ouvrez le lien reçu pour activer votre compte (en local sans SMTP configuré, le lien complet s\'affiche dans les logs du backend — logs/uvicorn.log avec lancer_local.sh).',
      });
    } catch (erreur) {
      // Erreur uniforme {status, code, message, details} déjà normalisée par client.js
      setErreurGlobale({
        libelle: libelleErreur(erreur),
        doublon: estErreurDoublon(erreur),
        emailNonVerifie: estErreurEmailNonVerifie(erreur),
      });
    } finally {
      setEnCours(false);
    }
  }

  const champClasse = (nomChamp) =>
    erreursChamps[nomChamp] ? 'champ champ-erreur' : 'champ';

  function ChampErreur({ nomChamp }) {
    if (!erreursChamps[nomChamp]) return null;
    return (
      <p className="mt-1 text-xs font-medium text-red-600" role="alert">
        {erreursChamps[nomChamp]}
      </p>
    );
  }

  /* ------------------------------ Rendus ------------------------------ */
  return (
    /* REFONTE 2 : fond ambiant « académie » — dérive lente de radiaux bleu/or
       sur la base marine (boucle sans couture 22 s, figée par les gardes
       « réduire les animations »). Le texte blanc reste à 18,6:1 sur la
       marine profonde. */
    <div className="fond-uv flex min-h-screen flex-col items-center justify-center bg-primaire-profond px-4 py-8">
      <div className="mb-6 flex justify-center">
        <Logo variante="clair" taille="lg" revele />
      </div>

      {/* Bandeau or académique en tête de carte (l'or sur marine : 7,4:1). */}
      <div className="carte relative w-full max-w-md overflow-hidden p-5 sm:p-7">
        <div className="absolute inset-x-0 top-0 h-1 bg-accent" aria-hidden="true" />
        {sessionExpiree ? (
          <div className="mb-4">
            <Alerte type="info">Session expirée ou invalide — reconnectez-vous.</Alerte>
          </div>
        ) : null}

        {succesInscription ? (
          <div className="space-y-4">
            <Alerte type="succes" titre="Inscription enregistrée">
              <p>{succesInscription.message}</p>
              <p className="mt-2">
                Profil détecté via le matricule :{' '}
                <strong>{LIBELLES_PROFILES[succesInscription.role] ?? succesInscription.role}</strong>.
              </p>
            </Alerte>
            <Link to="/verification" className="btn-accent">
              J'ai reçu le lien — vérifier mon e-mail
            </Link>
            <button
              type="button"
              className="btn-primaire"
              onClick={() => {
                setSuccesInscription(null);
                changerMode('connexion');
              }}
            >
              Ce compte existe déjà ? Se connecter
            </button>
          </div>
        ) : (
          <>
            {/* Onglets Connexion / Inscription */}
            <div className="grid grid-cols-2 gap-1 rounded-lg bg-slate-100 p-1" role="tablist">
              {[
                ['connexion', 'Connexion'],
                ['inscription', 'Inscription'],
              ].map(([valeur, libelle]) => (
                <button
                  key={valeur}
                  type="button"
                  role="tab"
                  aria-selected={mode === valeur}
                  onClick={() => changerMode(valeur)}
                  className={`rounded-md px-3 py-2 text-sm font-semibold transition ${
                    mode === valeur ? 'bg-white text-primaire shadow-sm' : 'text-slate-500 hover:text-primaire'
                  }`}
                >
                  {libelle}
                </button>
              ))}
            </div>

            {mode === 'inscription' ? (
              /* Profils publics : Étudiant / Enseignant uniquement (section 4.1) */
              <div className="mt-4 grid grid-cols-2 gap-2" role="tablist" aria-label="Profil d'inscription">
                {[
                  [PROFILS.ETUDIANT, 'Étudiant', ICONE_ETUDIANT],
                  [PROFILS.ENSEIGNANT, 'Enseignant', ICONE_ENSEIGNANT],
                ].map(([valeur, libelle, icone]) => (
                  <button
                    key={valeur}
                    type="button"
                    role="tab"
                    aria-selected={profil === valeur}
                    onClick={() => changerProfil(valeur)}
                    className={`flex items-center justify-center gap-2 rounded-lg border px-3 py-2.5 text-sm font-semibold transition ${
                      profil === valeur
                        ? 'border-accent bg-accent-pale text-amber-800'
                        : 'border-slate-300 bg-white text-slate-600 hover:border-primaire'
                    }`}
                  >
                    {icone}
                    {libelle}
                  </button>
                ))}
              </div>
            ) : null}

            <h1 className="mt-5 font-display text-xl font-bold text-slate-800">
              {mode === 'connexion'
                ? 'Accédez à votre espace documentaire'
                : `Inscription — profil ${LIBELLES_PROFILES[profil]}`}
            </h1>

            {erreurGlobale ? (
              <div className="mt-3">
                <Alerte type="erreur" titre="Impossible de continuer">
                  <p>{erreurGlobale.libelle}</p>
                  {erreurGlobale.doublon ? (
                    <button
                      type="button"
                      className="mt-2 inline-flex rounded-lg bg-primaire px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-primaire-clair"
                      onClick={() => changerMode('connexion')}
                    >
                      Ce compte existe déjà ? Se connecter
                    </button>
                  ) : null}
                  {erreurGlobale.emailNonVerifie ? (
                    <div className="mt-2 space-y-2">
                      <Link
                        to="/verification"
                        className="inline-flex rounded-lg bg-accent px-3 py-1.5 text-xs font-semibold text-sur-accent transition hover:bg-accent-clair"
                      >
                        Aller à l'écran de vérification
                      </Link>
                      <div>
                        <button
                          type="button"
                          className="text-xs font-semibold text-amber-800 underline-offset-2 hover:underline"
                          onClick={renvoyerLien}
                        >
                          Renvoyer le lien de vérification
                        </button>
                        {messageRenvoi ? (
                          <p
                            role="status"
                            className={`mt-1 text-xs ${messageRenvoi.type === 'succes' ? 'text-amber-800' : 'text-red-600'}`}
                          >
                            {messageRenvoi.texte}
                          </p>
                        ) : null}
                      </div>
                    </div>
                  ) : null}
                </Alerte>
              </div>
            ) : null}

            {mode === 'oubli' ? (
              /* M5c : formulaire « mot de passe oublié » — réponse toujours générique */
              <form className="mt-4 space-y-4" onSubmit={soumettreOubli} noValidate>
                <h1 className="font-display text-xl font-bold text-slate-800">Mot de passe oublié</h1>
                {messageOubli ? (
                  <Alerte type={messageOubli.type === 'succes' ? 'succes' : 'erreur'}>
                    {messageOubli.texte}
                  </Alerte>
                ) : null}
                <div>
                  <label className="etiquette" htmlFor="email-oubli">
                    Adresse e-mail
                  </label>
                  <input
                    id="email-oubli"
                    type="email"
                    className="champ"
                    value={emailOubli}
                    onChange={(e) => setEmailOubli(e.target.value)}
                    placeholder="prenom.nom@gmail.com"
                    autoComplete="email"
                  />
                </div>
                <button type="submit" className="btn-primaire" disabled={enCours}>
                  {enCours ? 'Envoi en cours…' : 'Envoyer le lien de réinitialisation'}
                </button>
                <p className="text-center text-xs text-slate-500">
                  <button
                    type="button"
                    className="font-semibold text-amber-800 underline-offset-2 hover:underline"
                    onClick={() => changerMode('connexion')}
                  >
                    Retour à la connexion
                  </button>
                </p>
              </form>
            ) : mode === 'connexion' ? (
              <form className="mt-4 space-y-4" onSubmit={soumettreConnexion} noValidate>
                <div>
                  <label className="etiquette" htmlFor="matricule-connexion">
                    Matricule
                  </label>
                  <input
                    id="matricule-connexion"
                    className={champClasse('matricule')}
                    value={matricule}
                    onChange={(e) => setMatricule(e.target.value)}
                    placeholder="24G00333, G133656 ou 1234567"
                    autoComplete="username"
                    autoCapitalize="characters"
                  />
                  <ChampErreur nomChamp="matricule" />
                </div>
                <div>
                  <label className="etiquette" htmlFor="motdepasse-connexion">
                    Mot de passe
                  </label>
                  <input
                    id="motdepasse-connexion"
                    type="password"
                    className={champClasse('motDePasse')}
                    value={motDePasse}
                    onChange={(e) => setMotDePasse(e.target.value)}
                    autoComplete="current-password"
                  />
                  <ChampErreur nomChamp="motDePasse" />
                </div>
                <button type="submit" className="btn-primaire" disabled={enCours}>
                  {enCours ? 'Connexion en cours…' : 'Se connecter'}
                </button>
                {/* M5c : mot de passe oublié */}
                <p className="text-center text-xs text-slate-500">
                  <button
                    type="button"
                    className="font-semibold text-amber-800 underline-offset-2 hover:underline"
                    onClick={() => changerMode('oubli')}
                  >
                    Mot de passe oublié ?
                  </button>
                </p>
                <p className="text-center text-xs text-slate-500">
                  Pas encore de compte ?{' '}
                  <button
                    type="button"
                    className="font-semibold text-amber-800 underline-offset-2 hover:underline"
                    onClick={() => changerMode('inscription')}
                  >
                    Créer un compte
                  </button>
                </p>
              </form>
            ) : (
              <form className="mt-4 space-y-4" onSubmit={soumettreInscription} noValidate>
                <div>
                  <label className="etiquette" htmlFor="matricule-inscription">
                    Matricule
                  </label>
                  <input
                    id="matricule-inscription"
                    className={champClasse('matricule')}
                    value={matricule}
                    onChange={(e) => setMatricule(e.target.value)}
                    placeholder={profil === PROFILS.ETUDIANT ? '24G00333' : 'G133656 ou 1234567'}
                    autoComplete="off"
                    autoCapitalize="characters"
                    aria-describedby="aide-matricule"
                  />
                  <p id="aide-matricule" className="mt-1 text-xs text-slate-500">
                    {AIDE_MATRICULE[profil]}
                  </p>
                  <ChampErreur nomChamp="matricule" />
                </div>
                <div>
                  <label className="etiquette" htmlFor="email-inscription">
                    Adresse e-mail
                  </label>
                  <input
                    id="email-inscription"
                    type="email"
                    className={champClasse('email')}
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="prenom.nom@gmail.com"
                    autoComplete="email"
                  />
                  <ChampErreur nomChamp="email" />
                </div>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div>
                    <label className="etiquette" htmlFor="nom-inscription">
                      Nom
                    </label>
                    <input
                      id="nom-inscription"
                      className={champClasse('nom')}
                      value={nom}
                      onChange={(e) => setNom(e.target.value)}
                      autoComplete="family-name"
                    />
                    <ChampErreur nomChamp="nom" />
                  </div>
                  <div>
                    <label className="etiquette" htmlFor="prenom-inscription">
                      Prénom
                    </label>
                    <input
                      id="prenom-inscription"
                      className={champClasse('prenom')}
                      value={prenom}
                      onChange={(e) => setPrenom(e.target.value)}
                      autoComplete="given-name"
                    />
                    <ChampErreur nomChamp="prenom" />
                  </div>
                </div>
                <div className={profil === PROFILS.ETUDIANT ? 'grid gap-3 sm:grid-cols-2' : 'hidden'}>
                  <div>
                    <label className="etiquette" htmlFor="promotion-inscription">
                      Promotion <span className="text-red-600">*</span>
                    </label>
                    <select
                      id="promotion-inscription"
                      className={champClasse('rattachement')}
                      value={idPromotion}
                      onChange={(e) => setIdPromotion(e.target.value)}
                    >
                      <option value="">— Choisir la promotion —</option>
                      {(referentielsInscriptionDonnees?.promotions ?? []).map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.libelle} ({p.code})
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="etiquette" htmlFor="departement-inscription">
                      Département <span className="text-red-600">*</span>
                    </label>
                    <select
                      id="departement-inscription"
                      className={champClasse('rattachement')}
                      value={idDepartement}
                      onChange={(e) => setIdDepartement(e.target.value)}
                    >
                      <option value="">— Choisir le département —</option>
                      {(referentielsInscriptionDonnees?.departements ?? []).map((d) => (
                        <option key={d.id} value={d.id}>
                          {d.nom} ({d.code})
                        </option>
                      ))}
                    </select>
                    <ChampErreur nomChamp="rattachement" />
                  </div>
                </div>
                <div>
                  <label className="etiquette" htmlFor="motdepasse-inscription">
                    Mot de passe
                  </label>
                  <input
                    id="motdepasse-inscription"
                    type="password"
                    className={champClasse('motDePasse')}
                    value={motDePasse}
                    onChange={(e) => setMotDePasse(e.target.value)}
                    autoComplete="new-password"
                    aria-describedby="aide-motdepasse"
                  />
                  <p id="aide-motdepasse" className="mt-1 text-xs text-slate-500">
                    8 caractères minimum.
                  </p>
                  <ChampErreur nomChamp="motDePasse" />
                </div>
                <button type="submit" className="btn-accent" disabled={enCours}>
                  {enCours ? 'Inscription en cours…' : 'Créer mon compte'}
                </button>
                <p className="text-center text-xs text-slate-500">
                  Le profil est détecté automatiquement via le matricule. Pour un compte Étudiant,
                  la promotion et le département sont obligatoires (annonces ciblées). Le rôle
                  « Modérateur » est attribué par l'administration, jamais à l'inscription.
                </p>
                <p className="text-center text-xs text-slate-500">
                  Déjà inscrit ?{' '}
                  <button
                    type="button"
                    className="font-semibold text-amber-800 underline-offset-2 hover:underline"
                    onClick={() => changerMode('connexion')}
                  >
                    Se connecter
                  </button>
                </p>
              </form>
            )}
          </>
        )}
      </div>

      <p className="mt-5 text-center text-xs text-sur-primaire/70">
        GED ENSPD — École Nationale Supérieure Polytechnique de Douala, Université de Douala
      </p>
    </div>
  );
}
