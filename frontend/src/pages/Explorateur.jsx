/* Page « Explorateur » (Jalon 2) — navigation hiérarchique avec compteurs :
 *
 *   Département → Filière → Axe → Niveau/Promotion
 *
 * - fil d'Ariane avec niveaux cliquables (libellés du référentiel) ;
 * - compteurs nb renvoyés par GET /documents/explorer (même ensemble visible que
 *   la liste : les statuts TRAITEMENT_OCR/EN_ATTENTE d'autres utilisateurs ne
 *   sortent jamais pour un étudiant) ;
 * - filtres type de document + année académique, pagination page/page_size ;
 * - cartes document (grille multi-colonnes ≥ 768px, contrat section 7) ;
 * - clic -> panneau détail (latéral PC / plein écran mobile) : métadonnées +
 *   versions + Aperçu / Téléchargement via URLs objet (Authorization impossible
 *   en <a href>/iframe -> tout passe par Axios blob) ;
 * - liste vide ≠ erreur (« Aucun document dans ce périmètre ») ;
 *   SERVICE_INDISPONIBLE avec bouton Réessayer ; parseur d'erreurs uniforme.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Alerte from '../components/common/Alerte.jsx';
import BadgeSource from '../components/documents/BadgeSource.jsx';
import BadgeStatut from '../components/documents/BadgeStatut.jsx';
import CarteDocument from '../components/documents/CarteDocument.jsx';
import { indexReferentiels } from '../hooks/useReferentiels.js';
import useReferentiels from '../hooks/useReferentiels.js';
import { explorer as apiExplorer, fiche as apiFiche } from '../api/documents.js';
import { libelleErreur } from '../utils/erreurs.js';
import {
  LIBELLES_ORIGINES,
  LIBELLES_STATUTS,
  LIBELLES_VISIBILITE,
  dateCourte,
  dateSeule,
  tailleLisible,
} from '../utils/documents.js';
import {
  libererApercu,
  lancerTelechargement,
  mimeApercuRendu,
  preparerApercu,
} from '../utils/telechargements.js';

const PAGE_SIZE = 20;

export default function Explorateur() {
  const { referentiels, chargement: referentielsEnCours, erreur: erreurReferentiels, recharge: rechargerReferentiels } =
    useReferentiels();

  // --- hiérarchie sélectionnée ------------------------------------------------
  const [selection, setSelection] = useState({
    id_departement: null,
    id_filiere: null,
    id_axe: null,
    id_promotion: null,
  });
  const [filtres, setFiltres] = useState({ id_type: '', annee_academique: '' });
  const [page, setPage] = useState(1);

  const [donnees, setDonnees] = useState(null); // ExplorerResponse
  const [chargement, setChargement] = useState(true);
  const [erreur, setErreur] = useState(null);

  const [idDetail, setIdDetail] = useState(null);
  const [detail, setDetail] = useState(null); // DocumentFicheResponse
  const [detailEnCours, setDetailEnCours] = useState(false);
  const [erreurDetail, setErreurDetail] = useState(null);
  const [apercu, setApercu] = useState(null); // {url, mime, nomFichier}
  const [apercuEnCours, setApercuEnCours] = useState(false);
  const [erreurApercu, setErreurApercu] = useState(null);
  const urlApercuCourante = useRef(null);

  const index = useMemo(() => indexReferentiels(referentiels), [referentiels]);

  /* Chargement de l'explorateur (compteurs + page de documents). */
  const charger = useCallback(async () => {
    setChargement(true);
    setErreur(null);
    try {
      const reponse = await apiExplorer({
        id_departement: selection.id_departement,
        id_filiere: selection.id_filiere,
        id_axe: selection.id_axe,
        id_promotion: selection.id_promotion,
        id_type: filtres.id_type || null,
        annee_academique: filtres.annee_academique || null,
        page,
        page_size: PAGE_SIZE,
      });
      setDonnees(reponse);
    } catch (erreurApi) {
      setErreur(erreurApi);
    } finally {
      setChargement(false);
    }
  }, [selection, filtres, page]);

  useEffect(() => {
    charger();
  }, [charger]);

  /* Détail : fiche complète quand une carte est ouverte. */
  useEffect(() => {
    if (!idDetail) {
      setDetail(null);
      return undefined;
    }
    let annule = false;
    setDetailEnCours(true);
    setErreurDetail(null);
    apiFiche(idDetail)
      .then((fiche) => {
        if (!annule) setDetail(fiche);
      })
      .catch((erreurApi) => {
        if (!annule) setErreurDetail(erreurApi);
      })
      .finally(() => {
        if (!annule) setDetailEnCours(false);
      });
    return () => {
      annule = true;
    };
  }, [idDetail]);

  /* URL objet de l'aperçu : libérée à chaque remplacement / fermeture du panneau. */
  useEffect(
    () => () => {
      libererApercu(urlApercuCourante.current);
      urlApercuCourante.current = null;
    },
    []
  );

  const poserApercu = (apercuSuivant) => {
    libererApercu(urlApercuCourante.current);
    urlApercuCourante.current = apercuSuivant?.url ?? null;
    setApercu(apercuSuivant);
  };

  async function ouvrirApercu(idVersion) {
    setErreurApercu(null);
    setApercuEnCours(true);
    try {
      poserApercu(await preparerApercu(idVersion));
    } catch (erreurApi) {
      setErreurApercu(libelleErreur(erreurApi));
    } finally {
      setApercuEnCours(false);
    }
  }

  function fermerDetail() {
    setIdDetail(null);
    setErreurApercu(null);
    poserApercu(null);
  }

  /* Changements de hiérarchie / filtres : retour à la page 1. */
  const choisir = (champ, valeur) => {
    setPage(1);
    setSelection((precedente) => {
      const suivante = { ...precedente, [champ]: valeur };
      // descendre la hiérarchie : les niveaux inférieurs deviennent incohérents
      const ordre = ['id_departement', 'id_filiere', 'id_axe', 'id_promotion'];
      const indexChoisi = ordre.indexOf(champ);
      for (let i = indexChoisi + 1; i < ordre.length; i += 1) {
        suivante[ordre[i]] = null;
      }
      return suivante;
    });
  };

  const changerFiltre = (champ, valeur) => {
    setPage(1);
    setFiltres((precedente) => ({ ...precedente, [champ]: valeur }));
  };

  const anneesAcademiques = useMemo(
    () =>
      [...new Set((referentiels?.promotions ?? []).map((p) => p.annee_academique))].sort(),
    [referentiels]
  );

  /* Niveaux du drill-down, calculés depuis les compteurs de la réponse courante. */
  const compteurDepartements = donnees?.compteurs?.departements ?? [];
  const compteurFilieres = useMemo(() => {
    const lignes = donnees?.compteurs?.filieres ?? [];
    if (!selection.id_departement) return [];
    // filières du département sélectionné (l'arborescence vient du référentiel)
    const filieresDuDept = new Set(
      index.departementParId.get(selection.id_departement)?.filieres?.map((f) => f.id) ?? []
    );
    return lignes.filter((ligne) => filieresDuDept.has(ligne.id));
  }, [donnees, selection.id_departement, index]);

  const compteurAxes = useMemo(() => {
    const lignes = donnees?.compteurs?.axes ?? [];
    if (!selection.id_filiere) return [];
    const axesDeLaFiliere = new Set(
      [...index.axeParId.values()]
        .filter((axe) => axe.id_filiere === selection.id_filiere)
        .map((axe) => axe.id)
    );
    return lignes.filter((ligne) => axesDeLaFiliere.has(ligne.id));
  }, [donnees, selection.id_filiere, index]);

  const compteurPromotions = donnees?.compteurs?.promotions ?? [];
  const pageDocuments = donnees?.documents;
  const total = pageDocuments?.total ?? 0;
  const nbPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  /* Prochain niveau du drill-down à afficher sous le fil d'Ariane. */
  const niveauCourant = selection.id_departement == null
    ? 'departements'
    : selection.id_filiere == null
      ? 'filieres'
      : selection.id_axe == null
        ? 'axes'
        : 'promotions';

  const carteSelectionnee = detail;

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
        <button type="button" onClick={rechargerReferentiels} className="btn-primaire max-w-xs">
          Réessayer
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-800">Explorateur</h1>
          <p className="mt-1 text-sm text-slate-500">
            Parcourez la GED par département, filière, axe et promotion — les compteurs
            reflètent vos droits d'accès.
          </p>
        </div>
        {/* Filtres : type de document + année académique (passent à la ligne en mobile) */}
        <div className="flex flex-wrap gap-2">
          <label className="sr-only" htmlFor="filtre-type">Filtre type de document</label>
          <select
            id="filtre-type"
            className="champ !w-auto text-sm"
            value={filtres.id_type}
            onChange={(e) => changerFiltre('id_type', e.target.value ? Number(e.target.value) : '')}
          >
            <option value="">Tous les types</option>
            {(referentiels?.types_documents ?? []).map((type) => (
              <option key={type.id} value={type.id}>{type.libelle}</option>
            ))}
          </select>
          <label className="sr-only" htmlFor="filtre-annee">Filtre année académique</label>
          <select
            id="filtre-annee"
            className="champ !w-auto text-sm"
            value={filtres.annee_academique}
            onChange={(e) => changerFiltre('annee_academique', e.target.value)}
          >
            <option value="">Toutes les années</option>
            {anneesAcademiques.map((annee) => (
              <option key={annee} value={annee}>{annee}</option>
            ))}
          </select>
        </div>
      </div>

      {/* Fil d'Ariane */}
      <nav aria-label="Fil d'Ariane" className="flex flex-wrap items-center gap-x-1 gap-y-1 text-sm">
        <button
          type="button"
          className={`rounded px-1.5 py-0.5 font-medium transition hover:bg-slate-200 ${
            selection.id_departement == null ? 'text-primaire' : 'text-slate-500'
          }`}
          onClick={() => choisir('id_departement', null)}
        >
          Tous les départements
        </button>
        {selection.id_departement != null ? (
          <>
            <span aria-hidden="true" className="text-slate-400">›</span>
            <button
              type="button"
              className={`rounded px-1.5 py-0.5 font-medium transition hover:bg-slate-200 ${
                selection.id_filiere == null ? 'text-primaire' : 'text-slate-500'
              }`}
              onClick={() => choisir('id_filiere', null)}
            >
              {index.departementParId.get(selection.id_departement)?.nom ?? `Département ${selection.id_departement}`}
            </button>
          </>
        ) : null}
        {selection.id_filiere != null ? (
          <>
            <span aria-hidden="true" className="text-slate-400">›</span>
            <button
              type="button"
              className={`rounded px-1.5 py-0.5 font-medium transition hover:bg-slate-200 ${
                selection.id_axe == null ? 'text-primaire' : 'text-slate-500'
              }`}
              onClick={() => choisir('id_axe', null)}
            >
              {index.filiereParId.get(selection.id_filiere)?.nom ?? `Filière ${selection.id_filiere}`}
            </button>
          </>
        ) : null}
        {selection.id_axe != null ? (
          <>
            <span aria-hidden="true" className="text-slate-400">›</span>
            <button
              type="button"
              className={`rounded px-1.5 py-0.5 font-medium transition hover:bg-slate-200 ${
                selection.id_promotion == null ? 'text-primaire' : 'text-slate-500'
              }`}
              onClick={() => choisir('id_promotion', null)}
            >
              {index.axeParId.get(selection.id_axe)?.nom ?? `Axe ${selection.id_axe}`}
            </button>
          </>
        ) : null}
        {selection.id_promotion != null ? (
          <>
            <span aria-hidden="true" className="text-slate-400">›</span>
            <span className="rounded px-1.5 py-0.5 font-medium text-primaire">
              {(donnees?.compteurs?.promotions ?? []).find((p) => p.id === selection.id_promotion)?.libelle ??
                `Promotion ${selection.id_promotion}`}
            </span>
          </>
        ) : null}
      </nav>

      {/* Drill-down vertical mobile / grilles multi-colonnes PC (section 7) */}
      <section aria-label="Niveaux de navigation">
        {niveauCourant === 'departements' ? (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {compteurDepartements.map((departement) => (
              <button
                key={departement.id}
                type="button"
                onClick={() => choisir('id_departement', departement.id)}
                className="carte flex items-center justify-between p-4 text-left transition hover:border-primaire/40 hover:shadow-md"
              >
                <span>
                  <span className="block font-semibold text-slate-800">{departement.nom}</span>
                  <span className="text-xs text-slate-500">{departement.code}</span>
                </span>
                <span className="rounded-full bg-primaire-pale px-2.5 py-1 text-xs font-bold text-primaire">
                  {departement.nb} document{departement.nb > 1 ? 's' : ''}
                </span>
              </button>
            ))}
          </div>
        ) : null}

        {niveauCourant === 'filieres' ? (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {compteurFilieres.map((filiere) => (
              <button
                key={filiere.id}
                type="button"
                onClick={() => choisir('id_filiere', filiere.id)}
                className="carte flex items-center justify-between p-4 text-left transition hover:border-primaire/40 hover:shadow-md"
              >
                <span>
                  <span className="block font-semibold text-slate-800">{filiere.nom}</span>
                  <span className="text-xs text-slate-500">{filiere.code}</span>
                </span>
                <span className="rounded-full bg-primaire-pale px-2.5 py-1 text-xs font-bold text-primaire">
                  {filiere.nb} document{filiere.nb > 1 ? 's' : ''}
                </span>
              </button>
            ))}
          </div>
        ) : null}

        {niveauCourant === 'axes' ? (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {compteurAxes.map((axe) => (
              <button
                key={axe.id}
                type="button"
                onClick={() => choisir('id_axe', axe.id)}
                className="carte flex items-center justify-between p-4 text-left transition hover:border-primaire/40 hover:shadow-md"
              >
                <span>
                  <span className="block font-semibold text-slate-800">{axe.nom}</span>
                  <span className="text-xs text-slate-500">Axe {axe.code}</span>
                </span>
                <span className="rounded-full bg-primaire-pale px-2.5 py-1 text-xs font-bold text-primaire">
                  {axe.nb} document{axe.nb > 1 ? 's' : ''}
                </span>
              </button>
            ))}
          </div>
        ) : null}

        {/* Niveau / Promotion : toujours proposé à partir du niveau axe (ou si les
            axes sont épuisés) */}
        {niveauCourant === 'axes' || niveauCourant === 'promotions' ? (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            {compteurPromotions.map((promotion) => (
              <button
                key={promotion.id}
                type="button"
                onClick={() =>
                  choisir('id_promotion', selection.id_promotion === promotion.id ? null : promotion.id)
                }
                className={`carte flex items-center justify-between gap-2 p-3 text-left transition hover:border-primaire/40 ${
                  selection.id_promotion === promotion.id ? 'border-primaire ring-1 ring-primaire/40' : ''
                }`}
              >
                <span>
                  <span className="block text-sm font-semibold text-slate-800">
                    {promotion.libelle}
                  </span>
                  <span className="text-xs text-slate-500">
                    N{promotion.niveau} · {promotion.annee_academique}
                  </span>
                </span>
                <span className="rounded-full bg-accent-pale px-2 py-0.5 text-xs font-bold text-amber-800">
                  {promotion.nb}
                </span>
              </button>
            ))}
          </div>
        ) : null}
      </section>

      {/* Documents de la sélection courante */}
      <section aria-label="Documents">
        <h2 className="mb-3 text-base font-bold text-slate-800">
          Documents <span className="text-sm font-medium text-slate-500">({total})</span>
        </h2>

        {erreur ? (
          <div className="space-y-3">
            <Alerte type="erreur" titre="Explorateur indisponible">
              {libelleErreur(erreur)}
            </Alerte>
            <button type="button" onClick={charger} className="btn-primaire max-w-xs">
              Réessayer
            </button>
          </div>
        ) : chargement ? (
          <div className="carte flex items-center gap-3 p-6" role="status" aria-live="polite">
            <div className="h-6 w-6 animate-spin rounded-full border-4 border-primaire/20 border-t-primaire" />
            <p className="text-sm text-slate-500">Chargement des documents…</p>
          </div>
        ) : (pageDocuments?.items ?? []).length === 0 ? (
          <div className="carte p-8 text-center text-sm text-slate-500">
            Aucun document dans ce périmètre.
          </div>
        ) : (
          <>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {pageDocuments.items.map((document) => (
                <CarteDocument
                  key={document.id}
                  document={document}
                  onClick={() => setIdDetail(document.id)}
                />
              ))}
            </div>

            {/* Pagination page / page_size */}
            {nbPages > 1 ? (
              <div className="mt-4 flex items-center justify-between">
                <button
                  type="button"
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-semibold text-slate-600 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page <= 1}
                >
                  ← Précédent
                </button>
                <p className="text-sm text-slate-500">Page {page} sur {nbPages}</p>
                <button
                  type="button"
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-semibold text-slate-600 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                  onClick={() => setPage((p) => Math.min(nbPages, p + 1))}
                  disabled={page >= nbPages}
                >
                  Suivant →
                </button>
              </div>
            ) : null}
          </>
        )}
      </section>

      {/* Panneau détail : latéral PC / plein écran mobile */}
      {idDetail != null ? (
        <div
          className="fixed inset-0 z-40 flex justify-end bg-primaire-fonce/50"
          onClick={fermerDetail}
          role="presentation"
        >
          <section
            className="h-full w-full overflow-y-auto bg-white shadow-xl sm:max-w-xl"
            onClick={(e) => e.stopPropagation()}
            aria-label="Détail du document"
          >
            {detailEnCours ? (
              <div className="flex items-center gap-3 p-6" role="status" aria-live="polite">
                <div className="h-6 w-6 animate-spin rounded-full border-4 border-primaire/20 border-t-primaire" />
                <p className="text-sm text-slate-500">Chargement du document…</p>
              </div>
            ) : erreurDetail ? (
              <div className="space-y-4 p-6">
                <Alerte type="erreur" titre="Détail indisponible">
                  {libelleErreur(erreurDetail)}
                </Alerte>
                <button
                  type="button"
                  onClick={fermerDetail}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-600 transition hover:bg-slate-50"
                >
                  Fermer
                </button>
              </div>
            ) : carteSelectionnee ? (
              <div className="space-y-5 p-5 sm:p-6">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h2 className="text-lg font-bold leading-snug text-slate-800">
                      {carteSelectionnee.titre}
                    </h2>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      <BadgeStatut statut={carteSelectionnee.statut} />
                      <BadgeSource source={carteSelectionnee.badge_source} />
                      <span className="rounded-full border border-slate-200 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                        {LIBELLES_VISIBILITE[carteSelectionnee.visibilite] ?? carteSelectionnee.visibilite}
                      </span>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={fermerDetail}
                    className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm font-semibold text-slate-600 transition hover:bg-slate-50"
                    aria-label="Fermer le détail"
                  >
                    ✕
                  </button>
                </div>

                {carteSelectionnee.description ? (
                  <p className="text-sm leading-relaxed text-slate-600">
                    {carteSelectionnee.description}
                  </p>
                ) : null}

                <dl className="grid grid-cols-1 gap-x-6 gap-y-2 rounded-lg border border-slate-200 p-4 text-sm sm:grid-cols-2">
                  <div>
                    <dt className="text-slate-500">Type</dt>
                    <dd className="font-medium text-slate-800">{carteSelectionnee.type?.libelle}</dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Module</dt>
                    <dd className="font-medium text-slate-800">
                      {carteSelectionnee.module?.code} — {carteSelectionnee.module?.nom}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Promotion</dt>
                    <dd className="font-medium text-slate-800">
                      {carteSelectionnee.promotion?.libelle} ({carteSelectionnee.annee_academique})
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Axe</dt>
                    <dd className="font-medium text-slate-800">
                      {carteSelectionnee.axe ? carteSelectionnee.axe.code : '—'}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Auteur</dt>
                    <dd className="font-medium text-slate-800">
                      {`${carteSelectionnee.auteur?.prenom ?? ''} ${carteSelectionnee.auteur?.nom ?? ''}`.trim()}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Origine</dt>
                    <dd className="font-medium text-slate-800">
                      {LIBELLES_ORIGINES[carteSelectionnee.origine] ?? carteSelectionnee.origine}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Créé le</dt>
                    <dd className="font-medium text-slate-800">{dateCourte(carteSelectionnee.date_creation)}</dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Statut</dt>
                    <dd className="font-medium text-slate-800">
                      {LIBELLES_STATUTS[carteSelectionnee.statut] ?? carteSelectionnee.statut}
                    </dd>
                  </div>
                </dl>

                {/* Versions : numéro, date, taille + aperçu/téléchargement */}
                <div>
                  <h3 className="mb-2 text-sm font-bold text-slate-800">
                    Versions ({carteSelectionnee.versions.length})
                  </h3>
                  <ul className="space-y-2">
                    {carteSelectionnee.versions.map((version) => (
                      <li
                        key={version.id}
                        className={`rounded-lg border p-3 text-sm ${
                          version.id === carteSelectionnee.id_version_courante
                            ? 'border-accent/50 bg-accent-pale/40'
                            : 'border-slate-200'
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-slate-800">
                            v{version.numero_version}
                            {version.id === carteSelectionnee.id_version_courante ? (
                              <span className="ml-2 rounded-full bg-accent px-2 py-0.5 text-[10px] font-bold text-sur-accent">
                                courante
                              </span>
                            ) : null}
                          </span>
                          <span className="text-xs text-slate-500">
                            {tailleLisible(version.taille_octets)} · {dateSeule(version.date_depot)}
                          </span>
                        </div>
                        {version.commentaire ? (
                          <p className="mt-1 text-xs italic text-slate-500">{version.commentaire}</p>
                        ) : null}
                        <div className="mt-2 flex flex-wrap gap-2">
                          <button
                            type="button"
                            className="rounded-lg border border-primaire px-3 py-1.5 text-xs font-semibold text-primaire transition hover:bg-primaire-pale"
                            onClick={() => ouvrirApercu(version.id)}
                            disabled={apercuEnCours}
                          >
                            {apercuEnCours ? 'Aperçu…' : 'Aperçu'}
                          </button>
                          <button
                            type="button"
                            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-600 transition hover:bg-slate-50"
                            onClick={() => lancerTelechargement(version.id)}
                          >
                            Télécharger
                          </button>
                        </div>
                      </li>
                    ))}
                  </ul>
                </div>

                {erreurApercu ? (
                  <Alerte type="erreur" titre="Aperçu indisponible">{erreurApercu}</Alerte>
                ) : null}

                {apercu ? (
                  mimeApercuRendu(apercu.mime) ? (
                    <div>
                      <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
                        Aperçu — {apercu.nomFichier}
                      </p>
                      {apercu.mime.startsWith('image/') ? (
                        <img
                          src={apercu.url}
                          alt={`Aperçu de ${carteSelectionnee.titre}`}
                          className="max-h-96 w-full rounded-lg border border-slate-200 object-contain"
                        />
                      ) : (
                        <iframe
                          src={apercu.url}
                          title={`Aperçu — ${carteSelectionnee.titre}`}
                          className="h-96 w-full rounded-lg border border-slate-200"
                        />
                      )}
                    </div>
                  ) : (
                    <Alerte type="info" titre="Aperçu non rendu">
                      Ce format (docx, pptx…) ne s'affiche pas dans le navigateur —
                      utilisez « Télécharger ».
                    </Alerte>
                  )
                ) : null}
              </div>
            ) : null}
          </section>
        </div>
      ) : null}
    </div>
  );
}
