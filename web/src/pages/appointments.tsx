import { useEffect, useState, useCallback } from 'react';
import { Shell } from '../components/Shell';
import { Button, Card, Chip, Banner, Spinner, Input, Label } from '../components/ui';
import { LoadError } from '../components/LoadError';
import { useRequireAuth } from '../lib/auth';
import * as api from '../lib/api';
import { Clinician, Appointment } from '../lib/api';

// ok = confirmed, warm = waiting on the clinician; declined/cancelled stay neutral (signal is crisis-only).
function statusTone(s: Appointment['status']): 'neutral' | 'ok' | 'warm' {
  if (s === 'confirmed') return 'ok';
  if (s === 'requested') return 'warm';
  return 'neutral';
}
const STATUS_LABEL: Record<Appointment['status'], string> = {
  requested: 'Waiting to confirm', confirmed: 'Confirmed', declined: 'Declined', cancelled: 'Cancelled',
};

export default function AppointmentsPage() {
  const { user } = useRequireAuth(['user']);
  const [clinicians, setClinicians] = useState<Clinician[]>([]);
  const [appts, setAppts] = useState<Appointment[]>([]);
  const [loading, setLoading] = useState(true);
  const [proId, setProId] = useState('');
  const [when, setWhen] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [loadError, setLoadError] = useState('');

  const [cancelling, setCancelling] = useState('');
  // A datetime-local floor of "now", so a request can't be booked in the past.
  const [minWhen] = useState(() => { const d = new Date(Date.now() - new Date().getTimezoneOffset() * 60000); return d.toISOString().slice(0, 16); });

  const load = useCallback(async () => {
    setLoadError(''); setLoading(true);
    try {
      const [c, a] = await Promise.all([api.listClinicians(), api.myAppointments()]);
      setClinicians(c); setAppts(a); if (c[0]) setProId(cur => cur || c[0].id);
    } catch (e) { setLoadError(e instanceof Error ? e.message : 'Could not load this page — please refresh.'); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { if (user) load(); }, [user, load]);

  const book = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setError('');
    if (!proId || !when) { setError('Pick a clinician and a time.'); return; }
    if (new Date(when).getTime() < Date.now()) { setError('Pick a time in the future.'); return; }
    setBusy(true);
    try {
      const a = await api.bookAppointment({ professional_id: proId, preferred_date: new Date(when).toISOString(), note });
      setAppts(p => [a, ...p]); setWhen(''); setNote('');
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not book'); }
    finally { setBusy(false); }
  };
  const cancel = async (id: string) => {
    if (cancelling) return;
    setCancelling(id); setError('');
    try { const a = await api.cancelAppointment(id); setAppts(p => p.map(x => x.id === id ? a : x)); }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not cancel'); }
    finally { setCancelling(''); }
  };
  const ics = (id: string) => api.downloadAppointmentIcs(id).catch(e => setError(e instanceof Error ? e.message : 'Could not download the calendar file.'));

  if (!user) return null;

  return (
    <Shell>
      {loadError && <LoadError message={loadError} onRetry={load} className="mb-4" />}
      <div className="mb-8 max-w-[60ch]">
        <h1 className="display text-[clamp(2rem,4vw,3rem)]">Book time with a clinician</h1>
        <p className="mt-3 text-[16px] leading-relaxed text-muted">Request a session with a verified clinician. They&apos;ll confirm a time with you.</p>
      </div>

      {loading ? <div className="flex items-center gap-2 text-[15px] text-muted"><Spinner /> Loading…</div> : loadError ? null : (
        <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
          <Card className="p-5 sm:p-7">
            <h2 className="font-display text-[1.45rem] font-medium tracking-[-0.015em]">Request a session</h2>
            {error && <Banner tone="warm" className="mt-4">{error}</Banner>}
            {clinicians.length === 0 ? (
              <p className="mt-3 text-[15px] text-muted">No verified clinicians are available yet.</p>
            ) : (
              <form onSubmit={book} className="mt-5 space-y-5">
                <div>
                  <Label htmlFor="pro">Clinician</Label>
                  <select id="pro" value={proId} onChange={e => setProId(e.target.value)} className="field">
                    {clinicians.map(c => <option key={c.id} value={c.id}>{c.display_name}</option>)}
                  </select>
                </div>
                <div>
                  <Label htmlFor="when">Preferred time</Label>
                  <Input id="when" type="datetime-local" min={minWhen} value={when} onChange={e => setWhen(e.target.value)} required />
                </div>
                <div>
                  <Label htmlFor="note">Note <span className="font-normal text-muted">(optional)</span></Label>
                  <Input id="note" value={note} onChange={e => setNote(e.target.value)} placeholder="Anything they should know" />
                </div>
                <Button type="submit" size="lg" className="w-full" disabled={busy}>{busy ? <><Spinner /><span className="sr-only">Sending request</span></> : 'Request session'}</Button>
              </form>
            )}
          </Card>

          <section className="rounded-card border border-line bg-surface-2 p-5 sm:p-7">
            <h2 className="font-display text-[1.45rem] font-medium tracking-[-0.015em]">Your sessions</h2>
            {appts.length === 0 && <p className="mt-3 text-[15px] text-muted">No sessions yet. Requests you make will show up here.</p>}
            <ul className="mt-3 divide-y divide-line">
              {appts.map(a => (
                <li key={a.id} className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 py-4">
                  <div className="min-w-0">
                    <div className="text-[16px] font-semibold text-ink">{a.clinician_name}</div>
                    <div className="mt-0.5 text-[14px] text-muted">{new Date(a.preferred_date).toLocaleString()}</div>
                    {a.note && <div className="mt-1 break-words text-[14px] text-ink-2">{a.note}</div>}
                  </div>
                  <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
                    <Chip tone={statusTone(a.status)}>{STATUS_LABEL[a.status] ?? a.status}</Chip>
                    {(a.status === 'requested' || a.status === 'confirmed') && (
                      <>
                        <button type="button" onClick={() => ics(a.id)} className="link text-[14px]">Add to calendar</button>
                        <button type="button" onClick={() => cancel(a.id)} disabled={!!cancelling} className="text-[14px] font-semibold text-muted underline-offset-4 hover:text-ink hover:underline disabled:opacity-50">{cancelling === a.id ? 'Cancelling…' : <>Cancel<span className="sr-only"> session with {a.clinician_name}</span></>}</button>
                      </>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </section>
        </div>
      )}
    </Shell>
  );
}
