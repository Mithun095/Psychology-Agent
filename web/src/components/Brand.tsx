import Link from 'next/link';

/** A small constellation mark — specialist agents converging on one response. */
export function Mark({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden="true">
      <rect width="32" height="32" rx="9" className="fill-primary" />
      {/* converging links */}
      <g className="stroke-on-primary" strokeOpacity="0.55" strokeWidth="1.1">
        <line x1="9" y1="9" x2="16" y2="20" />
        <line x1="23" y1="9" x2="16" y2="20" />
        <line x1="9" y1="18" x2="16" y2="20" />
        <line x1="23" y1="18" x2="16" y2="20" />
      </g>
      {/* agent nodes */}
      <g className="fill-on-primary">
        <circle cx="9" cy="9" r="2" fillOpacity="0.9" />
        <circle cx="23" cy="9" r="2" fillOpacity="0.9" />
        <circle cx="9" cy="18" r="1.7" fillOpacity="0.7" />
        <circle cx="23" cy="18" r="1.7" fillOpacity="0.7" />
      </g>
      {/* the synthesized reply */}
      <circle cx="16" cy="21" r="3.4" className="fill-accent" />
    </svg>
  );
}

export function Brand({ href = '/', subtitle }: { href?: string; subtitle?: string }) {
  return (
    <Link href={href} className="group inline-flex items-center gap-2.5">
      <Mark />
      <span className="leading-none">
        <span className="block font-display text-[17px] font-semibold tracking-tight text-ink">Aria</span>
        <span className="block font-mono text-[10px] uppercase tracking-[0.2em] text-muted">
          {subtitle || 'triage companion'}
        </span>
      </span>
    </Link>
  );
}
