/* Formulaire d'avertissement / suspension (POST /moderation/avertissements) —
 * composant PARTAGÉ du Jalon 4 : onglet « Avertissements & suspension » du
 * AdminDashboard (cible choisie via SelecteurUtilisateur) et action « Avertir
 * l'auteur » de la fiche document (cible imposée = auteur, id_document pré-rempli).
 *
 * Champs : nature (AVERTISSEMENT | SUSPENSION), motif OBLIGATOIRE (1-1000,
 * validation bloquante via validerAvertissement), id_document optionnel.
 * Confirmations : nature AVERTISSEMENT -> confirmation simple ; nature SUSPENSION ->
 * confirmation renforcée « La cible ne pourra plus se connecter. Continuer ? ».
 * Le contrôle serveur reste le contrôle final (403 ACCES_REFUSE auto-ciblage /
 * rôle non ciblable, 404 INTROUVABLE — libellés uniformes gérés par le parent).
 */

import { useState } from 'react';
import {
  MESSAGE_CONFIRMATION_SUSPENSION,
  validerAvertissement,
} from '../../utils/moderation.js';

export default function FormulaireAvertissement({
  nomCible = null,
  idDocumentInitial = null,
  enCours = false,
  erreur = null,
  onSoumettre,
}) {
  const [nature, setNature] = useState('AVERTISSEMENT');
  const [motif, setMotif] = useState('');
  const [idDocument, setIdDocument] = useState(
    idDocumentInitial != null ? String(idDocumentInitial) : ''
  );
  const [erreurLocale, setErreurLocale] = useState(null);

  const motifVide = motif.trim() === '';

  function soumettre(evenement) {
    evenement.preventDefault();
    // garde bloquante client (nature + motif requis) avant tout appel réseau
    const validation = validerAvertissement({ nature, motif });
    if (!validation.ok) {
      setErreurLocale(validation.message);
      return;
    }
    setErreurLocale(null);
    if (nature === 'SUSPENSION') {
      const ok = window.confirm(
        `Confirmer la SUSPENSION de ${nomCible ?? 'ce compte'} ?\n\n${MESSAGE_CONFIRMATION_SUSPENSION} Continuer ?`
      );
      if (!ok) return;
    } else {
      const ok = window.confirm(
        `Émettre un avertissement à ${nomCible ?? 'ce compte'} ?\n\nL'intéressé sera notifié et l'action journalisée.`
      );
      if (!ok) return;
    }
    const idDocumentNombre = Number(idDocument);
    onSoumettre?.({
      nature,
      motif,
      id_document:
        Number.isInteger(idDocumentNombre) && idDocumentNombre > 0
          ? idDocumentNombre
          : null,
    });
  }

  return (
    <form onSubmit={soumettre} className="space-y-3" aria-label="Émettre un avertissement">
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
        <span className="etiquette">Nature de la mesure <span className="text-red-600">*</span></span>
        <div className="flex gap-2">
          {['AVERTISSEMENT', 'SUSPENSION'].map((choix) => (
            <button
              key={choix}
              type="button"
              disabled={enCours}
              onClick={() => setNature(choix)}
              aria-pressed={nature === choix}
              className={`flex-1 rounded-lg border px-3 py-2 text-sm font-semibold transition disabled:opacity-50 ${
                nature === choix
                  ? 'border-primaire bg-primaire-pale text-primaire'
                  : 'border-slate-300 bg-white text-slate-600 hover:bg-slate-50'
              }`}
            >
              {choix === 'AVERTISSEMENT' ? 'Avertissement' : 'Suspension'}
            </button>
          ))}
        </div>
      </div>

      <div>
        <label className="etiquette" htmlFor="avertissement-motif">
          Motif <span className="text-red-600">*</span>
        </label>
        <textarea
          id="avertissement-motif"
          rows={3}
          value={motif}
          onChange={(evenement) => {
            setMotif(evenement.target.value);
            if (erreurLocale) setErreurLocale(null);
          }}
          disabled={enCours}
          placeholder="Obligatoire : expliquez la mesure (1000 caractères maximum)…"
          className="champ"
        />
      </div>

      <div>
        <label className="etiquette" htmlFor="avertissement-document">
          Document de contexte (optionnel)
        </label>
        <input
          id="avertissement-document"
          type="number"
          min="1"
          value={idDocument}
          onChange={(evenement) => setIdDocument(evenement.target.value)}
          disabled={enCours || idDocumentInitial != null}
          placeholder="Identifiant du document lié…"
          className="champ"
        />
        {idDocumentInitial != null ? (
          <p className="mt-1 text-xs text-slate-500">
            Pré-rempli depuis la fiche du document en cours.
          </p>
        ) : null}
      </div>

      {nature === 'SUSPENSION' ? (
        <p className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm font-medium text-amber-800" role="note">
          Une suspension empêche immédiatement la connexion du compte.
        </p>
      ) : null}

      <button
        type="submit"
        disabled={motifVide || enCours}
        title={motifVide ? 'Saisissez un motif obligatoire' : undefined}
        className="btn-primaire"
      >
        {enCours
          ? 'Envoi en cours…'
          : nature === 'SUSPENSION'
            ? 'Suspendre le compte'
            : 'Émettre l\u2019avertissement'}
      </button>
    </form>
  );
}
