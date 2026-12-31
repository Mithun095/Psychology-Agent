import { useEffect, useState, useCallback } from 'react';
import { useRouter } from 'next/router';
import { Shell } from '../components/Shell';
import { ChangePassword } from '../components/ChangePassword';
import { Button, Card, Chip, Banner, Spinner, Input, Label, cx } from '../components/ui';
import { useRequireAuth } from '../lib/auth';
import * as api from '../lib/api';
import { Profile, Consent, MoodLog } from '../lib/api';
import { MoodTrend, ScreenerTrend } from '../components/Trends';
import { EmaWidget } from '../components/EmaWidget';
import { LoadError } from '../components/LoadError';

const MOODS = ['happy', 'content', 'hopeful', 'neutral', 'anxious', 'overwhelmed', 'sad', 'lonely', 'angry'];

const REGION_LABELS: Record<string, string> = {
  india: 'India', us: 'United States', uk: 'United Kingdom',
  canada: 'Canada', australia: 'Australia', international: 'International',
};

function riskTone(level?: string): 'neutral' | 'primary' | 'warm' | 'signal' {
  if (level === 'high' || level === 'critical') return 'signal';
  if (level === 'medium') return 'warm';
  if (level === 'low') return 'primary';
  return 'neutral';
}

// Deleted inline components since they are now in Trends.tsx

