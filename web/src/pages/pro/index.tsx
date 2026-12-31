import { useEffect, useRef, useState, useCallback, KeyboardEvent } from 'react';
import { Shell } from '../../components/Shell';
import Link from 'next/link';
import { Button, Card, Chip, Banner, Input, Icon, cx } from '../../components/ui';
import { useRequireAuth } from '../../lib/auth';
import * as api from '../../lib/api';
import { Escalation, Client, Profile, ChatMessage, Appointment } from '../../lib/api';
import { MoodTrend, ScreenerTrend } from '../../components/Trends';
import { RichText } from '../../components/RichText';
import { Brief, Evidence, PRIO, PRIO_LABEL, PRIO_TONE } from '../../components/Referral';
import { enablePush } from '../../lib/push';
import { ApplicationStatus } from '../../components/ApplicationStatus';
import { CallBar, CallVideo, CareNotePanel, useCall } from '../../components/Call';

const STATUS_TONE = { open: 'neutral', claimed: 'warm', closed: 'ok', expired: 'neutral', dismissed: 'neutral' } as const;
const STATUS_LABEL = { open: 'Waiting', claimed: 'With a clinician', closed: 'Handed back', expired: 'Expired', dismissed: 'Dismissed' } as const;
const APPT_LABEL: Record<Appointment['status'], string> = { requested: 'Requested', confirmed: 'Confirmed', declined: 'Declined', cancelled: 'Cancelled' };
const TINTS = ['bg-tint-sage', 'bg-tint-peach', 'bg-tint-ochre', 'bg-tint-sky'];
function Initial({ name }: { name: string }) {
  const tint = TINTS[name.split('').reduce((n, ch) => n + ch.charCodeAt(0), 0) % TINTS.length];
  return <span aria-hidden className={cx('grid h-9 w-9 shrink-0 place-items-center rounded-full text-[14px] font-bold text-ink', tint)}>{name.trim().charAt(0).toUpperCase() || '?'}</span>;
}
type Selection = { kind: 'escalation'; esc: Escalation } | { kind: 'client'; client: Client } | null;

/** "just now", "12 min", "3 h", "2 days": how long ago, short enough for a queue row. */
function since(iso: string): string {
  const mins = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (mins < 1) return 'under a minute';
  if (mins < 60) return `${mins} min`;
  if (mins < 60 * 48) return `${Math.round(mins / 60)} h`;
  return `${Math.round(mins / 1440)} days`;
}

