/* Page « Recherche » (Jalon 3) — recherche plein texte multicritère :
 *
 *   GET /api/documents/search   query : q, id_filiere, id_axe, niveau, id_type, annee,
 *                               tri (PERTINENCE|DATE), page, page_size
 *
 * - saisie temporisée via useDebounce (400 ms) : UNE requête par pause de frappe,
 *   aucun appel sur champ vide (le back refuse q vide : 422) ;
 * - filtres depuis le référentiel : filière, axe (actif seulement si la filière
 *   choisie est divisée en axes), niveau, type de document, année académique + tri ;
 * - lien partageable : ?q= est lue au montage et réécrite (replace) à chaque requête ;
 * - résultats : CarteDocument réutilisée + l'« extrait » du back affiché TEL QUEL
 *   en texte brut (surlignage [crochets]) — jamais en innerHTML (défense XSS) ;
 * - « Aucun résultat » ≠ erreur ; erreurs via le parseur uniforme (422 q invalide ->
 *   libellé dédié dans utils/erreurs.js).
 */

import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import Alerte from '../components/common/Alerte.jsx';
import CarteDocument from '../components/documents/CarteDocument.jsx';
import useReferentiels from '../hooks/useReferentiels.js';
import { useDebounce } from '../hooks/useDebounce.js';
import { rechercher } from '../api/documents.js';
import { libelleErreur } from '../utils/erreurs.js';

const PAGE_SIZE = 20;
const DELAI_DEBOUNCE_MS = 400;

const FILTRES_INITIAUX = {
  id_filiere: '',
  id_axe: '',
  niveau: '',
  id_type: '',
  annee: '',
  // M8 (revue 2026-12-24) : filtres auteur + dates (API + UI)
  auteur: '',
  date_debut: '',
  date_fin: '',
};

