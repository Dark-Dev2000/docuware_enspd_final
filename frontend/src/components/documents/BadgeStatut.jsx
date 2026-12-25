/* Badge de statut d'un document — couleurs du contrat section 7 :
 * TRAITEMENT_OCR ambre (+ progression % si fournie), EN_ATTENTE ambre,
 * VALIDE accent, REJETE rouge, ARCHIVE gris (rampes thématées du design system).
 */

import { LIBELLES_STATUTS } from '../../utils/documents.js';

const STYLES = {
  TRAITEMENT_OCR: 'bg-amber-100 text-amber-800 border-amber-300',
  EN_ATTENTE: 'bg-amber-100 text-amber-800 border-amber-300',
  VALIDE: 'bg-accent-pale text-amber-800 border-accent/40',
  REJETE: 'bg-red-100 text-red-800 border-red-300',
  ARCHIVE: 'bg-slate-200 text-slate-600 border-slate-300',
};

export default function BadgeStatut({ statut, progression = null }) {
  const style = STYLES[statut] ?? 'bg-slate-200 text-slate-600 border-slate-300';
  const libelle = LIBELLES_STATUTS[statut] ?? String(statut ?? '—');
  const afficheProgression =
    statut === 'TRAITEMENT_OCR' && Number.isFinite(Number(progression));
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${style}`}
    >
      {libelle}
      {afficheProgression ? ` ${Math.min(Number(progression), 100)}%` : ''}
    </span>
  );
}