export default function ProDashboard() {
  const { user, refresh: refreshUser } = useRequireAuth(['professional']);
  const verified = !!user?.is_verified;
  // Pending: pick up an admin's verification without a manual reload.
  useEffect(() => {
    if (!user || verified) return;
    const t = setInterval(refreshUser, 15000);
    return () => clearInterval(t);
  }, [user, verified, refreshUser]);

  const [tab, setTab] = useState<'queue' | 'clients' | 'requests'>('queue');
  // Waiting times in the queue are relative: redraw them twice a minute.
  const [, setTick] = useState(0);
  useEffect(() => { const t = setInterval(() => setTick(n => n + 1), 30000); return () => clearInterval(t); }, []);
  const [escalations, setEscalations] = useState<Escalation[]>([]);
  const [clients, setClients] = useState<Client[]>([]);
  const [appts, setAppts] = useState<Appointment[]>([]);
  const [sel, setSel] = useState<Selection>(null);
  const [transcript, setTranscript] = useState<ChatMessage[]>([]);
  const [evidence, setEvidence] = useState<api.RiskSign[]>([]);
  const [clientProfile, setClientProfile] = useState<Profile | null>(null);
  const [input, setInput] = useState('');
  const [redeem, setRedeem] = useState('');
  const [note, setNote] = useState('');
  const [feedDown, setFeedDown] = useState(false);
  // Guaranteed handoff: on-call status, live alerts until acked/claimed, device push.
  const [availability, setAvailability] = useState<api.Availability>('busy'); // server default until the GET lands: never overstate on-call
  const [alerts, setAlerts] = useState<Record<string, { esc: Escalation; step: number }>>({});
  const [pushOn, setPushOn] = useState(false);
  // Losing verification drops every claim: don't come back to a stale open panel.
  useEffect(() => { if (!verified) { setSel(null); setTranscript([]); setEvidence([]); setAlerts({}); } }, [verified]);
  useEffect(() => { if (verified) api.getMyAvailability().then(r => setAvailability(r.availability)).catch(() => {}); }, [verified]);
  // One action at a time: a double-click must not claim, close or send twice.
  const [acting, setActing] = useState('');
  const actingRef = useRef(false);
  const act = async (key: string, fn: () => Promise<void>) => {
    if (actingRef.current) return;
    actingRef.current = true; setActing(key);
    try { await fn(); } finally { actingRef.current = false; setActing(''); }
  };
  const changeAvailability = async (a: api.Availability) => {
    try { setAvailability((await api.setMyAvailability(a)).availability); } catch { setNote('Could not update your status'); }
  };
  const turnOnPush = async () => {
    try { const ok = await enablePush(); setPushOn(ok); if (!ok) setNote('Alerts on this device are blocked or unsupported by the browser.'); }
    catch { setNote('Could not enable alerts on this device'); }
  };
  // Short beep every 10 s while any alert is unanswered (Web Audio, no asset).
  useEffect(() => {
    if (Object.keys(alerts).length === 0) return;
    const beep = () => {
      try {
        const ctx = new AudioContext(); const o = ctx.createOscillator(); const g = ctx.createGain();
        o.frequency.value = 880; g.gain.value = 0.15; o.connect(g); g.connect(ctx.destination);
        o.start(); o.stop(ctx.currentTime + 0.4); o.onended = () => ctx.close();
      } catch { /* autoplay blocked until the page is clicked */ }
    };
    beep();
    const t = setInterval(beep, 10000);
    return () => clearInterval(t);
  }, [alerts]);
  const ack = (esc: Escalation) => act(`ack:${esc.id}`, async () => {
    try {
      const updated = await api.ackEscalation(esc.id);
      setEscalations(p => p.map(e => e.id === esc.id ? updated : e));
      setAlerts(a => { const n = { ...a }; delete n[esc.id]; return n; });
    } catch (e) { setNote(e instanceof Error ? e.message : 'Could not acknowledge'); }
  });
  const wsRef = useRef<WebSocket | null>(null);
  const selRef = useRef<Selection>(null);
  // Voice call with a member whose chat you hold; after a call, the note-for-Aria panel opens.
  const [notesFor, setNotesFor] = useState('');
  const call = useCall(false, (secs, sid) => { if (secs > 0) setNotesFor(sid); });
  const callRef = useRef(call);
  callRef.current = call;
  const escRef = useRef<Escalation[]>([]);
  escRef.current = escalations;
  selRef.current = sel;
  const threadRef = useRef<HTMLDivElement>(null);

  const refresh = useCallback(async () => {
    if (!verified) return;
    try {
      const [esc, cl, ap] = await Promise.all([api.getEscalations(), api.getClients(), api.incomingAppointments()]);
      setEscalations(esc); setClients(cl); setAppts(ap);
    } catch { /* ignore */ }
  }, [verified]);

  const decideAppt = (id: string, decision: 'confirm' | 'decline') => act(`appt:${id}`, async () => {
    try { const a = await api.decideAppointment(id, decision); setAppts(p => p.map(x => x.id === id ? a : x)); }
    catch (e) { setNote(e instanceof Error ? e.message : 'Could not update'); }
  });

  useEffect(() => { if (verified) refresh(); }, [verified, refresh]);
  // Scroll the thread itself: scrollIntoView would also scroll the page, hiding the card header.
  useEffect(() => { const el = threadRef.current; if (el) el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' }); }, [transcript]);

  // Live feed: escalations + relayed user messages during a takeover.
  useEffect(() => {
    if (!verified) return;
    let stopped = false;
    let attempts = 0;
    let socket: WebSocket | undefined;
    // Reconnect with backoff so a network blip or laptop sleep doesn't silently stop the feed.
    const retry = () => {
      if (stopped) return;
      setFeedDown(true);
      attempts += 1;
      setTimeout(() => { if (!stopped) connect(); }, Math.min(1000 * attempts, 10000));
    };
    const connect = async () => {
    let url: string;
    try { url = await api.proWsUrl(); } catch { retry(); return; }
    if (stopped) return;
    socket = new WebSocket(url);
    wsRef.current = socket;
    socket.onopen = () => {
      if (attempts > 0) {
        refresh();
        // Messages the member wrote while this feed was down never arrived: reload the open conversation.
        const cur = selRef.current;
        if (cur?.kind === 'escalation' && cur.esc.status === 'claimed') {
          api.getTranscript(cur.esc.session_id).then(c => showChat(cur.esc.session_id, c)).catch(() => {});
        }
      }
      attempts = 0; setFeedDown(false);
    };
    // 1008 = policy, e.g. verification revoked: re-read the account so the page drops to
    // the pending screen (which stops this feed) instead of looping on "reconnecting".
    socket.onclose = (ev) => { if (ev.code === 1008) refreshUser(); retry(); };
    socket.onmessage = (ev) => {
      let d: Record<string, unknown>; try { d = JSON.parse(ev.data); } catch { return; }
      if (d.type === 'escalation_queue') {
        const items = (d.items as Escalation[]) || [];
        setEscalations(items);
        // The banners follow the queue: someone still waiting unanswered shows up after a reload too,
        // and an alert that was answered elsewhere goes away.
        setAlerts(a => Object.fromEntries(items
          .filter(i => i.status === 'open' && !i.acked_at && (i.priority || 'high') === 'high')
          .map(i => [i.id, a[i.id] || { esc: i, step: 1 }])));
        // On (re)connect the open panel may be stale (e.g. a claim released while offline).
        setSel(cur => { const fresh = cur?.kind === 'escalation' && items.find(i => i.id === cur.esc.id); return fresh ? { kind: 'escalation', esc: fresh } : cur; });
      }
      else if (d.type === 'escalation_alert') {
        const item = d.item as Escalation;
        if (!item.acked_at && item.status === 'open') setAlerts(a => ({ ...a, [item.id]: { esc: item, step: Number(d.step) || 1 } }));
      }
      else if (d.type === 'escalation') {
        const item = d.item as Escalation;
        const gone = ['closed', 'expired', 'dismissed'].includes(item.status);
        if (gone || item.acked_at || item.status !== 'open') setAlerts(a => { const n = { ...a }; delete n[item.id]; return n; });
        setEscalations(p => gone ? p.filter(e => e.id !== item.id) : [item, ...p.filter(e => e.id !== item.id)]);
        // The claim is gone (handed back, released, revoked): so is the call.
        if (item.session_id === callRef.current.sessionId && item.status !== 'claimed') callRef.current.drop('The chat was released, so the call ended.');
        // The brief arrives a moment after the alert: refresh the open detail panel too.
        setSel(cur => (cur?.kind === 'escalation' && cur.esc.id === item.id ? { kind: 'escalation', esc: item } : cur));
      }
      else if (d.type === 'appointments_changed') {
        api.incomingAppointments().then(setAppts).catch(() => {}); // a member booked or cancelled
      }
      else if (d.type === 'call_signal') {
        const s = d as unknown as api.CallSignal;
        // A member calling: bring their chat up wherever you are in the dashboard.
        if (s.kind === 'ring') {
          const esc = escRef.current.find(e => e.session_id === s.session_id && e.status === 'claimed');
          const cur = selRef.current;
          if (esc && !(cur?.kind === 'escalation' && cur.esc.session_id === s.session_id)) openEscalation(esc);
        }
        callRef.current.onSignal(s);
      }
      else if (d.type === 'user_message') {
        const cur = selRef.current;
        if (cur?.kind === 'escalation' && cur.esc.session_id === d.session_id) {
          setTranscript(t => [...t, { id: Math.random().toString(36), session_id: String(d.session_id), sender_type: 'user', content: String(d.content || ''), created_at: new Date().toISOString() }]);
        }
      }
    };
    };
    connect();
    return () => { stopped = true; socket?.close(); };
  }, [verified, refresh, refreshUser]);

  const showChat = (sid: string, chat: Awaited<ReturnType<typeof api.getTranscript>>) => {
    const cur = selRef.current;
    if (cur?.kind === 'escalation' && cur.esc.session_id !== sid) return; // they moved on to another case
    setTranscript(chat.messages); setEvidence(chat.evidence || []);
  };
  const openEscalation = async (esc: Escalation) => {
    setSel({ kind: 'escalation', esc }); setClientProfile(null); setTranscript([]); setEvidence([]); setNote('');
    if (esc.status === 'claimed' && esc.claimed_by === user?.id) {
      try { showChat(esc.session_id, await api.getTranscript(esc.session_id)); } catch { /* needs claim */ }
    }
  };
  const claim = (esc: Escalation) => act(`claim:${esc.id}`, async () => {
    try {
      const updated = await api.claimEscalation(esc.id);
      setEscalations(p => p.map(e => e.id === esc.id ? updated : e));
      setSel({ kind: 'escalation', esc: updated });
      showChat(esc.session_id, await api.getTranscript(esc.session_id));
    } catch (e) { setNote(e instanceof Error ? e.message : 'Could not claim'); }
  });
  const close = (esc: Escalation) => act(`close:${esc.id}`, async () => {
    if (call.sessionId === esc.session_id) call.hangup();
    try { const updated = await api.closeEscalation(esc.id); setEscalations(p => p.map(e => e.id === esc.id ? updated : e)); setSel({ kind: 'escalation', esc: updated }); }
    catch (e) { setNote(e instanceof Error ? e.message : 'Could not close'); }
  });
  const sendTakeover = () => act('send', async () => {
    const cur = selRef.current; const text = input.trim();
    if (!text || cur?.kind !== 'escalation') return;
    try {
      await api.proSendMessage(cur.esc.session_id, text);
      setTranscript(t => [...t, { id: Math.random().toString(36), session_id: cur.esc.session_id, sender_type: 'professional', content: text, created_at: new Date().toISOString() }]);
      setInput('');
    } catch (e) { setNote(e instanceof Error ? e.message : 'Could not send'); }
  });
  const [clientSessions, setClientSessions] = useState<{ session_id: string; created_at: string; message_count: number }[]>([]);
  const [openSessionId, setOpenSessionId] = useState('');
  const openClient = async (client: Client) => {
    setSel({ kind: 'client', client }); setTranscript([]); setClientProfile(null); setNote('');
    setClientSessions([]); setOpenSessionId('');
    // A slow answer for one person must never land under another person's name.
    const still = () => { const cur = selRef.current; return cur?.kind === 'client' && cur.client.user_id === client.user_id; };
    if (client.transcript_access) { api.getClientSessions(client.user_id).then(s => { if (still()) setClientSessions(s); }).catch(() => {}); }
    if (client.profile_access) {
      try { const p = await api.getClientProfile(client.user_id); if (still()) setClientProfile(p); }
      catch (e) { if (still()) setNote(e instanceof Error ? e.message : 'No access'); }
    }
  };
  const openSessionRef = useRef('');
  const openClientSession = async (sid: string) => {
    setOpenSessionId(sid); openSessionRef.current = sid;
    const owner = selRef.current;
    const still = () => selRef.current === owner && openSessionRef.current === sid;
    try { const t = (await api.getTranscript(sid)).messages; if (still()) setTranscript(t); }
    catch (e) { if (still()) { setTranscript([]); setNote(e instanceof Error ? e.message : 'No access'); } }
  };
  const doRedeem = () => act('redeem', async () => {
    if (!redeem.trim()) return;
    try { await api.redeemShareToken(redeem.trim()); setRedeem(''); setNote('Share code redeemed — client added.'); refresh(); }
    catch (e) { setNote(e instanceof Error ? e.message : 'Invalid code'); }
  });

  if (!user) return null;
  if (!verified) {
    return (
      <Shell>
        <ApplicationStatus />
      </Shell>
    );
  }

  const onKey = (e: KeyboardEvent) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); sendTakeover(); } };
  const mine = sel?.kind === 'escalation' && sel.esc.claimed_by === user.id;
  const callActive = !['idle', 'ended'].includes(call.state);
  const videoHere = call.video && (call.state === 'connecting' || call.state === 'live');
  const openCount = escalations.filter(e => e.status === 'open').length;

  return (
    <Shell mainClassName="mx-auto w-full max-w-[1120px] px-4 pb-16 pt-8 sm:px-6 sm:pt-10">
      {feedDown && <Banner tone="warm" className="mb-4">Live feed disconnected, reconnecting. New escalations may be delayed.</Banner>}
      {/* Outside the session panel so the call keeps going while you browse the queue. */}
      <CallBar call={call} peer="The member" />
      <div className="mb-7 flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
        <div>
          <span className="eyebrow">Clinician dashboard</span>
          <h1 className="display mt-1 text-[clamp(2rem,4vw,3rem)]">People who need you</h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select aria-label="Your on-call status" value={availability} onChange={e => changeAvailability(e.target.value as api.Availability)}
            className="field h-9 w-48 py-0 text-[14px]">
            {availability === 'auto' && <option value="auto">On call while open</option>}
            <option value="available">Available</option>
            <option value="busy">Busy</option>
            <option value="away">Away</option>
          </select>
          {!pushOn && <Button variant="outline" size="sm" onClick={turnOnPush}>Enable alerts on this device</Button>}
          <form className="flex gap-2" onSubmit={e => { e.preventDefault(); doRedeem(); }}>
            <Input value={redeem} onChange={e => setRedeem(e.target.value)} placeholder="Redeem share code" aria-label="Share code" className="h-9 w-44 py-0 text-[14px]" />
            <Button type="submit" variant="outline" size="sm" disabled={!!acting}>Redeem</Button>
          </form>
        </div>
      </div>

      {Object.values(alerts).map(({ esc, step }) => (
        <Banner key={esc.id} tone="signal" className="mb-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="min-w-0">
              <strong>{PRIO_LABEL[esc.priority || 'high']}: a member needs a counsellor now.</strong>{' '}
              {esc.reason === 'immediate_human' ? 'Imminent risk or repeated suicidal thoughts.' : esc.reason}
              <span className="mt-0.5 block text-[13px] font-normal opacity-85">
                Alert step {step}{esc.ladder_started_at ? `, waiting since ${new Date(esc.ladder_started_at).toLocaleTimeString()}` : ''}
              </span>
            </div>
            <div className="flex gap-2">
              <Button size="sm" variant="outline" onClick={() => ack(esc)} disabled={!!acting}>I&apos;m on it</Button>
              <Button size="sm" variant="danger" onClick={() => { openEscalation(esc); claim(esc); }} disabled={!!acting}>Join now</Button>
            </div>
          </div>
        </Banner>
      ))}
      {note && <Banner tone="info" className="mb-4">{note}</Banner>}

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,340px)_minmax(0,1fr)]">
        {/* List */}
        <div className="min-w-0">
          <div role="group" aria-label="Lists" className="mb-3 inline-flex max-w-full flex-wrap rounded-full border border-line bg-surface p-1">
            <button onClick={() => setTab('queue')} aria-pressed={tab === 'queue'} className={cx('rounded-full px-3.5 py-1.5 text-[14px] font-semibold transition-colors', tab === 'queue' ? 'bg-primary-soft text-primary-deep' : 'text-muted hover:text-ink')}>
              Queue{openCount > 0 ? ` (${openCount})` : ''}
            </button>
            <button onClick={() => setTab('clients')} aria-pressed={tab === 'clients'} className={cx('rounded-full px-3.5 py-1.5 text-[14px] font-semibold transition-colors', tab === 'clients' ? 'bg-primary-soft text-primary-deep' : 'text-muted hover:text-ink')}>Clients</button>
            <button onClick={() => setTab('requests')} aria-pressed={tab === 'requests'} className={cx('rounded-full px-3.5 py-1.5 text-[14px] font-semibold transition-colors', tab === 'requests' ? 'bg-primary-soft text-primary-deep' : 'text-muted hover:text-ink')}>
              Sessions{appts.filter(a => a.status === 'requested').length > 0 ? ` (${appts.filter(a => a.status === 'requested').length})` : ''}
            </button>
          </div>

          {tab === 'queue' && escalations.length === 0 && <div className="rounded-card border border-line bg-surface-2 p-5 text-[15px] text-muted">The queue is clear. New escalations appear here in real time.</div>}
          {tab === 'queue' && escalations.length > 0 && (
            <ul className="card divide-y divide-line overflow-hidden">
              {[...escalations].sort((a, b) => PRIO.indexOf(b.priority || 'high') - PRIO.indexOf(a.priority || 'high')).map(e => (
                <li key={e.id}>
                  <button onClick={() => openEscalation(e)} aria-current={sel?.kind === 'escalation' && sel.esc.id === e.id ? 'true' : undefined}
                    className={cx('flex w-full items-start gap-3 border-l-[3px] px-4 py-3.5 text-left transition-colors', sel?.kind === 'escalation' && sel.esc.id === e.id ? 'border-l-primary bg-primary-soft/50' : 'border-l-transparent hover:bg-surface-2')}>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Chip tone={PRIO_TONE[e.priority || 'high']}>{PRIO_LABEL[e.priority || 'high']}</Chip>
                        <Chip tone={STATUS_TONE[e.status]}>{STATUS_LABEL[e.status]}</Chip>
                      </div>
                      <div className="mt-2 text-[14px] font-semibold text-ink">Session <span className="font-mono text-[13px] font-normal">{e.session_id.slice(-6)}</span></div>
                      {e.reason !== 'immediate_human' && <div className="mt-0.5 text-[14px] text-ink-2">{e.reason}</div>}
                      {/* What matters at a glance is how long this person has been waiting, not a timestamp. */}
                      <div className={cx('mt-0.5 text-[13px]', e.status === 'open' && (e.priority || 'high') === 'high' ? 'font-semibold text-signal' : 'text-muted')}
                        title={new Date(e.created_at).toLocaleString()}>
                        {e.status === 'open' ? `Waiting ${since(e.created_at)}` : `Raised ${since(e.created_at)} ago`}
                      </div>
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}

          {tab === 'clients' && clients.length === 0 && <div className="rounded-card border border-line bg-surface-2 p-5 text-[15px] text-muted">No clients yet. They appear when someone shares their card or is escalated to you.</div>}
          {tab === 'clients' && clients.length > 0 && (
            <ul className="card divide-y divide-line overflow-hidden">
              {clients.map(c => (
                <li key={c.user_id}>
                  <button onClick={() => openClient(c)} aria-current={sel?.kind === 'client' && sel.client.user_id === c.user_id ? 'true' : undefined}
                    className={cx('flex w-full items-start gap-3 border-l-[3px] px-4 py-3.5 text-left transition-colors', sel?.kind === 'client' && sel.client.user_id === c.user_id ? 'border-l-primary bg-primary-soft/50' : 'border-l-transparent hover:bg-surface-2')}>
                    <Initial name={c.display_name || 'Member'} />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="truncate text-[15px] font-semibold text-ink">{c.display_name || 'Member'}</span>
                        {c.escalated && <Chip tone="signal">Escalated</Chip>}
                      </div>
                      <div className="mt-1 text-[13px] text-muted">
                        {[c.profile_access && 'Card shared', c.transcript_access && 'Conversations shared'].filter(Boolean).join(', ') || 'Nothing shared yet'}
                      </div>
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}

          {tab === 'requests' && appts.length === 0 && <div className="rounded-card border border-line bg-surface-2 p-5 text-[15px] text-muted">No session requests yet.</div>}
          {tab === 'requests' && appts.length > 0 && (
            <ul className="card divide-y divide-line">
              {appts.map(a => (
                <li key={a.id} className="p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-[15px] font-semibold text-ink">{a.member_name}</span>
                    <Chip tone={a.status === 'confirmed' ? 'ok' : a.status === 'requested' ? 'warm' : 'neutral'}>{APPT_LABEL[a.status] ?? a.status}</Chip>
                  </div>
                  <div className="mt-0.5 text-[14px] text-muted">{new Date(a.preferred_date).toLocaleString()}</div>
                  {a.note && <div className="mt-1 break-words text-[14px] text-ink-2">{a.note}</div>}
                  {a.status !== 'cancelled' && <div className="mt-3"><Brief text={a.brief} /></div>}
                  {a.status === 'requested' && (
                    <div className="mt-3 flex gap-2">
                      <Button size="sm" onClick={() => decideAppt(a.id, 'confirm')} disabled={!!acting}>Confirm</Button>
                      <Button size="sm" variant="outline" onClick={() => decideAppt(a.id, 'decline')} disabled={!!acting}>Decline</Button>
                    </div>
                  )}
                  {a.status === 'confirmed' && (
                    <div className="mt-3">
                      <button type="button" onClick={() => api.downloadAppointmentIcs(a.id).catch(e => setNote(e instanceof Error ? e.message : 'Could not download the calendar file.'))} className="link text-[14px]">Add to calendar</button>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Detail */}
        <div className="min-w-0">
          <CallVideo call={call} peer="The member" />
          {!sel && <div className="grid min-h-[120px] place-items-center rounded-card border border-dashed border-line-2 bg-surface-2 p-6 lg:min-h-[240px] lg:p-10 text-center text-[15px] text-muted">Select someone from the queue or your client list.</div>}

          {sel?.kind === 'escalation' && (
            <Card className={cx('flex min-h-[420px] flex-col overflow-hidden', videoHere ? 'h-[58vh]' : 'h-[70vh]')}>
              <div className="border-b border-line px-5 py-4">
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
                  <h2 className="font-display text-[1.35rem] font-medium tracking-[-0.015em]">Session <span className="font-mono text-[15px] font-normal">{sel.esc.session_id.slice(-6)}</span></h2>
                  <span className="flex flex-wrap gap-1.5">
                    <Chip tone={PRIO_TONE[sel.esc.priority || 'high']}>{PRIO_LABEL[sel.esc.priority || 'high']}</Chip>
                    <Chip tone={STATUS_TONE[sel.esc.status]}>{STATUS_LABEL[sel.esc.status]}</Chip>
                  </span>
                </div>
                {/* Toolbar: talk to them on the left, wrap up on the right. */}
                {(sel.esc.status === 'open' || mine) && (
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      {sel.esc.status === 'claimed' && mine && !callActive && <>
                        <Button size="sm" variant="ok" onClick={() => call.start(sel.esc.session_id)}><Icon name="phone" />Voice call</Button>
                        <Button size="sm" variant="mind" onClick={() => call.start(sel.esc.session_id, true)}><Icon name="video" />Video call</Button>
                      </>}
                      {sel.esc.status === 'claimed' && mine && callActive && (
                        <span className="inline-flex h-9 items-center gap-2 rounded-ctl bg-ok-soft px-3.5 text-[14px] font-semibold text-ok">
                          <span aria-hidden className="h-2 w-2 animate-pulse rounded-full bg-ok motion-reduce:animate-none" />
                          {call.sessionId !== sel.esc.session_id ? 'On a call in another chat'
                            : call.state === 'live' ? `On ${call.video ? 'video ' : ''}call` : call.state === 'ringing' ? 'Incoming call' : 'Calling…'}
                        </span>
                      )}
                      {sel.esc.status === 'closed' && mine && (
                        <span className="text-[14px] text-muted">Handed back to Aria. It&apos;s kept in your <Link href="/pro/history" className="link">History</Link>.</span>
                      )}
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      {sel.esc.status === 'open' && !sel.esc.acked_at && <Button size="sm" variant="outline" onClick={() => ack(sel.esc)} disabled={!!acting}>I&apos;m on it</Button>}
                      {sel.esc.status === 'open' && <Button size="sm" onClick={() => claim(sel.esc)} disabled={!!acting}>Take over</Button>}
                      {mine && (
                        <Button size="sm" variant="warm-soft" aria-pressed={notesFor === sel.esc.session_id}
                          onClick={() => setNotesFor(n => (n === sel.esc.session_id ? '' : sel.esc.session_id))}><Icon name="note" />Note for Aria</Button>
                      )}
                      {sel.esc.status === 'claimed' && mine && (
                        <Button size="sm" variant="soft" className="border border-primary/25" onClick={() => close(sel.esc)} disabled={!!acting}><Icon name="hand-back" />Hand back to Aria</Button>
                      )}
                    </div>
                  </div>
                )}
              </div>

              {/* Once joined, the conversation is the main view: cap the brief so it can't squeeze the thread. */}
              <div className={cx('shrink-0 border-b border-line p-4', sel.esc.status !== 'open' && 'scroll-soft max-h-[30%] overflow-y-auto')}>{sel.esc.status === 'claimed' && <Evidence signs={evidence} />}<Brief text={sel.esc.brief} /></div>
              {sel.esc.status === 'open' ? (
                <div className="flex flex-1 items-center justify-center p-8 text-center text-[15px] leading-relaxed text-muted"><p className="max-w-[44ch]">Take over to read the conversation and respond in person. Aria steps back while you&apos;re here.</p></div>
              ) : (
                <>
                  <div ref={threadRef} className="scroll-soft min-h-0 flex-1 space-y-3 overflow-y-auto bg-surface-2 p-5">
                    {transcript.map(m => (
                      <div key={m.id} className={cx('flex', m.sender_type === 'professional' ? 'justify-end' : 'justify-start')}>
                        <div className={cx('max-w-[85%] break-words rounded-card px-4 py-2.5 text-[14px] leading-relaxed',
                          m.sender_type === 'user' && 'rounded-bl-md border border-line bg-surface text-ink',
                          m.sender_type === 'agent' && 'rounded-bl-md bg-mind-soft text-ink',
                          m.sender_type === 'professional' && 'rounded-br-md bg-pill text-pill-on')}>
                          {m.sender_type === 'agent' && <div className="mb-0.5 text-[12px] font-semibold text-mind">Aria</div>}
                          {m.sender_type === 'agent' ? <RichText text={m.content} /> : m.content}
                        </div>
                      </div>
                    ))}
                  </div>
                  {notesFor === sel.esc.session_id && <CareNotePanel sessionId={sel.esc.session_id} onClose={() => setNotesFor('')} />}
                  {sel.esc.status === 'claimed' && sel.esc.claimed_by === user.id && (
                    <div className="border-t border-line p-3">
                      <div className="flex items-end gap-2">
                        <textarea value={input} onChange={e => setInput(e.target.value)} onKeyDown={onKey} rows={1} placeholder="Respond personally…" aria-label="Your reply"
                          className="field max-h-28 min-w-0 flex-1 resize-none py-2.5" />
                        <Button onClick={sendTakeover} disabled={!input.trim() || acting === 'send'}>Send</Button>
                      </div>
                    </div>
                  )}
                </>
              )}
            </Card>
          )}

          {sel?.kind === 'client' && (
            <Card className="p-5 sm:p-7">
              <div className="flex flex-wrap items-center gap-3">
                <Initial name={sel.client.display_name || 'Member'} />
                <h2 className="mr-auto font-display text-[1.6rem] font-medium tracking-[-0.015em]">{sel.client.display_name || 'Member'}</h2>
                {sel.client.escalated && <Chip tone="signal">Escalated</Chip>}
              </div>
              {clientProfile ? (
                <div className="mt-5 space-y-5">
                  <div>
                    <span className="eyebrow">Summary, as shown to the member</span>
                    <p className="mt-1.5 text-[15px] leading-relaxed text-ink">{clientProfile.rolling_summary || 'No summary yet.'}</p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Chip tone={clientProfile.current_risk === 'none' ? 'neutral' : 'warm'}>Risk: {clientProfile.current_risk}</Chip>
                    {clientProfile.issue_categories.map(c => <Chip key={c} tone="primary">{c}</Chip>)}
                  </div>
                  {(clientProfile.sensitive_categories || []).some(c => /substance|alcohol|drug/i.test(c)) && (
                    <div className="rounded-ctl border border-warm/30 bg-warm-soft px-4 py-3 text-[14px] text-warm-deep">
                      <span className="font-semibold">Substance-use disclosure.</span>{' '}
                      Records of substance-use treatment may be protected under 42 CFR Part 2; don&apos;t re-disclose without consent.
                    </div>
                  )}
                  {clientProfile.key_facts.length > 0 && (
                    <div>
                      <span className="eyebrow">Key facts</span>
                      <ul className="mt-1.5 space-y-1.5">{clientProfile.key_facts.map((f, i) => <li key={i} className="flex gap-2.5 text-[14px] text-ink-2"><span aria-hidden className="mt-[0.55em] h-1.5 w-1.5 shrink-0 rounded-full bg-thread" />{f}</li>)}</ul>
                    </div>
                  )}
                  {clientProfile.safety_plan && (
                    <div className="border-t border-line pt-5">
                      <h3 className="font-display text-[1.2rem] font-medium tracking-[-0.015em]">Safety plan</h3>
                      <ol className="mt-3 space-y-3">
                        {clientProfile.safety_plan.steps.map(step => (
                          <li key={step.step_number} className="text-[14px]">
                            <span className="font-semibold text-ink">{step.step_number}. {step.title}</span>
                            {step.items.length > 0 ? (
                              <ul className="mt-1 list-disc space-y-1 pl-5 text-muted">
                                {step.items.map((item, i) => <li key={i}>{item}</li>)}
                              </ul>
                            ) : (
                              <p className="mt-1 pl-5 text-muted">Nothing added yet</p>
                            )}
                          </li>
                        ))}
                      </ol>
                    </div>
                  )}
                  <div className="grid gap-6 border-t border-line pt-5 sm:grid-cols-2">
                    <div className="min-w-0">
                      <h3 className="font-display text-[1.2rem] font-medium tracking-[-0.015em]">Mood trend</h3>
                      <div className="mt-3"><MoodTrend points={clientProfile.mood_trend || []} /></div>
                    </div>
                    <div className="min-w-0">
                      <h3 className="font-display text-[1.2rem] font-medium tracking-[-0.015em]">Screener scores</h3>
                      <div className="mt-3"><ScreenerTrend results={clientProfile.screener_history || []} /></div>
                    </div>
                  </div>
                </div>
              ) : (
                <p className="mt-4 text-[15px] text-muted">You don&apos;t have consent to view this client&apos;s card.</p>
              )}
              {sel.client.transcript_access && (
                <div className="mt-6 border-t border-line pt-5">
                  <h3 className="font-display text-[1.2rem] font-medium tracking-[-0.015em]">Conversations</h3>
                  {clientSessions.length === 0 && <p className="mt-2 text-[14px] text-muted">No conversations yet.</p>}
                  <div className="mt-3 flex flex-wrap gap-2">
                    {clientSessions.map(cs => (
                      <button key={cs.session_id} type="button" onClick={() => openClientSession(cs.session_id)} aria-pressed={openSessionId === cs.session_id}
                        className={cx('rounded-full border px-3 py-1.5 text-[13px] font-medium transition-colors', openSessionId === cs.session_id ? 'border-primary bg-primary-soft text-primary-deep' : 'border-line-2 text-ink-2 hover:bg-surface-2')}>
                        {new Date(cs.created_at).toLocaleDateString()}, {cs.message_count} messages
                      </button>
                    ))}
                  </div>
                  {openSessionId && (
                    <div className="scroll-soft mt-3 max-h-96 divide-y divide-line overflow-y-auto rounded-ctl border border-line bg-surface-2 px-4">
                      {transcript.map(m => (
                        <div key={m.id} className="break-words py-2.5 text-[14px] leading-relaxed text-ink-2">
                          <span className={cx('mr-2 text-[13px] font-semibold', m.sender_type === 'agent' ? 'text-mind' : m.sender_type === 'user' ? 'text-ink' : 'text-warm')}>{m.sender_type === 'agent' ? 'Aria' : m.sender_type === 'user' ? 'Member' : 'Clinician'}</span>
                          {m.content}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </Card>
          )}
        </div>
      </div>
    </Shell>
  );
}
