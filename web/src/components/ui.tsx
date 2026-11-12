import { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, TextareaHTMLAttributes } from 'react';

function cx(...parts: (string | false | undefined | null)[]) { return parts.filter(Boolean).join(' '); }

// ---------------------------------------------------------------- Button
type Variant = 'primary' | 'soft' | 'ghost' | 'outline' | 'danger' | 'warm' | 'warm-soft' | 'ok' | 'mind';
type Size = 'sm' | 'md' | 'lg';
// primary = the ink pill (one per view). soft/outline are quieter; danger is crisis-only.
const BTN: Record<Variant, string> = {
  primary: 'border border-pill bg-pill text-pill-on hover:bg-pill-2 hover:shadow-warm-2 hover:-translate-y-px active:translate-y-0',
  soft: 'bg-primary-soft text-primary-deep hover:bg-primary-soft/70',
  ghost: 'text-ink hover:bg-ink/5',
  outline: 'border border-line-2 bg-surface text-ink hover:bg-surface-2',
  danger: 'bg-signal text-surface hover:opacity-90',
  warm: 'bg-warm text-surface hover:opacity-90',
  'warm-soft': 'border border-warm/25 bg-warm-soft text-warm-deep hover:border-warm/45',
  ok: 'bg-ok text-surface hover:opacity-90',     // calls (green, like a phone's answer button)
  mind: 'bg-mind text-surface hover:opacity-90',
};
const BTN_SIZE: Record<Size, string> = {
  sm: 'h-9 px-3.5 text-[14px] rounded-ctl',
  md: 'h-11 px-[18px] text-[15px] rounded-ctl',
  lg: 'h-12 px-[22px] text-[16px] rounded-ctl',
};
export function Button({ variant = 'primary', size = 'md', className, children, ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: Size }) {
  return (
    <button
      className={cx('inline-flex items-center justify-center gap-2 whitespace-nowrap font-semibold leading-none transition-[background-color,box-shadow,transform,color] duration-150 active:scale-[0.98] disabled:pointer-events-none disabled:opacity-50',
        BTN[variant], BTN_SIZE[size], className)}
      {...rest}
    >{children}</button>
  );
}

// ---------------------------------------------------------------- Icon
// Stroke icons (Lucide paths, ISC licence); decorative, so pair them with a visible or aria label.
const ICONS = {
  phone: ['M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z'],
  video: ['m16 13 5.22 3.48a.5.5 0 0 0 .78-.42V7.94a.5.5 0 0 0-.76-.43L16 10.5', 'M4 6h10a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2z'],
  'video-off': ['M10.66 6H14a2 2 0 0 1 2 2v2.5l5.25-3.5a.5.5 0 0 1 .75.43v8.14', 'M16 16a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h2', 'm2 2 20 20'],
  mic: ['M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z', 'M19 10v2a7 7 0 0 1-14 0v-2', 'M12 19v3'],
  'mic-off': ['m2 2 20 20', 'M18.89 13.23A7.12 7.12 0 0 0 19 12v-2', 'M5 10v2a7 7 0 0 0 12 5', 'M15 9.34V5a3 3 0 0 0-5.68-1.33', 'M9 9v3a3 3 0 0 0 5.12 2.12', 'M12 19v3'],
  note: ['M21.17 6.81a1 1 0 0 0-3.99-3.99L3.84 16.17a2 2 0 0 0-.5.83l-1.32 4.35a.5.5 0 0 0 .62.62l4.35-1.32a2 2 0 0 0 .83-.5z', 'm15 5 4 4'],
  'hand-back': ['M9 14 4 9l5-5', 'M4 9h10.5a5.5 5.5 0 0 1 5.5 5.5a5.5 5.5 0 0 1-5.5 5.5H11'],
};
export type IconName = keyof typeof ICONS;
export function Icon({ name, className }: { name: IconName; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={cx('h-4 w-4 shrink-0', className)} fill="none" stroke="currentColor"
      strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      {ICONS[name].map(d => <path key={d} d={d} />)}
    </svg>
  );
}

