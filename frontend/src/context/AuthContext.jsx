/* Contexte d'authentification global (Jalon 1 « Socle & Auth »).
 *
 * - conserve access_token / refresh_token (via src/api/tokens.js, localStorage) ;
 * - expose l'utilisateur courant : rôle et périmètres actifs si MODERATEUR ;
 * - login / logout ;
 * - restauration de session au chargement : si des jetons existent, GET /auth/me
 *   est rappelé ; un access_token expiré est rafraîchi automatiquement par
 *   l'interceptor de src/api/client.js (une seule tentative de refresh).
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from 'react';
import { me as apiMe, login as apiLogin } from '../api/auth.js';
import {
  abonnerChangementSession,
  effacerTokens,
  ecrireTokens,
  lireTokens,
  notifierChangementSession,
} from '../api/tokens.js';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [utilisateur, setUtilisateur] = useState(null);
  const [chargement, setChargement] = useState(true);

  /** Restauration de session au chargement de l'application. */
  const restaurerSession = useCallback(async () => {
    const { access_token, refresh_token } = lireTokens();
    if (!access_token && !refresh_token) {
      setUtilisateur(null);
      setChargement(false);
      return;
    }
    try {
      // 401 ici => refresh unique puis reprise par l'interceptor (client.js)
      const profil = await apiMe();
      setUtilisateur(profil);
    } catch {
      // Refresh échoué => jetons déjà purgés par l'interceptor
      setUtilisateur(null);
    } finally {
      setChargement(false);
    }
  }, []);

  useEffect(() => {
    restaurerSession();
    // Synchronisation si l'interceptor purge les jetons (session expirée)
    return abonnerChangementSession(() => {
      const { access_token, refresh_token } = lireTokens();
      if (!access_token && !refresh_token) {
        setUtilisateur(null);
      }
    });
  }, [restaurerSession]);

  /** Connexion : POST /auth/login puis stockage des jetons + profil utilisateur. */
  const connexion = useCallback(async ({ matricule, mot_de_passe }) => {
    const data = await apiLogin({ matricule, mot_de_passe });
    ecrireTokens({ access_token: data.access_token, refresh_token: data.refresh_token });
    setUtilisateur(data.utilisateur);
    notifierChangementSession();
    return data.utilisateur;
  }, []);

  /** Déconnexion locale (aucune route logout au contrat : on purge les jetons). */
  const deconnexion = useCallback(() => {
    effacerTokens();
    setUtilisateur(null);
    notifierChangementSession();
  }, []);

  const valeur = useMemo(
    () => ({
      utilisateur,
      chargement,
      connexion,
      deconnexion,
      estConnecte: Boolean(utilisateur),
      role: utilisateur?.role ?? null,
      perimetresActifs: Array.isArray(utilisateur?.perimetres_actifs)
        ? utilisateur.perimetres_actifs
        : [],
    }),
    [utilisateur, chargement, connexion, deconnexion]
  );

  return <AuthContext.Provider value={valeur}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const contexte = useContext(AuthContext);
  if (!contexte) {
    throw new Error('useAuth doit être utilisé à l’intérieur de <AuthProvider>.');
  }
  return contexte;
}
