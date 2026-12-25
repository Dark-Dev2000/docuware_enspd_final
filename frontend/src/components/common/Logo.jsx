/* Logo GED ENSPD (SVG inline, aucune dépendance externe). */

export default function Logo({ variante = 'clair', taille = 'md' }) {
  const tailles = { sm: 'h-9 w-9', md: 'h-12 w-12', lg: 'h-16 w-16' };
  const texteCouleur = variante === 'clair' ? 'text-sur-primaire' : 'text-primaire';
  return (
    <div className="flex items-center gap-3">
      <span
        className={`${tailles[taille] ?? tailles.md} flex shrink-0 items-center justify-center rounded-xl bg-sur-primaire/10 ring-1 ring-sur-primaire/20`}
        aria-hidden="true"
      >
        <svg viewBox="0 0 48 48" className="h-2/3 w-2/3" fill="none">
          <rect x="10" y="8" width="28" height="32" rx="4" fill="#FFFFFF" />
          <rect x="16" y="16" width="16" height="3" rx="1.5" fill="#17633F" />
          <rect x="16" y="23" width="12" height="3" rx="1.5" fill="#17633F" />
          <rect x="16" y="30" width="14" height="3" rx="1.5" fill="#17633F" />
        </svg>
      </span>
      <span className="leading-tight">
        <span className={`block text-lg font-bold tracking-wide ${texteCouleur}`}>GED ENSPD</span>
        <span
          className={`block text-[11px] font-medium uppercase tracking-wider ${
            variante === 'clair' ? 'text-sur-primaire/70' : 'text-slate-500'
          }`}
        >
          Université de Douala
        </span>
      </span>
    </div>
  );
}
