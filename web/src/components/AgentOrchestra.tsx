import { useState } from 'react';
import type { Trace, TraceStep } from '../lib/api';
import { cx } from './ui';

// The brain's pipeline, in order. Each is a distinct thinking agent.
const PIPELINE: { key: string; label: string; blurb: string }[] = [
  { key: 'safety', label: 'Safety', blurb: 'risk & crisis screen' },
  { key: 'signals', label: 'Signals', blurb: 'mood · tone · intent' },
  { key: 'guardrail', label: 'Guardrail', blurb: 'scope & safety' },
  { key: 'triage', label: 'Triage', blurb: 'level of care' },
  { key: 'composer', label: 'Composer', blurb: 'writes the reply' },
  { key: 'critic', label: 'Critic', blurb: 'reviews & revises' },
];

function shortModel(m: string) { return m.replace('openai/', '').replace('meta-llama/', ''); }

export function AgentOrchestra({ trace, thinking }: { trace?: Trace; thinking?: boolean }) {
  const [open, setOpen] = useState(false);
  const byAgent = new Map<string, TraceStep>();
  trace?.steps.forEach(s => { if (!byAgent.has(s.agent)) byAgent.set(s.agent, s); });

  return (
    <div className="rounded-2xl border border-line bg-surface/70 p-4">
      <div className="mb-3 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="eyebrow">Agent orchestra</span>
          {thinking && <span className="font-mono text-[11px] text-mind animate-thinking">deliberating…</span>}
        </div>
        {trace && (
          <button onClick={() => setOpen(v => !v)} className="font-mono text-[11px] text-muted hover:text-ink">
            {trace.llm_calls} calls · {trace.total_ms}ms {open ? '▲' : '▾'}
          </button>
        )}
      </div>

      {/* Pipeline lane */}
      <div className="flex items-stretch gap-1.5 overflow-x-auto scroll-soft pb-1">
        {PIPELINE.map((stage, i) => {
          const step = byAgent.get(stage.key);
          const ran = !!step;
          const active = thinking && !trace;
          return (
            <div key={stage.key} className="flex items-center">
              <div className={cx('min-w-[88px] rounded-xl border px-2.5 py-2 transition-colors',
                ran ? 'border-mind/30 bg-mind-soft/50' : 'border-line bg-canvas')}>
                <div className="flex items-center gap-1.5">
                  <span className={cx('h-1.5 w-1.5 rounded-full',
                    ran ? 'bg-mind' : 'bg-muted/40', active && 'bg-mind animate-thinking')}
                    style={active ? { animationDelay: `${i * 140}ms` } : undefined} />
                  <span className="text-[12px] font-semibold text-ink">{stage.label}</span>
                </div>
                <div className="mt-0.5 truncate text-[10px] text-muted">{stage.blurb}</div>
                {step && (
                  <div className="mt-1 font-mono text-[10px] text-mind">{step.latency_ms}ms</div>
                )}
              </div>
              {i < PIPELINE.length - 1 && <span className="px-0.5 text-line">›</span>}
            </div>
          );
        })}
      </div>

      {/* Expandable raw trace */}
      {trace && open && (
        <div className="mt-3 max-h-48 overflow-y-auto space-y-2 border-t border-line pt-3">
          <div className="space-y-1 font-mono text-[11px]">
            {trace.steps.map((s, i) => (
              <div key={i} className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-2">
                  <span className={cx('inline-block h-1.5 w-1.5 rounded-full', s.ok ? 'bg-primary' : 'bg-signal')} />
                  <span className="w-20 shrink-0 text-ink">{s.agent}</span>
                  <span className="text-muted">{shortModel(s.model)}</span>
                </span>
                <span className="shrink-0 text-muted">key#{s.key_index} · {s.latency_ms}ms{s.note ? ` · ${s.note}` : ''}</span>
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
