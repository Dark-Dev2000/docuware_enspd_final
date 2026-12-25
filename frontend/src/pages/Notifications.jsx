/* Page « Notifications » (Jalon 3 + Jalon 4) — centre de notifications :
 *
 *   GET   /api/notifications           query : lues (true|false|absent), page, page_size
 *   PATCH /api/notifications/{id}/read -> {id, lue: true} ; 404 si autrui (jamais affiché)
 *
 * - liste paginée triée par date décroissante (serveur) : pastille lu/non-lu, type,
 *   titre, contenu, lien « Ouvrir le document » vers /documents/{id_document} SEULEMENT
 *   si id_document est non null (annonces, nominations, suspensions… n'en portent pas),
 *   date ; les NOUVEAUX types du Jalon 4 (ANNONCE, AVERTISSEMENT, SUSPENSION,
 *   NOMINATION_MODERATEUR, MODIFICATION_PERIMETRE, REVOCATION_MODERATEUR,
 *   NOUVELLE_REQUETE, REQUETE_TRAITEE, SUPPRESSION_DOCUMENT, ARCHIVAGE) sont libellés
 *   en français via LIBELLES_TYPES_NOTIFICATION (utils/moderation.js) — le hook
 *   useNotifications (polling 60 s) reste inchangé, les nouveaux types arrivent
 *   naturellement dans le badge non-lues ;
 * - « Marquer comme lue » par item ; « Tout marquer comme lu » en séquentiel sur les
 *   items non-lus de la page courante (SANS nouvelle route) ;
 * - erreurs uniformes ; SERVICE_INDISPONIBLE -> bandeau + bouton Réessayer.
 */

import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import Alerte from '../components/common/Alerte.jsx';
import useNotifications from '../hooks/useNotifications.js';
import { lister, marquerLue } from '../api/notifications.js';
import { libelleErreur } from '../utils/erreurs.js';
import { LIBELLES_TYPES_NOTIFICATION } from '../utils/moderation.js';
import { dateCourte } from '../utils/documents.js';

const PAGE_SIZE = 20;

const FILTRES = [
  { cle: '', label: 'Toutes' },
  { cle: 'false', label: 'Non lues' },
  { cle: 'true', label: 'Lues' },
];

