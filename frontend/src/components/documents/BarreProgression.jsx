/* Barre de progression accessible (envoi de fichier, traitement OCR). */

export default function BarreProgression({ valeur = 0, label = null }) {
  const pourcentage = Math.max(0, Math.min(Number(valeur) || 0, 100));
  return (
    <div>
      <div
        className="h-2.5 w-full overflow-hidden rounded-full bg-slate-200"
        role="progressbar"
        aria-valuenow={pourcentage}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div
          className="h-full rounded-full bg-accent transition-[width] duration-300"
          style={{ width: `${pourcentage}%` }}
        />
      </div>
      <p className="mt-1 text-xs font-medium text-slate-500">
        {label ?? `${pourcentage} %`}
      </p>
    </div>
  );
}
