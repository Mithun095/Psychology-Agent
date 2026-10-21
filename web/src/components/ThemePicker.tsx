import { useEffect, useState } from 'react';
import { cx } from './ui';

type Theme = 'auto' | 'sage' | 'dawn' | 'night';
const THEMES: { id: Theme; label: string; hint: string; swatch: string[] }[] = [
  { id: 'auto', label: 'Auto', hint: 'Follows your device', swatch: ['#EDF2EF', '#0F1715'] },
  { id: 'sage', label: 'Sage', hint: 'Calm, clinical green', swatch: ['#EDF2EF', '#14796A'] },
  { id: 'dawn', label: 'Dawn', hint: 'Warm sand, soft blue', swatch: ['#F6F1EA', '#2F6B7A'] },
  { id: 'night', label: 'Night', hint: 'Low light, late hours', swatch: ['#0F1715', '#6FCBB7'] },
];

export function ThemePicker() {
  const [theme, setTheme] = useState<Theme>('auto');
  const [open, setOpen] = useState(false);
  useEffect(() => { setTheme((document.documentElement.dataset.theme as Theme) || 'auto'); }, []);

  const pick = (t: Theme) => {
    setTheme(t); setOpen(false);
    document.documentElement.dataset.theme = t;
    try { localStorage.setItem('aria-theme', t); } catch { /* private mode: still applies this visit */ }
  };
  const current = THEMES.find(t => t.id === theme) || THEMES[0];

  return (
    <div className="relative">
      <button onClick={() => setOpen(v => !v)} aria-label={`Theme: ${current.label}`} aria-expanded={open}
        className="flex h-9 w-9 items-center justify-center rounded-full text-muted transition-colors hover:bg-ink/5 hover:text-ink">
        <svg className="h-[18px] w-[18px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden>
          <circle cx="12" cy="12" r="8.5" />
          <path d="M12 3.5a8.5 8.5 0 0 0 0 17z" fill="currentColor" stroke="none" />
        </svg>
      </button>
      {open && (
        <>
          <div className="fixed inset-0 z-10" onClick={() => setOpen(false)} />
          <div role="menu" className="absolute right-0 z-20 mt-2 w-56 overflow-hidden rounded-xl border border-line bg-surface p-1 shadow-lift animate-rise">
            <div className="px-3 pb-1 pt-2 eyebrow">Appearance</div>
            {THEMES.map(t => (
              <button key={t.id} role="menuitemradio" aria-checked={theme === t.id} onClick={() => pick(t.id)}
                className={cx('flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left transition-colors',
                  theme === t.id ? 'bg-primary-soft' : 'hover:bg-ink/5')}>
                <span className="flex h-6 w-6 shrink-0 overflow-hidden rounded-full border border-line" aria-hidden>
                  <span className="h-full w-1/2" style={{ background: t.swatch[0] }} />
                  <span className="h-full w-1/2" style={{ background: t.swatch[1] }} />
                </span>
                <span className="min-w-0">
                  <span className={cx('block text-[13px] font-medium', theme === t.id ? 'text-primary-deep' : 'text-ink')}>{t.label}</span>
                  <span className="block text-[11px] text-muted">{t.hint}</span>
                </span>
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
