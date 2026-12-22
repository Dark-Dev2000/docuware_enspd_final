/* Sélecteur d'utilisateur alimenté par GET /admin/users (v1.1) — réutilisé par la
 * nomination de modérateur ET l'onglet Avertissements du dashboard :
 *
 * - recherche SERVEUR via le paramètre q sur matricule/nom/prénom/e-mail, debounce
 *   400 ms (même cadence que la Recherche du Jalon 3), filtre de rôle optionnel ;
 * - pagination « charger plus » (page_size 20) sur le total du back ;
 * - chaque item : matricule, nom, prénom, rôle et badge « suspendu » si
 *   statut_compte ≠ ACTIF ; la sélection alimente id_utilisateur chez le parent ;
 * - état vide : « Aucun utilisateur trouvé » ; erreur uniforme via libelleErreur ;
 * - idExclu : le compte courant est exclu des résultats de l'onglet Avertissements
 *   (anti auto-ciblage côté UI ; le 403 serveur reste géré par libelleErreur).
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { listerUtilisateurs } from '../../api/admin.js';
import { useDebounce } from '../../hooks/useDebounce.js';
import { filtrerUtilisateurCourant } from '../../utils/admin.js';
import { libelleErreur } from '../../utils/erreurs.js';

const PAGE_SIZE = 20;
const DELAI_RECHERCHE_MS = 400;

const LIBELLES_ROLES = {
  ETUDIANT: 'Étudiant',
  ENSEIGNANT: 'Enseignant',
  MODERATEUR: 'Modérateur',
  ADMINISTRATEUR: 'Administrateur',
};

const FILTRES_ROLES = [
  { cle: '', label: 'Tous les rôles' },
  { cle: 'ETUDIANT', label: 'Étudiants' },
  { cle: 'ENSEIGNANT', label: 'Enseignants' },
  { cle: 'MODERATEUR', label: 'Modérateurs' },
  { cle: 'ADMINISTRATEUR', label: 'Administrateurs' },
];

export default function SelecteurUtilisateur({
  valeur,
  onChoisir,
  idExclu = null,
  afficherFiltreRole = false,
  libelle = 'Utilisateur',
  requis = false,
  desactive = false,
}) {
  const [q, setQ] = useState('');
  const qDebounce = useDebounce(q, DELAI_RECHERCHE_MS);
  const [role, setRole] = useState('');
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [pageChargee, setPageChargee] = useState(1);
  const [chargement, setChargement] = useState(false);
  const [erreur, setErreur] = useState(null);
  const requeteEffective = useRef(0); // annule la réponse d'une requête périmée

  const charger = useCallback(
    async ({ q: terme, role: filtreRole, page }) => {
      const numero = ++requeteEffective.current;
      setChargement(true);
      setErreur(null);
      try {
        const reponse = await listerUtilisateurs({
          q: terme,
          role: filtreRole,
          page,
          page_size: PAGE_SIZE,
        });
        if (numero !== requeteEffective.current) return; // une recherche plus récente est passée
        const itemsRecus = filtrerUtilisateurCourant(reponse?.items, idExclu);
        setItems((precedents) =>
          page > 1 ? [...precedents, ...itemsRecus] : itemsRecus
        );
        setTotal(Number(reponse?.total) || 0);
        setPageChargee(Number(reponse?.page) || page);
      } catch (erreurApi) {
        if (numero === requeteEffective.current) {
          setErreur(erreurApi);
        }
      } finally {
        if (numero === requeteEffective.current) setChargement(false);
      }
    },
    [idExclu]
  );

  /* Recherche debouncée : TOUTE évolution de q ou du filtre de rôle repart à la page 1. */
  useEffect(() => {
    charger({ q: qDebounce, role, page: 1 });
  }, [qDebounce, role, charger]);

  const resteACharger = useMemo(
    () => items.length < total,
    [items, total]
  );

  function choisirPlus() {
    charger({ q: qDebounce, role, page: pageChargee + 1 });
  }

  return (
    <div className="space-y-2">
      <label className="etiquette" htmlFor="selecteur-utilisateur-recherche">
        {libelle} {requis ? <span className="text-red-600">*</span> : null}
      </label>

      {valeur ? (
        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-primaire/40 bg-primaire-pale px-3 py-2">
          <span className="text-sm font-semibold text-primaire">
            {`${valeur.prenom} ${valeur.nom}`} ({valeur.matricule})
          </span>
          <span className="rounded-full bg-white px-2 py-0.5 text-[11px] font-medium text-slate-600">
            {LIBELLES_ROLES[valeur.role] ?? valeur.role}
          </span>
          <button
            type="button"
            onClick={() => onChoisir?.(null)}
            disabled={desactive}
            className="ml-auto text-xs font-semibold text-slate-500 underline hover:text-slate-700 disabled:opacity-50"
          >
            Changer
          </button>
        </div>
      ) : (
        <>
          <div className="flex gap-2">
            <input
              id="selecteur-utilisateur-recherche"
              type="search"
              value={q}
              onChange={(evenement) => setQ(evenement.target.value)}
              placeholder="Rechercher par matricule, nom, prénom ou e-mail…"
              disabled={desactive}
              className="champ flex-1"
              autoComplete="off"
            />
            {afficherFiltreRole ? (
              <select
                aria-label="Filtrer par rôle"
                value={role}
                onChange={(evenement) => setRole(evenement.target.value)}
                disabled={desactive}
                className="champ w-auto min-w-[9rem]"
              >
                {FILTRES_ROLES.map((filtre) => (
                  <option key={filtre.cle} value={filtre.cle}>
                    {filtre.label}
                  </option>
                ))}
              </select>
            ) : null}
          </div>

          {erreur ? (
            <p
              className="rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-sm font-semibold text-red-800"
              role="alert"
            >
              {libelleErreur(erreur)}
            </p>
          ) : null}

          {chargement ? (
            <p className="text-sm text-slate-500" role="status">
              Recherche en cours…
            </p>
          ) : items.length === 0 && !erreur ? (
            <p className="rounded-lg border border-dashed border-slate-300 px-3 py-3 text-sm text-slate-500">
              Aucun utilisateur trouvé
            </p>
          ) : (
            <ul className="max-h-64 space-y-1 overflow-y-auto rounded-lg border border-slate-200 p-1">
              {items.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => onChoisir?.(item)}
                    disabled={desactive}
                    className="flex w-full flex-wrap items-center gap-2 rounded-lg px-3 py-2 text-left text-sm transition hover:bg-primaire-pale/60 disabled:opacity-50"
                  >
                    <span className="font-semibold text-slate-800">
                      {`${item.prenom} ${item.nom}`}
                    </span>
                    <span className="text-xs font-medium text-slate-500">
                      {item.matricule}
                    </span>
                    <span className="rounded-full border border-slate-200 px-2 py-0.5 text-[10px] font-semibold text-slate-600">
                      {LIBELLES_ROLES[item.role] ?? item.role}
                    </span>
                    {item.statut_compte && item.statut_compte !== 'ACTIF' ? (
                      <span className="rounded-full bg-red-100 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-red-700">
                        suspendu
                      </span>
                    ) : null}
                  </button>
                </li>
              ))}
              {resteACharger ? (
                <li className="p-1">
                  <button
                    type="button"
                    onClick={choisirPlus}
                    disabled={chargement}
                    className="text-xs font-semibold text-primaire underline hover:text-primaire/80 disabled:opacity-50"
                  >
                    {chargement ? 'Chargement…' : 'Charger plus'}
                  </button>
                </li>
              ) : null}
            </ul>
          )}
        </>
      )}
    </div>
  );
}
