import { useEffect, useState } from 'react';
import { Shell } from '../../components/Shell';
import { Card, Chip, Spinner, Button, Icon, cx } from '../../components/ui';
import { useRequireAuth } from '../../lib/auth';
import * as api from '../../lib/api';
import type { CareNote, Escalation } from '../../lib/api';
import { ApplicationStatus } from '../../components/ApplicationStatus';
import { CareNotePanel } from '../../components/Call';
import { Brief, PRIO_LABEL, PRIO_TONE, prio } from '../../components/Referral';
import { ChangePassword } from '../../components/ChangePassword';

const when = (iso?: string | null) => (iso ? new Date(iso).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }) : '—');
const short = (iso?: string | null) => (iso ? new Date(iso).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) : '—');
function minutesWith(e: Escalation) {
  if (!e.claimed_at || !e.closed_at) return '';
  const m = Math.max(1, Math.round((Date.parse(e.closed_at) - Date.parse(e.claimed_at)) / 60000));
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`;
}

/** The chats this clinician took over and handed back to Aria: what came in, when, and the notes left. */
export default function ProHistory() {
  const { user } = useRequireAuth(['professional']);
  const verified = !!user?.is_verified;
  const [items, setItems] = useState<Escalation[] | null>(null);
  const [error, setError] = useState('');
  const [sel, setSel] = useState<Escalation | null>(null);
  const [notes, setNotes] = useState<CareNote[] | null>(null);
  const [writing, setWriting] = useState(false);

  useEffect(() => {
    if (!verified) return;
    api.getEscalations('closed').then(setItems).catch(e => { setItems([]); setError(e instanceof Error ? e.message : 'Could not load your history'); });
  }, [verified]);

  const loadNotes = (sid: string) => api.getCareNotes(sid).then(setNotes).catch(() => setNotes([]));
  const open = (e: Escalation) => { setSel(e); setNotes(null); setWriting(false); loadNotes(e.session_id); };

  if (!user) return null;
  if (!verified) return <Shell><ApplicationStatus /></Shell>;

  return (
    <Shell mainClassName="mx-auto w-full max-w-[1120px] px-4 pb-16 pt-8 sm:px-6 sm:pt-10">
      <div className="mb-7">
        <span className="eyebrow">Clinician</span>
        <h1 className="display mt-1 text-[clamp(2rem,4vw,3rem)]">Your history</h1>
        <p className="mt-2 max-w-[60ch] text-[15px] text-muted">Every chat you took over and handed back to Aria, latest first, with the notes you left her.</p>
      </div>
      {error && <p role="alert" className="mb-4 text-[14px] text-signal">{error}</p>}

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,340px)_minmax(0,1fr)]">
        <div className="min-w-0">
          {items === null && <div className="flex items-center gap-2 p-5 text-muted"><Spinner /> Loading…</div>}
          {items?.length === 0 && !error && (
            <div className="rounded-card border border-line bg-surface-2 p-5 text-[15px] text-muted">Nothing here yet. Chats you hand back to Aria are kept here.</div>
          )}
          {!!items?.length && (
            <ul className="card divide-y divide-line overflow-hidden" data-history-list>
              {items.map(e => (
                <li key={e.id}>
                  <button onClick={() => open(e)} aria-current={sel?.id === e.id ? 'true' : undefined}
                    className={cx('w-full border-l-[3px] px-4 py-3.5 text-left transition-colors', sel?.id === e.id ? 'border-l-primary bg-primary-soft/50' : 'border-l-transparent hover:bg-surface-2')}>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Chip tone={PRIO_TONE[prio(e)]}>{PRIO_LABEL[prio(e)]}</Chip>
                      <Chip tone="ok">Handed back</Chip>
                    </div>
                    <div className="mt-2 text-[14px] font-semibold text-ink">Session <span className="font-mono text-[13px] font-normal">{e.session_id.slice(-6)}</span></div>
                    {e.reason !== 'immediate_human' && <div className="mt-0.5 text-[14px] text-ink-2">{e.reason}</div>}
                    <div className="mt-0.5 text-[13px] text-muted">{when(e.closed_at)}{minutesWith(e) && ` · ${minutesWith(e)} with you`}</div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="min-w-0">
          {!sel && <div className="grid min-h-[120px] place-items-center rounded-card border border-dashed border-line-2 bg-surface-2 p-6 text-center text-[15px] text-muted lg:min-h-[240px] lg:p-10">Select a chat to see what happened.</div>}
          {sel && (
            <Card className="overflow-hidden" data-history-detail>
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 border-b border-line px-5 py-4">
                <h2 className="font-display text-[1.35rem] font-medium tracking-[-0.015em]">Session <span className="font-mono text-[15px] font-normal">{sel.session_id.slice(-6)}</span></h2>
                <span className="flex flex-wrap gap-1.5">
                  <Chip tone={PRIO_TONE[prio(sel)]}>{PRIO_LABEL[prio(sel)]}</Chip>
                  <Chip tone="ok">Handed back</Chip>
                </span>
              </div>
              <div className="space-y-5 p-5">
                <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
                  {([['Flagged', short(sel.created_at)], ['You took over', short(sel.claimed_at)], ['Handed back', short(sel.closed_at)], ['Time with you', minutesWith(sel) || '—']] as const).map(([k, v]) => (
                    <div key={k} className="rounded-ctl border border-line bg-surface-2 px-3 py-2.5">
                      <dt className="text-[12px] font-semibold text-muted">{k}</dt>
                      <dd className="mt-0.5 text-[14px] text-ink">{v}</dd>
                    </div>
                  ))}
                </dl>
                <Brief text={sel.brief} pending={false} />
                <div>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="font-display text-[1.2rem] font-medium tracking-[-0.015em]">Notes for Aria</h3>
                    {!writing && <Button size="sm" variant="warm-soft" onClick={() => setWriting(true)}><Icon name="note" />Add a note</Button>}
                  </div>
                  {notes === null && <div className="mt-2 flex items-center gap-2 text-[14px] text-muted"><Spinner className="h-3 w-3" /> Loading…</div>}
                  {notes?.length === 0 && <p className="mt-2 text-[14px] text-muted">No notes on this chat.</p>}
                  {!!notes?.length && (
                    <ul className="mt-2 space-y-2" data-history-notes>
                      {notes.map((n, i) => (
                        <li key={i} className="rounded-ctl border border-warm/25 bg-warm-soft/60 px-3.5 py-2.5">
                          <div className="whitespace-pre-wrap break-words text-[14px] leading-relaxed text-ink">{n.text}</div>
                          <div className="mt-1 text-[12px] text-muted">{when(n.at)}{n.by_name ? ` · ${n.by_name}` : ''}</div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
                <p className="text-[13px] text-muted">The conversation itself went back to Aria at hand-back, so it isn&apos;t open here unless the member shares their conversations with you.</p>
              </div>
              {writing && <CareNotePanel sessionId={sel.session_id} onClose={() => setWriting(false)} onSaved={() => loadNotes(sel.session_id)} />}
            </Card>
          )}
        </div>
      </div>

      <div className="mt-10 max-w-xl"><ChangePassword /></div>
    </Shell>
  );
}
