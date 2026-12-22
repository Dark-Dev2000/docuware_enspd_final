/* Formulaire de décision de modération (Jalon 3 + ceinture OCR Jalon 4) : Valider
 * (confirmation) ou Rejeter (motif OBLIGATOIRE — bouton désactivé tant que le motif
 * est vide, validation bloquante client via validerDecision, sans jamais doubler le
 * contrôle serveur qui reste le contrôle final : 422 / 409 DEJA_TRAITEE /
 * 403 HORS_PERIMETRE gérés par la page via l'objet erreur uniforme).
 * Ceinture de sécurité UI (reprise résiduel Jalon 2) : si l'item est en TRAITEMENT_OCR
 * (ocrEnCours), les DEUX boutons de décision sont désactivés — le back ne propose
 * jamais un scan non terminé, c'est une protection d'affichage supplémentaire.
 */

import { useState } from 'react';
import { validerDecision } from '../../utils/moderation.js';

export default function FormulaireDecision({
  item,
  enCours = false,
  erreur = null,
  ocrEnCours = false,
  onDecider,
}) {
  const [motif, setMotif] = useState('');
  const [erreurLocale, setErreurLocale] = useState(null);

  const motifVide = motif.trim() === '';
  const bloque = enCours || ocrEnCours;

  function confirmer(decision) {
    // garde bloquante client (motif requis si REJETE) avant tout appel réseau
    const validation = validerDecision(decision, motif);
    if (!validation.ok) {
      setErreurLocale(validation.message);
      return;
    }
    setErreurLocale(null);
    if (decision === 'VALIDE') {
      const ok = window.confirm(
        `Valider « ${item.titre} » ?\n\nLe document sera publié selon sa visibilité et l'auteur sera notifié.`
      );
      if (!ok) return;
    } else {
      const ok = window.confirm(
        `Rejeter « ${item.titre} » avec le motif saisi ?\n\nL'auteur sera notifié et pourra soumettre une nouvelle version.`
      );
      if (!ok) return;
    }
    onDecider?.(decision, motif);
  }

  return (
    <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-4">
      <p className="text-sm font-semibold text-slate-700">
        Décision de modération — version n°&nbsp;
        {item?.id_version ?? '—'}
      </p>

      {erreur ? (
        <p
          className="rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-sm font-semibold text-red-800"
          role="alert"
        >
          {erreur}
        </p>
      ) : null}
      {erreurLocale ? (
        <p
          className="rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-sm font-semibold text-red-800"
          role="alert"
        >
          {erreurLocale}
        </p>
      ) : null}

      <div>
        <label className="etiquette" htmlFor="motif-rejet">
          Motif du rejet <span className="text-red-600">*</span>
        </label>
        <textarea
          id="motif-rejet"
          rows={3}
          value={motif}
          onChange={(evenement) => {
            setMotif(evenement.target.value);
            if (erreurLocale) setErreurLocale(null);
          }}
          disabled={bloque}
          placeholder="Obligatoire en cas de rejet : expliquez à l'auteur ce qui doit être corrigé…"
          className="champ"
        />
        <p className="mt-1 text-xs text-slate-500">
          Transmis tel quel à l'auteur dans la notification de rejet. Facultatif pour une validation.
        </p>
      </div>

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => confirmer('VALIDE')}
          disabled={bloque}
          className="btn-accent !w-auto"
        >
          {ocrEnCours ? 'OCR en cours…' : enCours ? 'Décision en cours…' : 'Valider'}
        </button>
        <button
          type="button"
          onClick={() => confirmer('REJETE')}
          disabled={motifVide || bloque}
          title={
            ocrEnCours
              ? 'OCR en cours : décisions désactivées'
              : motifVide
                ? 'Saisissez un motif pour rejeter'
                : undefined
          }
          className="rounded-lg border border-red-300 bg-red-50 px-4 py-2.5 text-sm font-semibold text-red-800 transition enabled:hover:bg-red-100 disabled:cursor-not-allowed disabled:opacity-50"
        >
          Rejeter
        </button>
      </div>
    </div>
  );
}
