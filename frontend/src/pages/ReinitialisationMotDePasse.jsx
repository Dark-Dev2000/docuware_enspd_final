/* Écran de réinitialisation du mot de passe (M5c, revue 2026-12-24).
 *
 * Le backend envoie un lien du type
 *   {EMAIL_RESET_BASE_URL}?token=<jeton>   (défaut back : http://localhost:5173/reinitialisation)
 * Cette page lit le paramètre `token` de l'URL et appelle
 * POST /api/auth/reinitialisation-mot-de-passe avec le corps EXACT
 * {token, nouveau_mot_de_passe} (jeton valable 30 minutes).
 *
 * Effets de sécurité côté back : le mot de passe est rehaché (Argon2id) et toute
 * session déjà émise est invalidée (refresh_jti_courant = null).
 *
 * Gestion d'erreurs uniformes obligatoire :
 *  - 401 TOKEN_EXPIRE / TOKEN_INVALIDE : libellé dédié + possibilité de coller
 *    manuellement le jeton reçu par e-mail ;
 *  - backend indisponible : « Service indisponible, réessayez » ;
 *  - jamais undefined ni [object Object].
 */

import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { reinitialiserMotDePasse } from '../api/auth.js';
import Alerte from '../components/common/Alerte.jsx';
import Logo from '../components/common/Logo.jsx';
import { libelleErreur } from '../utils/erreurs.js';

export default function ReinitialisationMotDePasse() {
  const [params] = useSearchParams();
  const jetonUrl = params.get('token') || '';

  const [jetonManuel, setJetonManuel] = useState('');
  const [motDePasse, setMotDePasse] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [erreursChamps, setErreursChamps] = useState({});
  const [succes, setSucces] = useState('');
  const [erreur, setErreur] = useState('');
  const [enCours, setEnCours] = useState(false);

  const jetonActif = (jetonUrl || jetonManuel).trim();

  async function soumettre(evenement) {
    evenement.preventDefault();
    setSucces('');
    setErreur('');
    const champs = {};
    if (motDePasse.length < 8) {
      champs.motDePasse = 'Mot de passe : 8 caractères minimum.';
    }
    if (confirmation !== motDePasse) {
      champs.confirmation = 'La confirmation ne correspond pas au mot de passe saisi.';
    }
    if (!jetonActif) {
      setErreur('Aucun jeton de réinitialisation fourni. Ouvrez le lien reçu par e-mail ou collez le jeton ci-dessous.');
    }
    if (Object.keys(champs).length > 0) {
      setErreursChamps(champs);
      return;
    }
    setErreursChamps({});
    setEnCours(true);
    try {
      const reponse = await reinitialiserMotDePasse({
        token: jetonActif,
        nouveau_mot_de_passe: motDePasse,
      });
      setSucces(reponse?.message || 'Votre mot de passe a été réinitialisé. Vous pouvez vous connecter.');
      setMotDePasse('');
      setConfirmation('');
    } catch (erreurApi) {
      setErreur(libelleErreur(erreurApi));
    } finally {
      setEnCours(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-primaire-profond px-4 py-8">
      <div className="mb-6 flex justify-center">
        <Logo variante="clair" taille="lg" />
      </div>

      <div className="carte w-full max-w-md p-5 sm:p-7">
        <h1 className="text-lg font-bold text-slate-800">Choisir un nouveau mot de passe</h1>
        <p className="mt-1 text-sm text-slate-500">
          Ce lien sécurisé vous permet de définir un nouveau mot de passe. Il est valable
          30 minutes après la demande.
        </p>

        {succes ? (
          <div className="mt-4 space-y-4">
            <Alerte type="succes" titre="Mot de passe réinitialisé">
              <p>{succes}</p>
              <p className="mt-1 text-xs">
                Pour votre sécurité, toutes vos sessions précédentes ont été fermées.
              </p>
            </Alerte>
            <Link to="/connexion" className="btn-primaire">
              Se connecter maintenant
            </Link>
          </div>
        ) : (
          <form className="mt-4 space-y-4" onSubmit={soumettre} noValidate>
            {erreur ? (
              <Alerte type="erreur" titre="Impossible de continuer">
                <p>{erreur}</p>
              </Alerte>
            ) : null}
            <div>
              <label className="etiquette" htmlFor="mdp-reinit">
                Nouveau mot de passe
              </label>
              <input
                id="mdp-reinit"
                type="password"
                className={`champ ${erreursChamps.motDePasse ? 'champ-erreur' : ''}`}
                value={motDePasse}
                onChange={(e) => setMotDePasse(e.target.value)}
                autoComplete="new-password"
                aria-describedby="aide-mdp-reinit"
              />
              <p id="aide-mdp-reinit" className="mt-1 text-xs text-slate-500">
                8 caractères minimum.
              </p>
              {erreursChamps.motDePasse ? (
                <p className="mt-1 text-xs font-medium text-red-600" role="alert">
                  {erreursChamps.motDePasse}
                </p>
              ) : null}
            </div>
            <div>
              <label className="etiquette" htmlFor="mdp-reinit-confirmation">
                Confirmer le nouveau mot de passe
              </label>
              <input
                id="mdp-reinit-confirmation"
                type="password"
                className={`champ ${erreursChamps.confirmation ? 'champ-erreur' : ''}`}
                value={confirmation}
                onChange={(e) => setConfirmation(e.target.value)}
                autoComplete="new-password"
              />
              {erreursChamps.confirmation ? (
                <p className="mt-1 text-xs font-medium text-red-600" role="alert">
                  {erreursChamps.confirmation}
                </p>
              ) : null}
            </div>
            <button type="submit" className="btn-primaire" disabled={enCours}>
              {enCours ? 'Réinitialisation en cours…' : 'Réinitialiser mon mot de passe'}
            </button>
            <div>
              <label className="etiquette" htmlFor="jeton-reinit">
                Jeton de réinitialisation (collez ici si le lien a expiré)
              </label>
              <input
                id="jeton-reinit"
                className="champ text-xs"
                value={jetonManuel}
                onChange={(e) => setJetonManuel(e.target.value)}
                placeholder="Jeton figurant dans l'e-mail reçu"
                autoComplete="off"
                spellCheck={false}
              />
            </div>
            <p className="text-center text-xs text-slate-500">
              <Link
                to="/connexion"
                className="font-semibold text-amber-800 underline-offset-2 hover:underline"
              >
                Retour à la connexion
              </Link>
            </p>
          </form>
        )}
      </div>

      <p className="mt-5 text-center text-xs text-sur-primaire/70">
        GED ENSPD — École Nationale Supérieure Polytechnique de Douala, Université de Douala
      </p>
    </div>
  );
}
