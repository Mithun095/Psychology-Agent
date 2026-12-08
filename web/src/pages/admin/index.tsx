import { useEffect, useState, useCallback } from 'react';
import { Shell } from '../../components/Shell';
import { ChangePassword } from '../../components/ChangePassword';
import { Banner, Button, Chip, Spinner, Avatar, cx, Input } from '../../components/ui';
import { useRequireAuth } from '../../lib/auth';
import { LoadError } from '../../components/LoadError';
import * as api from '../../lib/api';
import { User, SystemMetrics } from '../../lib/api';

type Filter = 'pending' | 'verified' | 'all';

const PRIO_TONE = { low: 'mind', medium: 'warm', high: 'signal' } as const;
const PRIO_LABEL = { low: 'Low priority', medium: 'Medium priority', high: 'High priority' } as const;

function Stat({ label, value }: { label: string; value: number | string }) {
  return (
    <div className="flex min-w-0 flex-col-reverse justify-end">
      <dt className="mt-1.5 text-[13px] leading-snug text-muted">{label}</dt>
      <dd className="font-display text-[1.75rem] font-medium leading-none tracking-[-0.015em] text-ink">{value}</dd>
    </div>
  );
}

export default function AdminDashboard() {
  const { user } = useRequireAuth(['admin']);
  const [filter, setFilter] = useState<Filter>('pending');
  const [pros, setPros] = useState<api.AdminPro[]>([]);
  const [metrics, setMetrics] = useState<SystemMetrics | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState('');
  const [loadError, setLoadError] = useState('');
  const [handoff, setHandoff] = useState<Awaited<ReturnType<typeof api.adminHandoffMetrics>>>({});
  const [openEsc, setOpenEsc] = useState<api.Escalation[]>([]);
  const loadHandoff = useCallback(() => {
    api.adminHandoffMetrics().then(setHandoff).catch(() => {});
    api.adminOpenEscalations().then(setOpenEsc).catch(() => {});
    api.adminMetrics().then(setMetrics).catch(() => {});
  }, []);
  const [dismissing, setDismissing] = useState('');
  const [actionError, setActionError] = useState('');
  // Admin-only data: wait until the role check has passed before asking for it.
  // Admins are alerted when no clinician is on call but have no live feed: poll so a new
  // unclaimed crisis shows up here without a manual reload.
  useEffect(() => {
    if (!user) return;
    loadHandoff();
    const t = setInterval(loadHandoff, 20000);
    return () => clearInterval(t);
  }, [user, loadHandoff]);
  const dismiss = async (id: string) => {
    if (dismissing) return;
    const reason = window.prompt('Why dismiss this escalation? (e.g. duplicate, test)');
    if (!reason?.trim()) return;
    setDismissing(id); setActionError('');
    try { await api.adminDismissEscalation(id, reason.trim()); loadHandoff(); }
    catch (e) { setActionError(e instanceof Error ? e.message : 'Could not dismiss'); }
    finally { setDismissing(''); }
  };
  const secs = (v: number | null | undefined) => (v == null ? '—' : v < 120 ? `${v}s` : `${Math.round(v / 60)}m`);

  const [rejecting, setRejecting] = useState('');
  const [rejectNotes, setRejectNotes] = useState<Record<string, string>>({});
  const load = useCallback(async () => {
    setLoading(true);
    try {
      const verified = filter === 'all' ? undefined : filter === 'verified';
      setPros(await api.adminListProfessionals(verified));
      setLoadError('');
    } catch (e) { setLoadError(e instanceof Error ? e.message : 'Could not load this page — please refresh.'); }
    finally { setLoading(false); }
  }, [filter]);

  useEffect(() => { if (user) load(); }, [user, load]);

  const setVerified = async (p: api.AdminPro, verify: boolean) => {
    if (busyId) return;
    setBusyId(p.id); setActionError('');
    try { await api.adminVerify(p.id, verify); await load(); api.adminMetrics().then(setMetrics).catch(() => {}); }
    catch (e) { setActionError(e instanceof Error ? e.message : 'Could not update verification'); }
    finally { setBusyId(''); }
  };

  // Open the window on the click (no popup block), then point it at the file once fetched.
  const viewCertificate = async (p: api.AdminPro) => {
    const win = window.open('', '_blank');
    if (win) win.opener = null;
    try {
      // A blob: URL is same-origin and drops the server's sandbox CSP, so only open the inert
      // types uploads are sniffed to (anything else could run script as this admin).
      const file = await api.getCredentialFile(p.id);
      if (!['application/pdf', 'image/png', 'image/jpeg'].includes(file.type)) throw new Error('This file type cannot be previewed safely.');
      const url = URL.createObjectURL(file);
      if (win) win.location.href = url; else window.location.href = url;
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (e) { win?.close(); setActionError(e instanceof Error ? e.message : "Couldn't open the certificate"); }
  };
  const reject = async (p: api.AdminPro) => {
    const reason = (rejectNotes[p.id] || '').trim();
    if (reason.length < 3 || busyId) return;
    setBusyId(p.id); setActionError('');
    try { await api.rejectProfessional(p.id, reason); setRejecting(''); await load(); }
    catch (e) { setActionError(e instanceof Error ? e.message : "Couldn't decline this application"); }
    finally { setBusyId(''); }
  };

  if (!user) return null;
  const pendingCount = pros.filter(p => !p.is_verified).length;

  return (
    <Shell>
      {loadError && <LoadError message={loadError} onRetry={load} className="mb-4" />}
      {actionError && <Banner tone="warm" className="mb-4">{actionError}</Banner>}
      <div className="mb-8 max-w-[62ch]">
        <h1 className="display text-[clamp(2rem,4vw,3rem)]">Clinician verification</h1>
        <p className="mt-3 text-[16px] leading-relaxed text-muted">Only verified clinicians can see escalations or any client data. Verify with care.</p>
      </div>

      {handoff.high && (
        <section className="mb-8">
          <h2 className="mb-3 font-display text-[1.35rem] font-medium tracking-[-0.015em]">High-priority crisis handoffs, last 30 days</h2>
          <dl className="card grid grid-cols-2 gap-x-6 gap-y-6 p-5 sm:grid-cols-4 sm:p-6">
            <Stat label="Escalations" value={handoff.high.count} />
            <Stat label="Time to acknowledge, median / p90" value={`${secs(handoff.high.ack_p50_s)} / ${secs(handoff.high.ack_p90_s)}`} />
            <Stat label="Time to join, median" value={secs(handoff.high.claim_p50_s)} />
            <Stat label={'Acknowledged within 60\u00a0s'} value={handoff.high.within_sla_pct == null ? '—' : `${handoff.high.within_sla_pct}%`} />
            <Stat label="Helpline fallbacks" value={handoff.high.fallback_count} />
            <Stat label="Missed" value={handoff.high.missed_count} />
            <Stat label="Dismissed" value={handoff.high.dismissed_count} />
          </dl>
        </section>
      )}
      {openEsc.length > 0 && (
        <section className="mb-8">
          <h2 className="mb-3 font-display text-[1.35rem] font-medium tracking-[-0.015em]">Unclaimed escalations</h2>
          <ul className="card divide-y divide-line px-5">
            {openEsc.map(e => (
              <li key={e.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-3 text-[14px]">
                <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
                  <Chip tone={PRIO_TONE[e.priority || 'high']}>{PRIO_LABEL[e.priority || 'high']}</Chip>
                  <span className="font-semibold text-ink">Session <span className="font-mono text-[13px] font-normal">{e.session_id.slice(-6)}</span></span>
                  <span className="text-muted">{new Date(e.created_at).toLocaleString()}</span>
                </div>
                <Button size="sm" variant="outline" onClick={() => dismiss(e.id)} disabled={!!dismissing}>{dismissing === e.id ? <Spinner /> : 'Dismiss'}</Button>
              </li>
            ))}
          </ul>
        </section>
      )}
      {metrics && (
        <section className="mb-10">
          <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
            <h2 className="font-display text-[1.35rem] font-medium tracking-[-0.015em]">System</h2>
            <span className="text-[13px] text-muted">
              Groq keys: {metrics.llm_key_pool.available ?? 0} of {metrics.llm_key_pool.total_keys ?? 0} available
              {metrics.llm_key_pool.cooling ? `, ${metrics.llm_key_pool.cooling} cooling down` : ''}
            </span>
          </div>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-6 rounded-card border border-line bg-surface-2 p-5 sm:grid-cols-3 sm:p-6 lg:grid-cols-6">
            <Stat label="Members" value={metrics.users.members ?? 0} />
            <Stat label="Clinicians" value={metrics.users.professionals ?? 0} />
            <Stat label="Verified clinicians" value={metrics.users.verified_professionals ?? 0} />
            <Stat label="Sessions" value={metrics.sessions.total ?? 0} />
            <Stat label="Open crises" value={metrics.escalations.open ?? 0} />
            <Stat label="Messages" value={metrics.messages ?? 0} />
          </dl>
        </section>
      )}

      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <h2 className="font-display text-[1.35rem] font-medium tracking-[-0.015em]">Clinicians</h2>
        <div role="group" aria-label="Filter clinicians" className="inline-flex rounded-full border border-line bg-surface p-1">
          {(['pending', 'verified', 'all'] as Filter[]).map(f => (
            <button key={f} onClick={() => setFilter(f)} aria-pressed={filter === f}
              className={cx('inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-[14px] font-semibold transition-colors',
                filter === f ? 'bg-primary-soft text-primary-deep' : 'text-muted hover:text-ink')}>
              {f === 'pending' ? 'Pending' : f === 'verified' ? 'Verified' : 'All'}
              {f === 'pending' && filter === 'pending' && pendingCount > 0 && (
                <span className="rounded-full bg-surface px-1.5 text-[12px] leading-[1.5] text-primary-deep">{pendingCount}</span>
              )}
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <div className="flex items-center gap-2 text-[15px] text-muted"><Spinner /> Loading clinicians…</div>
      ) : pros.length === 0 ? (
        <div className="rounded-card border border-line bg-surface-2 p-8 text-[15px] text-muted">No clinicians {filter !== 'all' ? filter : ''} right now.</div>
      ) : (
        <ul className="card divide-y divide-line px-4 sm:px-5">
          {pros.map(p => {
            const c = p.credential;
            const st = p.is_verified ? 'approved' : p.verification_status || 'pending';
            return (
            <li key={p.id} className="py-4">
              <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-3">
                <div className="flex min-w-0 items-start gap-3">
                  <Avatar name={p.display_name || p.username} tone="warm" />
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                      <span className="text-[15px] font-semibold text-ink">{p.display_name || p.username}</span>
                      <Chip tone={st === 'approved' ? 'ok' : st === 'rejected' ? 'neutral' : 'warm'}>
                        {st === 'approved' ? 'Verified' : st === 'rejected' ? 'Changes requested' : 'Pending review'}
                      </Chip>
                    </div>
                    <div className="mt-0.5 break-all text-[14px] text-muted">@{p.username}{p.email ? `, ${p.email}` : ''}</div>
                    {c ? (
                      <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-0.5 text-[14px]">
                        <dt className="text-muted">Qualification</dt><dd className="text-ink">{c.qualification}</dd>
                        <dt className="text-muted">Registration no.</dt><dd className="text-ink">{c.license_number}</dd>
                        <dt className="text-muted">Submitted</dt><dd className="text-ink">{new Date(c.uploaded_at.endsWith('Z') ? c.uploaded_at : c.uploaded_at + 'Z').toLocaleString()}</dd>
                      </dl>
                    ) : (
                      !p.is_verified && <p className="mt-2 text-[14px] text-warm-deep">No certificate uploaded yet.</p>
                    )}
                    {st === 'rejected' && p.rejection_reason && <p className="mt-1.5 text-[14px] text-muted">Your note: {p.rejection_reason}</p>}
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {c && <Button size="sm" variant="outline" onClick={() => viewCertificate(p)}>View certificate</Button>}
                  {p.is_verified
                    ? <Button size="sm" variant="outline" onClick={() => setVerified(p, false)} disabled={busyId === p.id}>{busyId === p.id ? <Spinner /> : 'Revoke'}</Button>
                    : <>
                        <Button size="sm" onClick={() => setVerified(p, true)} disabled={busyId === p.id}>{busyId === p.id ? <Spinner /> : 'Approve'}</Button>
                        {st !== 'rejected' && <Button size="sm" variant="ghost" onClick={() => setRejecting(rejecting === p.id ? '' : p.id)} aria-expanded={rejecting === p.id}>Decline</Button>}
                      </>}
                </div>
              </div>
              {rejecting === p.id && (
                <form onSubmit={e => { e.preventDefault(); reject(p); }} className="mt-3 flex flex-col gap-2 sm:flex-row">
                  <Input aria-label={`Reason for declining ${p.username}`} value={rejectNotes[p.id] || ''} autoFocus
                    onChange={e => setRejectNotes(n => ({ ...n, [p.id]: e.target.value }))}
                    placeholder="What should they fix? (they'll see this)" maxLength={500} className="h-10 flex-1 py-0 text-[14px]" />
                  <Button type="submit" size="sm" variant="outline" disabled={busyId === p.id || (rejectNotes[p.id] || '').trim().length < 3}>Decline with note</Button>
                </form>
              )}
            </li>
            );
          })}
        </ul>
      )}
      <div className="mt-8"><ChangePassword /></div>
    </Shell>
  );
}
