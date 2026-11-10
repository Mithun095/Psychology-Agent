import { useState } from 'react';
import type { LiveStages, Trace, TraceStep } from '../lib/api';
import { cx } from './ui';

// The brain's pipeline, in order. Each is a distinct thinking agent.
const PIPELINE: { key: string; label: string; blurb: string; tint: string }[] = [
  { key: 'safety', label: 'Safety', blurb: 'risk check', tint: 'bg-tint-peach' },
  { key: 'signals', label: 'Signals', blurb: 'mood and intent', tint: 'bg-tint-sky' },
  { key: 'guardrail', label: 'Guardrail', blurb: 'scope check', tint: 'bg-tint-ochre' },
  { key: 'triage', label: 'Triage', blurb: 'level of care', tint: 'bg-tint-sage' },
  { key: 'composer', label: 'Composer', blurb: 'writes the reply', tint: 'bg-tint-peach' },
  { key: 'critic', label: 'Critic', blurb: 'reviews the reply', tint: 'bg-tint-sky' },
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

// How each bead on the thread looks for a stage's state.
const BEAD: Record<Look, string> = {
  idle: 'bg-surface ring-line-2',
  running: 'bg-surface ring-thread bead-live',
  ran: 'ring-thread',
  rule: 'ring-ink/70',
  skipped: 'border-2 border-dashed border-muted/50 bg-surface ring-0',
  degraded: 'bg-warm-soft ring-warm',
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

  // How far down the thread the work has reached: the furthest stage with any status
  // (Safety, Signals and Guardrail can run side by side). -1 = nothing yet.
  const reached = PIPELINE.reduce((r, st, i) => (statusOf(st.key) !== 'idle' ? i : r), -1);
  const settled = !thinking && !!trace;
  const bead = (i: number) => `${((2 * i + 1) * 100) / 12}%`; // centre of row i (rows are equal height)

  return (
    <div className="rounded-card border border-line bg-surface p-4 shadow-warm-1">
      <div className="mb-2 flex items-center justify-between gap-2">
        <h2 className="text-[14px] font-semibold text-muted">{thinking ? 'Working on your reply' : 'Behind this reply'}</h2>
        {trace && !thinking && (
          <button onClick={() => setOpen(v => !v)} aria-expanded={open}
            className="rounded-full px-2 py-1 text-[13px] font-medium text-muted hover:bg-canvas-2 hover:text-ink">
            {open ? 'Hide details' : `Details, ${(trace.total_ms / 1000).toFixed(1)}s`}
          </button>
        )}
      </div>

      {/* The agents as beads on one thread, in pipeline order */}
      <ol className="relative">
        <span aria-hidden className="absolute left-[7px] w-[2px] rounded bg-thread/25" style={{ top: bead(0), bottom: bead(0) }} />
        {/* The thread fills bead to bead as the reply is worked on; a soft glow leads it. */}
        <span aria-hidden className="absolute left-[7px] w-[2px] rounded bg-thread/70 transition-[height] duration-700 ease-out"
          style={{ top: bead(0), height: settled ? `calc(100% - 2 * ${bead(0)})` : `calc(${bead(Math.max(reached, 0))} - ${bead(0)})` }} />
        {thinking && reached >= 0 && (
          <span aria-hidden className="thread-head absolute left-[5px] z-[1] h-[6px] w-[6px] -translate-y-1/2 rounded-full bg-thread transition-[top] duration-700 ease-out"
            style={{ top: bead(reached) }} />
        )}
        {PIPELINE.map(stage => {
          const status = statusOf(stage.key);
          const meta = STATUS[status] || { look: 'idle' as Look, caption: stage.blurb };
          const step = steps.get(stage.key);
          const why = reason.get(stage.key);
          const idle = meta.look === 'idle';
          const filled = meta.look === 'ran' || meta.look === 'rule';
          return (
            <li key={stage.key} title={why || stage.blurb} className="relative flex items-center gap-3 py-[7px]">
              <span aria-hidden className={cx('relative z-[2] h-4 w-4 flex-none rounded-full ring-2 transition-[background-color,box-shadow] duration-500', BEAD[meta.look], filled && stage.tint)} />
              <span className={cx('w-[5.2rem] flex-none text-[14.5px] font-semibold', meta.look === 'skipped' || idle ? 'text-muted' : 'text-ink')}>{stage.label}</span>
              <span className={cx('min-w-0 flex-1 truncate text-[13.5px]', meta.look === 'degraded' ? 'text-warm-deep' : 'text-muted')}>
                {idle ? stage.blurb : meta.caption}
              </span>
              {step && !thinking && meta.look === 'ran' && (
                <span className="flex-none text-[12.5px] tabular-nums text-muted">{(step.latency_ms / 1000).toFixed(1)}s</span>
              )}
            </li>
          );
        })}
      </ol>

      {/* Expandable raw trace */}
      {trace && open && !thinking && (
        <div className="mt-3 max-h-56 space-y-2 overflow-y-auto border-t border-line pt-3 scroll-soft">
          <div className="space-y-1 font-mono text-[11px]">
            {trace.steps.map((s, i) => (
              <div key={i} className="flex items-center justify-between gap-2">
                <span className="flex min-w-0 items-center gap-2">
                  <span className={cx('inline-block h-1.5 w-1.5 shrink-0 rounded-full', s.ok ? 'bg-ok' : 'bg-warm')} />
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
                <div key={i} className="text-[12px] text-muted"><b className="font-semibold text-ink-2">{e.agent}</b>: {e.detail}</div>
              ))}
            </div>
          )}
          <div className="pt-1 text-[12px] text-muted">
            {trace.llm_calls} model calls. Models: {trace.models.map(shortModel).join(', ')}
          </div>
        </div>
      )}
    </div>
  );
}
