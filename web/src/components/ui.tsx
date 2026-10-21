import { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, TextareaHTMLAttributes } from 'react';

function cx(...parts: (string | false | undefined | null)[]) { return parts.filter(Boolean).join(' '); }

// ---------------------------------------------------------------- Button
type Variant = 'primary' | 'soft' | 'ghost' | 'outline' | 'danger' | 'warm';
type Size = 'sm' | 'md' | 'lg';
const BTN: Record<Variant, string> = {
  primary: 'bg-primary text-on-primary hover:opacity-90 shadow-card',
  soft: 'bg-primary-soft text-primary-deep hover:bg-primary-soft/70',
  ghost: 'text-ink hover:bg-ink/5',
  outline: 'border border-line text-ink hover:border-primary hover:text-primary bg-surface',
  danger: 'bg-signal text-on-primary hover:opacity-90',
  warm: 'bg-warm text-on-primary hover:opacity-90',
};
const BTN_SIZE: Record<Size, string> = {
  sm: 'h-9 px-3 text-[13px] rounded-lg',
  md: 'h-11 px-5 text-sm rounded-xl',
  lg: 'h-12 px-6 text-[15px] rounded-xl',
};
export function Button({ variant = 'primary', size = 'md', className, children, ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: Size }) {
  return (
    <button
      className={cx('inline-flex items-center justify-center gap-2 font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed',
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
const CHIP: Record<ChipTone, string> = {
  neutral: 'bg-ink/5 text-muted',
  primary: 'bg-primary-soft text-primary-deep',
  mind: 'bg-mind-soft text-mind',
  warm: 'bg-warm-soft text-warm',
  signal: 'bg-signal-soft text-signal',
};
export function Chip({ tone = 'neutral', className, children }: { tone?: ChipTone; className?: string; children: ReactNode }) {
  return <span className={cx('inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium', CHIP[tone], className)}>{children}</span>;
}

// ---------------------------------------------------------------- Banner
type BannerTone = 'info' | 'signal' | 'warm' | 'success';
const BANNER: Record<BannerTone, string> = {
  info: 'bg-mind-soft/60 border-mind/20 text-ink',
  signal: 'bg-signal-soft border-signal/30 text-signal',
  warm: 'bg-warm-soft border-warm/30 text-warm-deep',
  success: 'bg-primary-soft border-primary/30 text-primary-deep',
};
export function Banner({ tone = 'info', className, children }: { tone?: BannerTone; className?: string; children: ReactNode }) {
  return <div role="status" className={cx('rounded-xl border px-4 py-3 text-sm', BANNER[tone], className)}>{children}</div>;
}

// ---------------------------------------------------------------- Fields
export function Label({ children, htmlFor }: { children: ReactNode; htmlFor?: string }) {
  return <label htmlFor={htmlFor} className="mb-1.5 block text-[13px] font-medium text-ink">{children}</label>;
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
  const tones = { primary: 'bg-primary-soft text-primary-deep', mind: 'bg-mind-soft text-mind', warm: 'bg-warm-soft text-warm' };
  return <span className={cx('inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-[13px] font-semibold', tones[tone])}>{initials}</span>;
}

// ---------------------------------------------------------------- Spinner / typing
export function TypingDots() {
  return (
    <span className="inline-flex items-end gap-1">
      {[0, 1, 2].map(i => (
        <span key={i} className="h-1.5 w-1.5 rounded-full bg-primary animate-dot" style={{ animationDelay: `${i * 160}ms` }} />
      ))}
    </span>
  );
}
export function Spinner({ className }: { className?: string }) {
  return <span className={cx('inline-block h-4 w-4 animate-spin rounded-full border-2 border-primary/30 border-t-primary', className)} />;
}

export { cx };