// ---------------------------------------------------------------- Card
export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={cx('card', className)}>{children}</div>;
}

// ---------------------------------------------------------------- Chip
type ChipTone = 'neutral' | 'primary' | 'mind' | 'warm' | 'signal';
const CHIP: Record<ChipTone | 'ok', string> = {
  ok: 'bg-ok-soft text-ok',
  neutral: 'bg-canvas-2 text-ink-2',
  primary: 'bg-primary-soft text-primary-deep',
  mind: 'bg-mind-soft text-mind',
  warm: 'bg-warm-soft text-warm',
  signal: 'bg-signal-soft text-signal',
};
export function Chip({ tone = 'neutral', className, children }: { tone?: ChipTone | 'ok'; className?: string; children: ReactNode }) {
  return <span className={cx('inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-[0.7em] py-[0.22em] text-[13px] font-semibold leading-[1.35]', CHIP[tone], className)}>{children}</span>;
}

// ---------------------------------------------------------------- Banner
type BannerTone = 'info' | 'signal' | 'warm' | 'success';
const BANNER: Record<BannerTone, string> = {
  info: 'bg-mind-soft border-mind/20 text-ink',
  signal: 'bg-signal-soft border-signal/40 text-signal font-medium',
  warm: 'bg-warm-soft border-warm/30 text-warm-deep',
  success: 'bg-ok-soft border-ok/30 text-ok',
};
export function Banner({ tone = 'info', className, children }: { tone?: BannerTone; className?: string; children: ReactNode }) {
  return <div role={tone === 'signal' ? 'alert' : 'status'} className={cx('rounded-ctl border px-4 py-3 text-[15px] leading-snug', BANNER[tone], className)}>{children}</div>;
}

// ---------------------------------------------------------------- Fields
export function Label({ children, htmlFor }: { children: ReactNode; htmlFor?: string }) {
  return <label htmlFor={htmlFor} className="mb-1.5 block text-[14px] font-semibold text-ink">{children}</label>;
}
export function Input({ className, ...rest }: InputHTMLAttributes<HTMLInputElement>) {
  return <input className={cx('field', className)} {...rest} />;
}
export function Textarea({ className, ...rest }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea className={cx('field resize-none', className)} {...rest} />;
}

// ---------------------------------------------------------------- Avatar
export function Avatar({ name, tone = 'primary' }: { name?: string; tone?: 'primary' | 'mind' | 'warm' }) {
  const initials = (name || '?').trim().slice(0, 2).toUpperCase();
  const tones = { primary: 'bg-tint-peach', mind: 'bg-tint-sky', warm: 'bg-tint-ochre' };
  return <span className={cx('inline-grid h-9 w-9 shrink-0 place-items-center rounded-full text-[13px] font-bold text-ink', tones[tone])}>{initials}</span>;
}

// ---------------------------------------------------------------- Spinner / typing
/** Aria is writing: a bright stretch travels along a faint drawn wave (the brand thread). */
export function TypingThread({ label = 'Aria is writing' }: { label?: string }) {
  const d = 'M2 9 C 7 9 8 3 13 3 C 18 3 18 13 23 13 C 28 13 29 5 34 5 C 37 5 38 7 40 8';
  return (
    <span className="inline-flex items-center">
      <svg width="42" height="16" viewBox="0 0 42 16" fill="none" aria-hidden className="overflow-visible">
        <path d={d} pathLength={1} className="thread-line" style={{ stroke: 'rgb(var(--thread) / .25)', strokeWidth: 2.4 }} />
        <path d={d} pathLength={1} className="thread-line wave-run" style={{ strokeWidth: 2.4 }} />
      </svg>
      <span className="sr-only">{label}</span>
    </span>
  );
}
export function Spinner({ className }: { className?: string }) {
  return <span className={cx('inline-block h-4 w-4 animate-spin rounded-full border-2 border-thread/30 border-t-thread', className)} />;
}

export { cx };
