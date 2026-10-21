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
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-label="Talk to a real consultant"
      onKeyDown={e => { if (e.key === 'Escape' && !busy) onClose(); }}>
      <div className="absolute inset-0 bg-scrim/50 backdrop-blur-sm" onClick={busy ? undefined : onClose} />
      <div ref={panelRef} tabIndex={-1} className="card relative z-10 w-full max-w-md p-6 animate-rise focus:outline-none">
        <div className="flex items-start justify-between gap-4">
          <div>
            <span className="eyebrow">A little extra support</span>
            <h2 className="mt-1 font-display text-xl font-semibold tracking-tight">Talk to a real consultant</h2>
          </div>
          <button onClick={onClose} disabled={busy} aria-label="Close" className="text-muted hover:text-ink disabled:opacity-50">✕</button>
        </div>
        <p className="mt-2 text-[13px] leading-relaxed text-muted">
          I&apos;ll request a session with a verified consultant and share a short summary of
          what we&apos;ve talked about, so you don&apos;t have to start over. They&apos;ll confirm a time with you.
        </p>

        {error && <Banner tone="signal" className="mt-3">{error}</Banner>}

        {loading ? (
          <div className="mt-4 flex items-center gap-2 text-muted"><Spinner /> Loading consultants…</div>
        ) : clinicians.length === 0 ? (
          <Banner tone="warm" className="mt-4">
            No consultants are available to book just yet. If you need to talk to someone now,
            you can reach <span className="font-mono">iCall 9152987821</span> or{' '}
            <span className="font-mono">Vandrevala 1860-2662-345</span> (24/7).
          </Banner>
        ) : (
          <div className="mt-4 space-y-4">
            <div>
              <Label htmlFor="c-pro">Consultant</Label>
              <select id="c-pro" value={proId} onChange={e => setProId(e.target.value)} className="field">
                {clinicians.map(c => <option key={c.id} value={c.id}>{c.display_name}</option>)}
              </select>
            </div>
            <div>
              <Label htmlFor="c-when">Preferred time</Label>
              <Input id="c-when" type="datetime-local" value={when} onChange={e => setWhen(e.target.value)} />
            </div>
            <div>
              <Label htmlFor="c-note">Anything to add <span className="font-normal text-muted">(optional)</span></Label>
              <Input id="c-note" value={note} onChange={e => setNote(e.target.value)} placeholder="Anything they should know" />
            </div>
            <div className="flex gap-2">
              <Button variant="outline" className="flex-1" onClick={onClose} disabled={busy}>Not now</Button>
              <Button className="flex-1" onClick={book} disabled={busy}>{busy ? <Spinner /> : 'Book & share'}</Button>
            </div>
            <p className="text-center text-[11px] text-muted">You can revoke sharing anytime from your profile.</p>
          </div>
        )}
      </div>
    </div>
  );
}
