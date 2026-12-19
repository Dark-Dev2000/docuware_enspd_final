/* Page d'accueil authentifiée (Jalon 1) : profil courant issu de GET /api/auth/me,
 * rôle et périmètres actifs si MODERATEUR. Les fonctionnalités documentaires
 * arrivent aux jalons 2 à 4 (aucune route API inventée ici).
 */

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
  const { utilisateur, perimetresActifs, deconnexion } = useAuth();

  if (!utilisateur) return null;

  return (
    <div className="mx-auto max-w-3xl space-y-6">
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

      {utilisateur.role === 'MODERATEUR' ? (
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

      <div className="carte border-dashed p-6">
        <h2 className="text-base font-bold text-slate-800">Prochaines étapes</h2>
        <ul className="mt-3 space-y-2 text-sm text-slate-600">
          <li className="flex items-center gap-2">
            <span className="h-1.5 w-1.5 rounded-full bg-accent" aria-hidden="true" />
            <span><strong>Jalon 2</strong> — Dépôt de documents, scan OCR et Explorateur.</span>
          </li>
          <li className="flex items-center gap-2">
            <span className="h-1.5 w-1.5 rounded-full bg-accent" aria-hidden="true" />
            <span><strong>Jalon 3</strong> — Modération, versions et recherche plein texte.</span>
          </li>
          <li className="flex items-center gap-2">
            <span className="h-1.5 w-1.5 rounded-full bg-accent" aria-hidden="true" />
            <span><strong>Jalon 4</strong> — Administration, notifications et journal d'activité.</span>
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
