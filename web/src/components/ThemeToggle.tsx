import { useEffect, useState } from 'react';

type Theme = 'sage' | 'night';

/** The theme actually showing: the saved choice, else the device preference. */
function effective(): Theme {
  const t = document.documentElement.dataset.theme;
  if (t === 'sage' || t === 'night') return t;
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'night' : 'sage';
}

/** One-click light/dark toggle for the header. */
export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>('sage');
  useEffect(() => { setTheme(effective()); }, []);

  const toggle = () => {
    const next: Theme = effective() === 'night' ? 'sage' : 'night';
    setTheme(next);
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem('aria-theme', next); } catch { /* private mode: still applies this visit */ }
  };
  const dark = theme === 'night';

  return (
    <button onClick={toggle} aria-label={dark ? 'Switch to light theme' : 'Switch to dark theme'} title={dark ? 'Light theme' : 'Dark theme'}
      className="flex h-10 w-10 flex-none items-center justify-center rounded-full text-muted transition-colors hover:bg-canvas-2 hover:text-ink">
      {dark ? (
        <svg className="h-[18px] w-[18px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden>
          <circle cx="12" cy="12" r="4" />
          <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
        </svg>
      ) : (
        <svg className="h-[18px] w-[18px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" />
        </svg>
      )}
    </button>
  );
}