export default function Recherche() {
  const navigate = useNavigate();
  const [parametresRecherche] = useSearchParams();
  const { referentiels, chargement: referentielsEnCours, erreur: erreurReferentiels, recharge } =
    useReferentiels();

  const [texte, setTexte] = useState(parametresRecherche.get('q') ?? '');
  const requete = useDebounce(texte, DELAI_DEBOUNCE_MS);
  const [filtres, setFiltres] = useState(FILTRES_INITIAUX);
  const [tri, setTri] = useState('PERTINENCE');
  const [page, setPage] = useState(1);

  const [donnees, setDonnees] = useState(null); // RechercheResponse
  const [chargement, setChargement] = useState(false);
  const [erreur, setErreur] = useState(null);
  const [derniereRequete, setDerniereRequete] = useState(null); // terme effectivement recherché

  const requeteNettoyee = requete.trim();

  /* Une seule requête par pause de frappe / changement de filtre. */
  useEffect(() => {
    const q = requeteNettoyee;
    if (q === '') {
      // champ vide : jamais d'appel, écran d'accueil de la recherche
      setDonnees(null);
      setErreur(null);
      setChargement(false);
      setDerniereRequete(null);
      navigate('/recherche', { replace: true });
      return undefined;
    }
    let annule = false;
    setChargement(true);
    setErreur(null);
    setDerniereRequete(q);
    // lien partageable (remplace l'historique, n'empile pas)
    navigate(`/recherche?q=${encodeURIComponent(q)}`, { replace: true });
    rechercher({
      q,
      tri,
      page,
      page_size: PAGE_SIZE,
      id_filiere: filtres.id_filiere || null,
      id_axe: filtres.id_axe || null,
      niveau: filtres.niveau || null,
      id_type: filtres.id_type || null,
      annee: filtres.annee || null,
      auteur: filtres.auteur || null,
      date_debut: filtres.date_debut || null,
      date_fin: filtres.date_fin || null,
    })
      .then((reponse) => {
        if (!annule) setDonnees(reponse);
      })
      .catch((erreurApi) => {
        if (!annule) setErreur(erreurApi);
      })
      .finally(() => {
        if (!annule) setChargement(false);
      });
    return () => {
      annule = true;
    };
  }, [requeteNettoyee, tri, page, filtres, navigate]);

  function majFiltre(cle, valeur) {
    setFiltres((precedents) => ({ ...precedents, [cle]: valeur }));
    setPage(1);
  }

  /* Options des filtres (référentiel ENSPD, une seule réponse Jalon 2). */
  const filieres = useMemo(() => {
    const parDepartement = (referentiels?.departements ?? []).map((departement) => ({
      departement: `${departement.code} — ${departement.nom}`,
      filieres: departement.filieres ?? [],
    }));
    return {
      parDepartement,
      troncsCommuns: referentiels?.filieres_tronc_commun ?? [],
    };
  }, [referentiels]);

  const filiereChoisie = useMemo(() => {
    const idFiliere = Number(filtres.id_filiere);
    if (!Number.isFinite(idFiliere) || idFiliere <= 0) return null;
    for (const departement of referentiels?.departements ?? []) {
      const trouvee = (departement.filieres ?? []).find((f) => f.id === idFiliere);
      if (trouvee) return trouvee;
    }
    return null;
  }, [referentiels, filtres.id_filiere]);

  const axesFiliereChoisie = filiereChoisie?.axes ?? [];

  const niveaux = useMemo(() => {
    const ensemble = new Set(
      (referentiels?.promotions ?? []).map((promotion) => promotion.niveau)
    );
    return [...ensemble].sort((a, b) => a - b);
  }, [referentiels]);

  const annees = useMemo(() => {
    const ensemble = new Set(
      (referentiels?.promotions ?? []).map((promotion) => promotion.annee_academique)
    );
    return [...ensemble].sort();
  }, [referentiels]);

  const resultats = donnees?.resultats ?? null;
  const totalPages =
    resultats && resultats.page_size > 0
      ? Math.max(1, Math.ceil(resultats.total / resultats.page_size))
      : 1;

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
    <div className="mx-auto max-w-5xl space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-800">Recherche</h1>
        <p className="mt-1 text-sm text-slate-500">
          Recherche plein texte dans les titres, descriptions et contenus OCR —
          filtrée par filière, axe, niveau, type et année académique.
        </p>
      </div>

      {/* Saisie temporisée */}
      <form
        className="carte space-y-4 p-5"
        onSubmit={(evenement) => {
          evenement.preventDefault(); // la recherche est déjà pilotée par le debounce
        }}
        role="search"
      >
        <div>
          <label className="etiquette" htmlFor="q-recherche">
            Termes de recherche
          </label>
          <div className="relative">
            <svg
              viewBox="0 0 20 20"
              className="pointer-events-none absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-slate-400"
              fill="currentColor"
              aria-hidden="true"
            >
              <path d="M9 3a6 6 0 1 1 0 12A6 6 0 0 1 9 3Zm0 2a4 4 0 1 0 0 8 4 4 0 0 0 0-8Zm8.7 10.3-3.4-3.4a1 1 0 1 0-1.4 1.4l3.4 3.4a1 1 0 0 0 1.4-1.4Z" />
            </svg>
            <input
              id="q-recherche"
              type="search"
              value={texte}
              onChange={(evenement) => {
                setTexte(evenement.target.value);
                setPage(1);
              }}
              disabled={chargement}
              placeholder="Ex. : traitement du signal, Dijkstra, mémoire…"
              autoComplete="off"
              className="champ pl-10"
              aria-describedby="q-recherche-aide"
            />
          </div>
          <p id="q-recherche-aide" className="mt-1 text-xs text-slate-500">
            La recherche part automatiquement 400 ms après votre dernière frappe.
          </p>
        </div>

        {/* Filtres multicritères */}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <label className="etiquette" htmlFor="filtre-filiere">Filière</label>
            <select
              id="filtre-filiere"
              className="champ"
              value={filtres.id_filiere}
              onChange={(evenement) => majFiltre('id_filiere', evenement.target.value)}
            >
              <option value="">Toutes les filières</option>
              {filieres.troncsCommuns.length ? (
                <optgroup label="Troncs communs">
                  {filieres.troncsCommuns.map((filiere) => (
                    <option key={filiere.id} value={filiere.id}>
                      {filiere.code} — {filiere.nom}
                    </option>
                  ))}
                </optgroup>
              ) : null}
              {filieres.parDepartement.map((groupe) =>
                groupe.filieres.length ? (
                  <optgroup key={groupe.departement} label={groupe.departement}>
                    {groupe.filieres.map((filiere) => (
                      <option key={filiere.id} value={filiere.id}>
                        {filiere.code} — {filiere.nom}
                      </option>
                    ))}
                  </optgroup>
                ) : null
              )}
            </select>
          </div>

          <div>
            <label className="etiquette" htmlFor="filtre-axe">Axe</label>
            <select
              id="filtre-axe"
              className="champ"
              value={filtres.id_axe}
              onChange={(evenement) => majFiltre('id_axe', evenement.target.value)}
              disabled={!filiereChoisie || axesFiliereChoisie.length === 0}
            >
              <option value="">
                {!filiereChoisie
                  ? 'Choisissez une filière d’abord'
                  : axesFiliereChoisie.length === 0
                    ? 'Filière non divisée en axes'
                    : 'Tous les axes'}
              </option>
              {axesFiliereChoisie.map((axe) => (
                <option key={axe.id} value={axe.id}>
                  {axe.code} — {axe.nom}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="etiquette" htmlFor="filtre-niveau">Niveau</label>
            <select
              id="filtre-niveau"
              className="champ"
              value={filtres.niveau}
              onChange={(evenement) => majFiltre('niveau', evenement.target.value)}
            >
              <option value="">Tous les niveaux</option>
              {niveaux.map((niveau) => (
                <option key={niveau} value={niveau}>
                  Niveau {niveau}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="etiquette" htmlFor="filtre-type">Type de document</label>
            <select
              id="filtre-type"
              className="champ"
              value={filtres.id_type}
              onChange={(evenement) => majFiltre('id_type', evenement.target.value)}
            >
              <option value="">Tous les types</option>
              {(referentiels?.types_documents ?? []).map((type) => (
                <option key={type.id} value={type.id}>
                  {type.libelle}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="etiquette" htmlFor="filtre-annee">Année académique</label>
            <select
              id="filtre-annee"
              className="champ"
              value={filtres.annee}
              onChange={(evenement) => majFiltre('annee', evenement.target.value)}
            >
              <option value="">Toutes les années</option>
              {annees.map((annee) => (
                <option key={annee} value={annee}>
                  {annee}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="etiquette" htmlFor="filtre-tri">Trier par</label>
            <select
              id="filtre-tri"
              className="champ"
              value={tri}
              onChange={(evenement) => {
                setTri(evenement.target.value);
                setPage(1);
              }}
            >
              <option value="PERTINENCE">Pertinence</option>
              <option value="DATE">Date (plus récents)</option>
            </select>
          </div>

          {/* M8 (revue 2026-12-24) : filtres auteur + dates de dépôt */}
          <div>
            <label className="etiquette" htmlFor="filtre-auteur">Auteur</label>
            <input
              id="filtre-auteur"
              type="text"
              className="champ"
              value={filtres.auteur}
              onChange={(evenement) => majFiltre('auteur', evenement.target.value)}
              placeholder="Matricule, nom ou prénom"
            />
          </div>
          <div>
            <label className="etiquette" htmlFor="filtre-date-debut">Déposé depuis le</label>
            <input
              id="filtre-date-debut"
              type="date"
              className="champ"
              value={filtres.date_debut}
              onChange={(evenement) => majFiltre('date_debut', evenement.target.value)}
            />
          </div>
          <div>
            <label className="etiquette" htmlFor="filtre-date-fin">Déposé jusqu'au</label>
            <input
              id="filtre-date-fin"
              type="date"
              className="champ"
              value={filtres.date_fin}
              onChange={(evenement) => majFiltre('date_fin', evenement.target.value)}
            />
          </div>
        </div>
      </form>

      {/* Erreur uniforme (422 q invalide -> libellé dédié utils/erreurs.js) */}
      {erreur ? (
        <Alerte type="erreur" titre="Recherche impossible">
          {libelleErreur(erreur)}
        </Alerte>
      ) : null}

      {/* Résultats */}
      {requeteNettoyee === '' && !erreur ? (
        <div className="carte border-dashed p-8 text-center">
          <p className="text-sm font-medium text-slate-600">
            Saisissez un terme de recherche pour explorer le corpus de la GED.
          </p>
          <p className="mt-1 text-xs text-slate-500">
            La recherche couvre les titres, les descriptions et le texte reconnu par OCR.
          </p>
        </div>
      ) : null}

      {chargement ? (
        <div className="carte flex items-center gap-3 p-6" role="status" aria-live="polite">
          <div className="h-6 w-6 animate-spin rounded-full border-4 border-primaire/20 border-t-primaire" />
          <p className="text-sm text-slate-500">Recherche en cours…</p>
        </div>
      ) : null}

      {!chargement && resultats && resultats.total === 0 ? (
        <div className="carte border-dashed p-8 text-center">
          <p className="text-sm font-medium text-slate-600">
            Aucun résultat pour «&nbsp;{derniereRequete}&nbsp;».
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Vérifiez l'orthographe, essayez des termes plus généraux ou retirez des filtres.
          </p>
        </div>
      ) : null}

      {!chargement && resultats && resultats.total > 0 ? (
        <>
          <p className="text-sm text-slate-500" role="status">
            {resultats.total} résultat{resultats.total > 1 ? 's' : ''} pour «&nbsp;
            {derniereRequete}&nbsp;» — page {resultats.page} sur {totalPages} (tri&nbsp;:
            {tri === 'PERTINENCE' ? ' pertinence' : ' date'}).
          </p>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
            {resultats.items.map((item) => (
              <CarteDocument
                key={item.id}
                document={item}
                extrait={item.extrait}
                onClick={(doc) => navigate(`/documents/${doc.id}`)}
              />
            ))}
          </div>

          {/* Pagination */}
          <div className="flex items-center justify-between gap-3">
            <button
              type="button"
              className="btn-primaire !w-auto"
              onClick={() => setPage((precedente) => Math.max(1, precedente - 1))}
              disabled={resultats.page <= 1 || chargement}
            >
              ← Précédent
            </button>
            <span className="text-xs font-medium text-slate-500">
              Page {resultats.page} / {totalPages}
            </span>
            <button
              type="button"
              className="btn-primaire !w-auto"
              onClick={() =>
                setPage((precedente) => Math.min(totalPages, precedente + 1))
              }
              disabled={resultats.page >= totalPages || chargement}
            >
              Suivant →
            </button>
          </div>
        </>
      ) : null}
    </div>
  );
}
