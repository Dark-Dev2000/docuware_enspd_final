/** @type {import('tailwindcss').Config} */
// Couleurs institutionnelles ENSPD (contrat ARCHITECTURE.md, section 7) :
// primaire #00355F — accents techniques / statuts validés #0F766E.
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        primaire: {
          DEFAULT: '#00355F',
          fonce: '#00233F',
          clair: '#0A4A7C',
          pale: '#E6EEF6',
        },
        accent: {
          DEFAULT: '#0F766E',
          clair: '#14B8A6',
          pale: '#E0F2F0',
        },
      },
      fontFamily: {
        sans: ['system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'Helvetica Neue', 'Arial', 'sans-serif'],
      },
    },
  },
  plugins: [],
};
