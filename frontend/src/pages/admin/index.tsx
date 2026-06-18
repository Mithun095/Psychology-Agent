import { useEffect, useState, useCallback } from 'react';
import { Shell } from '../../components/Shell';
import { Button, Card, Chip, Spinner, Avatar, cx } from '../../components/ui';
import { useRequireAuth } from '../../lib/auth';
import * as api from '../../lib/api';
import { User } from '../../lib/api';

type Filter = 'pending' | 'verified' | 'all';

export default function AdminDashboard() {
  const { user } = useRequireAuth(['admin']);
  const [filter, setFilter] = useState<Filter>('pending');
  const [pros, setPros] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const verified = filter === 'all' ? undefined : filter === 'verified';
      setPros(await api.adminListProfessionals(verified));
    } finally { setLoading(false); }
  }, [filter]);

  useEffect(() => { if (user) load(); }, [user, load]);

  const setVerified = async (p: User, verify: boolean) => {
    setBusyId(p.id);
    try { await api.adminVerify(p.id, verify); await load(); }
    finally { setBusyId(''); }
  };

  if (!user) return null;
  const pendingCount = pros.filter(p => !p.is_verified).length;

  return (
    <Shell>
      <div className="mb-6">
        <span className="eyebrow">Admin</span>
        <h1 className="mt-1 font-display text-3xl font-semibold tracking-tight">Clinician verification</h1>
        <p className="mt-1 text-[14px] text-muted">Only verified clinicians can see escalations or any client data. Verify with care.</p>
      </div>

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
