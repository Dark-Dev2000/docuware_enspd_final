/* Bandeau de message (info, succès, erreur) avec libellés UI contrôlés.
 * Le texte affiché provient toujours de libelleErreur() ou d'un texte littéral :
 * jamais d'objet brut, jamais undefined.
 */

const STYLES = {
  erreur: 'border-red-300 bg-red-50 text-red-800',
  succes: 'border-accent/40 bg-accent-pale text-amber-800',
  info: 'border-primaire/30 bg-primaire-pale text-primaire',
};

const TITRES = {
  erreur: 'Erreur',
  succes: 'Succès',
  info: 'Information',
};

export default function Alerte({ type = 'info', titre, children }) {
  const style = STYLES[type] ?? STYLES.info;
  const titreDefaut = TITRES[type] ?? TITRES.info;
  return (
    <div className={`rounded-lg border p-3 text-sm ${style}`} role={type === 'erreur' ? 'alert' : 'status'}>
      <p className="font-semibold">{titre || titreDefaut}</p>
      <div className="mt-1 leading-relaxed">{children}</div>
    </div>
  );
}
