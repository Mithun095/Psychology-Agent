/** @type {import('tailwindcss').Config} */
const c = (v) => `rgb(var(--${v}) / <alpha-value>)`;

module.exports = {
  content: [
    './src/pages/**/*.{js,ts,jsx,tsx}',
    './src/components/**/*.{js,ts,jsx,tsx}',
  ],
  theme: {
    extend: {
      colors: {
        // Theme tokens live in globals.css (sage = warm paper, night = warm dark).
        canvas: { DEFAULT: c('canvas'), 2: c('canvas-2') },
        surface: { DEFAULT: c('surface'), 2: c('surface-2') },
        ink: { DEFAULT: c('ink'), 2: c('ink-2') },
        muted: c('muted'),
        line: { DEFAULT: c('line'), 2: c('line-2') },
        scrim: c('scrim'),
        accent: c('accent'),
        thread: c('thread'),
        pill: { DEFAULT: c('pill'), 2: c('pill-2') },
        'pill-on': c('pill-on'),
        primary: { DEFAULT: c('primary'), soft: c('primary-soft'), deep: c('primary-deep') },
        'on-primary': c('on-primary'),
        mind: { DEFAULT: c('mind'), soft: c('mind-soft') },
        warm: { DEFAULT: c('warm'), soft: c('warm-soft'), deep: c('warm-deep') },
        signal: { DEFAULT: c('signal'), soft: c('signal-soft') },
        ok: { DEFAULT: c('ok'), soft: c('ok-soft') },
        tint: { sage: c('tint-sage'), peach: c('tint-peach'), ochre: c('tint-ochre'), sky: c('tint-sky') },
      },
      fontFamily: {
        display: ['Newsreader', 'Georgia', '"Times New Roman"', 'serif'],
        sans: ['"Hanken Grotesk"', 'ui-sans-serif', 'system-ui', '-apple-system', '"Segoe UI"', 'sans-serif'],
        mono: ['ui-monospace', '"SF Mono"', 'Menlo', 'Consolas', 'monospace'],
      },
      borderRadius: {
        ctl: '12px',
        card: '20px',
        hero: '28px',
        xl: '12px',
        '2xl': '20px',
        '3xl': '28px',
      },
      boxShadow: {
        'warm-1': '0 1px 2px rgb(var(--scrim) / .06), 0 1px 1px rgb(var(--scrim) / .04)',
        'warm-2': '0 6px 14px rgb(var(--scrim) / .08), 0 1px 3px rgb(var(--scrim) / .05)',
        'warm-3': '0 18px 40px -8px rgb(var(--scrim) / .22), 0 4px 10px rgb(var(--scrim) / .08)',
        card: '0 1px 2px rgb(var(--scrim) / .06), 0 1px 1px rgb(var(--scrim) / .04)',
        lift: '0 18px 40px -8px rgb(var(--scrim) / .22), 0 4px 10px rgb(var(--scrim) / .08)',
        focus: '0 0 0 3px rgb(var(--thread) / .35)',
      },
      keyframes: {
        rise: { '0%': { opacity: '0', transform: 'translateY(6px)' }, '100%': { opacity: '1', transform: 'translateY(0)' } },
        breathe: { '0%,100%': { transform: 'scale(1)', opacity: '0.55' }, '50%': { transform: 'scale(1.06)', opacity: '0.9' } },
        // Voice mode's "thinking" orb: a soft blob that keeps changing shape
        morph: {
          '0%,100%': { borderRadius: '42% 58% 63% 37% / 41% 44% 56% 59%' },
          '33%': { borderRadius: '63% 37% 41% 59% / 58% 61% 39% 42%' },
          '66%': { borderRadius: '38% 62% 52% 48% / 62% 38% 62% 38%' },
        },
        fadein: { '0%': { opacity: '0', transform: 'translateY(4px)' }, '100%': { opacity: '1', transform: 'translateY(0)' } },
        thinking: { '0%,100%': { opacity: '0.35' }, '50%': { opacity: '1' } },
        dot: { '0%,80%,100%': { transform: 'translateY(0)', opacity: '0.4' }, '40%': { transform: 'translateY(-4px)', opacity: '1' } },
      },
      animation: {
        rise: 'rise 0.35s ease-out both',
        breathe: 'breathe 6s ease-in-out infinite',
        morph: 'morph 5s ease-in-out infinite',
        'spin-slow': 'spin 9s linear infinite',
        fadein: 'fadein 0.45s ease-out both',
        thinking: 'thinking 1.3s ease-in-out infinite',
        dot: 'dot 1.2s ease-in-out infinite',
      },
    },
  },
  plugins: [],
}
