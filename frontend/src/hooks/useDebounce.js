/* Hook utilitaire : valeur différée (anti-rebond) pour les futurs champs de
 * recherche du contrat (GET /documents/search?q=... au Jalon 3).
 * Aucun appel API ici : simple utilité client, conforme au contrat section 3.
 */

import { useEffect, useState } from 'react';

export function useDebounce(valeur, delaiMs = 300) {
  const [valeurDifferee, setValeurDifferee] = useState(valeur);

  useEffect(() => {
    const minuteur = window.setTimeout(() => setValeurDifferee(valeur), delaiMs);
    return () => window.clearTimeout(minuteur);
  }, [valeur, delaiMs]);

  return valeurDifferee;
}
