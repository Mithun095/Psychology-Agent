import Link from 'next/link';

/** Aria's mark: one unbroken line that dips and lifts — a breath held, then let go. */
export const BREATH_PATH = 'M4 20 C 10 20 12 9 20 9 C 28 9 27 24 35 24 C 43 24 44 7 52 7 C 57 7 59 12 60 15';

export function Mark({ size = 40, draw = false }: { size?: number; draw?: boolean }) {
  return (
    <svg width={size} height={size * 0.5} viewBox="0 0 64 32" fill="none" aria-hidden="true" className="shrink-0">
      <path d={BREATH_PATH} pathLength={1} className={draw ? 'thread-line thread-draw' : 'thread-line'} style={{ strokeWidth: 4.2 }} />
      <circle cx="60" cy="15" r="3.2" className="fill-thread" />
    </svg>
  );
}

export function Brand({ href = '/', subtitle }: { href?: string; subtitle?: string }) {
  return (
    <Link href={href} aria-label="Aria home" className="group inline-flex items-center gap-2.5 rounded-full">
      <Mark />
      <span className="font-display text-[23px] font-semibold leading-none tracking-[-0.02em] text-ink">Aria</span>
      {subtitle && <span className="hidden text-[13px] font-medium text-muted sm:inline">{subtitle}</span>}
    </Link>
  );
}
