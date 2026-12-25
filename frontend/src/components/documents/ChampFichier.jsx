/* Champ « choisir un fichier » 100 % francisé (lot 4 — refonte-ui).
 *
 * DÉFAUT RÉSOLU : l'input `type="file"` natif du navigateur rend ses libellés
 * dans la LOCALE DU NAVIGATEUR — Chromium en anglais (locale d'un jury non
 * configuré en français) affichait ses libellés natifs anglophones de choix et
 * d'absence de fichier au cœur de l'interface française (Dépôt « Importer un
 * fichier » et fiche document « Ajouter une version »). Ces textes ne sont pas
 * traduisibles en JavaScript (pseudo-éléments natifs) : le « chrome » du champ
 * est donc rendu par l'application, l'input natif restant le vrai sélecteur.
 *
 * PRÉSERVÉ (contrats inchangés pour les deux pages intégratrices) :
 *   - input natif toujours présent, masqué en sr-only : clic sur le label
 *     (htmlFor) = sélecteur natif, champ focusable au clavier ;
 *   - `name="fichier"` exposé au formulaire englobant : soumettreFichier lit
 *     form.elements.fichier (DepotIndexation) ;
 *   - comportement NON CONTRÔLÉ conservé (comme l'input natif qu'il remplace) :
 *     la prop onChange reçoit l'événement React TEL QUEL — contrat
 *     evenement.target.files[0] inchangé (validation dès la sélection) ;
 *   - anneau de focus focus-within (convention design system :ring-2 /40).
 */

import { useState } from 'react';
import { tailleLisible } from '../../utils/documents.js';

/** Libellé d'état du champ : « Aucun fichier choisi » ou « nom — taille » (fonction pure, pour les tests). */
export function libelleSelection(fichier, texteAucun = 'Aucun fichier choisi') {
  if (!fichier) return texteAucun;
  return `${fichier.name} — ${tailleLisible(fichier.size)}`;
}

export default function ChampFichier({
  id,
  name = 'fichier',
  accept,
  disabled = false,
  onChange,
  texteAucun = 'Aucun fichier choisi',
}) {
  // State d'affichage SEULEMENT : l'input reste non contrôlé (comme le natif).
  const [selection, setSelection] = useState(null);

  const gererChangement = (evenement) => {
    setSelection(evenement.target.files?.[0] ?? null);
    if (onChange) onChange(evenement);
  };

  return (
    <div className="champ flex flex-wrap items-center gap-x-4 gap-y-2 focus-within:border-primaire focus-within:ring-2 focus-within:ring-primaire/40">
      <input
        id={id}
        name={name}
        type="file"
        accept={accept}
        disabled={disabled}
        onChange={gererChangement}
        className="sr-only"
      />
      <label
        htmlFor={id}
        className={`inline-flex cursor-pointer items-center rounded-md bg-primaire-pale px-3 py-1.5 text-sm font-semibold text-primaire transition hover:bg-primaire/20 ${
          disabled ? 'pointer-events-none opacity-50' : ''
        }`}
      >
        Choisir un fichier…
      </label>
      <span aria-live="polite" className="min-w-0 break-all text-sm text-slate-600">
        {libelleSelection(selection, texteAucun)}
      </span>
    </div>
  );
}