export default function Notifications() {
  const { marquerLue: marquerLuePartagee, charger: rafraichirBadge } = useNotifications();

  const [boite, setBoite] = useState(null); // NotificationListResponse (page courante)
  const [chargement, setChargement] = useState(true);
  const [erreur, setErreur] = useState(null);
  const [filtre, setFiltre] = useState('');
  const [page, setPage] = useState(1);

  const [lueEnCours, setLueEnCours] = useState(null); // id en cours de marquage
  const [toutEnCours, setToutEnCours] = useState(false);
  const [erreurAction, setErreurAction] = useState(null);

  const chargerBoite = useCallback(
    async (pageDemandee = page, filtreDemande = filtre) => {
      setChargement(true);
      setErreur(null);
      try {
        const reponse = await lister({
          lues: filtreDemande, // '' filtré par le module API -> sans le paramètre
          page: pageDemandee,
          page_size: PAGE_SIZE,
        });
        if ((reponse?.items?.length ?? 0) === 0 && pageDemandee > 1) {
          return chargerBoite(pageDemandee - 1, filtreDemande);
        }
        setBoite(reponse);
        setPage(reponse?.page ?? pageDemandee);
      } catch (erreurApi) {
        setErreur(erreurApi);
      } finally {
        setChargement(false);
      }
    },
    // dépendances vides : la page et le filtre sont toujours passés explicitement
    // eslint-disable-next-line react-hooks/exhaustive-deps
    []
  );

  useEffect(() => {
    chargerBoite(1, '');
  }, [chargerBoite]);

  async function marquerUne(id) {
    setErreurAction(null);
    setLueEnCours(id);
    try {
      await marquerLue(id); // PATCH + compteur partagé rafraîchi par le hook
      await chargerBoite();
    } catch (erreurApi) {
      setErreurAction(libelleErreur(erreurApi));
    } finally {
      setLueEnCours(null);
    }
  }

  /* Tout marquer comme lu : séquentiel sur les non-lues de la page courante,
   * sans nouvelle route (le contrat n'expose pas de PATCH en masse). */
  async function toutMarquerLu() {
    const nonLuesPage = (boite?.items ?? []).filter((n) => !n.lue);
    if (nonLuesPage.length === 0) return;
    setToutEnCours(true);
    setErreurAction(null);
    try {
      for (const notification of nonLuesPage) {
        await marquerLue(notification.id);
      }
      rafraichirBadge();
      await chargerBoite();
    } catch (erreurApi) {
      setErreurAction(libelleErreur(erreurApi));
      await chargerBoite(); // état réel après l'échec éventuel
    } finally {
      setToutEnCours(false);
    }
  }

  const items = boite?.items ?? [];
  const nombreNonLuesPage = items.filter((n) => !n.lue).length;
  const totalPages =
    boite && boite.page_size > 0
      ? Math.max(1, Math.ceil(boite.total / boite.page_size))
      : 1;

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-800">Notifications</h1>
          <p className="mt-1 text-sm text-slate-500">
            Décisions de modération, annonces, avertissements et suivi de vos documents.
            {boite ? ` ${boite.non_lues} non lue${boite.non_lues > 1 ? 's' : ''}.` : ''}
          </p>
        </div>
        <button
          type="button"
          onClick={toutMarquerLu}
          disabled={toutEnCours || nombreNonLuesPage === 0}
          className="btn-accent !w-auto"
          title={
            nombreNonLuesPage === 0
              ? 'Aucune notification non lue sur cette page'
              : `Marquer ${nombreNonLuesPage} notification(s) comme lue(s)`
          }
        >
          {toutEnCours ? 'Marquage en cours…' : 'Tout marquer comme lu'}
        </button>
      </div>

      {/* Filtre Toutes / Non lues / Lues */}
      <div className="flex gap-1 rounded-xl border border-slate-200 bg-white p-1" role="tablist" aria-label="Filtre des notifications">
        {FILTRES.map((entree) => (
          <button
            key={entree.cle}
            type="button"
            role="tab"
            aria-selected={filtre === entree.cle}
            onClick={() => {
              setFiltre(entree.cle);
              chargerBoite(1, entree.cle);
            }}
            className={`flex-1 rounded-lg px-3 py-2 text-sm font-semibold transition ${
              filtre === entree.cle
                ? 'bg-primaire text-white'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            {entree.label}
          </button>
        ))}
      </div>

      {erreurAction ? (
        <Alerte type="erreur" titre="Action impossible">
          {erreurAction}
        </Alerte>
      ) : null}

      {erreur ? (
        <div className="space-y-4">
          <Alerte type="erreur" titre="Notifications indisponibles">
            {libelleErreur(erreur)}
          </Alerte>
          <button
            type="button"
            onClick={() => chargerBoite()}
            className="btn-primaire max-w-xs"
          >
            Réessayer
          </button>
        </div>
      ) : null}

      {chargement ? (
        <div className="carte flex items-center gap-3 p-6" role="status" aria-live="polite">
          <div className="h-6 w-6 animate-spin rounded-full border-4 border-primaire/20 border-t-primaire" />
          <p className="text-sm text-slate-500">Chargement des notifications…</p>
        </div>
      ) : null}

      {!chargement && !erreur && items.length === 0 ? (
        <div className="carte border-dashed p-8 text-center">
          <p className="text-sm font-medium text-slate-600">
            {filtre === 'false'
              ? 'Aucune notification non lue — vous êtes à jour.'
              : 'Aucune notification pour le moment.'}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Les décisions de modération sur vos documents apparaîtront ici.
          </p>
        </div>
      ) : null}

      {!chargement && items.length > 0 ? (
        <>
          <ul className="space-y-3">
            {items.map((notification) => (
              <li
                key={notification.id}
                className={`carte flex flex-col gap-2 p-4 sm:flex-row sm:items-start ${
                  notification.lue ? '' : 'border-primaire/40 bg-primaire-pale/40'
                }`}
              >
                {/* Pastille état lu / non-lu */}
                <span
                  className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${
                    notification.lue ? 'bg-slate-300' : 'bg-accent'
                  }`}
                  title={notification.lue ? 'Lue' : 'Non lue'}
                  aria-hidden="true"
                />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p
                      className={`text-sm ${
                        notification.lue
                          ? 'font-medium text-slate-700'
                          : 'font-bold text-slate-900'
                      }`}
                    >
                      {notification.titre}
                    </p>
                    <span className="rounded-full border border-slate-200 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                      {LIBELLES_TYPES_NOTIFICATION[notification.type] ?? notification.type}
                    </span>
                  </div>
                  {notification.contenu ? (
                    <p className="mt-1 text-sm leading-relaxed text-slate-600">
                      {notification.contenu}
                    </p>
                  ) : null}
                  <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
                    <span className="text-slate-500">{dateCourte(notification.date_creation)}</span>
                    {notification.id_document ? (
                      <Link
                        to={`/documents/${notification.id_document}`}
                        className="font-semibold text-primaire underline hover:text-primaire/80"
                      >
                        Ouvrir le document
                      </Link>
                    ) : null}
                    {!notification.lue ? (
                      <button
                        type="button"
                        onClick={() => marquerUne(notification.id)}
                        disabled={lueEnCours === notification.id || toutEnCours}
                        className="font-semibold text-amber-800 underline hover:text-amber-800/80 disabled:opacity-50"
                      >
                        {lueEnCours === notification.id ? 'Marquage…' : 'Marquer comme lue'}
                      </button>
                    ) : (
                      <span className="text-slate-400">Lue</span>
                    )}
                  </div>
                </div>
              </li>
            ))}
          </ul>

          <div className="flex items-center justify-between gap-3">
            <button
              type="button"
              className="btn-primaire !w-auto"
              onClick={() => chargerBoite(page - 1)}
              disabled={page <= 1 || chargement}
            >
              ← Précédent
            </button>
            <span className="text-xs font-medium text-slate-500">
              Page {boite.page} / {totalPages} — {boite.total} notification
              {boite.total > 1 ? 's' : ''}
            </span>
            <button
              type="button"
              className="btn-primaire !w-auto"
              onClick={() => chargerBoite(page + 1)}
              disabled={page >= totalPages || chargement}
            >
              Suivant →
            </button>
          </div>
        </>
      ) : null}
    </div>
  );
}
