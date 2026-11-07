import { useEffect, useRef, useState, useCallback, KeyboardEvent } from 'react';
import { Shell } from '../../components/Shell';
import { Button, Card, Chip, Banner, Spinner, Input, cx } from '../../components/ui';
import { useRequireAuth } from '../../lib/auth';
import * as api from '../../lib/api';
import { Escalation, Client, Profile, ChatMessage, Appointment } from '../../lib/api';
import { MoodTrend, ScreenerTrend } from '../../components/Trends';
import { RichText } from '../../components/RichText';
import { enablePush } from '../../lib/push';

// Queue priority: graduated ideation flags (low/medium) sit below real escalations.
const PRIO = ['low', 'medium', 'high'];
const PRIO_TONE = { low: 'neutral', medium: 'warm', high: 'signal' } as const;
/** The referral brief Aria writes for the doctor on every handoff. */
function Brief({ text }: { text?: string }) {
  return (
    <div className="rounded-xl border border-mind/20 bg-mind-soft/30 p-3.5">
      <div className="eyebrow mb-1.5">Patient summary</div>
      {text ? <div className="text-[13px] leading-relaxed text-ink"><RichText text={text} /></div>
        : <div className="flex items-center gap-2 text-[12px] text-muted"><Spinner className="h-3 w-3" /> Aria is writing a summary…</div>}
    </div>
  );
}

type Selection = { kind: 'escalation'; esc: Escalation } | { kind: 'client'; client: Client } | null;

