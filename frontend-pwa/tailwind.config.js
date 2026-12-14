/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    './src/pages/**/*.{js,ts,jsx,tsx,mdx}',
    './src/components/**/*.{js,ts,jsx,tsx,mdx}',
    './src/app/**/*.{js,ts,jsx,tsx,mdx}',
    './src/lib/**/*.{js,ts,jsx,tsx,mdx}',
  ],
  theme: {
    extend: {
      colors: {
        // Legacy aliases preserved for compatibility
        'nature-brown': '#241911',
        'nature-tan': '#f4ecd8',
        'nature-dark': '#7a1f1f',

        // 18th-century naturalist pigment palette
        ink: {
          DEFAULT: '#241911',
          soft: '#4d3b2c',
          muted: '#635140',
          faint: '#756350',
        },
        vellum: {
          DEFAULT: '#faf4e6',
          warm: '#f4ecd8',
          deep: '#e8dcc3',
          tint: '#fdf9f0',
        },
        oxblood: {
          DEFAULT: '#7a1f1f',
          dark: '#5c1414',
          soft: '#f5e6e4',
        },
        verdigris: {
          DEFAULT: '#2d5c42',
          dark: '#1f4430',
          soft: '#e7f0ea',
        },
        prussian: {
          DEFAULT: '#244b6e',
          soft: '#e5edf4',
        },
        ochre: {
          DEFAULT: '#7d5210',
          light: '#9a6e1f',
          soft: '#f6ebd5',
        },
        madder: {
          DEFAULT: '#942b2b',
          soft: '#f6e5e3',
        },
      },
      fontFamily: {
        'old-standard': ['var(--font-old-standard)', '"Old Standard TT"', 'Georgia', 'serif'],
        garamond: ['var(--font-garamond)', '"EB Garamond"', 'Georgia', 'serif'],
        'special-elite': ['var(--font-special-elite)', '"Special Elite"', 'Courier New', 'monospace'],
        typewriter: ['var(--font-special-elite)', '"Special Elite"', 'Courier New', 'monospace'],
        tinos: ['var(--font-garamond)', '"EB Garamond"', 'Georgia', 'serif'],
      },
      boxShadow: {
        folio: '0 1px 2px rgba(36, 25, 17, 0.06), 0 6px 20px -6px rgba(36, 25, 17, 0.12)',
        'folio-lg': '0 4px 12px rgba(36, 25, 17, 0.08), 0 18px 40px -12px rgba(36, 25, 17, 0.22)',
        plate: 'inset 0 1px 0 rgba(255, 252, 245, 0.8), 0 2px 10px -2px rgba(36, 25, 17, 0.1)',
        pill: '0 1px 3px rgba(36, 25, 17, 0.08), inset 0 1px 0 rgba(255, 252, 245, 0.75)',
      },
    },
  },
  plugins: [],
};
