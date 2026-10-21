/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    './src/pages/**/*.{js,ts,jsx,tsx}',
    './src/components/**/*.{js,ts,jsx,tsx}',
  ],
  theme: {
    extend: {
      colors: {
        // Theme tokens live in globals.css (sage / dawn / night).
        canvas: 'rgb(var(--canvas) / <alpha-value>)',
        surface: 'rgb(var(--surface) / <alpha-value>)',
        ink: 'rgb(var(--ink) / <alpha-value>)',
        muted: 'rgb(var(--muted) / <alpha-value>)',
        line: 'rgb(var(--line) / <alpha-value>)',
        scrim: 'rgb(var(--scrim) / <alpha-value>)',
        accent: 'rgb(var(--accent) / <alpha-value>)',
        // Trust / actions
        primary: { DEFAULT: 'rgb(var(--primary) / <alpha-value>)', soft: 'rgb(var(--primary-soft) / <alpha-value>)', deep: 'rgb(var(--primary-deep) / <alpha-value>)' },
        'on-primary': 'rgb(var(--on-primary) / <alpha-value>)',
        // The thinking agents (cognition) — the orchestration accent
        mind: { DEFAULT: 'rgb(var(--mind) / <alpha-value>)', soft: 'rgb(var(--mind-soft) / <alpha-value>)' },
        // Human handoff
        warm: { DEFAULT: 'rgb(var(--warm) / <alpha-value>)', soft: 'rgb(var(--warm-soft) / <alpha-value>)', deep: 'rgb(var(--warm-deep) / <alpha-value>)' },
        // Crisis only
        signal: { DEFAULT: 'rgb(var(--signal) / <alpha-value>)', soft: 'rgb(var(--signal-soft) / <alpha-value>)' },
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
        card: '0 1px 2px rgb(var(--scrim) / 0.04), 0 8px 24px -12px rgb(var(--scrim) / 0.14)',
        lift: '0 2px 4px rgb(var(--scrim) / 0.06), 0 18px 40px -16px rgb(var(--scrim) / 0.24)',
        focus: '0 0 0 3px rgb(var(--primary) / 0.3)',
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
