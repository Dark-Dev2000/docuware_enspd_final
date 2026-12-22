/* Carte document de l'Explorateur et de la Recherche — contrat section 7 : titre,
 * badges STATUT + SOURCE, type, module, promotion, auteur, taille lisible, date de
 * dépôt. Grille multi-colonnes sur tablette/PC, pile verticale sur mobile.
 * Jalon 3 : prop optionnelle `extrait` — TEXTE BRUT renvoyé par GET /documents/search
 * (ts_headline surligné entre [crochets]). Affiché TEL QUEL en texte React — JAMAIS
 * via innerHTML ni dangerouslySetInnerHTML (le texte du back ne contient aucune
 * balise, mais la défense XSS est structurelle : React échappe le contenu).
 */

import BadgeSource from './BadgeSource.jsx';
import BadgeStatut from './BadgeStatut.jsx';
import { dateSeule, tailleLisible } from '../../utils/documents.js';

export default function CarteDocument({ document: doc, extrait = null, onClick }) {
  return (
    <button
      type="button"
      onClick={() => onClick?.(doc)}
      className="carte flex h-full w-full flex-col gap-2 p-4 text-left transition hover:border-primaire/40 hover:shadow-md focus:outline-none focus:ring-2 focus:ring-primaire/40"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="font-semibold leading-snug text-slate-800">{doc.titre}</p>
        <div className="flex flex-wrap gap-1.5">
          <BadgeStatut statut={doc.statut} progression={doc.progression_ocr} />
        </div>
      </div>

      {/* Extrait plein texte (recherche Jalon 3) : texte brut TEL QUEL, jamais en HTML */}
      {typeof extrait === 'string' && extrait.trim() !== '' ? (
        <p className="line-clamp-3 rounded-md bg-slate-50 px-2 py-1.5 text-xs italic leading-relaxed text-slate-600">
          {extrait}
        </p>
      ) : null}

      <div className="flex flex-wrap gap-1.5">
        <BadgeSource source={doc.badge_source} />
        <span className="rounded-full border border-slate-200 px-2 py-0.5 text-[11px] font-medium text-slate-600">
          {doc.type?.libelle ?? '—'}
        </span>
        <span className="rounded-full border border-slate-200 px-2 py-0.5 text-[11px] font-medium text-slate-600">
          {doc.module?.code ?? '—'}
        </span>
        <span className="rounded-full border border-slate-200 px-2 py-0.5 text-[11px] font-medium text-slate-600">
          {doc.promotion?.code ?? '—'}
        </span>
      </div>

      <div className="mt-auto border-t border-slate-100 pt-2 text-xs text-slate-500">
        <p>
          {`${doc.auteur?.prenom ?? ''} ${doc.auteur?.nom ?? ''}`.trim() || 'Auteur inconnu'}
        </p>
        <p className="mt-0.5 flex flex-wrap gap-x-2">
          <span>{tailleLisible(doc.taille)}</span>
          <span aria-hidden="true">·</span>
          <span>Déposé le {dateSeule(doc.date_depot)}</span>
        </p>
      </div>
    </button>
  );
}
