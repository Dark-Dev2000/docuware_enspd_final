/* Badge SOURCE d'un document (déduit côté back du rôle de l'auteur) :
 * Officiel — Enseignant (primaire), Modérateur, Admin (primaire foncé), Étudiant (gris).
 */

import { LIBELLES_SOURCES } from '../../utils/documents.js';

const STYLES = {
  ENSEIGNANT: 'bg-primaire text-white',
  MODERATEUR: 'bg-primaire-clair text-white',
  ADMIN: 'bg-primaire-fonce text-white',
  ETUDIANT: 'bg-slate-200 text-slate-700',
};

export default function BadgeSource({ source }) {
  const style = STYLES[source] ?? 'bg-slate-200 text-slate-700';
  const libelle = LIBELLES_SOURCES[source] ?? String(source ?? '—');
  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-semibold ${style}`}>
      {libelle}
    </span>
  );
}
