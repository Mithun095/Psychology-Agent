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

// Most urgent first: the panel scrolls, so what is seen without scrolling must matter most.
const SIGN_ORDER = ['plan', 'intent', 'preparation', 'recent_behaviour', 'method_request', 'method', 'ideation',
  'passive_wish', 'past_behaviour'];
const rank = (s: RiskSign) => (s.when === 'past' ? 100 : 0) + (SIGN_ORDER.indexOf(s.sign) + 1 || 99);

/** The member's own words behind the flag, for the clinician who took the chat. */
export function Evidence({ signs }: { signs: RiskSign[] }) {
  if (!signs.length) return null;
  return (
    <section aria-label="What they said" className="mb-3 rounded-ctl border border-line bg-surface px-4 py-3">
      <h3 className="mb-1 text-[13px] font-semibold text-ink">What they said</h3>
      <ul className="space-y-1">
        {[...signs].reverse().sort((a, b) => rank(a) - rank(b)).map((s, i) => (
          <li key={i} className="text-[14px] leading-snug text-ink">
            <span className="font-semibold">{SIGN_LABEL[s.sign] || s.sign}{s.when === 'past' && s.sign !== 'past_behaviour' && ' (in the past)'}:</span>{' '}
            <q className="break-words">{s.quote}</q>
          </li>
        ))}
      </ul>
      <p className="mt-1.5 text-[12px] text-muted">Picked out automatically and may miss things. Read the conversation too.</p>
    </section>
  );
}
