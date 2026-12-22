/* Item de la file de modération (Jalon 3) — une carte cliquable de la bannette :
 * titre + badges STATUT (EN_ATTENTE) et SOURCE, référentiels du document, auteur,
 * taille, date de dépôt et commentaire du dépôt (DocumentQueueItem.commentaire).
 * La sélection ouvre le panneau d'examen (aperçu + décision) dans BannetteValidation.
 */

import BadgeSource from '../documents/BadgeSource.jsx';
import BadgeStatut from '../documents/BadgeStatut.jsx';
import { dateSeule, tailleLisible } from '../../utils/documents.js';

export default function ItemBannette({ item, selectionne = false, onSelectionner }) {
  const selectionActive =
    'border-primaire bg-primaire-pale/60 ring-2 ring-primaire/30';
  return (
    <button
      type="button"
      onClick={() => onSelectionner?.(item)}
      aria-pressed={selectionne}
      className={`carte flex w-full flex-col gap-2 p-4 text-left transition hover:border-primaire/40 hover:shadow-md focus:outline-none focus:ring-2 focus:ring-primaire/40 ${
        selectionne ? selectionActive : ''
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="font-semibold leading-snug text-slate-800">{item.titre}</p>
        <div className="flex flex-wrap gap-1.5">
          <BadgeStatut statut={item.statut} />
          <BadgeSource source={item.badge_source} />
        </div>
      </div>

      <div className="flex flex-wrap gap-1.5">
        <span className="rounded-full border border-slate-200 px-2 py-0.5 text-[11px] font-medium text-slate-600">
          {item.type?.libelle ?? '—'}
        </span>
        <span className="rounded-full border border-slate-200 px-2 py-0.5 text-[11px] font-medium text-slate-600">
          {item.module?.code ?? '—'}
        </span>
        <span className="rounded-full border border-slate-200 px-2 py-0.5 text-[11px] font-medium text-slate-600">
          {item.promotion?.libelle ?? '—'}
        </span>
        {item.axe ? (
          <span className="rounded-full border border-slate-200 px-2 py-0.5 text-[11px] font-medium text-slate-600">
            Axe {item.axe.code}
          </span>
        ) : null}
      </div>

      <div className="border-t border-slate-100 pt-2 text-xs text-slate-500">
        <p>
          {`${item.auteur?.prenom ?? ''} ${item.auteur?.nom ?? ''}`.trim() || 'Auteur inconnu'}
        </p>
        <p className="mt-0.5 flex flex-wrap gap-x-2">
          <span>{tailleLisible(item.taille)}</span>
          <span aria-hidden="true">·</span>
          <span>Déposé le {dateSeule(item.date_depot)}</span>
        </p>
        {/* Ceinture de sécurité UI (reprise résiduel Jalon 2) : un scan non terminé
         * n'est jamais proposé par le back — si TRAITEMENT_OCR apparaît, on le dit. */}
        {item.statut === 'TRAITEMENT_OCR' ? (
          <p className="mt-1.5 rounded-md bg-amber-50 px-2 py-1.5 font-semibold text-amber-800">
            OCR en cours…
          </p>
        ) : null}
        {item.commentaire ? (
          <p className="mt-1.5 rounded-md bg-slate-50 px-2 py-1.5 italic text-slate-600">
            « {item.commentaire} »
          </p>
        ) : null}
      </div>
    </button>
  );
}
