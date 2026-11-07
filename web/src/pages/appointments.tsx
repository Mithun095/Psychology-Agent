import { useEffect, useState, useCallback } from 'react';
import { Shell } from '../components/Shell';
import { Button, Card, Chip, Banner, Spinner, Input, Label } from '../components/ui';
import { useRequireAuth } from '../lib/auth';
import * as api from '../lib/api';
import { Clinician, Appointment } from '../lib/api';

function statusTone(s: Appointment['status']): 'neutral' | 'primary' | 'warm' | 'signal' {
  if (s === 'confirmed') return 'primary';
  if (s === 'requested') return 'warm';
  if (s === 'declined' || s === 'cancelled') return 'signal';
  return 'neutral';
}

export default function AppointmentsPage() {
  const { user } = useRequireAuth();
  const [clinicians, setClinicians] = useState<Clinician[]>([]);
  const [appts, setAppts] = useState<Appointment[]>([]);
  const [loading, setLoading] = useState(true);
  const [proId, setProId] = useState('');
  const [when, setWhen] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [loadError, setLoadError] = useState('');

  const load = useCallback(async () => {
    try {
      const [c, a] = await Promise.all([api.listClinicians(), api.myAppointments()]);
      setClinicians(c); setAppts(a); if (c[0]) setProId(cur => cur || c[0].id);
    } catch (e) { setLoadError(e instanceof Error ? e.message : 'Could not load this page — please refresh.'); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { if (user) load(); }, [user, load]);

  const book = async () => {
    setError('');
    if (!proId || !when) { setError('Pick a clinician and a time.'); return; }
    setBusy(true);
    try {
      const a = await api.bookAppointment({ professional_id: proId, preferred_date: new Date(when).toISOString(), note });
      setAppts(p => [a, ...p]); setWhen(''); setNote('');
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not book'); }
    finally { setBusy(false); }
  };
  const cancel = async (id: string) => {
    try { const a = await api.cancelAppointment(id); setAppts(p => p.map(x => x.id === id ? a : x)); }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not cancel'); }
  };

  if (!user) return null;

  return (
    <Shell>
      {loadError && <Banner tone="signal" className="mb-4">{loadError}</Banner>}
      <div className="mb-6">
        <span className="eyebrow">Sessions</span>
        <h1 className="mt-1 font-display text-3xl font-semibold tracking-tight">Book time with a clinician</h1>
        <p className="mt-1 text-[14px] text-muted">Request a session with a verified clinician. They’ll confirm a time with you.</p>
      </div>

      {loading ? <div className="flex items-center gap-2 text-muted"><Spinner /> Loading…</div> : (
        <div className="grid gap-5 lg:grid-cols-[1fr_1.2fr]">
          <Card className="p-6">
            <span className="eyebrow">Request a session</span>
            {error && <Banner tone="signal" className="mt-3">{error}</Banner>}
            {clinicians.length === 0 ? (
              <p className="mt-3 text-[13px] text-muted">No verified clinicians are available yet.</p>
            ) : (
              <div className="mt-3 space-y-4">
                <div>
                  <Label htmlFor="pro">Clinician</Label>
                  <select id="pro" value={proId} onChange={e => setProId(e.target.value)} className="field">
                    {clinicians.map(c => <option key={c.id} value={c.id}>{c.display_name}</option>)}
                  </select>
                </div>
                <div>
                  <Label htmlFor="when">Preferred time</Label>
                  <Input id="when" type="datetime-local" value={when} onChange={e => setWhen(e.target.value)} />
                </div>
                <div>
                  <Label htmlFor="note">Note <span className="font-normal text-muted">(optional)</span></Label>
                  <Input id="note" value={note} onChange={e => setNote(e.target.value)} placeholder="Anything they should know" />
                </div>
                <Button className="w-full" onClick={book} disabled={busy}>{busy ? <Spinner /> : 'Request session'}</Button>
              </div>
            )}
          </Card>

          <Card className="p-6">
            <span className="eyebrow">Your sessions</span>
            <div className="mt-3 space-y-2">
              {appts.length === 0 && <p className="text-[13px] text-muted">No sessions yet.</p>}
              {appts.map(a => (
                <div key={a.id} className="flex items-center justify-between rounded-xl border border-line px-4 py-3">
                  <div>
                    <div className="text-[14px] font-medium text-ink">{a.clinician_name}</div>
                    <div className="text-[12px] text-muted">{new Date(a.preferred_date).toLocaleString()}{a.note ? ` · ${a.note}` : ''}</div>
                  </div>
                  <div className="flex items-center gap-3">
                    <Chip tone={statusTone(a.status)}>{a.status}</Chip>
                    {(a.status === 'requested' || a.status === 'confirmed') && (
                      <div className="flex items-center gap-3">
                        <button type="button" onClick={() => api.downloadAppointmentIcs(a.id).catch(() => alert('Could not download the calendar file.'))} className="text-[12px] font-medium text-primary hover:underline">Add to calendar</button>
                        <button onClick={() => cancel(a.id)} className="text-[12px] font-medium text-signal hover:underline">Cancel</button>
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </Card>
        </div>
      )}
    </Shell>
  );
}
