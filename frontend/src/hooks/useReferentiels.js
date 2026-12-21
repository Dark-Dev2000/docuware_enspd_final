/* Hook « Référentiels » (Jalon 2) : charge GET /referentiels UNE SEULE fois.
 *
 * - garde anti double-appel StrictMode : la promesse est mémorisée au niveau du
 *   module, le second montage réutilise le même appel (pas de requête doublée) ;
 * - expose {referentiels, chargement, erreur, recharge} ;
 * - expose des helpers purs (exportés pour les tests) : promotionsTriées,
 *   modulesPour, filières/axes d'un département, index de libellés.
 *
 * En cas d'échec (par ex. SERVICE_INDISPONIBLE), l'erreur uniforme est posée dans
 * `erreur` et recharge() repart l'appel.
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import { getReferentiels } from '../api/referentiels.js';

// --- Garde anti double-appel (StrictMode) : un seul appel réseau partagé -------
let promessePartagee = null;
let donneesPartagees = null;
let erreurPartagee = null;

function lancerChargement() {
  promessePartagee = getReferentiels()
    .then((referentiels) => {
      donneesPartagees = referentiels;
      erreurPartagee = null;
      return referentiels;
    })
    .catch((erreur) => {
      // on garde l'erreur mais on permet un nouvel essai (recharge)
      erreurPartagee = erreur;
      promessePartagee = null;
      throw erreur;
    });
  return promessePartagee;
}

/** Promotions triées par niveau puis code (défensif, le back trie déjà par niveau). */
export function promotionsTriees(referentiels) {
  return [...(referentiels?.promotions ?? [])].sort(
    (a, b) => a.niveau - b.niveau || String(a.code).localeCompare(String(b.code))
  );
}

/**
 * Modules filtrés selon l'axe / la filière choisis :
 *   - idAxe fourni      -> modules portés par cet axe ;
 *   - sinon idFilière   -> modules de la filière (troncs communs TCO / SCO) ;
 *   - sinon             -> tous les modules.
 */
export function modulesPour(referentiels, { idAxe = null, idFiliere = null } = {}) {
  const modules = referentiels?.modules ?? [];
  if (idAxe != null) {
    return modules.filter((m) => m.id_axe === idAxe);
  }
  if (idFiliere != null) {
    return modules.filter((m) => m.id_filiere === idFiliere);
  }
  return modules;
}

/** Filières d'un département (sans les troncs communs, qui n'ont pas de département). */
export function filieresDe(referentiels, idDepartement) {
  const departement = (referentiels?.departements ?? []).find((d) => d.id === idDepartement);
  return departement?.filieres ?? [];
}

/** Index de libellés {departements, filieres, axes} pour les fils d'Ariane et badges.
 * Les axes sont enrichis d'id_filiere (le référentiel ne les porte pas : ils sont
 * déduits de l'arborescence départements -> filières -> axes). */
export function indexReferentiels(referentiels) {
  const departementParId = new Map();
  const filiereParId = new Map();
  const axeParId = new Map();
  for (const departement of referentiels?.departements ?? []) {
    departementParId.set(departement.id, departement);
    for (const filiere of departement.filieres ?? []) {
      filiereParId.set(filiere.id, filiere);
      for (const axe of filiere.axes ?? []) {
        axeParId.set(axe.id, { ...axe, id_filiere: filiere.id });
      }
    }
  }
  for (const filiere of referentiels?.filieres_tronc_commun ?? []) {
    if (!filiereParId.has(filiere.id)) filiereParId.set(filiere.id, filiere);
  }
  for (const module_ of referentiels?.modules ?? []) {
    if (module_.id_axe != null && !axeParId.has(module_.id_axe)) {
      // axe porté par un module : libellé minimal si hors arborescence
      axeParId.set(module_.id_axe, { id: module_.id_axe, code: `Axe ${module_.id_axe}`, nom: `Axe ${module_.id_axe}` });
    }
  }
  return { departementParId, filiereParId, axeParId };
}

export default function useReferentiels() {
  const [etat, setEtat] = useState(() => ({
    referentiels: donneesPartagees,
    chargement: !donneesPartagees && !erreurPartagee,
    erreur: erreurPartagee,
  }));
  const monte = useRef(true);

  useEffect(() => {
    monte.current = true;
    // données déjà présentes (second montage StrictMode) : rien à faire
    if (donneesPartagees) {
      setEtat({ referentiels: donneesPartagees, chargement: false, erreur: null });
      return;
    }
    if (!promessePartagee) {
      lancerChargement();
    }
    promessePartagee
      .then((referentiels) => {
        if (monte.current) {
          setEtat({ referentiels, chargement: false, erreur: null });
        }
      })
      .catch((erreur) => {
        if (monte.current) {
          setEtat({ referentiels: null, chargement: false, erreur });
        }
      });
    return () => {
      monte.current = false;
    };
  }, []);

  /** Nouvel essai après échec (nouvel appel réseau). */
  const recharge = useCallback(() => {
    setEtat((precedent) => ({ ...precedent, chargement: true, erreur: null }));
    if (!promessePartagee) {
      lancerChargement();
    }
    promessePartagee
      .then((referentiels) => {
        if (monte.current) {
          setEtat({ referentiels, chargement: false, erreur: null });
        }
      })
      .catch((erreur) => {
        if (monte.current) {
          setEtat({ referentiels: null, chargement: false, erreur });
        }
      });
  }, []);

  return etat;
}
