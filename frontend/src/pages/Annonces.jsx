/* Page « Annonces » (Jalon 4) — publication ciblée (POST /annonces), rôles
 * ENSEIGNANT + MODERATEUR + ADMINISTRATEUR (garde de rôle sur la route /annonces ;
 * le RBAC serveur reste le contrôle final) :
 *
 *   - titre (1-200), contenu (1-5000, textarea avec compteur) ;
 *   - cible en 5 choix : CLASSE / PROMOTION / AXE / FILIERE / DEPARTEMENT, puis
 *     sélecteur de cible alimenté par GET /referentiels :
 *       * CLASSE -> module + promotion OBLIGATOIRES (contrat : une classe = un module
 *         enseigné à une promotion) -> corps {cible:'CLASSE', id_cible:<module>,
 *         id_promotion} ;
 *       * PROMOTION -> promotion ; AXE -> axe ; FILIERE -> filière ;
 *         DEPARTEMENT -> département ;
 *   - confirmation après publication : « Annonce diffusée à N destinataires »
 *     (nombre_destinataires de la réponse 201) ;
 *   - validations client bloquantes via validerAnnonce (utils/annonces.js), erreurs
 *     serveur uniformes via libelleErreur (404 INTROUVABLE sur la cible référentielle,
 *     422 VALIDATION_ERROR, 403 ACCES_REFUSE).
 */

import { useEffect, useMemo, useState } from 'react';
import Alerte from '../components/common/Alerte.jsx';
import useReferentiels from '../hooks/useReferentiels.js';
import { publierAnnonce } from '../api/annonces.js';
import { dateCourte } from '../utils/documents.js';
import { libelleErreur } from '../utils/erreurs.js';
import {
  confirmationPublication,
  LIBELLES_CIBLES_ANNONCE,
  validerAnnonce,
} from '../utils/annonces.js';

const TITRE_MAX = 200;
const CONTENU_MAX = 5000;