export default function ProDashboard() {
  const { user } = useRequireAuth(['professional']);
  const verified = !!user?.is_verified;

  const [tab, setTab] = useState<'queue' | 'clients' | 'requests'>('queue');
  const [escalations, setEscalations] = useState<Escalation[]>([]);
  const [clients, setClients] = useState<Client[]>([]);
  const [appts, setAppts] = useState<Appointment[]>([]);
  const [sel, setSel] = useState<Selection>(null);
  const [transcript, setTranscript] = useState<ChatMessage[]>([]);
  const [clientProfile, setClientProfile] = useState<Profile | null>(null);
  const [input, setInput] = useState('');
  const [redeem, setRedeem] = useState('');
  const [note, setNote] = useState('');
  const [feedDown, setFeedDown] = useState(false);
  // Guaranteed handoff: on-call status, live alerts until acked/claimed, device push.
  const [availability, setAvailability] = useState<api.Availability>('available');
  const [alerts, setAlerts] = useState<Record<string, { esc: Escalation; step: number }>>({});
  const [pushOn, setPushOn] = useState(false);
  useEffect(() => { api.getMyAvailability().then(r => setAvailability(r.availability)).catch(() => {}); }, []);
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
  const ack = async (esc: Escalation) => {
    try {
      const updated = await api.ackEscalation(esc.id);
      setEscalations(p => p.map(e => e.id === esc.id ? updated : e));
      setAlerts(a => { const n = { ...a }; delete n[esc.id]; return n; });
    } catch (e) { setNote(e instanceof Error ? e.message : 'Could not acknowledge'); }
  };
  const wsRef = useRef<WebSocket | null>(null);
  const selRef = useRef<Selection>(null);
  selRef.current = sel;
  const endRef = useRef<HTMLDivElement>(null);

  const refresh = useCallback(async () => {
    if (!verified) return;
    try {
      const [esc, cl, ap] = await Promise.all([api.getEscalations(), api.getClients(), api.incomingAppointments()]);
      setEscalations(esc); setClients(cl); setAppts(ap);
    } catch { /* ignore */ }
  }, [verified]);

  const decideAppt = async (id: string, decision: 'confirm' | 'decline') => {
    try { const a = await api.decideAppointment(id, decision); setAppts(p => p.map(x => x.id === id ? a : x)); }
    catch (e) { setNote(e instanceof Error ? e.message : 'Could not update'); }
  };

  useEffect(() => { if (verified) refresh(); }, [verified, refresh]);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }); }, [transcript]);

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
    socket.onopen = () => { if (attempts > 0) refresh(); attempts = 0; setFeedDown(false); };
    socket.onclose = retry;
    socket.onmessage = (ev) => {
      let d: Record<string, unknown>; try { d = JSON.parse(ev.data); } catch { return; }
      if (d.type === 'escalation_queue') setEscalations((d.items as Escalation[]) || []);
      else if (d.type === 'escalation_alert') {
        const item = d.item as Escalation;
        if (!item.acked_at && item.status === 'open') setAlerts(a => ({ ...a, [item.id]: { esc: item, step: Number(d.step) || 1 } }));
      }
      else if (d.type === 'escalation') {
        const item = d.item as Escalation;
        const gone = ['closed', 'expired', 'dismissed'].includes(item.status);
        if (gone || item.acked_at || item.status !== 'open') setAlerts(a => { const n = { ...a }; delete n[item.id]; return n; });
        setEscalations(p => gone ? p.filter(e => e.id !== item.id) : [item, ...p.filter(e => e.id !== item.id)]);
        // The brief arrives a moment after the alert: refresh the open detail panel too.
        setSel(cur => (cur?.kind === 'escalation' && cur.esc.id === item.id ? { kind: 'escalation', esc: item } : cur));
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
  }, [verified, refresh]);

  const openEscalation = async (esc: Escalation) => {
    setSel({ kind: 'escalation', esc }); setClientProfile(null); setTranscript([]); setNote('');
    if (esc.status === 'claimed' && esc.claimed_by === user?.id) {
      try { setTranscript((await api.getTranscript(esc.session_id)).messages); } catch { /* needs claim */ }
    }
  };
  const claim = async (esc: Escalation) => {
    try {
      const updated = await api.claimEscalation(esc.id);
      setEscalations(p => p.map(e => e.id === esc.id ? updated : e));
      setSel({ kind: 'escalation', esc: updated });
      setTranscript((await api.getTranscript(esc.session_id)).messages);
    } catch (e) { setNote(e instanceof Error ? e.message : 'Could not claim'); }
  };
  const close = async (esc: Escalation) => {
    try { const updated = await api.closeEscalation(esc.id); setEscalations(p => p.map(e => e.id === esc.id ? updated : e)); setSel({ kind: 'escalation', esc: updated }); }
    catch (e) { setNote(e instanceof Error ? e.message : 'Could not close'); }
  };
  const sendTakeover = async () => {
    const cur = selRef.current; const text = input.trim();
    if (!text || cur?.kind !== 'escalation') return;
    try {
      await api.proSendMessage(cur.esc.session_id, text);
      setTranscript(t => [...t, { id: Math.random().toString(36), session_id: cur.esc.session_id, sender_type: 'professional', content: text, created_at: new Date().toISOString() }]);
      setInput('');
    } catch (e) { setNote(e instanceof Error ? e.message : 'Could not send'); }
  };
  const [clientSessions, setClientSessions] = useState<{ session_id: string; created_at: string; message_count: number }[]>([]);
  const [openSessionId, setOpenSessionId] = useState('');
  const openClient = async (client: Client) => {
    setSel({ kind: 'client', client }); setTranscript([]); setClientProfile(null); setNote('');
    setClientSessions([]); setOpenSessionId('');
    if (client.transcript_access) { api.getClientSessions(client.user_id).then(setClientSessions).catch(() => {}); }
    if (client.profile_access) { try { setClientProfile(await api.getClientProfile(client.user_id)); } catch (e) { setNote(e instanceof Error ? e.message : 'No access'); } }
  };
  const openClientSession = async (sid: string) => {
    setOpenSessionId(sid);
    try { setTranscript((await api.getTranscript(sid)).messages); }
    catch (e) { setTranscript([]); setNote(e instanceof Error ? e.message : 'No access'); }
  };
  const doRedeem = async () => {
    if (!redeem.trim()) return;
    try { await api.redeemShareToken(redeem.trim()); setRedeem(''); setNote('Share code redeemed — client added.'); refresh(); }
    catch (e) { setNote(e instanceof Error ? e.message : 'Invalid code'); }
  };

  if (!user) return null;
  if (!verified) {
    return (
      <Shell>
        <div className="mx-auto max-w-lg py-16 text-center">
          <h1 className="font-display text-2xl font-semibold">Your clinician account is pending</h1>
          <p className="mt-3 text-[14px] leading-relaxed text-muted">An admin needs to verify you before you can see escalations or client data. You’ll get access here as soon as that’s done.</p>
        </div>
      </Shell>
    );
  }

  const onKey = (e: KeyboardEvent) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendTakeover(); } };
  const openCount = escalations.filter(e => e.status === 'open').length;

  return (
    <Shell mainClassName="mx-auto w-full max-w-6xl px-4 py-6 sm:px-6">
      {feedDown && <Banner tone="warm" className="mb-3">Live feed disconnected — reconnecting. New escalations may be delayed.</Banner>}
      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <div>
          <span className="eyebrow">Clinician dashboard</span>
          <h1 className="mt-1 font-display text-3xl font-semibold tracking-tight">People who need you</h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select aria-label="Your on-call status" value={availability} onChange={e => changeAvailability(e.target.value as api.Availability)}
            className="field h-10 w-36">
            <option value="available">Available</option>
            <option value="busy">Busy</option>
            <option value="away">Away</option>
          </select>
          {!pushOn && <Button variant="outline" size="sm" onClick={turnOnPush}>Enable alerts on this device</Button>}
          <Input value={redeem} onChange={e => setRedeem(e.target.value)} placeholder="Redeem share code" className="h-10 w-48" />
          <Button variant="outline" size="sm" onClick={doRedeem}>Redeem</Button>
        </div>
      </div>

      {Object.values(alerts).map(({ esc, step }) => (
        <Banner key={esc.id} tone="signal" className="mb-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <strong>{(esc.priority || 'high').toUpperCase()} — a member needs a counsellor now.</strong>{' '}
              {esc.reason === 'immediate_human' ? 'Imminent risk or repeated suicidal thoughts.' : esc.reason}
              <span className="block text-[12px] opacity-80">
                Alert step {step}{esc.ladder_started_at ? ` · waiting since ${new Date(esc.ladder_started_at).toLocaleTimeString()}` : ''}
              </span>
            </div>
            <div className="flex gap-2">
              <Button size="sm" variant="outline" onClick={() => ack(esc)}>I&apos;m on it</Button>
              <Button size="sm" variant="danger" onClick={() => { openEscalation(esc); claim(esc); }}>Join now</Button>
            </div>
          </div>
        </Banner>
      ))}
      {note && <Banner tone="info" className="mb-4">{note}</Banner>}

      <div className="grid gap-5 lg:grid-cols-[340px_1fr]">
        {/* List */}
        <div>
          <div className="mb-3 inline-flex rounded-xl border border-line bg-surface p-1">
            <button onClick={() => setTab('queue')} className={cx('rounded-lg px-3 py-1.5 text-[13px] font-medium', tab === 'queue' ? 'bg-signal-soft text-signal' : 'text-muted')}>
              Queue{openCount > 0 ? ` · ${openCount}` : ''}
            </button>
            <button onClick={() => setTab('clients')} className={cx('rounded-lg px-3 py-1.5 text-[13px] font-medium', tab === 'clients' ? 'bg-primary-soft text-primary-deep' : 'text-muted')}>Clients</button>
            <button onClick={() => setTab('requests')} className={cx('rounded-lg px-3 py-1.5 text-[13px] font-medium', tab === 'requests' ? 'bg-warm-soft text-warm' : 'text-muted')}>
              Sessions{appts.filter(a => a.status === 'requested').length > 0 ? ` · ${appts.filter(a => a.status === 'requested').length}` : ''}
            </button>
          </div>

          <div className="space-y-2">
            {tab === 'queue' && escalations.length === 0 && <Card className="p-5 text-[13px] text-muted">The queue is clear. New escalations appear here in real time.</Card>}
            {tab === 'queue' && [...escalations].sort((a, b) => PRIO.indexOf(b.priority || 'high') - PRIO.indexOf(a.priority || 'high')).map(e => (
              <button key={e.id} onClick={() => openEscalation(e)} className={cx('w-full rounded-xl border p-3 text-left transition', sel?.kind === 'escalation' && sel.esc.id === e.id ? 'border-primary bg-primary-soft/40' : 'border-line bg-surface hover:border-primary/40')}>
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[12px] text-ink">session · {e.session_id.slice(-6)}</span>
                  <span className="flex gap-1">
                    <Chip tone={PRIO_TONE[e.priority || 'high']}>{e.priority || 'high'}</Chip>
                    <Chip tone={e.status === 'open' ? 'mind' : e.status === 'claimed' ? 'warm' : 'neutral'}>{e.status}</Chip>
                  </span>
                </div>
                {e.reason !== 'immediate_human' && <div className="mt-1 text-[12px] text-ink">{e.reason}</div>}
                <div className="mt-1 text-[11px] text-muted">{new Date(e.created_at).toLocaleString()}</div>
              </button>
            ))}

            {tab === 'clients' && clients.length === 0 && <Card className="p-5 text-[13px] text-muted">No clients yet. They appear when someone shares their card or is escalated to you.</Card>}
            {tab === 'clients' && clients.map(c => (
              <button key={c.user_id} onClick={() => openClient(c)} className={cx('w-full rounded-xl border p-3 text-left transition', sel?.kind === 'client' && sel.client.user_id === c.user_id ? 'border-primary bg-primary-soft/40' : 'border-line bg-surface hover:border-primary/40')}>
                <div className="flex items-center justify-between">
                  <span className="text-[13px] font-medium text-ink">{c.display_name || 'Member'}</span>
                  {c.escalated && <Chip tone="signal">escalated</Chip>}
                </div>
                <div className="mt-1 flex gap-1">
                  {c.profile_access && <Chip tone="primary">card</Chip>}
                  {c.transcript_access && <Chip tone="neutral">transcript</Chip>}
                </div>
              </button>
            ))}

            {tab === 'requests' && appts.length === 0 && <Card className="p-5 text-[13px] text-muted">No session requests yet.</Card>}
            {tab === 'requests' && appts.map(a => (
              <Card key={a.id} className="p-4">
                <div className="flex items-center justify-between">
                  <span className="text-[13px] font-medium text-ink">{a.member_name}</span>
                  <Chip tone={a.status === 'confirmed' ? 'primary' : a.status === 'requested' ? 'warm' : 'neutral'}>{a.status}</Chip>
                </div>
                <div className="mt-1 text-[12px] text-muted">{new Date(a.preferred_date).toLocaleString()}{a.note ? ` · ${a.note}` : ''}</div>
                {a.status !== 'cancelled' && <div className="mt-3"><Brief text={a.brief} /></div>}
                {a.status === 'requested' && (
                  <div className="mt-3 flex gap-2">
                    <Button size="sm" onClick={() => decideAppt(a.id, 'confirm')}>Confirm</Button>
                    <Button size="sm" variant="outline" onClick={() => decideAppt(a.id, 'decline')}>Decline</Button>
                  </div>
                )}
                {a.status === 'confirmed' && (
                  <div className="mt-3 flex gap-2">
                    <button type="button" onClick={() => api.downloadAppointmentIcs(a.id).catch(() => alert('Could not download the calendar file.'))} className="text-[12px] font-medium text-primary hover:underline">Add to calendar</button>
                  </div>
                )}
              </Card>
            ))}
          </div>
        </div>

        {/* Detail */}
        <div>
          {!sel && <Card className="flex h-full items-center justify-center p-10 text-center text-[14px] text-muted">Select someone from the queue or your client list.</Card>}

          {sel?.kind === 'escalation' && (
            <Card className="flex h-[70vh] flex-col p-0">
              <div className="flex items-center justify-between border-b border-line px-5 py-3">
                <div>
                  <div className="font-mono text-[12px] text-ink">session · {sel.esc.session_id.slice(-6)}</div>
                  <div className="text-[11px] text-muted">status: {sel.esc.status}</div>
                </div>
                <div className="flex gap-2">
                  {sel.esc.status === 'open' && !sel.esc.acked_at && <Button size="sm" variant="outline" onClick={() => ack(sel.esc)}>I&apos;m on it</Button>}
                  {sel.esc.status === 'open' && <Button size="sm" onClick={() => claim(sel.esc)}>Take over</Button>}
                  {sel.esc.status === 'claimed' && sel.esc.claimed_by === user.id && <Button size="sm" variant="outline" onClick={() => close(sel.esc)}>Hand back to Aria</Button>}
                </div>
              </div>

              <div className="border-b border-line p-4"><Brief text={sel.esc.brief} /></div>
              {sel.esc.status === 'open' ? (
                <div className="flex flex-1 items-center justify-center p-8 text-center text-[13px] text-muted">Take over to read the conversation and respond in person. The bot steps back while you’re here.</div>
              ) : (
                <>
                  <div className="scroll-soft flex-1 space-y-3 overflow-y-auto p-5">
                    {transcript.map(m => (
                      <div key={m.id} className={cx('flex', m.sender_type === 'professional' ? 'justify-end' : 'justify-start')}>
                        <div className={cx('max-w-[80%] rounded-2xl px-3.5 py-2.5 text-[13px] leading-relaxed',
                          m.sender_type === 'user' && 'bg-canvas text-ink',
                          m.sender_type === 'agent' && 'border border-line bg-surface text-muted',
                          m.sender_type === 'professional' && 'bg-primary text-on-primary')}>
                          {m.sender_type === 'agent' && <div className="mb-0.5 text-[10px] uppercase tracking-wide text-muted">Aria</div>}
                          {m.content}
                        </div>
                      </div>
                    ))}
                    <div ref={endRef} />
                  </div>
                  {sel.esc.status === 'claimed' && sel.esc.claimed_by === user.id && (
                    <div className="border-t border-line p-3">
                      <div className="flex items-end gap-2">
                        <textarea value={input} onChange={e => setInput(e.target.value)} onKeyDown={onKey} rows={1} placeholder="Respond personally…"
                          className="max-h-28 flex-1 resize-none rounded-xl border border-line px-3 py-2 text-[14px] focus:border-primary focus:outline-none" />
                        <Button onClick={sendTakeover} disabled={!input.trim()}>Send</Button>
                      </div>
                    </div>
                  )}
                </>
              )}
            </Card>
          )}

          {sel?.kind === 'client' && (
            <Card className="p-6">
              <div className="flex items-center justify-between">
                <h2 className="font-display text-xl font-semibold">{sel.client.display_name || 'Member'}</h2>
                {sel.client.escalated && <Chip tone="signal">escalated</Chip>}
              </div>
              {clientProfile ? (
                <div className="mt-4 space-y-4">
                  <div>
                    <span className="eyebrow">Summary</span>
                    <p className="mt-1.5 text-[14px] leading-relaxed text-ink">{clientProfile.rolling_summary || 'No summary yet.'}</p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Chip tone={clientProfile.current_risk === 'none' ? 'neutral' : 'warm'}>risk · {clientProfile.current_risk}</Chip>
                    {clientProfile.issue_categories.map(c => <Chip key={c} tone="primary">{c}</Chip>)}
                  </div>
                  {clientProfile.sensitive_categories && clientProfile.sensitive_categories.length > 0 && (
                    <div className="mt-2 rounded-lg border border-signal/20 bg-signal-soft/30 p-2 text-[12px] text-signal flex gap-2">
                      <span className="font-bold">⚠ 42 CFR Part 2 (Sensitive):</span>
                      {clientProfile.sensitive_categories.join(', ')}
                    </div>
                  )}
                  {clientProfile.key_facts.length > 0 && (
                    <div>
                      <span className="eyebrow">Key facts</span>
                      <ul className="mt-1.5 space-y-1">{clientProfile.key_facts.map((f, i) => <li key={i} className="flex gap-2 text-[13px]"><span className="text-primary">•</span>{f}</li>)}</ul>
                    </div>
                  )}
                  {clientProfile.safety_plan && (
                    <div className="mt-6 border-t border-line pt-4">
                      <span className="eyebrow">Safety Plan</span>
                      <div className="mt-3 space-y-3">
                        {clientProfile.safety_plan.steps.map(step => (
                          <div key={step.step_number} className="text-[13px]">
                            <span className="font-semibold text-ink">{step.step_number}. {step.title}</span>
                            {step.items.length > 0 ? (
                              <ul className="mt-1 space-y-1 pl-4">
                                {step.items.map((item, i) => <li key={i} className="text-muted list-disc">{item}</li>)}
                              </ul>
                            ) : (
                              <p className="mt-1 pl-4 text-muted italic">No items</p>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                  <div className="mt-6 grid gap-5 sm:grid-cols-2 border-t border-line pt-4">
                    <div>
                      <span className="eyebrow">Mood trend</span>
                      <div className="mt-3"><MoodTrend points={clientProfile.mood_trend || []} /></div>
                    </div>
                    <div>
                      <span className="eyebrow">Screener scores</span>
                      <div className="mt-3"><ScreenerTrend results={clientProfile.screener_history || []} /></div>
                    </div>
                  </div>
                </div>
              ) : (
                <p className="mt-4 text-[13px] text-muted">You don’t have consent to view this client’s card.</p>
              )}
              {sel.client.transcript_access && (
                <div className="mt-6 border-t border-line pt-4">
                  <span className="eyebrow">Conversations</span>
                  {clientSessions.length === 0 && <p className="mt-2 text-[13px] text-muted">No conversations yet.</p>}
                  <div className="mt-2 flex flex-wrap gap-2">
                    {clientSessions.map(cs => (
                      <button key={cs.session_id} type="button" onClick={() => openClientSession(cs.session_id)}
                        className={cx('rounded-lg border px-2.5 py-1 text-[12px]', openSessionId === cs.session_id ? 'border-primary bg-primary-soft/40' : 'border-line hover:border-primary/40')}>
                        {new Date(cs.created_at).toLocaleDateString()} · {cs.message_count} msgs
                      </button>
                    ))}
                  </div>
                  {openSessionId && (
                    <div className="scroll-soft mt-3 max-h-96 space-y-2 overflow-y-auto rounded-xl border border-line p-3">
                      {transcript.map(m => (
                        <div key={m.id} className="text-[13px] leading-relaxed">
                          <span className="mr-1 text-[10px] uppercase tracking-wide text-muted">{m.sender_type === 'agent' ? 'Aria' : m.sender_type === 'user' ? 'Member' : 'Clinician'}</span>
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
