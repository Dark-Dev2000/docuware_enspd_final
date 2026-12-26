/* Écran de vérification de l'adresse e-mail.
 *
 * Le backend envoie un lien du type
 *   {EMAIL_VERIFY_BASE_URL}?token=<jeton>   (défaut back : http://localhost:5173/verification)
 * Cette page lit le paramètre `token` de l'URL et appelle POST /api/auth/verify-email
 * avec le corps EXACT {token} (contrat section 6).
 *
 * Gestion d'erreurs uniformes obligatoire :
 *  - 401 TOKEN_EXPIRE / TOKEN_INVALIDE : message dédié (jamais de 200 silencieux),
 *    avec possibilité de coller manuellement le jeton reçu par e-mail ;
 *  - backend indisponible : « Service indisponible, réessayez » ;
 *  - jamais undefined ni [object Object].
 */

import { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { verifyEmail } from '../api/auth.js';
import Alerte from '../components/common/Alerte.jsx';
import EcranChargement from '../components/common/EcranChargement.jsx';
import Logo from '../components/common/Logo.jsx';
import { libelleErreur } from '../utils/erreurs.js';

export default function VerificationEmail() {
  const [params] = useSearchParams();
  const jetonUrl = params.get('token') || '';

  const [statut, setStatut] = useState(jetonUrl ? 'en_cours' : 'saisie'); // en_cours | succes | echec | saisie
  const [message, setMessage] = useState('');
  const [codeErreur, setCodeErreur] = useState('');
  const [jetonManuel, setJetonManuel] = useState('');
  const [enCours, setEnCours] = useState(false);
  const dejaLance = useRef(false);

  async function verifier(jeton) {
    const jetonPropre = (jeton || '').trim();
    if (!jetonPropre) {
      setStatut('echec');
      setMessage('Aucun jeton de vérification fourni. Collez le jeton reçu par e-mail.');
      return;
    }
    setEnCours(true);
    try {
      const reponse = await verifyEmail(jetonPropre); // corps {token}
      setStatut('succes');
      setCodeErreur('');
      setMessage(
        reponse?.message || 'Adresse e-mail vérifiée : votre compte est désormais actif.'
      );
    } catch (erreur) {
      setStatut('echec');
      setCodeErreur(typeof erreur?.code === 'string' ? erreur.code : '');
      setMessage(libelleErreur(erreur)); // libellé dédié si TOKEN_EXPIRE / TOKEN_INVALIDE
    } finally {
      setEnCours(false);
    }
  }

  useEffect(() => {
    if (jetonUrl && !dejaLance.current) {
      dejaLance.current = true; // évite le double appel en StrictMode
      verifier(jetonUrl);
    }
  }, [jetonUrl]);

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-primaire-profond px-4 py-8">
      <div className="mb-6 flex justify-center">
        <Logo variante="clair" taille="lg" />
      </div>

      <div className="carte w-full max-w-md p-5 sm:p-7">
        <h1 className="text-lg font-bold text-slate-800">Vérification de votre e-mail</h1>
        <p className="mt-1 text-sm text-slate-500">
          Ce lien confirme votre adresse e-mail et active votre compte.
        </p>

        {statut === 'en_cours' || enCours ? (
          <div className="mt-6">
            <EcranChargement label="Vérification en cours…" />
          </div>
        ) : null}

        {statut === 'succes' ? (
          <div className="mt-4 space-y-4">
            <Alerte type="succes" titre="E-mail vérifié">
              <p>{message}</p>
            </Alerte>
            <Link to="/connexion" className="btn-primaire">
              Se connecter maintenant
            </Link>
          </div>
        ) : null}

        {statut === 'echec' && !enCours ? (
          <div className="mt-4 space-y-4">
            <Alerte
              type="erreur"
              titre={
                codeErreur === 'TOKEN_EXPIRE' || codeErreur === 'TOKEN_INVALIDE'
                  ? 'Lien invalide ou expiré'
                  : 'Échec de la vérification'
              }
            >
              <p>{message}</p>
            </Alerte>
            <form
              className="space-y-3"
              onSubmit={(evenement) => {
                evenement.preventDefault();
                verifier(jetonManuel);
              }}
            >
              <div>
                <label className="etiquette" htmlFor="jeton-manuel">
                  Jeton de vérification (collez ici si le lien a expiré)
                </label>
                <input
                  id="jeton-manuel"
                  className="champ text-xs"
                  value={jetonManuel}
                  onChange={(e) => setJetonManuel(e.target.value)}
                  placeholder="Jeton figurant dans l'e-mail reçu"
                  autoComplete="off"
                  spellCheck={false}
                />
              </div>
              <button type="submit" className="btn-accent" disabled={enCours}>
                Vérifier mon e-mail
              </button>
            </form>
            <p className="text-xs text-slate-500">
              Vous pouvez aussi rouvrir le dernier lien reçu par e-mail (en local sans
              SMTP : le lien complet figure dans les logs du backend). Le lien est
              valable 48 heures.
            </p>
          </div>
        ) : null}

        {statut === 'saisie' && !enCours ? (
          <div className="mt-4 space-y-4">
            <Alerte type="info" titre="Jeton requis">
              <p>
                Aucun jeton détecté dans l'adresse. Ouvrez le lien reçu par e-mail, ou collez
                ci-dessous le jeton de vérification.
              </p>
            </Alerte>
            <form
              className="space-y-3"
              onSubmit={(evenement) => {
                evenement.preventDefault();
                verifier(jetonManuel);
              }}
            >
              <div>
                <label className="etiquette" htmlFor="jeton-manuel-saisie">
                  Jeton de vérification
                </label>
                <input
                  id="jeton-manuel-saisie"
                  className="champ text-xs"
                  value={jetonManuel}
                  onChange={(e) => setJetonManuel(e.target.value)}
                  placeholder="Jeton figurant dans l'e-mail reçu"
                  autoComplete="off"
                  spellCheck={false}
                />
              </div>
              <button type="submit" className="btn-accent" disabled={enCours}>
                Vérifier mon e-mail
              </button>
            </form>
          </div>
        ) : null}
      </div>

      <p className="mt-5 text-xs text-sur-primaire/70">
        GED ENSPD — École Nationale Supérieure Polytechnique de Douala
      </p>
    </div>
  );
}
