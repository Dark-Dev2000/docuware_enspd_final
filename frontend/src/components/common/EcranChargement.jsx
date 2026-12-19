/* Écran de chargement partagé (restauration de session, transitions). */

export default function EcranChargement({ label = 'Chargement…' }) {
  return (
    <div
      className="flex min-h-[40vh] flex-col items-center justify-center gap-3"
      role="status"
      aria-live="polite"
    >
      <div
        className="h-10 w-10 animate-spin rounded-full border-4 border-primaire/20 border-t-primaire"
        aria-hidden="true"
      />
      <p className="text-sm text-slate-500">{label}</p>
    </div>
  );
}
