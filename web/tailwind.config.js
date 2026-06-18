/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    './src/pages/**/*.{js,ts,jsx,tsx}',
    './src/components/**/*.{js,ts,jsx,tsx}',
  ],
  theme: {
    extend: {
      colors: {
        // Calm clinical palette — a breathable sage-tinted light world.
        canvas: '#EDF2EF',
        surface: '#FFFFFF',
        ink: '#13231E',
        muted: '#5E6E68',
        line: '#DCE6E1',
        // Trust / actions
        primary: { DEFAULT: '#14796A', soft: '#D7EAE4', deep: '#0E5A4F' },
        // The thinking agents (cognition) — the orchestration accent
        mind: { DEFAULT: '#6A5BD0', soft: '#E7E3F8' },
        // Human handoff
        warm: { DEFAULT: '#BE7426', soft: '#F6E9D6' },
        // Crisis only
        signal: { DEFAULT: '#B14438', soft: '#F6E2DE' },
      },
      fontFamily: {
        display: ['"Bricolage Grotesque"', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['"IBM Plex Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      borderRadius: {
        xl: '0.9rem',
        '2xl': '1.25rem',
        '3xl': '1.75rem',
      },
      boxShadow: {
        card: '0 1px 2px rgba(19,35,30,0.04), 0 8px 24px -12px rgba(19,35,30,0.12)',
        lift: '0 2px 4px rgba(19,35,30,0.06), 0 18px 40px -16px rgba(19,35,30,0.20)',
        focus: '0 0 0 3px rgba(20,121,106,0.25)',
      },
      keyframes: {
        rise: { '0%': { opacity: '0', transform: 'translateY(8px)' }, '100%': { opacity: '1', transform: 'translateY(0)' } },
        breathe: { '0%,100%': { transform: 'scale(1)', opacity: '0.55' }, '50%': { transform: 'scale(1.06)', opacity: '0.9' } },
        thinking: { '0%,100%': { opacity: '0.35' }, '50%': { opacity: '1' } },
        dot: { '0%,80%,100%': { transform: 'translateY(0)', opacity: '0.4' }, '40%': { transform: 'translateY(-4px)', opacity: '1' } },
      },
      animation: {
        rise: 'rise 0.4s ease-out both',
        breathe: 'breathe 6s ease-in-out infinite',
        thinking: 'thinking 1.3s ease-in-out infinite',
        dot: 'dot 1.2s ease-in-out infinite',
      },
    },
  },
  plugins: [],
}
