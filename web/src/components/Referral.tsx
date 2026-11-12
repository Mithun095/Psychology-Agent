import { RichText } from './RichText';
import { Spinner } from './ui';
import type { Escalation } from '../lib/api';

// Queue priority: graduated ideation flags (low/medium) sit below real escalations.
export const PRIO = ['low', 'medium', 'high'] as const;
// Priority is always shown as words; colour only reinforces it (signal stays crisis-only).
export const PRIO_TONE = { low: 'mind', medium: 'warm', high: 'signal' } as const;
export const PRIO_LABEL = { low: 'Low priority', medium: 'Medium priority', high: 'High priority' } as const;
export const prio = (e: Escalation) => e.priority || 'high';

/** The referral brief Aria writes for the doctor on every handoff. `pending=false` for past
 * chats, where a missing brief is never coming. */
export function Brief({ text, pending = true }: { text?: string; pending?: boolean }) {
  return (
    <div className="rounded-ctl border border-mind/20 bg-mind-soft p-4">
      <div className="mb-1.5 text-[13px] font-semibold text-mind">Summary from Aria</div>
      {text ? <div className="text-[14px] leading-relaxed text-ink"><RichText text={text} /></div>
        : !pending ? <div className="text-[14px] text-muted">No summary was written for this chat.</div>
        : <div className="flex items-center gap-2 text-[14px] text-muted"><Spinner className="h-3 w-3" /> Aria is writing a summary…</div>}
    </div>
  );
}
