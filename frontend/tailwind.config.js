/** @type {import('tailwindcss').Config} */
// LOT 1 (refonte-ui) — design system clair/sombre.
//
// Chaque couleur est un TRIPLET RGB stocké dans une variable CSS (src/index.css)
// consommée via rgb(var(--x) / <alpha-value>) : les modificateurs d'opacité
// Tailwind (/10, /30, /40…) continuent de fonctionner, et les DEUX thèmes sont
// obtenus en changeant les valeurs des variables sous [data-theme='sombre'].
//
// Les noms de classes EXISTANTS sont conservés (aucune page réécrite en masse) :
//   primaire / accent  -> palette institutionnelle ENSPD (ARCHITECTURE.md §7)
//   slate-50..950      -> rampes « encre marine » thématées (texte, contours,
//                         fonds) : elles suivent le thème automatiquement
//   red-50..900        -> rampes danger thématées
//   amber-50..900      -> rampes accent OR thématées (avertissements / badges)
//   white              -> var(--surface) : bg-white devient la carte sombre en
//                         mode sombre et text-white posé sur bg-primaire suit
//                         automatiquement le contraste (blanc sur bleu nuit en
//                         clair, encre marine sur bleu clair en sombre).
//
// Palette « université » (refonte 2 — ancrée dans la charte RÉELLE de l'ENSPD,
// skin officiel enspd-udo.cm ; contrastes WCAG vérifiés, voir
// scripts/contrastes_palette_universite.py) :
//   Clair  : fond #F2F4F8, surface #FFFFFF, texte #17233D, primaire #1F386B
//            (texte blanc dessus, 11,4:1), accent or #C2B45F (encre #221A04
//            dessus, 8,2:1), danger #C62828.
//   Sombre : fond #0B1226, surface #131C33, texte #E9EDF6, primaire #9CB8EC
//            (encre surface dessus, 8,4:1), accent or #DCC884, danger #FF8B80.
// Jetons additionnels : primaire-profond (grandes surfaces : Sidebar, pages
// publiques — #142343 clair / #0B1226 navy-noir sombre), sur-primaire /
// sur-accent / sur-danger (textes posés sur ces fonds), voile (arrière-plan
// de modale).
// RÈGLE OR : l'or brut #C2B45F est réservé aux fonds marine et aux
// remplissages à encre foncée ; en texte => amber-800, en bordure d'UI sur
// fond clair => amber-600.
const rgb = (nom) => `rgb(var(${nom}) / <alpha-value>)`;

export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        primaire: {
          DEFAULT: rgb('--primaire'),
          fonce: rgb('--primaire-fonce'),
          clair: rgb('--primaire-clair'),
          pale: rgb('--primaire-pale'),
          profond: rgb('--primaire-profond'),
        },
        accent: {
          DEFAULT: rgb('--accent'),
          clair: rgb('--accent-clair'),
          pale: rgb('--accent-pale'),
        },
        danger: {
          DEFAULT: rgb('--danger'),
          pale: rgb('--danger-pale'),
        },
        'sur-primaire': rgb('--sur-primaire'),
        'sur-accent': rgb('--sur-accent'),
        'sur-danger': rgb('--sur-danger'),
        voile: rgb('--voile'),
        fond: rgb('--fond'),
        slate: {
          50: rgb('--slate-50'),
          100: rgb('--slate-100'),
          200: rgb('--slate-200'),
          300: rgb('--slate-300'),
          400: rgb('--slate-400'),
          500: rgb('--slate-500'),
          600: rgb('--slate-600'),
          700: rgb('--slate-700'),
          800: rgb('--slate-800'),
          900: rgb('--slate-900'),
          950: rgb('--slate-950'),
        },
        red: {
          50: rgb('--red-50'),
          100: rgb('--red-100'),
          200: rgb('--red-200'),
          300: rgb('--red-300'),
          400: rgb('--red-400'),
          500: rgb('--red-500'),
          600: rgb('--red-600'),
          700: rgb('--red-700'),
          800: rgb('--red-800'),
          900: rgb('--red-900'),
        },
        amber: {
          50: rgb('--amber-50'),
          100: rgb('--amber-100'),
          200: rgb('--amber-200'),
          300: rgb('--amber-300'),
          400: rgb('--amber-400'),
          500: rgb('--amber-500'),
          600: rgb('--amber-600'),
          700: rgb('--amber-700'),
          800: rgb('--amber-800'),
          900: rgb('--amber-900'),
        },
        white: rgb('--surface'),
      },
      fontFamily: {
        sans: ['system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'Helvetica Neue', 'Arial', 'sans-serif'],
        // Voix académique des titres de pages (système, zéro ressource externe).
        display: ['Georgia', 'Cambria', 'Times New Roman', 'serif'],
      },
    },
  },
  plugins: [],
};
