import { useEffect, useState } from 'react';
import { cx } from './ui';

type Theme = 'sage' | 'night';

/** The theme actually showing: the saved choice, else light. */
function effective(): Theme {
  const t = document.documentElement.dataset.theme;
  if (t === 'sage' || t === 'night') return t;
  return 'sage'; // light is the default unless the visitor chose Night
}

/** One-click light/dark toggle for the header. */
export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>('sage');
  useEffect(() => {
    const t = effective();
    setTheme(t);
    if (t === 'night') document.querySelector('meta[name="theme-color"]')?.setAttribute('content', '#1C1A17');
  }, []);

  const toggle = () => {
    const next: Theme = effective() === 'night' ? 'sage' : 'night';
    setTheme(next);
    const apply = () => {
      document.documentElement.dataset.theme = next;
      document.querySelector('meta[name="theme-color"]')?.setAttribute('content', next === 'night' ? '#1C1A17' : '#F0EEE6');
    };
    // A quiet whole-page cross-fade where supported; instant under reduced motion.
    const doc = document as Document & { startViewTransition?: (cb: () => void) => unknown };
    if (doc.startViewTransition && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) doc.startViewTransition(apply);
    else apply();
    try { localStorage.setItem('aria-theme', next); } catch { /* private mode: still applies this visit */ }
  };
  const dark = theme === 'night';

  return (
    <button onClick={toggle} aria-label={dark ? 'Switch to light theme' : 'Switch to dark theme'} title={dark ? 'Light theme' : 'Dark theme'}
      className="flex h-10 w-10 flex-none items-center justify-center rounded-full text-muted transition-colors hover:bg-canvas-2 hover:text-ink active:bg-line">
      {/* Both icons stay mounted; the outgoing one turns away as the other turns in. */}
      <span className="relative h-[18px] w-[18px]">
        <svg className={cx('absolute inset-0 h-[18px] w-[18px] transition-[opacity,transform] duration-300', dark ? 'opacity-100 rotate-0' : 'opacity-0 -rotate-90 scale-75')} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden>
          <circle cx="12" cy="12" r="4" />
          <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
        </svg>
        <svg className={cx('absolute inset-0 h-[18px] w-[18px] transition-[opacity,transform] duration-300', dark ? 'opacity-0 rotate-90 scale-75' : 'opacity-100 rotate-0')} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" />
        </svg>
      </span>
    </button>
  );
}
