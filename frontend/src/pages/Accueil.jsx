/* Page d'accueil authentifiée (Jalon 3) : profil courant issu de GET /api/auth/me,
 * rôle et périmètres actifs si MODERATEUR, et actions rapides — Explorateur, Dépôt
 * (Jalon 2), Recherche (tous rôles) et Bannette de validation avec compteur de
 * dépôts non traités (MODERATEUR/ADMINISTRATEUR, GET /moderation/queue page_size=1).
 * Affiche aussi le bandeau « Accès réservé aux modérateurs. » quand la garde de
 * rôle de /moderation redirige vers / (location.state.message, puis effacé).
 */

import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import Alerte from '../components/common/Alerte.jsx';
import { file as fileModeration } from '../api/moderation.js';
import { useAuth } from '../context/AuthContext.jsx';

const LIBELLES_ROLES = {
  ETUDIANT: 'Étudiant',
  ENSEIGNANT: 'Enseignant',
  MODERATEUR: 'Modérateur',
  ADMINISTRATEUR: 'Administrateur',
};

const LIBELLES_STATUTS = {
  ACTIF: 'Compte actif',
  EN_ATTENTE_EMAIL: 'En attente de vérification e-mail',
  SUSPENDU: 'Compte suspendu',
};

const LIBELLES_PERIMETRES = {
  TRONC_COMMUN: 'Tronc commun',
  DEPARTEMENT: 'Département',
  FILIERE: 'Filière',
  AXE: 'Axe',
};

