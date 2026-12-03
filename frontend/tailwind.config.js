/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        navy: '#0B2545',
        teal: '#13A89E',
        surface: '#F6F8FB',
      },
      fontFamily: {
        sans: ['"Noto Sans Tamil"', 'Inter', 'system-ui', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
