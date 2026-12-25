/* Onglet « Utilisateurs » (B3, revue 2026-12-24) : annuaire v1.1 + rattachement
 * promotion/département des comptes (correction a posteriori des comptes inscrits
 * sans rattachement — une annonce ciblée ne leur parvenait jamais).
 * Route back : PATCH /api/admin/utilisateurs/{id}/affectation (ADMINISTRATEUR).
 * Le référentiel (promotions + départements) vient de la route PUBLIQUE
 * GET /api/referentiels/inscription.
 */
import { useCallback, useEffect, useState } from 'react';
import { activerEnseignant, affecterUtilisateur, listerUtilisateurs } from '../../api/admin.js';
import { referentielsInscription } from '../../api/auth.js';
import Alerte from '../common/Alerte.jsx';
import { libelleErreur } from '../../utils/erreurs.js';

const LIBELLES_ROLES = {
  ETUDIANT: 'Étudiant',
  ENSEIGNANT: 'Enseignant',
  MODERATEUR: 'Modérateur',
  ADMINISTRATEUR: 'Administrateur',
};

export default function OngletUtilisateurs() {
  const [recherche, setRecherche] = useState('');
  const [filtreRole, setFiltreRole] = useState('');
  const [page, setPage] = useState(1);
  const [donnees, setDonnees] = useState(null);
  const [referentiels, setReferentiels] = useState(null);
  const [enCours, setEnCours] = useState(false);
  const [alerte, setAlerte] = useState(null); // {type, texte}
  // éditation en cours : {id, id_promotion, id_departement}
  const [edition, setEdition] = useState(null);
  // C4 : activation en cours d'un compte enseignant (id)
  const [activationEnCours, setActivationEnCours] = useState(null);

  const charger = useCallback(async () => {
    setEnCours(true);
    try {
      const reponse = await listerUtilisateurs({
        q: recherche.trim() || undefined,
        role: filtreRole || undefined,
        page,
        page_size: 10,
      });
      setDonnees(reponse);
    } catch (erreur) {
      setAlerte({ type: 'erreur', texte: libelleErreur(erreur) });
    } finally {
      setEnCours(false);
    }
  }, [recherche, filtreRole, page]);

  useEffect(() => {
    referentielsInscription()
      .then(setReferentiels)
      .catch(() => setReferentiels(null));
  }, []);

  useEffect(() => {
    const minuteur = setTimeout(charger, recherche ? 400 : 0);
    return () => clearTimeout(minuteur);
  }, [charger, recherche]);

  function demarrerEdition(utilisateur) {
    setEdition({
      id: utilisateur.id,
      id_promotion: utilisateur.id_promotion ?? '',
      id_departement: utilisateur.id_departement ?? '',
    });
    setAlerte(null);
  }

  async function enregistrerAffectation(evenement) {
    evenement.preventDefault();
    if (!edition) return;
    setEnCours(true);
    setAlerte(null);
    try {
      const corps = {};
      if (edition.id_promotion !== '') corps.id_promotion = Number(edition.id_promotion);
      if (edition.id_departement !== '') corps.id_departement = Number(edition.id_departement);
      const reponse = await affecterUtilisateur(edition.id, corps);
      setAlerte({
        type: 'succes',
        texte: `Rattachement enregistré pour ${reponse.matricule} (promotion ${
          reponse.id_promotion ?? '—'
        }, département ${reponse.id_departement ?? '—'}).`,
      });
      setEdition(null);
      await charger();
    } catch (erreur) {
      setAlerte({ type: 'erreur', texte: libelleErreur(erreur) });
    } finally {
      setEnCours(false);
    }
  }

  /* C4 (revue 2026-12-24) : validation d'un compte ENSEIGNANT vérifié resté
   * EN_ATTENTE_VALIDATION — le compte passe ACTIF et peut publier. */
  async function validerEnseignant(utilisateur) {
    const ok = window.confirm(
      `Valider le compte enseignant ${utilisateur.matricule} (${utilisateur.nom} ${utilisateur.prenom}) ?\n\nLe compte passera au statut Actif : il pourra se connecter et publier directement.`
    );
    if (!ok) return;
    setActivationEnCours(utilisateur.id);
    setAlerte(null);
    try {
      const reponse = await activerEnseignant(utilisateur.id);
      setAlerte({
        type: 'succes',
        texte: `Compte ${reponse.matricule} validé : statut Actif.`,
      });
      await charger();
    } catch (erreur) {
      setAlerte({ type: 'erreur', texte: libelleErreur(erreur) });
    } finally {
      setActivationEnCours(null);
    }
  }

  return (
    <section className="space-y-4" aria-label="Utilisateurs et rattachements">
      <div className="flex flex-wrap items-end gap-3">
        <div>
          <label className="etiquette" htmlFor="recherche-utilisateurs">
            Recherche (matricule, nom, e-mail)
          </label>
          <input
            id="recherche-utilisateurs"
            type="search"
            className="champ"
            value={recherche}
            onChange={(e) => {
              setRecherche(e.target.value);
              setPage(1);
            }}
            placeholder="ex. 24G00123 ou NDJANGO"
          />
        </div>
        <div>
          <label className="etiquette" htmlFor="filtre-role">
            Rôle
          </label>
          <select
            id="filtre-role"
            className="champ"
            value={filtreRole}
            onChange={(e) => {
              setFiltreRole(e.target.value);
              setPage(1);
            }}
          >
            <option value="">Tous</option>
            <option value="ETUDIANT">Étudiants</option>
            <option value="ENSEIGNANT">Enseignants</option>
            <option value="MODERATEUR">Modérateurs</option>
            <option value="ADMINISTRATEUR">Administrateurs</option>
          </select>
        </div>
      </div>

      {alerte ? <Alerte type={alerte.type} texte={alerte.texte} /> : null}

      {edition ? (
        <form
          className="carte space-y-3 p-4"
          onSubmit={enregistrerAffectation}
          aria-label="Rattacher le compte"
        >
          <h2 className="text-sm font-bold text-slate-800">
            Rattacher le compte #{edition.id} (B3 : promotion + département)
          </h2>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="etiquette" htmlFor="edition-promotion">
                Promotion
              </label>
              <select
                id="edition-promotion"
                className="champ"
                value={edition.id_promotion}
                onChange={(e) => setEdition({ ...edition, id_promotion: e.target.value })}
              >
                <option value="">— Aucune —</option>
                {(referentiels?.promotions ?? []).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.libelle} ({p.code})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="etiquette" htmlFor="edition-departement">
                Département
              </label>
              <select
                id="edition-departement"
                className="champ"
                value={edition.id_departement}
                onChange={(e) => setEdition({ ...edition, id_departement: e.target.value })}
              >
                <option value="">— Aucun —</option>
                {(referentiels?.departements ?? []).map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.nom} ({d.code})
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div className="flex gap-2">
            <button type="submit" disabled={enCours} className="bouton-primaire">
              {enCours ? 'Enregistrement…' : 'Enregistrer'}
            </button>
            <button
              type="button"
              className="bouton-secondaire"
              onClick={() => setEdition(null)}
              disabled={enCours}
            >
              Annuler
            </button>
          </div>
        </form>
      ) : null}

      <div className="carte overflow-x-auto p-0">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-left text-xs uppercase tracking-wide text-slate-500">
              <th className="px-4 py-3">Compte</th>
              <th className="px-4 py-3">Rôle</th>
              <th className="px-4 py-3">Promotion / Département</th>
              <th className="px-4 py-3">Action</th>
            </tr>
          </thead>
          <tbody>
            {(donnees?.items ?? []).map((u) => (
              <tr key={u.id} className="border-b border-slate-100">
                <td className="px-4 py-3 font-semibold text-slate-800">
                  {u.matricule}
                  <span className="block text-xs font-normal text-slate-500">
                    {u.nom} {u.prenom}
                  </span>
                </td>
                <td className="px-4 py-3">{LIBELLES_ROLES[u.role] ?? u.role}</td>
                <td className="px-4 py-3 text-slate-600">
                  {u.id_promotion ?? '—'} / {u.id_departement ?? '—'}
                  {u.statut_compte === 'EN_ATTENTE_VALIDATION' ? (
                    <span className="mt-1 block text-xs font-semibold text-amber-600">
                      En attente de validation
                    </span>
                  ) : null}
                </td>
                <td className="px-4 py-3">
                  <div className="flex flex-wrap gap-1.5">
                    <button
                      type="button"
                      className="rounded-lg border border-primaire/40 bg-primaire-pale px-2.5 py-1.5 font-semibold text-primaire transition hover:bg-primaire/10"
                      onClick={() => demarrerEdition(u)}
                    >
                      Rattacher
                    </button>
                    {u.role === 'ENSEIGNANT' && u.statut_compte === 'EN_ATTENTE_VALIDATION' ? (
                      <button
                        type="button"
                        className="rounded-lg border border-accent/40 bg-accent-pale px-2.5 py-1.5 font-semibold text-amber-800 transition hover:bg-accent/10"
                        disabled={activationEnCours === u.id}
                        onClick={() => validerEnseignant(u)}
                      >
                        {activationEnCours === u.id ? 'Validation…' : 'Valider le compte'}
                      </button>
                    ) : null}
                  </div>
                </td>
              </tr>
            ))}
            {!enCours && (donnees?.items ?? []).length === 0 ? (
              <tr>
                <td colSpan={4} className="px-4 py-6 text-center text-slate-500">
                  Aucun compte pour cette recherche.
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>

      {donnees && donnees.total > donnees.page_size ? (
        <div className="flex items-center justify-between text-sm text-slate-600">
          <span>
            Page {donnees.page} / {Math.ceil(donnees.total / donnees.page_size)} — {donnees.total}{' '}
            comptes
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              className="bouton-secondaire"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              Précédent
            </button>
            <button
              type="button"
              className="bouton-secondaire"
              disabled={donnees.page >= Math.ceil(donnees.total / donnees.page_size)}
              onClick={() => setPage((p) => p + 1)}
            >
              Suivant
            </button>
          </div>
        </div>
      ) : null}
    </section>
  );
}