export default function Accueil() {
  const { utilisateur, role, perimetresActifs, deconnexion } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  // Bandeau de redirection (garde de rôle /moderation) : affiché puis effacé de l'historique
  const [message, setMessage] = useState(location.state?.message ?? null);
  useEffect(() => {
    if (message && location.state?.message) {
      navigate(location.pathname, { replace: true });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [message]);

  // Compteur de dépôts non traités de la bannette (staff uniquement, silencieux en erreur)
  const estStaff = role === 'MODERATEUR' || role === 'ADMINISTRATEUR';
  const [aEnAttente, setAEnAttente] = useState(null);
  useEffect(() => {
    if (!estStaff) {
      setAEnAttente(null);
      return undefined;
    }
    let annule = false;
    fileModeration({ page: 1, page_size: 1 })
      .then((reponse) => {
        if (!annule) setAEnAttente(Number(reponse?.total) || 0);
      })
      .catch(() => {
        if (!annule) setAEnAttente(null); // compteur indisponible : la carte reste utile
      });
    return () => {
      annule = true;
    };
  }, [estStaff]);

  if (!utilisateur) return null;

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      {message ? (
        <Alerte type="info" titre="Accès réservé aux modérateurs">
          {message}
        </Alerte>
      ) : null}

      <div className="carte p-6">
        <p className="text-sm font-medium text-slate-500">Bienvenue sur la GED ENSPD</p>
        <h1 className="mt-1 text-2xl font-bold text-slate-800">
          {`${utilisateur.prenom} ${utilisateur.nom}`}
        </h1>
        <div className="mt-4 flex flex-wrap gap-2">
          <span className="rounded-full bg-primaire-pale px-3 py-1 text-xs font-semibold text-primaire">
            {LIBELLES_ROLES[utilisateur.role] ?? utilisateur.role}
          </span>
          <span className="rounded-full bg-accent-pale px-3 py-1 text-xs font-semibold text-accent">
            {LIBELLES_STATUTS[utilisateur.statut_compte] ?? utilisateur.statut_compte}
          </span>
          <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-600">
            Matricule : {utilisateur.matricule}
          </span>
        </div>
        <dl className="mt-5 grid grid-cols-1 gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
          <div>
            <dt className="text-slate-500">E-mail institutionnel</dt>
            <dd className="font-medium text-slate-800">{utilisateur.email}</dd>
          </div>
          <div>
            <dt className="text-slate-500">E-mail vérifié</dt>
            <dd className="font-medium text-slate-800">
              {utilisateur.email_verifie ? 'Oui' : 'Non'}
            </dd>
          </div>
        </dl>
      </div>

      {role === 'MODERATEUR' ? (
        <div className="carte p-6">
          <h2 className="text-base font-bold text-slate-800">Périmètres actifs</h2>
          {perimetresActifs.length === 0 ? (
            <p className="mt-2 text-sm text-slate-500">
              Aucun périmètre actif pour le moment — contactez l'administration.
            </p>
          ) : (
            <ul className="mt-3 space-y-2">
              {perimetresActifs.map((perimetre) => (
                <li
                  key={perimetre.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm"
                >
                  <span className="font-medium text-slate-700">
                    {LIBELLES_PERIMETRES[perimetre.type_perimetre] ?? perimetre.type_perimetre}
                    {' — cible '}
                    {perimetre.id_cible}
                    {perimetre.niveau ? `, niveau ${perimetre.niveau}` : ''}
                  </span>
                  <span className="text-xs text-slate-500">
                    {perimetre.date_fin_mandat
                      ? `Mandat jusqu'au ${perimetre.date_fin_mandat}`
                      : 'Sans date de fin'}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : null}

      {/* Actions rapides — Jalon 3 : Explorateur, Dépôt, Recherche (+ Bannette pour le staff) */}
      <div className="carte p-6">
        <h2 className="text-base font-bold text-slate-800">Actions rapides</h2>
        <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Link
            to="/explorateur"
            className="flex items-center gap-3 rounded-lg border border-primaire/30 bg-primaire-pale px-4 py-3 transition hover:border-primaire hover:shadow-sm"
          >
            <svg viewBox="0 0 20 20" className="h-6 w-6 shrink-0 text-primaire" fill="currentColor" aria-hidden="true">
              <path d="M4 4h12v3H4V4Zm0 4.5h8v3H4v-3Zm0 4.5h12v3H4v-3Z" />
            </svg>
            <span>
              <span className="block text-sm font-semibold text-primaire">Explorer la GED</span>
              <span className="text-xs text-slate-600">
                Documents par département, filière, axe et promotion
              </span>
            </span>
          </Link>
          <Link
            to="/depot"
            className="flex items-center gap-3 rounded-lg border border-accent/40 bg-accent-pale px-4 py-3 transition hover:border-accent hover:shadow-sm"
          >
            <svg viewBox="0 0 20 20" className="h-6 w-6 shrink-0 text-accent" fill="currentColor" aria-hidden="true">
              <path d="M10 3a1.5 1.5 0 0 1 1.5 1.5V8h3.5a1.5 1.5 0 1 1 0 3h-3.5v3.5a1.5 1.5 0 1 1-3 0V11H5a1.5 1.5 0 1 1 0-3h3.5V4.5A1.5 1.5 0 0 1 10 3Z" />
            </svg>
            <span>
              <span className="block text-sm font-semibold text-accent">Déposer un document</span>
              <span className="text-xs text-slate-600">
                Fichier, scan OCR ou rédaction Markdown
              </span>
            </span>
          </Link>
          <Link
            to="/recherche"
            className="flex items-center gap-3 rounded-lg border border-primaire/30 bg-primaire-pale px-4 py-3 transition hover:border-primaire hover:shadow-sm"
          >
            <svg viewBox="0 0 20 20" className="h-6 w-6 shrink-0 text-primaire" fill="currentColor" aria-hidden="true">
              <path d="M9 3a6 6 0 1 1 0 12A6 6 0 0 1 9 3Zm0 2a4 4 0 1 0 0 8 4 4 0 0 0 0-8Zm8.7 10.3-3.4-3.4a1 1 0 1 0-1.4 1.4l3.4 3.4a1 1 0 0 0 1.4-1.4Z" />
            </svg>
            <span>
              <span className="block text-sm font-semibold text-primaire">Rechercher</span>
              <span className="text-xs text-slate-600">
                Plein texte (titres, descriptions, OCR) + filtres et tri
              </span>
            </span>
          </Link>
          {estStaff ? (
            <Link
              to="/moderation"
              className="flex items-center gap-3 rounded-lg border border-accent/40 bg-accent-pale px-4 py-3 transition hover:border-accent hover:shadow-sm"
            >
              <svg viewBox="0 0 20 20" className="h-6 w-6 shrink-0 text-accent" fill="currentColor" aria-hidden="true">
                <path d="M10 2a1 1 0 0 1 1 1v1.05A5.5 5.5 0 0 1 15.5 9.5v3l1.2 2.1a1 1 0 0 1-.87 1.5H4.17a1 1 0 0 1-.87-1.5L4.5 12.5v-3A5.5 5.5 0 0 1 9 4.05V3a1 1 0 0 1 1-1Zm-2.4 15h4.8a2.4 2.4 0 0 1-4.8 0Z" />
              </svg>
              <span>
                <span className="block text-sm font-semibold text-accent">
                  Bannette de validation
                </span>
                <span className="text-xs text-slate-600">
                  {aEnAttente === null
                    ? 'Dépôts étudiants à traiter dans votre périmètre'
                    : `${aEnAttente} dépôt${aEnAttente > 1 ? 's' : ''} en attente dans votre périmètre`}
                </span>
              </span>
              {aEnAttente !== null && aEnAttente > 0 ? (
                <span className="ml-auto rounded-full bg-red-600 px-2 py-0.5 text-[10px] font-bold text-white">
                  {aEnAttente > 9 ? '9+' : aEnAttente}
                </span>
              ) : null}
            </Link>
          ) : null}
        </div>
      </div>

      <div className="carte border-dashed p-6">
        <h2 className="text-base font-bold text-slate-800">Prochaines étapes</h2>
        <ul className="mt-3 space-y-2 text-sm text-slate-600">
          <li className="flex items-center gap-2">
            <span className="h-1.5 w-1.5 rounded-full bg-accent" aria-hidden="true" />
            <span>
              <strong>Jalon 4</strong> — Administration, requêtes de modération et annonces.
            </span>
          </li>
        </ul>
        <button
          type="button"
          onClick={deconnexion}
          className="mt-5 rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-600 transition hover:bg-slate-50 md:hidden"
        >
          Se déconnecter
        </button>
      </div>
    </div>
  );
}
