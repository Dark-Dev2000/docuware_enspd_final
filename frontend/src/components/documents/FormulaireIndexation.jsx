/* Formulaire d'indexation COMMUN aux trois onglets du Dépôt (Jalon 2) :
 * fichier importé, scan OCR et création directe Markdown -> PDF.
 *
 * Champs (contrat POST /documents et POST /ocr/scan — AUCUN champ de plus) :
 *   titre (requis), description, type de document, promotion, axe (optionnel,
 *   affiché seulement pour les filières divisées au niveau de la promotion),
 *   module (filtré selon l'axe choisi, sinon groupé par filière/axe),
 *   visibilité (5 valeurs, défaut PROMOTION), commentaire.
 *
 * annee_academique N'EST PAS envoyée (le back la déduit de la promotion) et
 * badge_source est déduit du rôle. Les erreurs 422 du back (details[] champ par
 * champ) s'affichent sous chaque champ concerné.
 */

import { LIBELLES_VISIBILITE } from '../../utils/documents.js';
import { indexReferentiels, promotionsTriees } from '../../hooks/useReferentiels.js';

const VALEURS_INITIALES = {
  titre: '',
  description: '',
  id_type: '',
  id_promotion: '',
  id_axe: '',
  id_module: '',
  visibilite: 'PROMOTION',
  commentaire: '',
};

/** Filières divisées en axes (niveau_debut_division renseigné et axes présents). */
function filieresDivisees(referentiels) {
  const filieres = [];
  for (const departement of referentiels?.departements ?? []) {
    for (const filiere of departement.filieres ?? []) {
      if ((filiere.axes ?? []).length > 0) {
        filieres.push(filiere);
      }
    }
  }
  return filieres;
}

/** Liste des axes proposables pour un niveau de promotion (filières divisées). */
function axesProposes(referentiels, niveau) {
  const axes = [];
  for (const filiere of filieresDivisees(referentiels)) {
    if (niveau >= (filiere.niveau_debut_division ?? 0)) {
      for (const axe of filiere.axes ?? []) {
        if (!axes.some((a) => a.id === axe.id)) {
          axes.push({ ...axe, filiere: { id: filiere.id, code: filiere.code } });
        }
      }
    }
  }
  return axes;
}

export { VALEURS_INITIALES };

