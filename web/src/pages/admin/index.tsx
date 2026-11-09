import { useEffect, useState, useCallback } from 'react';
import { Shell } from '../../components/Shell';
import { Banner, Button, Card, Chip, Spinner, Avatar, cx } from '../../components/ui';
import { useRequireAuth } from '../../lib/auth';
import * as api from '../../lib/api';
import { User, SystemMetrics } from '../../lib/api';

type Filter = 'pending' | 'verified' | 'all';

function Stat({ label, value }: { label: string; value: number | string }) {
  return (
    <div className="rounded-xl border border-line bg-surface px-4 py-3">
      <div className="font-display text-2xl font-semibold text-ink">{value}</div>
      <div className="mt-0.5 text-[11px] uppercase tracking-wide text-muted">{label}</div>
    </div>
  );
}

export default function AdminDashboard() {
  const { user } = useRequireAuth(['admin']);
  const [filter, setFilter] = useState<Filter>('pending');
  const [pros, setPros] = useState<User[]>([]);
  const [metrics, setMetrics] = useState<SystemMetrics | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState('');
  const [loadError, setLoadError] = useState('');
  const [handoff, setHandoff] = useState<Awaited<ReturnType<typeof api.adminHandoffMetrics>>>({});
  const [openEsc, setOpenEsc] = useState<api.Escalation[]>([]);
  const loadHandoff = useCallback(() => {
    api.adminHandoffMetrics().then(setHandoff).catch(() => {});
    api.adminOpenEscalations().then(setOpenEsc).catch(() => {});
  }, []);
  useEffect(() => { loadHandoff(); }, [loadHandoff]);
  const dismiss = async (id: string) => {
    const reason = window.prompt('Why dismiss this escalation? (e.g. duplicate, test)');
    if (!reason) return;
    try { await api.adminDismissEscalation(id, reason); loadHandoff(); } catch (e) { setLoadError(e instanceof Error ? e.message : 'Could not dismiss'); }
  };
  const secs = (v: number | null | undefined) => (v == null ? '—' : v < 120 ? `${v}s` : `${Math.round(v / 60)}m`);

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
  useEffect(() => { if (user) api.adminMetrics().then(setMetrics).catch(() => {}); }, [user]);

  const setVerified = async (p: User, verify: boolean) => {
    setBusyId(p.id);
    try { await api.adminVerify(p.id, verify); await load(); api.adminMetrics().then(setMetrics).catch(() => {}); }
    catch (e) { setLoadError(e instanceof Error ? e.message : 'Could not update verification'); }
    finally { setBusyId(''); }
  };

  if (!user) return null;
  const pendingCount = pros.filter(p => !p.is_verified).length;

  return (
    <Shell>
      {loadError && <Banner tone="signal" className="mb-4">{loadError}</Banner>}
      <div className="mb-6">
        <span className="eyebrow">Admin</span>
        <h1 className="mt-1 font-display text-3xl font-semibold tracking-tight">Clinician verification</h1>
        <p className="mt-1 text-[14px] text-muted">Only verified clinicians can see escalations or any client data. Verify with care.</p>
      </div>

      {handoff.high && (
        <div className="mb-7">
          <span className="eyebrow mb-2 block">Crisis handoff · high priority · last 30 days</span>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
            <Stat label="Escalations" value={handoff.high.count} />
            <Stat label="Ack p50 / p90" value={`${secs(handoff.high.ack_p50_s)} / ${secs(handoff.high.ack_p90_s)}`} />
            <Stat label="Joined p50" value={secs(handoff.high.claim_p50_s)} />
            <Stat label="Acked ≤ 60 s" value={handoff.high.within_sla_pct == null ? '—' : `${handoff.high.within_sla_pct}%`} />
            <Stat label="Helpline fallbacks" value={handoff.high.fallback_count} />
            <Stat label="Missed" value={handoff.high.missed_count} />
            <Stat label="Dismissed" value={handoff.high.dismissed_count} />
          </div>
        </div>
      )}
      {openEsc.length > 0 && (
        <div className="mb-7">
          <span className="eyebrow mb-2 block">Unclaimed escalations</span>
          <div className="space-y-2">
            {openEsc.map(e => (
              <div key={e.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line bg-surface px-4 py-2 text-[13px]">
                <span><span className="font-mono">session · {e.session_id.slice(-6)}</span> · {e.priority} · {new Date(e.created_at).toLocaleString()}</span>
                <Button size="sm" variant="outline" onClick={() => dismiss(e.id)}>Dismiss</Button>
              </div>
            ))}
          </div>
        </div>
      )}
      {metrics && (
        <div className="mb-7">
          <div className="mb-2 flex items-center justify-between">
            <span className="eyebrow">System</span>
            <span className="font-mono text-[11px] text-muted">
              Groq keys: {metrics.llm_key_pool.available ?? 0}/{metrics.llm_key_pool.total_keys ?? 0} available
              {metrics.llm_key_pool.cooling ? ` · ${metrics.llm_key_pool.cooling} cooling` : ''}
            </span>
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            <Stat label="Members" value={metrics.users.members ?? 0} />
            <Stat label="Clinicians" value={metrics.users.professionals ?? 0} />
            <Stat label="Verified" value={metrics.users.verified_professionals ?? 0} />
            <Stat label="Sessions" value={metrics.sessions.total ?? 0} />
            <Stat label="Open crises" value={metrics.escalations.open ?? 0} />
            <Stat label="Messages" value={metrics.messages ?? 0} />
          </div>
        </div>
      )}

      <div className="mb-4 inline-flex rounded-xl border border-line bg-surface p-1">
        {(['pending', 'verified', 'all'] as Filter[]).map(f => (
          <button key={f} onClick={() => setFilter(f)}
            className={cx('rounded-lg px-3.5 py-1.5 text-[13px] font-medium capitalize', filter === f ? 'bg-mind-soft text-mind' : 'text-muted hover:text-ink')}>
            {f}{f === 'pending' && filter === 'pending' && pendingCount > 0 ? ` · ${pendingCount}` : ''}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="flex items-center gap-2 text-muted"><Spinner /> Loading clinicians…</div>
      ) : pros.length === 0 ? (
        <Card className="p-8 text-center text-[14px] text-muted">No clinicians {filter !== 'all' ? filter : ''} right now.</Card>
      ) : (
        <div className="space-y-2">
          {pros.map(p => (
            <Card key={p.id} className="flex flex-wrap items-center justify-between gap-4 p-4">
              <div className="flex items-center gap-3">
                <Avatar name={p.display_name || p.username} tone="warm" />
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-[14px] font-medium text-ink">{p.display_name || p.username}</span>
                    <Chip tone={p.is_verified ? 'primary' : 'warm'}>{p.is_verified ? 'verified' : 'pending'}</Chip>
                  </div>
                  <div className="font-mono text-[12px] text-muted">@{p.username}{p.email ? ` · ${p.email}` : ''}</div>
                </div>
              </div>
              <div className="flex items-center gap-2">
                {p.is_verified
                  ? <Button size="sm" variant="outline" onClick={() => setVerified(p, false)} disabled={busyId === p.id}>{busyId === p.id ? <Spinner /> : 'Revoke'}</Button>
                  : <Button size="sm" onClick={() => setVerified(p, true)} disabled={busyId === p.id}>{busyId === p.id ? <Spinner /> : 'Verify clinician'}</Button>}
              </div>
            </Card>
          ))}
        </div>
      )}
    </Shell>
  );
}
