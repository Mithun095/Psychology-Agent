import { useEffect, useState, useCallback } from 'react';
import { useRouter } from 'next/router';
import { Shell } from '../components/Shell';
import { Button, Card, Chip, Banner, Spinner, Input, Label, cx } from '../components/ui';
import { useRequireAuth } from '../lib/auth';
import * as api from '../lib/api';
import { Profile, Consent, MoodLog } from '../lib/api';
import { MoodTrend, ScreenerTrend } from '../components/Trends';
import { EmaWidget } from '../components/EmaWidget';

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
  const { user, logout } = useRequireAuth();
  const router = useRouter();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [consents, setConsents] = useState<Consent[]>([]);
  const [logs, setLogs] = useState<Array<{ accessor_role: string; resource: string; at: string }>>([]);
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

  const load = useCallback(async () => {
    try {
      const [p, c, l, j, r, s] = await Promise.all([
        api.getMyProfile(), api.listMyConsents(), api.getAccessLogs(), 
        api.getMoodJournal(), api.getRegions(), api.getScreenerResults()
      ]);
      setProfile(p); setConsents(c); setLogs(l); setJournal(j);
      setRegions(r.regions); setRegionDefault(r.default); setScreenerHistory(s.results);
    } catch (e) { setLoadError(e instanceof Error ? e.message : 'Could not load this page — please refresh.'); }
    finally { setLoading(false); }
  }, []);

  // Actions surface failures in the page banner instead of an unhandled rejection.
  const fail = (e: unknown) => setLoadError(e instanceof Error ? e.message : 'Something went wrong — please try again.');

  const saveRegion = async (region: string) => {
    setSavingRegion(true);
    try { const p = await api.setRegion(region); setProfile(p); }
    catch (e) { fail(e); }
    finally { setSavingRegion(false); }
  };

  const logCheckin = async () => {
    if (!pickMood) return;
    setLogging(true);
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
    setBusy(true);
    try {
      const sc = [scope.profile && 'profile', scope.transcript && 'transcript'].filter(Boolean) as string[];
      const t = await api.createShareToken({ scope: sc.length ? sc : ['profile'], ttl_hours: 24 });
      setToken({ token: t.token, expires_at: t.expires_at });
    } catch (e) { fail(e); } finally { setBusy(false); }
  };

  const revoke = async (id: string) => {
    try { await api.revokeConsent(id); setConsents(c => c.filter(x => x.id !== id)); } catch (e) { fail(e); }
  };
  const deleteAccount = async () => {
    if (!window.confirm('Permanently delete your account and all your data? This cannot be undone.')) return;
    // Sign out only once the data is really gone — a failed delete must not look like success.
    try { await api.deleteMyAccount(); }
    catch (e) { window.alert(e instanceof Error ? `Could not delete your account: ${e.message}` : 'Could not delete your account.'); return; }
    logout(); router.push('/');
  };
  const copy = () => { if (token) { navigator.clipboard.writeText(token.token); setCopied(true); setTimeout(() => setCopied(false), 1500); } };

  if (!user) return null;

  return (
    <Shell>
      {loadError && <Banner tone="signal" className="mb-4">{loadError}</Banner>}
      <div className="mb-6">
        <span className="eyebrow">Your profile card</span>
        <h1 className="mt-1 font-display text-3xl font-semibold tracking-tight">What Aria understands so far</h1>
        <p className="mt-1 text-[14px] text-muted">Private to you. A clinician sees it only if you share it — and you can revoke that anytime.</p>
      </div>

      {loading ? (
        <div className="flex items-center gap-2 text-muted"><Spinner /> Loading your card…</div>
      ) : (
        <div className="grid gap-5 lg:grid-cols-[1.4fr_1fr]">
          {/* The card */}
          <div className="space-y-5">
            {showEma && (
              <EmaWidget onComplete={() => setShowEma(false)} />
            )}

            <Card className="p-6">
              <div className="flex items-center justify-between">
                <span className="eyebrow">Rolling summary</span>
                <Chip tone={riskTone(profile?.current_risk)}>current risk · {profile?.current_risk || 'none'}</Chip>
              </div>
              <p className="mt-3 text-[15px] leading-relaxed text-ink">
                {profile?.rolling_summary || 'Nothing yet. After a few messages, a quiet summary of what you’re going through will appear here.'}
              </p>
              <div className="mt-4 text-[12px] text-muted">{profile?.turn_count ?? 0} turns reflected{profile?.updated_at ? ` · updated ${new Date(profile.updated_at.endsWith('Z') ? profile.updated_at : profile.updated_at + 'Z').toLocaleString()}` : ''}</div>
            </Card>

            <Card className="p-6">
              <span className="eyebrow">Screener scores</span>
              <div className="mt-3"><ScreenerTrend results={screenerHistory} /></div>
            </Card>

            <Card className="p-6">
              <span className="eyebrow">Mood trend</span>
              <div className="mt-3"><MoodTrend points={profile?.mood_trend || []} /></div>
            </Card>

            <Card className="p-6">
              <span className="eyebrow">Mood journal</span>
              <p className="mt-2 text-[13px] text-muted">How are you feeling right now?</p>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {MOODS.map(m => (
                  <button key={m} onClick={() => setPickMood(m)}
                    className={cx('rounded-full px-3 py-1.5 text-[12px] font-medium capitalize transition',
                      pickMood === m ? 'bg-primary text-on-primary' : 'bg-ink/5 text-muted hover:bg-ink/10')}>
                    {m}
                  </button>
                ))}
              </div>
              <Input className="mt-3" value={moodNote} onChange={e => setMoodNote(e.target.value)} placeholder="Add a note (optional)" />
              <Button className="mt-3" size="sm" onClick={logCheckin} disabled={!pickMood || logging}>{logging ? <Spinner /> : 'Log check-in'}</Button>
              {journal.length > 0 && (
                <div className="mt-4 space-y-1.5 border-t border-line pt-3">
                  {journal.slice(0, 5).map(e => (
                    <div key={e.id} className="flex items-center justify-between text-[12px]">
                      <span className="capitalize text-ink">{e.mood}{e.note ? <span className="text-muted"> — {e.note}</span> : ''}</span>
                      <span className="font-mono text-muted">{new Date(e.at).toLocaleDateString()}</span>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            <div className="grid gap-5 sm:grid-cols-2">
              <Card className="p-6">
                <span className="eyebrow">Themes</span>
                <div className="mt-3 flex flex-wrap gap-2">
                  {profile && profile.issue_categories.length > 0
                    ? profile.issue_categories.map(c => <Chip key={c} tone="primary">{c}</Chip>)
                    : <span className="text-[13px] text-muted">None identified yet.</span>}
                </div>
              </Card>
              <Card className="p-6">
                <span className="eyebrow">Key facts</span>
                <ul className="mt-3 space-y-1.5">
                  {profile && profile.key_facts.length > 0
                    ? profile.key_facts.map((f, i) => <li key={i} className="flex gap-2 text-[13px] text-ink"><span className="text-primary">•</span>{f}</li>)
                    : <span className="text-[13px] text-muted">Nothing noted yet.</span>}
                </ul>
              </Card>
            </div>
          </div>

          {/* Sharing */}
          <div className="space-y-5">
            <Card className="p-6">
              <span className="eyebrow">Share with a clinician</span>
              <p className="mt-2 text-[13px] leading-relaxed text-muted">Create a 24-hour code and give it to a clinician you trust. They redeem it to gain access.</p>
              <div className="mt-3 flex flex-wrap gap-3 text-[13px]">
                <label className="inline-flex items-center gap-2"><input type="checkbox" checked={scope.profile} onChange={e => setScope(s => ({ ...s, profile: e.target.checked }))} /> Profile card</label>
                <label className="inline-flex items-center gap-2"><input type="checkbox" checked={scope.transcript} onChange={e => setScope(s => ({ ...s, transcript: e.target.checked }))} /> Transcripts</label>
              </div>
              <Button className="mt-4 w-full" onClick={mintToken} disabled={busy}>{busy ? <Spinner /> : 'Create share code'}</Button>
              {token && (
                <div className="mt-4 rounded-xl border border-line bg-canvas p-3">
                  <div className="break-all font-mono text-[12px] text-ink">{token.token}</div>
                  <div className="mt-2 flex items-center justify-between">
                    <span className="text-[11px] text-muted">Expires {new Date(token.expires_at).toLocaleString()}</span>
                    <button onClick={copy} className="link text-[12px]">{copied ? 'Copied' : 'Copy'}</button>
                  </div>
                </div>
              )}
            </Card>

            <Card className="p-6">
              <span className="eyebrow">Active shares</span>
              <div className="mt-3 space-y-2">
                {consents.length === 0 && <p className="text-[13px] text-muted">You haven’t shared with anyone.</p>}
                {consents.map(c => (
                  <div key={c.id} className="flex items-center justify-between rounded-xl border border-line px-3 py-2">
                    <div>
                      <div className="font-mono text-[12px] text-ink">clinician · {c.professional_id.slice(-6)}</div>
                      <div className="mt-0.5 flex gap-1">{c.scope.map(s => <Chip key={s} tone="neutral">{s}</Chip>)}</div>
                    </div>
                    <button onClick={() => revoke(c.id)} className="text-[12px] font-medium text-signal hover:underline">Revoke</button>
                  </div>
                ))}
              </div>
            </Card>

            <Card className="p-6">
              <span className="eyebrow">Who accessed your data</span>
              <div className="mt-3 space-y-1.5">
                {logs.length === 0 && <p className="text-[13px] text-muted">No access yet.</p>}
                {logs.slice(0, 8).map((l, i) => (
                  <div key={i} className="flex items-center justify-between text-[12px]">
                    <span className="text-ink">{l.accessor_role} viewed your {l.resource}</span>
                    <span className="font-mono text-muted">{new Date(l.at).toLocaleDateString()}</span>
                  </div>
                ))}
              </div>
            </Card>

            <Card className="p-6">
              <span className="eyebrow">Crisis resources region</span>
              <p className="mt-2 text-[13px] leading-relaxed text-muted">
                If things ever get really hard, Aria shares local helplines. Pick the region whose
                hotlines should show — defaults to {REGION_LABELS[regionDefault] || regionDefault}.
              </p>
              <select
                className="mt-3 w-full rounded-xl border border-line bg-surface px-3 py-2 text-[14px] text-ink focus:border-primary focus:outline-none disabled:opacity-60"
                value={profile?.region || regionDefault}
                disabled={savingRegion}
                onChange={e => saveRegion(e.target.value)}
              >
                {regions.map(r => <option key={r} value={r}>{REGION_LABELS[r] || r}</option>)}
              </select>
              {savingRegion && <div className="mt-2 flex items-center gap-2 text-[12px] text-muted"><Spinner /> Saving…</div>}
            </Card>
          </div>
        </div>
      )}

      {!loading && (
        <Card className="mt-6 border-signal/30 p-6">
          <span className="eyebrow text-signal">Danger zone</span>
          <div className="mt-2 flex flex-wrap items-center justify-between gap-3">
            <p className="max-w-md text-[13px] leading-relaxed text-muted">
              Delete your account and erase everything tied to it — conversations, profile card,
              mood journal, shares, and appointments. This can’t be undone.
            </p>
            <Button variant="danger" onClick={deleteAccount}>Delete my account &amp; data</Button>
          </div>
        </Card>
      )}
    </Shell>
  );
}
