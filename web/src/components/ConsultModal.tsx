import { useEffect, useRef, useState } from 'react';
import { Button, Banner, Spinner, Input, Label } from './ui';
import * as api from '../lib/api';
import { Clinician } from '../lib/api';

interface Props {
  open: boolean;
  onClose: () => void;
  /** Called after a session is booked and the profile is shared with the clinician. */
  onBooked: (clinicianName: string) => void;
  /** The chat to summarise for the clinician (their referral brief). */
  sessionId?: string | null;
}

/**
 * In-chat "talk to a real consultant" popup. Lists verified clinicians, books a
 * session, and — so their context follows them — auto-grants that clinician consent
 * to view the user's profile summary. Surfaced when distress has persisted.
 */
export function ConsultModal({ open, onClose, onBooked, sessionId }: Props) {
  const [clinicians, setClinicians] = useState<Clinician[]>([]);
  const [loading, setLoading] = useState(true);
  const [proId, setProId] = useState('');
  const [when, setWhen] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    setLoading(true); setError('');
    api.listClinicians()
      .then(c => { if (!cancelled) { setClinicians(c); if (c[0]) setProId(c[0].id); } })
      .catch(() => { if (!cancelled) setError('Could not load consultants right now.'); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [open]);

  const panelRef = useRef<HTMLDivElement>(null);
  useEffect(() => { if (open) panelRef.current?.focus(); }, [open]);

  if (!open) return null;

  const book = async () => {
    setError('');
    if (!proId || !when) { setError('Please pick a consultant and a time.'); return; }
    if (new Date(when) <= new Date()) { setError('Please pick a time in the future.'); return; }
    setBusy(true);
    try {
      await api.bookAppointment({ professional_id: proId, preferred_date: new Date(when).toISOString(), note,
        session_id: sessionId || undefined });
      // Share context so the consultant can pick up where you left off.
      try { await api.grantConsent({ professional_id: proId }); } catch { /* booking still succeeded */ }
      const name = clinicians.find(c => c.id === proId)?.display_name || 'your consultant';
      onBooked(name);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not book the session.');
    } finally { setBusy(false); }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center p-3 sm:items-center sm:p-4" role="dialog" aria-modal="true" aria-label="Book a session with a counsellor"
      onKeyDown={e => { if (e.key === 'Escape' && !busy) onClose(); }}>
      <div className="absolute inset-0 bg-scrim/50 backdrop-blur-sm" onClick={busy ? undefined : onClose} />
      <div ref={panelRef} tabIndex={-1} className="scroll-soft relative z-10 max-h-[calc(100vh-24px)] max-h-[calc(100dvh-24px)] w-full max-w-[460px] overflow-y-auto rounded-hero border border-line bg-surface p-6 shadow-warm-3 animate-rise focus:outline-none sm:p-7">
        <div className="flex items-start justify-between gap-4">
          <div>
            <span className="eyebrow">A little extra support</span>
            <h2 className="mt-1 font-display text-[1.6rem] font-medium leading-tight tracking-[-0.015em]">Book a session with a counsellor</h2>
          </div>
          <button onClick={onClose} disabled={busy} aria-label="Close"
            className="-mr-2 -mt-1 grid h-10 w-10 shrink-0 place-items-center rounded-full text-[18px] text-muted transition-colors hover:bg-ink/5 hover:text-ink disabled:opacity-50">✕</button>
        </div>
        <p className="mt-3 text-[15px] leading-relaxed text-muted">
          I&apos;ll request a session with a verified counsellor and share a short summary of
          what we&apos;ve talked about, so you don&apos;t have to start over. They&apos;ll confirm a time with you.
        </p>

        {error && (
          <Banner tone="warm" className="mt-4">
            {error} If you need someone now, call{' '}
            <a href="tel:14416" className="whitespace-nowrap font-semibold underline underline-offset-2">Tele-MANAS 14416</a> or your local emergency number.
          </Banner>
        )}

        {loading ? (
          <div className="mt-5 flex items-center gap-2 text-[15px] text-muted"><Spinner /> Loading counsellors…</div>
        ) : clinicians.length === 0 ? (
          <Banner tone="warm" className="mt-5">
            No counsellors are available to book just yet. If you need to talk to someone now,
            you can reach <a href="tel:14416" className="whitespace-nowrap font-semibold underline underline-offset-2">Tele-MANAS 14416</a> (free, 24 hours),{' '}
            <a href="tel:9152987821" className="whitespace-nowrap font-semibold underline underline-offset-2">iCall 9152987821</a> or{' '}
            <a href="tel:18602662345" className="whitespace-nowrap font-semibold underline underline-offset-2">Vandrevala 1860-2662-345</a> (24 hours).
          </Banner>
        ) : (
          <div className="mt-5 space-y-5">
            <div>
              <Label htmlFor="c-pro">Consultant</Label>
              <select id="c-pro" value={proId} onChange={e => setProId(e.target.value)} className="field">
                {clinicians.map(c => <option key={c.id} value={c.id}>{c.display_name}</option>)}
              </select>
            </div>
            <div>
              <Label htmlFor="c-when">Preferred time</Label>
              <Input id="c-when" type="datetime-local" value={when} onChange={e => setWhen(e.target.value)}
                min={new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 16)} />
            </div>
            <div>
              <Label htmlFor="c-note">Anything to add <span className="font-normal text-muted">(optional)</span></Label>
              <Input id="c-note" value={note} onChange={e => setNote(e.target.value)} placeholder="Anything they should know" />
            </div>
            <div className="flex flex-col-reverse gap-2 pt-1 sm:flex-row">
              <Button variant="ghost" className="sm:flex-1" onClick={onClose} disabled={busy}>Not now</Button>
              <Button className="sm:flex-[1.4]" onClick={book} disabled={busy}>{busy ? <Spinner /> : 'Book and share my summary'}</Button>
            </div>
            <p className="text-[13px] leading-snug text-muted">You can stop sharing at any time from your card.</p>
          </div>
        )}
      </div>
    </div>
  );
}
