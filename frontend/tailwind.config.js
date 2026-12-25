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
//   slate-50..950      -> rampes « papier chaud » thématées (texte, contours,
//                         fonds) : elles suivent le thème automatiquement
//   red-50..900        -> rampes danger thématées
//   amber-50..900      -> rampes accent (avertissements / badges) thématées
//   white              -> var(--surface) : bg-white devient la carte sombre en
//                         mode sombre et text-white posé sur bg-primaire suit
//                         automatiquement le contraste (blanc sur vert foncé en
//                         clair, vert-noir sur menthe en sombre).
//
// Palette imposée (cahier des charges refonte) :
//   Clair  : fond #F8F7F2, surface #FFFFFF, texte #17201B, primaire #17633F
//            (texte blanc dessus), accent #E9A23B (texte foncé), danger #C62828.
//   Sombre : fond #0E1411, surface #17201B, texte #ECF1ED, primaire #5FD39A
//            (texte #072014), accent #F4BC63, danger #FF7B72.
// Jetons additionnels : primaire-profond (grandes surfaces : Sidebar, pages
// publiques — reste vert-noir #081C12 en sombre au lieu d'un plein écran menthe),
// sur-primaire / sur-accent / sur-danger (textes posés sur ces fonds), voile
// (arrière-plan de modale).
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
      },
    },
  },
  plugins: [],
};