export default function FormulaireIndexation({
  referentiels,
  valeurs,
  onChange,
  erreursChamps = [],
  desactive = false,
}) {
  const { departementParId, filiereParId, axeParId } = indexReferentiels(referentiels);
  const promotions = promotionsTriees(referentiels);

  // erreur 422 champ par champ : {id_type: "…", id_module: "…", …}
  const erreurParChamp = {};
  for (const item of erreursChamps) {
    if (item.champ && !erreurParChamp[item.champ]) erreurParChamp[item.champ] = item.message;
  }

  const promotionChoisie = promotions.find((p) => p.id === valeurs.id_promotion);
  const axes = promotionChoisie
    ? axesProposes(referentiels, promotionChoisie.niveau)
    : [];
  const axeVisible = axes.length > 0;

  // modules selon axe choisi, sinon groupes par filière/axe
  let optionsModules = [];
  if (valeurs.id_axe) {
    optionsModules = (referentiels?.modules ?? []).filter(
      (m) => m.id_axe === valeurs.id_axe
    );
  } else {
    const groupes = new Map(); // libellé groupe -> modules
    for (const module_ of referentiels?.modules ?? []) {
      let libelleGroupe;
      if (module_.id_axe != null) {
        const axe = axeParId.get(module_.id_axe);
        const filiere = axe ? filiereParId.get(axe.id_filiere) : null;
        const departement = filiere ? departementParId.get(filiere.id_departement) : null;
        libelleGroupe = [
          departement?.code,
          filiere?.code,
          axe ? `axe ${axe.code}` : null,
        ]
          .filter(Boolean)
          .join(' / ');
      } else if (module_.id_filiere != null) {
        const filiere = filiereParId.get(module_.id_filiere);
        libelleGroupe = `${filiere?.code ?? 'Filière'} — tronc commun`;
      } else {
        libelleGroupe = 'Autres modules';
      }
      if (!groupes.has(libelleGroupe)) groupes.set(libelleGroupe, []);
      groupes.get(libelleGroupe).push(module_);
    }
    optionsModules = [...groupes.entries()];
  }

  const maj = (champ, valeur) => onChange({ ...valeurs, [champ]: valeur });

  /** Changement de promotion : réinitialise axe/module devenus incohérents. */
  const changerPromotion = (id) => {
    const suivantes = { ...valeurs, id_promotion: id };
    const promotion = promotions.find((p) => p.id === id);
    const axesSuivants = promotion ? axesProposes(referentiels, promotion.niveau) : [];
    if (axesSuivants.length === 0) suivantes.id_axe = '';
    if (
      suivantes.id_axe &&
      !axesSuivants.some((a) => a.id === suivantes.id_axe)
    ) {
      suivantes.id_axe = '';
    }
    if (
      suivantes.id_axe &&
      !(referentiels?.modules ?? []).some(
        (m) => m.id === suivantes.id_module && m.id_axe === suivantes.id_axe
      )
    ) {
      suivantes.id_module = '';
    }
    onChange(suivantes);
  };

  /** Changement d'axe : réinitialise le module s'il n'appartient plus à l'axe. */
  const changerAxe = (id) => {
    const suivantes = { ...valeurs, id_axe: id };
    if (
      suivantes.id_module &&
      !(referentiels?.modules ?? []).some(
        (m) => m.id === suivantes.id_module && (id === '' || m.id_axe === id)
      )
    ) {
      suivantes.id_module = '';
    }
    onChange(suivantes);
  };

  const erreurChampSimple = (champ) =>
    erreurParChamp[champ] ? (
      <p className="mt-1 text-xs font-medium text-red-600">{erreurParChamp[champ]}</p>
    ) : null;

  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
      <div className="sm:col-span-2">
        <label className="etiquette" htmlFor="titre-document">
          Titre du document <span className="text-red-600">*</span>
        </label>
        <input
          id="titre-document"
          type="text"
          className={`champ ${erreurParChamp.titre ? 'champ-erreur' : ''}`}
          value={valeurs.titre}
          onChange={(e) => maj('titre', e.target.value)}
          maxLength={255}
          required
          disabled={desactive}
          placeholder="Ex. : Chapitre 3 — Analyse numérique"
        />
        {erreurChampSimple('titre')}
      </div>

      <div className="sm:col-span-2">
        <label className="etiquette" htmlFor="description-document">
          Description <span className="text-slate-400">(optionnel)</span>
        </label>
        <textarea
          id="description-document"
          rows={2}
          className="champ"
          value={valeurs.description}
          onChange={(e) => maj('description', e.target.value)}
          disabled={desactive}
          placeholder="Résumé, consignes d'usage…"
        />
      </div>

      <div>
        <label className="etiquette" htmlFor="type-document">
          Type de document <span className="text-red-600">*</span>
        </label>
        <select
          id="type-document"
          className={`champ ${erreurParChamp.id_type ? 'champ-erreur' : ''}`}
          value={valeurs.id_type}
          onChange={(e) => maj('id_type', e.target.value ? Number(e.target.value) : '')}
          required
          disabled={desactive}
        >
          <option value="">— Choisir un type —</option>
          {(referentiels?.types_documents ?? []).map((type) => (
            <option key={type.id} value={type.id}>
              {type.libelle}
            </option>
          ))}
        </select>
        {erreurChampSimple('id_type')}
      </div>

      <div>
        <label className="etiquette" htmlFor="promotion-document">
          Promotion <span className="text-red-600">*</span>
        </label>
        <select
          id="promotion-document"
          className={`champ ${erreurParChamp.id_promotion ? 'champ-erreur' : ''}`}
          value={valeurs.id_promotion}
          onChange={(e) => changerPromotion(e.target.value ? Number(e.target.value) : '')}
          required
          disabled={desactive}
        >
          <option value="">— Choisir une promotion —</option>
          {promotions.map((promotion) => (
            <option key={promotion.id} value={promotion.id}>
              {promotion.libelle} ({promotion.annee_academique})
            </option>
          ))}
        </select>
        {erreurChampSimple('id_promotion')}
      </div>

      {axeVisible ? (
        <div>
          <label className="etiquette" htmlFor="axe-document">
            Axe <span className="text-slate-400">(optionnel)</span>
          </label>
          <select
            id="axe-document"
            className={`champ ${erreurParChamp.id_axe ? 'champ-erreur' : ''}`}
            value={valeurs.id_axe}
            onChange={(e) => changerAxe(e.target.value ? Number(e.target.value) : '')}
            disabled={desactive}
          >
            <option value="">— Aucun axe —</option>
            {axes.map((axe) => (
              <option key={axe.id} value={axe.id}>
                {axe.code} ({axe.filiere.code})
              </option>
            ))}
          </select>
          {erreurChampSimple('id_axe')}
        </div>
      ) : null}

      <div>
        <label className="etiquette" htmlFor="module-document">
          Module <span className="text-red-600">*</span>
        </label>
        <select
          id="module-document"
          className={`champ ${erreurParChamp.id_module ? 'champ-erreur' : ''}`}
          value={valeurs.id_module}
          onChange={(e) => maj('id_module', e.target.value ? Number(e.target.value) : '')}
          required
          disabled={desactive}
        >
          <option value="">— Choisir un module —</option>
          {valeurs.id_axe
            ? optionsModules.map((module_) => (
                <option key={module_.id} value={module_.id}>
                  {module_.code} — {module_.nom}
                </option>
              ))
            : optionsModules.map(([libelleGroupe, modulesGroupe]) => (
                <optgroup key={libelleGroupe} label={libelleGroupe}>
                  {modulesGroupe.map((module_) => (
                    <option key={module_.id} value={module_.id}>
                      {module_.code} — {module_.nom}
                    </option>
                  ))}
                </optgroup>
              ))}
        </select>
        {erreurChampSimple('id_module')}
      </div>

      <div>
        <label className="etiquette" htmlFor="visibilite-document">
          Visibilité <span className="text-red-600">*</span>
        </label>
        <select
          id="visibilite-document"
          className="champ"
          value={valeurs.visibilite}
          onChange={(e) => maj('visibilite', e.target.value)}
          disabled={desactive}
        >
          {Object.entries(LIBELLES_VISIBILITE).map(([valeur, libelle]) => (
            <option key={valeur} value={valeur}>
              {libelle}
            </option>
          ))}
        </select>
        <p className="mt-1 text-xs text-slate-500">
          Par défaut, le document est réservé à votre promotion.
        </p>
      </div>

      <div className="sm:col-span-2">
        <label className="etiquette" htmlFor="commentaire-document">
          Commentaire <span className="text-slate-400">(optionnel, joint à la version)</span>
        </label>
        <input
          id="commentaire-document"
          type="text"
          className="champ"
          value={valeurs.commentaire}
          onChange={(e) => maj('commentaire', e.target.value)}
          disabled={desactive}
          placeholder="Ex. : version corrigée après la séance 4"
        />
      </div>
    </div>
  );
}
