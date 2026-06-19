import { useEffect, useRef, useState, KeyboardEvent } from 'react';
import { Shell } from '../components/Shell';
import { Banner, Button, Chip, TypingDots, cx } from '../components/ui';
import { AgentOrchestra } from '../components/AgentOrchestra';
import { ConsultModal } from '../components/ConsultModal';
import { useAuth } from '../lib/auth';
import { createSession, chatWsUrl, getGreeting, Trace } from '../lib/api';

type Sender = 'user' | 'agent' | 'professional';
interface Msg { id: string; sender: Sender; content: string }
interface Insight {
  mood?: string; crisis_level?: string; intent?: string;
  triage_action?: string; triage_rationale?: string; clinical_categories?: string[];
}

const WELCOME = "Hey there! 🌿 I'm Aria — it's so nice to meet you. Think of me as someone in your corner, here to listen anytime, about anything at all. So tell me — how are you doing today? 💛";
const uid = () => Math.random().toString(36).slice(2);

export default function ChatPage() {
  const { user, loading, startAnonymous } = useAuth();
  const [messages, setMessages] = useState<Msg[]>([{ id: 'welcome', sender: 'agent', content: WELCOME }]);
  const [input, setInput] = useState('');
  const [thinking, setThinking] = useState(false);
  const [connected, setConnected] = useState(false);
  const [reconnecting, setReconnecting] = useState(false);
  const [fatal, setFatal] = useState('');
  const [trace, setTrace] = useState<Trace | undefined>();
  const [insight, setInsight] = useState<Insight>({});
  const [escalated, setEscalated] = useState(false);
  const [humanControlled, setHumanControlled] = useState(false);
  const [showConsult, setShowConsult] = useState(false);

  // Graduated, non-alarming nudge: the brain suggests a real consultant only when
  // distress has persisted (not on a single hard turn). Acute crisis uses the
  // separate `escalated` banner with hotlines.
  const consultSuggested = insight.triage_action === 'suggest_professional' || escalated;

  const socketRef = useRef<WebSocket | null>(null);
  const sessionRef = useRef<string | null>(null);
  const reconnectedRef = useRef(false);
  const cancelledRef = useRef(false);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }); }, [messages, thinking]);

  const openSocket = (sid: string) => {
    const socket = new WebSocket(chatWsUrl(sid));
    socketRef.current = socket;
    socket.onopen = () => {
      setConnected(true);
      setReconnecting(false);
      // Healthy (re)connection: allow a future drop to attempt its own reconnect
      // instead of immediately going fatal.
      reconnectedRef.current = false;
    };
    socket.onerror = () => setConnected(false);
    socket.onclose = () => {
      setConnected(false);
      // Unexpected drop (not a fatal/initial error, not unmount): show a banner
      // and try a single reconnect.
      if (cancelledRef.current || fatal) return;
      if (!reconnectedRef.current) {
        reconnectedRef.current = true;
        setReconnecting(true);
        setTimeout(() => { if (!cancelledRef.current) openSocket(sid); }, 1500);
      } else {
        setReconnecting(false);
        setFatal('Connection lost. Please refresh to continue.');
      }
    };
    socket.onmessage = (ev) => {
      let data: Record<string, unknown>;
      try { data = JSON.parse(ev.data); } catch { return; }
      const type = data.type as string;
      if (type === 'agent_message') {
        setThinking(false);
        setMessages(m => [...m, { id: uid(), sender: 'agent', content: String(data.content || '') }]);
        const meta = (data.metadata || {}) as Insight & { should_escalate?: boolean };
        setInsight(meta);
        setTrace(data.orchestration as Trace | undefined);
        if (meta.should_escalate || ['high', 'critical'].includes(String(meta.crisis_level))) setEscalated(true);
      } else if (type === 'professional_message') {
        setThinking(false); setHumanControlled(true);
        setMessages(m => [...m, { id: uid(), sender: 'professional', content: String(data.content || '') }]);
      } else if (type === 'control') {
        // A clinician claimed (or released) the session — flip the banner and
        // stop the bot-typing indicator immediately.
        const hc = Boolean(data.human_controlled);
        setHumanControlled(hc);
        if (hc) setThinking(false);
      } else if (type === 'error') {
        // Server-side notice (e.g. rate limit): clear the spinner so the UI
        // doesn't hang, and surface the message as a system line.
        setThinking(false);
        setMessages(m => [...m, { id: uid(), sender: 'agent', content: String(data.message || 'Something went wrong — please try again.') }]);
      }
      // user_message echoes are our own — already shown optimistically.
    };
  };

  useEffect(() => {
    if (loading) return;
    // Per-run guard: tearing down THIS effect run cancels its own async init, but a
    // fresh run can still connect. (`user` is intentionally NOT a dependency —
    // startAnonymous() sets it, and we must not let that re-fire and tear us down.)
    let cancelled = false;
    cancelledRef.current = false;

    (async () => {
      if (!user) { try { await startAnonymous('Guest'); } catch { if (!cancelled) setFatal('Could not start a private session.'); return; } }
      let sid: string;
      try { sid = (await createSession()).session_id; } catch { if (!cancelled) setFatal('Could not open a conversation.'); return; }
      if (cancelled) return;
      sessionRef.current = sid;
      openSocket(sid);
      // Personalised opening line from the Profile Card (continuity for returning
      // members). Best-effort — the generic WELCOME stays if this fails.
      try {
        const { greeting } = await getGreeting();
        if (!cancelled && greeting) {
          setMessages(m => m.map(x => (x.id === 'welcome' ? { ...x, content: greeting } : x)));
        }
      } catch { /* keep the default welcome */ }
    })();

    return () => { cancelled = true; cancelledRef.current = true; socketRef.current?.close(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading, startAnonymous]);

  const send = () => {
    const text = input.trim();
    const socket = socketRef.current;
    if (!text || thinking || !socket || socket.readyState !== WebSocket.OPEN) return;
    setMessages(m => [...m, { id: uid(), sender: 'user', content: text }]);
    setInput('');
    if (!humanControlled) setThinking(true);
    socket.send(JSON.stringify({ content: text }));
  };

  const onKey = (e: KeyboardEvent) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); } };

  const onBooked = (name: string) => {
    setShowConsult(false);
    setMessages(m => [...m, {
      id: uid(), sender: 'agent',
      content: `Done — I've requested a session with ${name} and shared a short summary so they're already up to speed. They'll confirm a time with you soon. I'm still right here with you in the meantime. 💛`,
    }]);
  };

  return (
    <Shell fullHeight mainClassName="mx-auto flex w-full min-h-0 max-w-6xl flex-1 flex-col px-4 pb-4 pt-4 sm:px-6">
      {escalated && (
        <Banner tone="signal" className="mb-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <strong>You don’t have to handle this alone.</strong> A real person can help right now. In immediate
              danger, call your local emergency number. In India: <span className="font-mono">Tele-MANAS 14416</span>,{' '}
              <span className="font-mono">iCall 9152987821</span>.
            </div>
            <Button size="sm" variant="danger" onClick={() => setShowConsult(true)}>Talk to a consultant</Button>
          </div>
        </Banner>
      )}
      {consultSuggested && !escalated && (
        <Banner tone="warm" className="mb-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              This has felt heavy for a little while now. Talking with a real consultant could help more than I can on
              my own — I can connect you with one whenever you’re ready.
              <span className="mt-1 block text-[12px] opacity-80">
                Need someone right now? <span className="font-mono">iCall 9152987821</span> ·{' '}
                <span className="font-mono">Vandrevala 1860-2662-345</span> (24/7).
              </span>
            </div>
            <Button size="sm" variant="warm" onClick={() => setShowConsult(true)}>Talk to a consultant</Button>
          </div>
        </Banner>
      )}
      {humanControlled && (
        <Banner tone="warm" className="mb-3">A clinician has joined this conversation and is responding personally.</Banner>
      )}
      {reconnecting && !fatal && (
        <Banner tone="warm" className="mb-3">Connection lost — trying to reconnect…</Banner>
      )}
      {fatal && <Banner tone="signal" className="mb-3">{fatal}</Banner>}

      <div className="grid min-h-0 flex-1 gap-4 lg:grid-cols-[1fr_330px]">
        {/* Conversation */}
        <div className="flex min-h-0 flex-col">
          <div className="scroll-soft flex-1 space-y-4 overflow-y-auto pr-1">
            {messages.map(m => (
              <div key={m.id} className={cx('flex animate-rise', m.sender === 'user' ? 'justify-end' : 'justify-start')}>
                <div className={cx('max-w-[82%] rounded-2xl px-4 py-3 text-[14px] leading-relaxed',
                  m.sender === 'user' && 'bg-primary text-white rounded-br-md',
                  m.sender === 'agent' && 'card rounded-bl-md',
                  m.sender === 'professional' && 'rounded-bl-md border border-warm/30 bg-warm-soft text-[#5e3a10]')}>
                  {m.sender === 'professional' && <div className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-warm">Clinician</div>}
                  <p className="whitespace-pre-wrap">{m.content}</p>
                </div>
              </div>
            ))}
            {thinking && (
              <div className="flex justify-start animate-rise">
                <div className="card rounded-2xl rounded-bl-md px-4 py-3"><TypingDots /></div>
              </div>
            )}
            <div ref={endRef} />
          </div>

          {/* Composer */}
          <div className="mt-3">
            <div className="card flex items-end gap-2 p-2">
              <textarea
                value={input} onChange={e => setInput(e.target.value)} onKeyDown={onKey}
                rows={1} placeholder={connected ? 'Share what’s on your mind…' : 'Connecting…'}
                disabled={!connected || !!fatal}
                className="max-h-32 flex-1 resize-none bg-transparent px-3 py-2 text-[14px] text-ink placeholder:text-muted/60 focus:outline-none"
              />
              <Button onClick={send} disabled={!input.trim() || thinking || !connected} aria-label="Send">Send</Button>
            </div>
            <p className="mt-2 text-center text-[11px] text-muted">
              Private &amp; confidential · Aria offers support, not medical advice or diagnosis.
            </p>
          </div>
        </div>

        {/* Insight rail */}
        <aside className="hidden min-h-0 flex-col gap-4 lg:flex">
          <AgentOrchestra trace={trace} thinking={thinking} />
          <div className="card p-4">
            <span className="eyebrow">This conversation</span>
            <div className="mt-3 flex flex-wrap gap-2">
              {insight.mood && <Chip tone="mind">mood · {insight.mood}</Chip>}
              {insight.intent && <Chip tone="neutral">intent · {insight.intent}</Chip>}
              {insight.crisis_level && insight.crisis_level !== 'none' && (
                <Chip tone={['high', 'critical'].includes(insight.crisis_level) ? 'signal' : 'warm'}>risk · {insight.crisis_level}</Chip>
              )}
            </div>
            {insight.clinical_categories && insight.clinical_categories.length > 0 && (
              <div className="mt-3">
                <div className="text-[11px] text-muted">Themes</div>
                <div className="mt-1 flex flex-wrap gap-1.5">
                  {insight.clinical_categories.map(c => <Chip key={c} tone="primary">{c}</Chip>)}
                </div>
              </div>
            )}
            {insight.triage_rationale && (
              <div className="mt-3 border-t border-line pt-3">
                <div className="text-[11px] text-muted">Triage decision</div>
                <p className="mt-1 text-[12px] leading-relaxed text-ink">{insight.triage_rationale}</p>
              </div>
            )}
            {!insight.mood && !insight.triage_rationale && (
              <p className="mt-3 text-[12px] leading-relaxed text-muted">
                As you talk, you’ll see which agents weighed in and how Aria read the moment.
              </p>
            )}
          </div>
        </aside>
      </div>

      <ConsultModal open={showConsult} onClose={() => setShowConsult(false)} onBooked={onBooked} />
    </Shell>
  );
}