export default function ProfilePage() {
  const { user, logout } = useRequireAuth(['user']);
  const router = useRouter();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [consents, setConsents] = useState<Consent[]>([]);
  const [logs, setLogs] = useState<Array<{ accessor_role: string; accessor_name?: string | null; resource: string; at: string }>>([]);
  const [journal, setJournal] = useState<MoodLog[]>([]);
  const [screenerHistory, setScreenerHistory] = useState<api.ScreenerResult[]>([]);
  const [pickMood, setPickMood] = useState('');
  const [moodNote, setMoodNote] = useState('');
  const [logging, setLogging] = useState(false);
  const [loading, setLoading] = useState(true);
  const [token, setToken] = useState<{ token: string; expires_at: string } | null>(null);
  const [scope, setScope] = useState<{ profile: boolean; transcript: boolean }>({ profile: true, transcript: false });
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [regions, setRegions] = useState<string[]>([]);
  const [regionDefault, setRegionDefault] = useState('india');
  const [savingRegion, setSavingRegion] = useState(false);
  const [showEma, setShowEma] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [actionError, setActionError] = useState('');
  const [revoking, setRevoking] = useState('');
  const [deleting, setDeleting] = useState(false);

  const load = useCallback(async () => {
    try {
      const [p, c, l, j, r, s] = await Promise.all([
        api.getMyProfile(), api.listMyConsents(), api.getAccessLogs(), 
        api.getMoodJournal(), api.getRegions(), api.getScreenerResults()
      ]);
      setProfile(p); setConsents(c); setLogs(l); setJournal(j);
      setRegions(r.regions); setRegionDefault(r.default); setScreenerHistory(s.results);
      setLoadError('');
    } catch (e) { setLoadError(e instanceof Error ? e.message : 'Could not load this page — please refresh.'); }
    finally { setLoading(false); }
  }, []);

  // Actions surface failures in the page banner instead of an unhandled rejection.
  const fail = (e: unknown) => setActionError(e instanceof Error ? e.message : 'Something went wrong — please try again.');

  const saveRegion = async (region: string) => {
    setSavingRegion(true); setActionError('');
    try { const p = await api.setRegion(region); setProfile(p); }
    catch (e) { fail(e); }
    finally { setSavingRegion(false); }
  };

  const logCheckin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pickMood || logging) return;
    setLogging(true); setActionError('');
    try { const entry = await api.logMood(pickMood, moodNote); setJournal(j => [entry, ...j]); setPickMood(''); setMoodNote(''); }
    catch (e) { fail(e); }
    finally { setLogging(false); }
  };

  useEffect(() => { if (user) load(); }, [user, load]);

  // Re-fetch when the user navigates back to this tab (e.g. after chatting).
  useEffect(() => {
    const onVisibility = () => { if (!document.hidden && user) load(); };
    document.addEventListener('visibilitychange', onVisibility);
    return () => document.removeEventListener('visibilitychange', onVisibility);
  }, [user, load]);

  const mintToken = async () => {
    if (busy) return;
    setBusy(true); setActionError('');
    try {
      const sc = [scope.profile && 'profile', scope.transcript && 'transcript'].filter(Boolean) as string[];
      const t = await api.createShareToken({ scope: sc.length ? sc : ['profile'], ttl_hours: 24 });
      setToken({ token: t.token, expires_at: t.expires_at });
    } catch (e) { fail(e); } finally { setBusy(false); }
  };

  const revoke = async (id: string) => {
    if (revoking) return;
    setRevoking(id); setActionError('');
    try { await api.revokeConsent(id); setConsents(c => c.filter(x => x.id !== id)); } catch (e) { fail(e); }
    finally { setRevoking(''); }
  };
  const deleteAccount = async () => {
    if (deleting || !window.confirm('Permanently delete your account and all your data? This cannot be undone.')) return;
    setDeleting(true); setActionError('');
    // Sign out only once the data is really gone — a failed delete must not look like success.
    try { await api.deleteMyAccount(); }
    catch (e) { setActionError(e instanceof Error ? `Could not delete your account: ${e.message}` : 'Could not delete your account.'); setDeleting(false); return; }
    logout(); router.push('/');
  };
  const copy = () => {
    if (!token) return;
    // Clipboard is missing on http and can be refused: the code stays visible to copy by hand.
    (navigator.clipboard?.writeText(token.token) ?? Promise.reject())
      .then(() => { setCopied(true); setTimeout(() => setCopied(false), 1500); })
      .catch(() => setActionError('Could not copy automatically. Select the code and copy it by hand.'));
  };

  if (!user) return null;

  const title = 'font-display text-[1.3rem] font-medium tracking-[-0.015em] text-ink';
  const quiet = 'text-[15px] text-muted';
  const date = (d: string) => new Date(d).toLocaleDateString();

  return (
    <Shell>
      {loadError && <LoadError message={loadError} onRetry={load} className="mb-4" />}
      {actionError && <Banner tone="warm" className="mb-4">{actionError}</Banner>}
      <div className="mb-8 max-w-[68ch]">
        <p className="eyebrow">My card</p>
        <h1 className="display mt-2 text-[clamp(2rem,4vw,3rem)]">What Aria understands so far</h1>
        <p className="mt-3 text-[16px] leading-relaxed text-muted">Private to you. A clinician sees it only if you share it, and you can take that back at any time.</p>
      </div>

      {loading ? (
        <div className="flex items-center gap-2 text-muted"><Spinner /> Loading your card…</div>
      ) : !profile ? null : (
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
          {/* The card */}
          <div className="min-w-0 space-y-5">
            {showEma && (
              <EmaWidget onComplete={() => { setShowEma(false); load(); }} />
            )}

            <Card className="p-6">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className={title}>Rolling summary</h2>
                {/* Member-facing: no clinical risk label on someone's own card (clinicians see the real level). */}
                {profile?.current_risk && !['none', 'low'].includes(profile.current_risk) && (
                  <Chip tone="warm">{profile.current_risk === 'medium' ? 'Checking in on you' : 'Taking extra care'}</Chip>
                )}
              </div>
              <p className="mt-3 max-w-[68ch] text-[16px] leading-relaxed text-ink-2">
                {profile?.rolling_summary || 'Nothing yet. After a few messages, a quiet summary of what you’re going through will appear here.'}
              </p>
              <p className="mt-4 text-[13px] text-muted">
                Built from {profile?.turn_count ?? 0} messages. Aria refreshes this summary every few messages and whenever you start a new chat.
              </p>
            </Card>

            <Card className="p-6">
              <h2 className={title}>Screener scores</h2>
              <div className="mt-4"><ScreenerTrend results={screenerHistory} /></div>
            </Card>

            <Card className="p-6">
              <h2 className={title}>Mood trend</h2>
              <div className="mt-4"><MoodTrend points={profile?.mood_trend || []} /></div>
            </Card>

            <Card className="p-6">
              <h2 className={title}>Mood journal</h2>
              <p id="mood-q" className={cx('mt-1', quiet)}>How are you feeling right now?</p>
              <div role="group" aria-labelledby="mood-q" className="mt-4 flex flex-wrap gap-2">
                {MOODS.map(m => (
                  <button key={m} type="button" onClick={() => setPickMood(m)} aria-pressed={pickMood === m}
                    className={cx('rounded-full border px-3.5 py-1.5 text-[14px] font-medium capitalize transition-colors',
                      pickMood === m ? 'border-primary bg-primary text-on-primary' : 'border-line-2 bg-surface text-ink-2 hover:bg-surface-2')}>
                    {m}
                  </button>
                ))}
              </div>
              <form onSubmit={logCheckin}>
              <div className="mt-4">
                <Label htmlFor="mood-note">Note <span className="font-normal text-muted">(optional)</span></Label>
                <Input id="mood-note" value={moodNote} onChange={e => setMoodNote(e.target.value)} placeholder="What’s behind it?" />
              </div>
              <Button type="submit" className="mt-4" size="sm" disabled={!pickMood || logging}>{logging ? <><Spinner /><span className="sr-only">Saving</span></> : 'Log check-in'}</Button>
              </form>
              {journal.length > 0 && (
                <ul className="mt-5 space-y-2 border-t border-line pt-4">
                  {journal.slice(0, 5).map(e => (
                    <li key={e.id} className="flex items-baseline justify-between gap-3 text-[14px]">
                      <span className="min-w-0 capitalize text-ink">{e.mood}{e.note ? <span className="normal-case text-muted">: {e.note}</span> : ''}</span>
                      <span className="shrink-0 text-[13px] text-muted">{date(e.at)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            <div className="grid gap-5 sm:grid-cols-2">
              <Card className="p-6">
                <h2 className={title}>Themes</h2>
                <div className="mt-3 flex flex-wrap gap-2">
                  {profile && profile.issue_categories.length > 0
                    ? profile.issue_categories.map(c => <span key={c} className="rounded-full bg-tint-sage px-3 py-1 text-[14px] font-medium text-ink">{c}</span>)
                    : <span className={quiet}>None identified yet.</span>}
                </div>
              </Card>
              <Card className="p-6">
                <h2 className={title}>Key facts</h2>
                {profile && profile.key_facts.length > 0
                  ? (
                    <ul className="mt-3 space-y-2">
                      {profile.key_facts.map((f, i) => (
                        <li key={i} className="flex gap-2.5 text-[15px] leading-snug text-ink-2">
                          <span aria-hidden className="mt-[0.45em] h-1.5 w-1.5 shrink-0 rounded-full bg-thread" />{f}
                        </li>
                      ))}
                    </ul>
                  )
                  : <p className={cx('mt-3', quiet)}>Nothing noted yet.</p>}
              </Card>
            </div>
          </div>

          {/* Sharing */}
          <div className="min-w-0 space-y-5">
            <Card className="p-6">
              <h2 className={title}>Share with a clinician</h2>
              <p className="mt-2 text-[15px] leading-relaxed text-muted">Create a 24-hour code and give it to a clinician you trust. They redeem it to gain access.</p>
              <fieldset className="mt-4">
                <legend className="mb-2 text-[14px] font-semibold text-ink">What they can see</legend>
                <div className="flex flex-wrap gap-x-5 gap-y-2 text-[15px] text-ink">
                  <label className="inline-flex items-center gap-2"><input type="checkbox" className="h-4 w-4 accent-primary" checked={scope.profile} onChange={e => setScope(s => ({ ...s, profile: e.target.checked }))} /> Profile card</label>
                  <label className="inline-flex items-center gap-2"><input type="checkbox" className="h-4 w-4 accent-primary" checked={scope.transcript} onChange={e => setScope(s => ({ ...s, transcript: e.target.checked }))} /> Transcripts</label>
                </div>
              </fieldset>
              <Button className="mt-5 w-full" onClick={mintToken} disabled={busy}>{busy ? <><Spinner /><span className="sr-only">Creating code</span></> : 'Create share code'}</Button>
              {token && (
                <div className="mt-4 rounded-ctl bg-tint-ochre/50 p-4">
                  <div className="break-all font-mono text-[14px] text-ink" aria-label="Share code">{token.token}</div>
                  <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                    <span className="text-[13px] text-ink-2">Expires {new Date(token.expires_at).toLocaleString()}</span>
                    <button type="button" onClick={copy} className="link text-[14px]">{copied ? 'Copied' : 'Copy code'}</button>
                  </div>
                </div>
              )}
            </Card>

            <Card className="p-6">
              <h2 className={title}>Active shares</h2>
              <div className="mt-3 space-y-2">
                {consents.length === 0 && <p className={quiet}>You haven’t shared with anyone.</p>}
                {consents.map(c => (
                  <div key={c.id} className="flex items-center justify-between gap-3 rounded-ctl bg-surface-2 px-4 py-3">
                    <div className="min-w-0">
                      <div className="text-[14px] font-semibold text-ink">{c.professional_name || `Clinician ending ${c.professional_id.slice(-6)}`}</div>
                      <div className="mt-1 flex flex-wrap gap-1">{c.scope.map(s => <Chip key={s} tone="warm">{s}</Chip>)}</div>
                    </div>
                    <Button variant="outline" size="sm" onClick={() => revoke(c.id)} disabled={!!revoking}>{revoking === c.id ? <Spinner /> : 'Revoke'}</Button>
                  </div>
                ))}
              </div>
            </Card>

            <Card className="p-6">
              <h2 className={title}>Who accessed your data</h2>
              <ul className="mt-3 space-y-2">
                {logs.length === 0 && <li className={quiet}>No one yet.</li>}
                {logs.slice(0, 8).map((l, i) => (
                  <li key={i} className="flex items-baseline justify-between gap-3 text-[14px]">
                    <span className="min-w-0 text-ink">{l.accessor_name ? <b className="font-semibold">{l.accessor_name}</b> : <span className="capitalize">{l.accessor_role}</span>} {l.resource === 'voice_call' ? 'had a call with you' : `viewed your ${l.resource}`}</span>
                    <span className="shrink-0 text-[13px] text-muted">{new Date(l.at.endsWith('Z') ? l.at : l.at + 'Z').toLocaleString([], { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })}</span>
                  </li>
                ))}
              </ul>
            </Card>

            <Card className="p-6">
              <h2 className={title}>Crisis resources region</h2>
              <p className="mt-2 text-[15px] leading-relaxed text-muted">
                If things ever get really hard, Aria shares local helplines. Pick the region whose
                hotlines should show. The default is {REGION_LABELS[regionDefault] || regionDefault}.
              </p>
              <label htmlFor="region" className="sr-only">Helpline region</label>
              <select
                id="region"
                className="field mt-4 disabled:opacity-60"
                value={profile?.region || regionDefault}
                disabled={savingRegion}
                onChange={e => saveRegion(e.target.value)}
              >
                {regions.map(r => <option key={r} value={r}>{REGION_LABELS[r] || r}</option>)}
              </select>
              {savingRegion && <div className="mt-2 flex items-center gap-2 text-[13px] text-muted"><Spinner /> Saving…</div>}
            </Card>
          </div>
        </div>
      )}

      {!loading && profile && !user?.is_anonymous && <div className="mt-6"><ChangePassword /></div>}

      {!loading && profile && (
        <Card className="mt-6 bg-surface-2 p-6">
          <h2 className={title}>Delete your account</h2>
          <div className="mt-2 flex flex-wrap items-center justify-between gap-4">
            <p className="max-w-[60ch] text-[15px] leading-relaxed text-muted">
              Erase everything tied to your account: conversations, profile card,
              mood journal, shares and appointments. This can’t be undone.
            </p>
            <Button variant="outline" onClick={deleteAccount} disabled={deleting}>{deleting ? <><Spinner /> Deleting…</> : 'Delete my account and data'}</Button>
          </div>
        </Card>
      )}
    </Shell>
  );
}
