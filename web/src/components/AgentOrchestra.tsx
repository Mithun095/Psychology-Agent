import { useState } from 'react';
import type { LiveStages, Trace, TraceStep } from '../lib/api';
import { cx } from './ui';

// The brain's pipeline, in order. Each is a distinct thinking agent.
const PIPELINE: { key: string; label: string; blurb: string }[] = [
  { key: 'safety', label: 'Safety', blurb: 'risk screen' },
  { key: 'signals', label: 'Signals', blurb: 'mood · intent' },
  { key: 'guardrail', label: 'Guardrail', blurb: 'scope check' },
  { key: 'triage', label: 'Triage', blurb: 'level of care' },
  { key: 'composer', label: 'Composer', blurb: 'writes reply' },
  { key: 'critic', label: 'Critic', blurb: 'reviews reply' },
];

type Look = 'idle' | 'running' | 'ran' | 'rule' | 'skipped' | 'degraded';
// Stage status (from the brain's trace / live socket) -> how the chip looks + its caption.
const STATUS: Record<string, { look: Look; caption: string }> = {
  running: { look: 'running', caption: 'working…' },
  done: { look: 'ran', caption: 'done' },
  llm: { look: 'ran', caption: 'reasoned' },
  fast: { look: 'ran', caption: 'fast model' },
  approved: { look: 'ran', caption: 'approved' },
  revised: { look: 'ran', caption: 'revised reply' },
  kept: { look: 'ran', caption: 'kept draft' },
  deterministic: { look: 'rule', caption: 'rules-based' },
  floor: { look: 'rule', caption: 'safety floor' },
  keyword: { look: 'rule', caption: 'keyword net' },
  template: { look: 'rule', caption: 'crisis template' },
  redirect: { look: 'rule', caption: 'safe redirect' },
  skipped: { look: 'skipped', caption: 'not needed' },
  timeout: { look: 'degraded', caption: 'timed out' },
  unavailable: { look: 'degraded', caption: 'unavailable' },
  fallback: { look: 'degraded', caption: 'fallback rules' },
  error: { look: 'degraded', caption: 'retrying' },
};

const CHIP: Record<Look, string> = {
  idle: 'border-line bg-canvas/60',
  running: 'border-mind/40 bg-mind-soft/40',
  ran: 'border-mind/30 bg-mind-soft/60',
  rule: 'border-primary/30 bg-primary-soft/50',
  skipped: 'border-dashed border-line bg-transparent',
  degraded: 'border-warm/40 bg-warm-soft/60',
};
const DOT: Record<Look, string> = {
  idle: 'bg-muted/30', running: 'bg-mind animate-thinking', ran: 'bg-mind',
  rule: 'bg-primary', skipped: 'bg-muted/40', degraded: 'bg-warm',
};

function shortModel(m: string) { return m.replace('openai/', '').replace('meta-llama/', ''); }

/** Phrase for the typing bubble while a stage is running (user-facing, gentle). */
export function liveLabel(live: LiveStages): string {
  const running = (k: string) => live[k] === 'running';
  if (running('critic')) return 'Reviewing my reply with care…';
  if (running('composer')) return 'Writing to you…';
  if (running('triage')) return 'Thinking about how best to help…';
  if (Object.keys(live).length) return 'Listening closely…';
  return '';
}

export function AgentOrchestra({ trace, live, thinking }: { trace?: Trace; live?: LiveStages; thinking?: boolean }) {
  const [open, setOpen] = useState(false);
  const steps = new Map<string, TraceStep>();
  // Last successful call per agent (a retried call records a failed step first).
  trace?.steps.forEach(s => { if (s.ok || !steps.has(s.agent)) steps.set(s.agent, s); });
  const reason = new Map<string, string>();
  trace?.events.forEach(e => reason.set(e.agent, e.detail));

  const statusOf = (key: string): string => {
    if (thinking || !trace) return live?.[key] || 'idle';
    return trace.stages?.[key] || (steps.has(key) ? 'done' : 'idle');
  };

  return (
    <div className="rounded-2xl border border-line bg-surface/70 p-4">
      <div className="mb-3 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="eyebrow">Agent orchestra</span>
          {thinking && <span className="font-mono text-[11px] text-mind animate-thinking">deliberating…</span>}
        </div>
        {trace && !thinking && (
          <button onClick={() => setOpen(v => !v)} aria-expanded={open} className="font-mono text-[11px] text-muted hover:text-ink">
            {trace.llm_calls} calls · {(trace.total_ms / 1000).toFixed(1)}s {open ? '▲' : '▾'}
          </button>
        )}
      </div>

      {/* Pipeline grid: 3×2 fits the rail without sideways scrolling */}
      <div className="grid grid-cols-3 gap-1.5">
        {PIPELINE.map(stage => {
          const status = statusOf(stage.key);
          const meta = STATUS[status] || { look: 'idle' as Look, caption: stage.blurb };
          const step = steps.get(stage.key);
          const why = reason.get(stage.key);
          const idle = meta.look === 'idle';
          return (
            <div key={stage.key} title={why || stage.blurb}
              className={cx('rounded-xl border px-2.5 py-2 transition-colors duration-300', CHIP[meta.look])}>
              <div className="flex items-center gap-1.5">
                <span className={cx('h-1.5 w-1.5 shrink-0 rounded-full', DOT[meta.look])} />
                <span className={cx('text-[12px] font-semibold', meta.look === 'skipped' ? 'text-muted' : 'text-ink')}>{stage.label}</span>
              </div>
              <div className="mt-0.5 flex items-baseline justify-between gap-1 text-[10px]">
                <span className={cx('min-w-0 truncate', meta.look === 'degraded' ? 'text-warm-deep'
                  : meta.look === 'rule' ? 'text-primary-deep' : idle || meta.look === 'skipped' ? 'text-muted' : 'text-mind')}>
                  {idle ? stage.blurb : meta.caption}
                </span>
                {step && !thinking && meta.look === 'ran' && (
                  <span className="shrink-0 font-mono text-[9px] text-muted">{(step.latency_ms / 1000).toFixed(1)}s</span>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* Expandable raw trace */}
      {trace && open && !thinking && (
        <div className="mt-3 max-h-56 space-y-2 overflow-y-auto border-t border-line pt-3 scroll-soft">
          <div className="space-y-1 font-mono text-[11px]">
            {trace.steps.map((s, i) => (
              <div key={i} className="flex items-center justify-between gap-2">
                <span className="flex min-w-0 items-center gap-2">
                  <span className={cx('inline-block h-1.5 w-1.5 shrink-0 rounded-full', s.ok ? 'bg-primary' : 'bg-warm')} />
                  <span className="w-16 shrink-0 text-ink">{s.agent}</span>
                  <span className="truncate text-muted">{shortModel(s.model)}</span>
                </span>
                <span className="shrink-0 text-muted">{s.latency_ms}ms{s.note ? ` · ${s.note}` : ''}</span>
              </div>
            ))}
          </div>
          {trace.events.length > 0 && (
            <div className="space-y-0.5 pt-1">
              {trace.events.map((e, i) => (
                <div key={i} className="font-mono text-[10px] text-muted">▸ {e.agent}: {e.detail}</div>
              ))}
            </div>
          )}
          <div className="pt-1 font-mono text-[10px] text-muted">
            models: {trace.models.map(shortModel).join(' · ')}
          </div>
        </div>
      )}
    </div>
  );
}
