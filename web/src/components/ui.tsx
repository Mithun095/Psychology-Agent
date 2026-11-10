import { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, TextareaHTMLAttributes } from 'react';

function cx(...parts: (string | false | undefined | null)[]) { return parts.filter(Boolean).join(' '); }

// ---------------------------------------------------------------- Button
type Variant = 'primary' | 'soft' | 'ghost' | 'outline' | 'danger' | 'warm';
type Size = 'sm' | 'md' | 'lg';
// primary = the ink pill (one per view). soft/outline are quieter; danger is crisis-only.
const BTN: Record<Variant, string> = {
  primary: 'border border-pill bg-pill text-pill-on hover:bg-pill-2 hover:shadow-warm-2 hover:-translate-y-px active:translate-y-0',
  soft: 'bg-primary-soft text-primary-deep hover:bg-primary-soft/70',
  ghost: 'text-ink hover:bg-ink/5',
  outline: 'border border-line-2 bg-surface text-ink hover:bg-surface-2',
  danger: 'bg-signal text-surface hover:opacity-90',
  warm: 'bg-warm text-surface hover:opacity-90',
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
