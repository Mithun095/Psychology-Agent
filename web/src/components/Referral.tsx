import { RichText } from './RichText';
import { Spinner } from './ui';
import type { Escalation, RiskSign } from '../lib/api';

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

const SIGN_LABEL: Record<string, string> = {
  passive_wish: 'Wish to be dead', ideation: 'Suicidal thoughts', method: 'Mentioned a method', intent: 'Intent to act',
  plan: 'Has a plan', preparation: 'Has prepared', method_request: 'Asked for a method',
  recent_behaviour: 'Recent self-harm or attempt', past_behaviour: 'Past self-harm or attempt',
};

/** The member's own words behind the flag, for the clinician who took the chat. */
export function Evidence({ signs }: { signs: RiskSign[] }) {
  if (!signs.length) return null;
  return (
    <section aria-label="What they said" className="mt-3 rounded-ctl border border-line bg-surface p-4">
      <h3 className="mb-2 text-[13px] font-semibold text-ink">What they said</h3>
      <ul className="space-y-2">
        {[...signs].reverse().map((s, i) => (
          <li key={i} className="text-[14px] leading-relaxed text-ink">
            <span className="font-semibold">{SIGN_LABEL[s.sign] || s.sign}{s.when === 'past' && ' (in the past)'}:</span>{' '}
            <q className="break-words">{s.quote}</q>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-[12px] text-muted">Picked out automatically and may miss things. Read the conversation too.</p>
    </section>
  );
}