export default function Annonces() {
  const { referentiels } = useReferentiels();

  const [titre, setTitre] = useState('');
  const [contenu, setContenu] = useState('');
  const [cible, setCible] = useState('');
  const [idCible, setIdCible] = useState('');
  const [idPromotion, setIdPromotion] = useState('');
  const [erreurForm, setErreurForm] = useState(null);
  const [envoiEnCours, setEnvoiEnCours] = useState(false);
  const [annoncePubliee, setAnnoncePubliee] = useState(null); // AnnonceResponse

  /* Réinitialisation de la cible quand le choix change (CLASSE change le sens de id_cible). */
  useEffect(() => {
    setIdCible('');
  }, [cible]);

  const promotions = useMemo(
    () =>
      [...(referentiels?.promotions ?? [])].sort(
        (a, b) => a.niveau - b.niveau || String(a.code).localeCompare(String(b.code))
      ),
    [referentiels]
  );
  const modules = referentiels?.modules ?? [];
  const departements = referentiels?.departements ?? [];

  /* Options de cible selon le choix (référentiels, même style que l'Explorateur). */
  const optionsCible = useMemo(() => {
    if (cible === 'CLASSE') {
      return modules.map((m) => ({
        id: m.id,
        label: `${m.code} — ${m.nom}`,
      }));
    }
    if (cible === 'PROMOTION') {
      return promotions.map((p) => ({
        id: p.id,
        label: `${p.libelle} (N${p.niveau} — ${p.annee_academique})`,
      }));
    }
    if (cible === 'AXE') {
      return departements.flatMap((d) =>
        (d.filieres ?? []).flatMap((f) =>
          (f.axes ?? []).map((a) => ({ id: a.id, label: `${a.code} — ${a.nom} (${f.code})` }))
        )
      );
    }
    if (cible === 'FILIERE') {
      return departements.flatMap((d) =>
        (d.filieres ?? []).map((f) => ({ id: f.id, label: `${f.code} — ${f.nom}` }))
      );
    }
    if (cible === 'DEPARTEMENT') {
      return departements.map((d) => ({ id: d.id, label: d.nom }));
    }
    return [];
  }, [cible, modules, promotions, departements]);

  async function publier(evenement) {
    evenement.preventDefault();
    setAnnoncePubliee(null);
    setErreurForm(null);
    // garde bloquante client (CLASSE sans promotion, contenu vide/trop long…)
    const validation = validerAnnonce({
      titre,
      contenu,
      cible,
      id_cible: idCible,
      id_promotion: cible === 'CLASSE' ? idPromotion : null,
    });
    if (!validation.ok) {
      setErreurForm(validation.message);
      return;
    }
    setEnvoiEnCours(true);
    try {
      const reponse = await publierAnnonce({
        titre: titre.trim(),
        contenu: contenu.trim(),
        cible,
        id_cible: Number(idCible),
        // id_promotion N'EST envoyé QUE pour CLASSE (extra="forbid" côté back)
        ...(cible === 'CLASSE' ? { id_promotion: Number(idPromotion) } : {}),
      });
      setAnnoncePubliee(reponse);
      setTitre('');
      setContenu('');
      setCible('');
      setIdCible('');
      setIdPromotion('');
    } catch (erreurApi) {
      setErreurForm(libelleErreur(erreurApi));
    } finally {
      setEnvoiEnCours(false);
    }
  }

  const etiquetteCible =
    cible === 'CLASSE' ? 'Module enseigné' : `Cible ${LIBELLES_CIBLES_ANNONCE[cible] ?? ''}`;

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-800">Publier une annonce</h1>
        <p className="mt-1 text-sm text-slate-500">
          Diffusion ciblée aux comptes actifs : chaque destinataire reçoit une notification.
          Vous ne recevez jamais votre propre annonce.
        </p>
      </div>

      {annoncePubliee ? (
        <Alerte type="succes" titre="Annonce publiée">
          {confirmationPublication(annoncePubliee)} — cible{' '}
          {LIBELLES_CIBLES_ANNONCE[annoncePubliee.cible] ?? annoncePubliee.cible}, le{' '}
          {dateCourte(annoncePubliee.date_creation)}.
        </Alerte>
      ) : null}
      {erreurForm ? (
        <Alerte type="erreur" titre="Publication impossible">
          {erreurForm}
        </Alerte>
      ) : null}

      <form className="carte space-y-4 p-4" onSubmit={publier} aria-label="Publier une annonce">
        <div>
          <label className="etiquette" htmlFor="annonce-titre">
            Titre <span className="text-red-600">*</span>{' '}
            <span className="text-xs font-normal text-slate-400">
              ({titre.trim().length}/{TITRE_MAX})
            </span>
          </label>
          <input
            id="annonce-titre"
            type="text"
            value={titre}
            onChange={(evenement) => setTitre(evenement.target.value)}
            maxLength={TITRE_MAX}
            disabled={envoiEnCours}
            placeholder="Ex. : remise des rapports de stage avant le 30 janvier"
            className="champ"
          />
        </div>

        <div>
          <label className="etiquette" htmlFor="annonce-contenu">
            Contenu <span className="text-red-600">*</span>{' '}
            <span className="text-xs font-normal text-slate-400">
              ({contenu.trim().length}/{CONTENU_MAX})
            </span>
          </label>
          <textarea
            id="annonce-contenu"
            rows={6}
            value={contenu}
            onChange={(evenement) => setContenu(evenement.target.value)}
            disabled={envoiEnCours}
            placeholder="Texte de l'annonce transmis tel quel dans la notification des destinataires…"
            className="champ"
          />
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label className="etiquette" htmlFor="annonce-cible">
              Cible de diffusion <span className="text-red-600">*</span>
            </label>
            <select
              id="annonce-cible"
              value={cible}
              onChange={(evenement) => setCible(evenement.target.value)}
              disabled={envoiEnCours}
              className="champ"
            >
              <option value="">Choisir une cible…</option>
              {Object.entries(LIBELLES_CIBLES_ANNONCE).map(([cle, libelle]) => (
                <option key={cle} value={cle}>
                  {libelle}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="etiquette" htmlFor="annonce-cible-referentiel">
              {etiquetteCible || 'Cible'}{' '}
              {cible ? <span className="text-red-600">*</span> : null}
            </label>
            <select
              id="annonce-cible-referentiel"
              value={idCible}
              onChange={(evenement) => setIdCible(evenement.target.value)}
              disabled={envoiEnCours || !cible}
              className="champ"
            >
              <option value="">
                {cible ? 'Choisir dans les référentiels…' : 'Choisissez d\u2019abord une cible'}
              </option>
              {optionsCible.map((option) => (
                <option key={option.id} value={option.id}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>
          {cible === 'CLASSE' ? (
            <div className="sm:col-span-2">
              <label className="etiquette" htmlFor="annonce-promotion">
                Promotion <span className="text-red-600">*</span>
              </label>
              <select
                id="annonce-promotion"
                value={idPromotion}
                onChange={(evenement) => setIdPromotion(evenement.target.value)}
                disabled={envoiEnCours}
                className="champ"
              >
                <option value="">
                  Une classe = un module enseigné à une promotion — choisissez la promotion
                </option>
                {promotions.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.libelle} (N{p.niveau} — {p.annee_academique})
                  </option>
                ))}
              </select>
            </div>
          ) : null}
        </div>

        <button type="submit" className="btn-primaire !w-auto" disabled={envoiEnCours}>
          {envoiEnCours ? 'Publication en cours…' : 'Publier l\u2019annonce'}
        </button>
      </form>
    </div>
  );
}
