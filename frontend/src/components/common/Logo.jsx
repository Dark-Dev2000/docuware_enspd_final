/* Logo GED ENSPD (SVG inline, aucune dépendance externe).
 * Refonte 2 : marque académique — bouclier universitaire portant un livre
 * ouvert dont les lignes alternent marine et or (charte ENSPD réelle).
 * `revele` joue la révélation build-on (opacité/échelle 520 ms, CSS) sur les
 * écrans publics ; la double garde « réduire les animations » fournit le
 * repli statique. */

export default function Logo({ variante = 'clair', taille = 'md', revele = false }) {
  const tailles = { sm: 'h-9 w-9', md: 'h-12 w-12', lg: 'h-16 w-16' };
  const texteCouleur = variante === 'clair' ? 'text-sur-primaire' : 'text-primaire';
  return (
    <div className={`flex items-center gap-3 ${revele ? 'logo-revele' : ''}`}>
      <span
        className={`${tailles[taille] ?? tailles.md} flex shrink-0 items-center justify-center rounded-xl bg-sur-primaire/10 ring-1 ring-sur-primaire/20`}
        aria-hidden="true"
      >
        <svg viewBox="0 0 48 48" className="h-2/3 w-2/3" fill="none">
          {/* Bouclier universitaire */}
          <path
            d="M24 3 41 9v14c0 10-7 17.5-17 22C14 40.5 7 33 7 23V9L24 3Z"
            fill="#FFFFFF"
          />
          {/* Livre ouvert : tranche marine, feuillets or */}
          <path
            d="M13 17.5c3.2-1.8 6.8-1.8 9.5-.3v14c-2.7-1.5-6.3-1.5-9.5.3v-14Z"
            fill="#142343"
          />
          <path
            d="M35 17.5c-3.2-1.8-6.8-1.8-9.5-.3v14c2.7-1.5 6.3-1.5 9.5.3v-14Z"
            fill="#C2B45F"
          />
          {/* Ligne de reliure (jarretière) */}
          <rect x="23.1" y="16" width="1.8" height="16.4" rx="0.9" fill="#142343" />
          {/* Chevrons académiques en pied de bouclier */}
          <path d="M18 34.5l6 3.2 6-3.2v2.6l-6 3.2-6-3.2v-2.6Z" fill="#C2B45F" />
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
