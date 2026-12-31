import { useEffect, useRef, useState, KeyboardEvent, useCallback } from 'react';
import { useRouter } from 'next/router';
import { Shell } from '../components/Shell';
import { Banner, Button, Chip, Icon, TypingThread, cx } from '../components/ui';
import { AgentOrchestra, liveLabel } from '../components/AgentOrchestra';
import { ConsultModal } from '../components/ConsultModal';
import { RichText } from '../components/RichText';
import { ReadAloud } from '../components/ReadAloud';
import { VoiceConversation, AriaReply } from '../components/VoiceConversation';
import { SkillExercise } from '../components/SkillExercise';
import { CallBar, CallVideo, useCall } from '../components/Call';
import { ChatsDrawer, chatWhen } from '../components/ChatsDrawer';
import { useAuth, homeForRole } from '../lib/auth';
import { ApiError, OFFLINE_MESSAGE, createSession, chatWsUrl, getGreeting, getHandoffStatus, getHistory, getMyProfile, getSkillModules, listSessions, sendChatMessage, Trace } from '../lib/api';
import type { CallSignal, DbtModule, HandoffStatus, LiveStages, SuggestedSkill } from '../lib/api';

type Sender = 'user' | 'agent' | 'professional';
// serverId: the persisted agent message id, so a practice can be linked to the reply that suggested it.
// streaming: Aria's draft arriving word by word; the final (reviewed) reply replaces it.
// failed: the member's own message did not reach the server (shown with a retry, never as sent).
interface Msg { id: string; sender: Sender; content: string; mood?: string; isVoice?: boolean; skill?: SuggestedSkill | null; serverId?: string; practised?: boolean; streaming?: boolean; failed?: boolean }
const dropDraft = (m: Msg[]) => (m.some(x => x.streaming) ? m.filter(x => !x.streaming) : m);
interface Insight {
  mood?: string; crisis_level?: string; intent?: string;
  triage_action?: string; triage_rationale?: string; clinical_categories?: string[];
}

const WELCOME = "Hey there! 🌿 I'm Aria — it's so nice to meet you. Think of me as someone in your corner, here to listen anytime, about anything at all. So tell me — how are you doing today? 💛";
const uid = () => Math.random().toString(36).slice(2);
// Same rule on the WebSocket and REST paths, so the hotline banner can't depend on transport.
// Only a real escalation (imminent danger, or repeated suicidal thoughts) brings up the
// hotline banner; an earlier mention is met in the conversation itself.
const MAX_MESSAGE = 5000; // the server's limit (ChatMessageRequest)
const isCrisis = (r: { should_escalate?: boolean; crisis_level?: string }) =>
  Boolean(r.should_escalate) || String(r.crisis_level) === 'critical';

/** /chat opens a new conversation (reusing an empty one); /chat?session=ID continues a past
 *  one with its history as context. The key remounts the view on every switch, so no socket
 *  or state from the previous chat can leak into the next. */
export default function ChatPage() {
  const router = useRouter();
  const [fresh, setFresh] = useState(0);
  // Set by "New chat": the next view must not jump back into a live handoff chat.
  const [explicitNew, setExplicitNew] = useState(false);
  // Render on the server and on the first client pass alike (no early `return null`, which
  // broke hydration); the view just waits for the router before opening a conversation.
  const sessionParam = router.isReady && typeof router.query.session === 'string' ? router.query.session : undefined;
  return (
    <ChatView
      key={`${sessionParam || 'new'}:${fresh}`}
      ready={router.isReady}
      sessionParam={sessionParam}
      explicitNew={explicitNew}
      onNewChat={() => { setExplicitNew(true); if (sessionParam) router.push('/chat'); else setFresh(n => n + 1); }}
      onOpenChat={id => router.push(`/chat?session=${encodeURIComponent(id)}`)}
    />
  );
}

function ChatView({ ready, sessionParam, explicitNew, onNewChat, onOpenChat }:
  { ready: boolean; sessionParam?: string; explicitNew: boolean; onNewChat: () => void; onOpenChat: (id: string) => void }) {
  const { user, loading } = useAuth();
  const router = useRouter();
  const [chatsOpen, setChatsOpen] = useState(false);
  // Set when continuing a past chat: its title and when it started.
  const [continuing, setContinuing] = useState<{ title: string; when: string } | null>(null);
  const [openNotice, setOpenNotice] = useState('');
  const closeChats = useCallback(() => setChatsOpen(false), []);
  const [messages, setMessages] = useState<Msg[]>([]);
  const [greetingLoading, setGreetingLoading] = useState(true);
  const [input, setInput] = useState('');
  const [thinking, setThinking] = useState(false);
  const [connected, setConnected] = useState(false);
  const [reconnecting, setReconnecting] = useState(false);
  const [fatal, setFatal] = useState('');
  const [trace, setTrace] = useState<Trace | undefined>();
  // Per-agent status streamed over the socket while the current turn runs.
  const [live, setLive] = useState<LiveStages>({});
  const [insight, setInsight] = useState<Insight>({});
  const [escalated, setEscalated] = useState(false);
  const [humanControlled, setHumanControlled] = useState(false);
  const humanControlledRef = useRef(false);
  useEffect(() => { humanControlledRef.current = humanControlled; }, [humanControlled]);
  // Crisis handoff: counsellor alerted → acknowledged → joined, or helpline fallback.
  const [handoff, setHandoff] = useState<HandoffStatus | null>(null);
  const refreshHandoff = useCallback(() => { getHandoffStatus().then(setHandoff).catch(() => {}); }, []);
  const [showConsult, setShowConsult] = useState(false);
  // Banner hotlines follow the member's region; India numbers only for India.
  const [region, setRegion] = useState('india');
  const [skillModules, setSkillModules] = useState<DbtModule[] | null>(null);
  const [openSkill, setOpenSkill] = useState<{ msgId: string; skill: SuggestedSkill; serverId?: string } | null>(null);

  // Graduated, non-alarming nudge: the brain suggests a real consultant only when
  // distress has persisted (not on a single hard turn). Acute crisis uses the
  // separate `escalated` banner with hotlines.
  // Not while a clinician is already with them: the booking nudge would compete with the live handoff.
  const consultSuggested = (insight.triage_action === 'suggest_professional' || escalated) && !humanControlled;

  // Latest Aria reply exposed to VoiceConversation for TTS — use a unique id to avoid double-speak.
  const [ariaReply, setAriaReply] = useState<AriaReply | null>(null);

  const socketRef = useRef<WebSocket | null>(null);
  const sessionRef = useRef<string | null>(null);
  // The live handoff belongs to another chat (the member pressed "New chat"): point them back.
  const handoffElsewhere = handoff?.session_id && handoff.session_id !== sessionRef.current ? handoff : null;
  // Voice call with the counsellor holding this chat (the member is the "polite" side).
  const call = useCall(true);
  const callRef = useRef(call);
  callRef.current = call;
  const reconnectAttempts = useRef(0);
  const cancelledRef = useRef(false);
  const MAX_RECONNECT = 6;

  // Follow the conversation only while the reader is at the bottom (don't yank someone
  // reading back up), but always when they've just sent something themselves.
  const scrollerRef = useRef<HTMLDivElement>(null);
  const atBottomRef = useRef(true);
  const onScroll = () => {
    const el = scrollerRef.current;
    if (el) atBottomRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
  };
  useEffect(() => {
    const el = scrollerRef.current;
    if (!el) return;
    if (!atBottomRef.current && messages[messages.length - 1]?.sender !== 'user') return;
    const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const streaming = messages[messages.length - 1]?.streaming;
    el.scrollTo({ top: el.scrollHeight, behavior: calm || streaming ? 'auto' : 'smooth' });
    atBottomRef.current = true;
  }, [messages, thinking]);

  // Pull clinician messages the socket missed (poll fallback, and after every reconnect).
  const seenProRef = useRef<Set<string>>(new Set());
  const lastSentRef = useRef('');
  const lastBeatRef = useRef(0);       // last time the socket said anything for this chat
  const restPendingRef = useRef(false);
  // A send that failed, or a reply that never came: one calm status line above the composer.
  const [sendError, setSendError] = useState('');
  const syncPro = async (sid: string) => {
    try {
      const { messages: hist } = await getHistory(sid);
      const fresh = hist.filter(h => h.sender_type === 'professional' && !seenProRef.current.has(h.id));
      if (!fresh.length) return;
      fresh.forEach(h => seenProRef.current.add(h.id));
      setMessages(m => {
        const shown = new Set(m.filter(x => x.sender === 'professional').map(x => x.content));
        const add = fresh.filter(h => !shown.has(h.content));
        return add.length ? [...m, ...add.map(h => ({ id: uid(), sender: 'professional' as Sender, content: h.content }))] : m;
      });
    } catch { /* best effort */ }
  };

  const openingRef = useRef(false);
  // Unexpected drop (or failed ticket fetch): retry with backoff before ever going fatal.
  const retryLater = () => {
    if (cancelledRef.current) return; // intentional teardown (unmount / nav away)
    if (reconnectAttempts.current < MAX_RECONNECT) {
      reconnectAttempts.current += 1;
      setReconnecting(true);
      const delay = Math.min(800 * reconnectAttempts.current, 5000);
      setTimeout(() => {
        if (!cancelledRef.current && sessionRef.current) openSocket(sessionRef.current);
      }, delay);
    } else {
      setReconnecting(false);
      // Not a dead end: messages still go over plain HTTP, and we reconnect when the network is back.
      setFatal("Connection lost. You can keep writing; we'll reconnect when you're back online.");
    }
  };

  const openSocket = async (sid: string) => {
    // Don't stack sockets: if one is already live, connecting, or fetching its ticket, leave it.
    const existing = socketRef.current;
    if (existing && (existing.readyState === WebSocket.OPEN || existing.readyState === WebSocket.CONNECTING)) return;
    if (openingRef.current) return;
    openingRef.current = true;
    let url: string;
    try { url = await chatWsUrl(sid); }
    catch { openingRef.current = false; retryLater(); return; }
    openingRef.current = false;
    if (cancelledRef.current) return;

    const socket = new WebSocket(url);
    socketRef.current = socket;
    socket.onopen = () => {
      setConnected(true);
      setReconnecting(false);
      setFatal('');
      reconnectAttempts.current = 0;
    };
    socket.onerror = () => setConnected(false);
    socket.onclose = () => {
      setConnected(false);
      retryLater();
    };
    socket.onmessage = (ev) => {
      let data: Record<string, unknown>;
      try { data = JSON.parse(ev.data); } catch { return; }
      const type = data.type as string;
      lastBeatRef.current = Date.now();
      // The server fans out to every socket this user has open; ignore other tabs' sessions,
      // except that a counsellor moving on the member's crisis chat must reach every tab.
      if (data.session_id && data.session_id !== sessionRef.current) {
        if (['handoff_status', 'control', 'professional_message'].includes(type)) refreshHandoff();
        return;
      }
      if (type === 'connection') {
        // (Re)connected: restore handoff state the socket may have missed while down.
        const hc = Boolean(data.human_controlled);
        setHumanControlled(hc);
        if (hc) { setThinking(false); syncPro(sid); }
        refreshHandoff(); // a "counsellor delayed, here are the helplines" sent while offline must not be missed
      } else if (type === 'agent_progress') {
        const agent = String(data.agent || ''), status = String(data.status || '');
        // A late "done" must not overwrite a richer outcome (e.g. critic: revised).
        if (agent) setLive(l => (status === 'done' && l[agent] && l[agent] !== 'running') ? l : { ...l, [agent]: status });
      } else if (type === 'agent_delta') {
        // Draft text for a benign turn, streamed as it's written; grows one bubble.
        const delta = String(data.delta || '');
        if (!delta) return;
        setMessages(m => {
          const last = m[m.length - 1];
          if (last?.streaming) return [...m.slice(0, -1), { ...last, content: last.content + delta }];
          return [...m, { id: 'draft-' + uid(), sender: 'agent', content: delta, streaming: true }];
        });
      } else if (type === 'stream_cancel') {
        setMessages(dropDraft);
      } else if (type === 'agent_message') {
        setThinking(false);
        const agentContent = String(data.content || '');
        const msgId = uid();
        const meta = (data.metadata || {}) as Insight & { should_escalate?: boolean; suggested_skill?: SuggestedSkill | null };
        // The reviewed reply takes the draft's place (the critic may have refined it).
        setMessages(m => [...dropDraft(m), {
          id: msgId, sender: 'agent', content: agentContent, mood: meta.mood,
          skill: meta.suggested_skill, serverId: data.message_id as string | undefined,
        }]);
        setInsight(meta);
        setTrace(data.orchestration as Trace | undefined);
        if (isCrisis(meta)) setEscalated(true);
        // Expose to VoiceConversation for TTS (only speaks if voice mode is active)
        setAriaReply({ text: agentContent, id: msgId, mood: meta.mood });
      } else if (type === 'professional_message') {
        setThinking(false); setHumanControlled(true);
        const proId = uid();
        const proContent = String(data.content || '');
        setMessages(m => [...m, { id: proId, sender: 'professional', content: proContent }]);
        setAriaReply({ text: proContent, id: proId });
      } else if (type === 'handoff_status') {
        refreshHandoff();
      } else if (type === 'call_signal') {
        callRef.current.onSignal(data as unknown as CallSignal);
      } else if (type === 'control') {
        // A clinician claimed (or released) the session — flip the banner and
        // stop the bot-typing indicator immediately.
        const hc = Boolean(data.human_controlled);
        // Hand-back: say so, instead of the clinician just silently disappearing.
        if (humanControlledRef.current && !hc) setMessages(m => [...m, { id: uid(), sender: 'agent',
          content: "Your counsellor has handed the conversation back to me. I'm still here with you, and you can keep talking whenever you're ready." }]);
        setHumanControlled(hc);
        if (hc) { setThinking(false); setMessages(dropDraft); }
        else callRef.current.drop('The call ended because your counsellor handed the chat back to Aria.');
      } else if (type === 'error') {
        // Server-side notice (e.g. rate limit): clear the spinner so the UI
        // doesn't hang, and surface the message as a system line.
        setThinking(false);
        setMessages(dropDraft);
        if (data.unsaved) {
          // Refused before it was saved: take the bubble back and return the text to the
          // composer, instead of showing it as sent and losing it on reload.
          setMessages(m => { const i = m.map(x => x.sender).lastIndexOf('user'); return i < 0 ? m : m.filter((_, j) => j !== i); });
          setInput(t => t || lastSentRef.current);
        }
        const errId = uid();
        const errContent = String(data.message || 'Something went wrong — please try again.');
        setMessages(m => [...m, { id: errId, sender: 'agent', content: errContent }]);
        setAriaReply({ text: errContent, id: errId });
      }
      // user_message echoes are our own — already shown optimistically.
    };
  };

  useEffect(() => {
    if (loading || !ready) return; // ?session= isn't known until the router is ready
    // Per-run guard: tearing down THIS effect run cancels its own async init, but a
    // fresh run can still connect. (`user` is intentionally NOT a dependency —
    // startAnonymous() sets it, and we must not let that re-fire and tear us down.)
    let cancelled = false;
    cancelledRef.current = false;

    (async () => {
      // Guest access is off: chatting needs an account.
      if (!user) { router.replace('/login?next=/chat'); return; }
      if (user.role !== 'user') { router.replace(homeForRole(user.role)); return; }  // clinicians / admins have their own pages
      if (cancelled) return; // a newer run owns the session (StrictMode double-mount)
      // A reload mid-handoff must land back in the clinician's session, not a fresh bot one.
      let sid = '';
      let resumed = false;
      try {
        if (sessionParam) {
          // Continue a past chat: its messages come back on screen and, server-side, the last
          // 20 of them are the brain's context (plus the Profile Card, as for every chat).
          const { session, messages: hist } = await getHistory(sessionParam);
          if (cancelled) return;
          sid = sessionParam;
          hist.filter(h => h.sender_type === 'professional').forEach(h => seenProRef.current.add(h.id));
          setMessages(hist.map(h => ({ id: h.id, sender: h.sender_type, content: h.content, serverId: h.id })));
          setHumanControlled(Boolean(session?.human_controlled));
          if (session?.crisis_detected || session?.escalated_to_professional) setEscalated(true);
          const first = hist.find(h => h.sender_type === 'user');
          setContinuing({ title: session?.title || first?.content.slice(0, 60) || 'Earlier chat',
                          when: chatWhen(session?.created_at || hist[0]?.created_at) });
          setGreetingLoading(false);
          resumed = true;
        }
      } catch {
        if (cancelled) return;
        setOpenNotice("That chat couldn't be opened, so this is a new one.");
        // Drop the dead id from the address bar, so a reload doesn't repeat the failure and
        // open yet another chat. (No router call: that would remount this view.)
        window.history.replaceState({ ...window.history.state, as: '/chat', url: '/chat' }, '', '/chat');
      }
      if (cancelled) return;
      try {
        // A live crisis handoff (counsellor alerted, on the way or joined) wins over the newest
        // chat: a member who closed the tab lands back where the counsellor will find them.
        // "New chat" opts out, or the member could never leave that chat.
        const live = resumed || explicitNew ? null : await getHandoffStatus().catch(() => null);
        const [last] = resumed ? [] : await listSessions(1);
        const target = live?.session_id || (!explicitNew && last?.human_controlled ? last.session_id : '');
        if (target) {
          const { session, messages: hist } = await getHistory(target);
          if (cancelled) return;
          sid = target;
          hist.filter(h => h.sender_type === 'professional').forEach(h => seenProRef.current.add(h.id));
          setMessages(hist.map(h => ({ id: h.id, sender: h.sender_type, content: h.content, serverId: h.id })));
          setHumanControlled(Boolean(session?.human_controlled));
          if (live || session?.crisis_detected || session?.escalated_to_professional) setEscalated(true); // keep the hotline banner
          const first = hist.find(h => h.sender_type === 'user');
          setContinuing({ title: session?.title || first?.content.slice(0, 60) || 'Earlier chat',
                          when: chatWhen(session?.created_at || hist[0]?.created_at) });
          setGreetingLoading(false);
          resumed = true;
        } else if (last && !last.human_controlled && last.message_count === 0) {
          sid = last.session_id; // an unused chat from a previous visit: reuse it, don't pile up empties
        }
      } catch { /* fall through to a new session */ }
      if (cancelled) return;
      if (!sid) {
        try { sid = (await createSession()).session_id; } catch { if (!cancelled) setFatal('Could not open a conversation.'); return; }
        if (cancelled) return;
      }
      sessionRef.current = sid;
      refreshHandoff(); // next-visit delivery: a fallback shown while away stays visible
      openSocket(sid);
      getMyProfile().then(p => { if (!cancelled && p.region) setRegion(p.region); }).catch(() => {});
      if (resumed) return; // history is already on screen: no greeting
      // Personalised opening line from the Profile Card (continuity for returning
      // members). We show a typing indicator until it arrives, then reveal it ONCE —
      // no generic-then-swap flicker. Falls back to the generic WELCOME on error.
      try {
        const { greeting } = await getGreeting();
        if (!cancelled) setMessages([{ id: 'welcome', sender: 'agent', content: greeting || WELCOME }]);
      } catch {
        if (!cancelled) setMessages([{ id: 'welcome', sender: 'agent', content: WELCOME }]);
      } finally {
        if (!cancelled) setGreetingLoading(false);
      }
    })();

    return () => { cancelled = true; cancelledRef.current = true; socketRef.current?.close(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading, sessionParam, ready]);

  // Reopen the socket if it's dead and we have a session (used by the focus/visibility
  // heal and by send()). Browsers may drop a backgrounded socket; coming back should
  // just reconnect, not strand the user on "Connecting…".
  const reconnect = () => {
    if (cancelledRef.current || !sessionRef.current) return;
    const s = socketRef.current;
    if (!s || s.readyState === WebSocket.CLOSED || s.readyState === WebSocket.CLOSING) {
      reconnectAttempts.current = 0;
      setFatal('');
      openSocket(sessionRef.current);
    }
  };

  useEffect(() => {
    const heal = () => { if (!document.hidden) { reconnect(); if (sessionRef.current) refreshHandoff(); } };
    window.addEventListener('focus', heal);
    window.addEventListener('online', heal);
    document.addEventListener('visibilitychange', heal);
    return () => {
      window.removeEventListener('focus', heal);
      window.removeEventListener('online', heal);
      document.removeEventListener('visibilitychange', heal);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // One path for typed and voice messages: WebSocket when open (waiting briefly if it
  // is still connecting), REST otherwise, so a blocked socket never drops a message.
  const sendRest = async (text: string) => {
    if (!humanControlled) setThinking(true);
    restPendingRef.current = true;
    try {
      const reply = await sendChatMessage(text, sessionRef.current);
      restPendingRef.current = false;
      setThinking(false);
      if (reply.human_controlled) {
        setHumanControlled(true);
        if (reply.notice) {
          const id = uid();
          setMessages(m => [...m, { id, sender: 'agent', content: reply.notice! }]);
          setAriaReply({ text: reply.notice, id });
        }
      }
      if (reply.response) {
        const msgId = uid();
        setMessages(m => [...m, {
          id: msgId, sender: 'agent', content: reply.response!, mood: reply.mood,
          skill: reply.suggested_skill, serverId: reply.message_id,
        }]);
        setAriaReply({ text: reply.response!, id: msgId, mood: reply.mood });
        setInsight({
          mood: reply.mood, crisis_level: reply.crisis_level,
          intent: reply.intent, triage_action: reply.triage_action,
          triage_rationale: reply.triage_rationale,
          clinical_categories: reply.clinical_categories,
        });
        if (reply.orchestration) setTrace(reply.orchestration);
        if (isCrisis(reply)) { setEscalated(true); refreshHandoff(); }
      }
    } catch (e) {
      restPendingRef.current = false;
      setThinking(false);
      // Say what happened (a rate limit is not a lost connection), keep the words, offer a retry.
      setSendError(e instanceof ApiError && e.status !== 0 ? e.message : OFFLINE_MESSAGE);
      setMessages(m => { const i = m.map(x => x.sender).lastIndexOf('user'); return i < 0 ? m : m.map((x, j) => (j === i ? { ...x, failed: true } : x)); });
    }
  };

  const retry = (msg: Msg) => {
    if (thinking) return;
    setSendError('');
    setMessages(m => m.map(x => (x.id === msg.id ? { ...x, failed: false } : x)));
    deliver(msg.content);
  };

  // The reply (already saved by the server) that a dropped socket never delivered.
  const pullReply = async (): Promise<boolean> => {
    const sid = sessionRef.current;
    if (!sid) return false;
    try {
      const { messages: hist } = await getHistory(sid);
      const iu = hist.map(h => h.sender_type).lastIndexOf('user');
      if (iu < 0 || hist[iu].content !== lastSentRef.current) return false;
      const replies = hist.slice(iu + 1).filter(h => h.sender_type === 'agent' || h.sender_type === 'professional');
      if (!replies.length) return false;
      setThinking(false);
      setMessages(m => [...dropDraft(m), ...replies
        .filter(r => !m.some(x => x.serverId === r.id || (x.sender !== 'user' && x.content === r.content)))
        .map(r => ({ id: uid(), sender: (r.sender_type === 'professional' ? 'professional' : 'agent') as Sender, content: r.content, serverId: r.id }))]);
      refreshHandoff();
      return true;
    } catch { return false; }
  };
  const pullReplyRef = useRef(pullReply);
  pullReplyRef.current = pullReply;

  // "Aria is writing" must never stick. While waiting on the live socket, if it goes quiet or
  // drops, look for the reply in the saved history; after 75 s give the composer back.
  useEffect(() => {
    if (!thinking) return;
    const started = Date.now();
    lastBeatRef.current = started;
    const timer = setInterval(async () => {
      if (restPendingRef.current) return; // the HTTP request has its own timeout and error path
      const s = socketRef.current;
      const live = !!s && s.readyState === WebSocket.OPEN && Date.now() - lastBeatRef.current < 20000;
      const waited = Date.now() - started;
      if (live && waited < 90000) return;
      if (await pullReplyRef.current()) return;
      // A dead socket gets 75 s; a live one that is merely slow (busy models) gets 2 minutes.
      if (waited >= (s && s.readyState === WebSocket.OPEN ? 120000 : 75000)) {
        setThinking(false);
        setMessages(dropDraft);
        setSendError("Aria's reply didn't arrive. Your message is saved; send it again, or write something new, when you're ready.");
      }
    }, 5000);
    return () => clearInterval(timer);
  }, [thinking]);

  // While a counsellor is on the way, keep the status current even if a socket event is missed.
  useEffect(() => {
    if (!handoff || handoff.state === 'joined') return;
    const timer = setInterval(refreshHandoff, 15000);
    return () => clearInterval(timer);
  }, [handoff, refreshHandoff]);

  // Signed out while this tab was open (the session lasts a day): keep the draft, go sign in.
  useEffect(() => {
    if (loading || user || !sessionRef.current) return;
    try { if (input.trim()) sessionStorage.setItem('aria-draft', input); } catch { /* private mode */ }
    router.replace(`/login?next=${encodeURIComponent(router.asPath)}`);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user, loading]);
  useEffect(() => {
    try {
      const d = sessionStorage.getItem('aria-draft');
      if (d) { setInput(t => t || d); sessionStorage.removeItem('aria-draft'); }
    } catch { /* private mode */ }
  }, []);

  const deliver = (text: string, waited = 0) => {
    lastSentRef.current = text; // restored to the composer if the server refuses it
    setTrace(undefined); setLive({});
    let socket = socketRef.current;
    const dead = !socket || socket.readyState === WebSocket.CLOSED || socket.readyState === WebSocket.CLOSING;
    // Page-load race: the socket is still fetching its ticket. Wait briefly so this
    // message gets the live path (streamed replies, agent progress) instead of REST.
    if (dead && openingRef.current && waited < 3000) {
      setTimeout(() => deliverRef.current(text, waited + 100), 100);
      return;
    }
    if (dead) {
      reconnect(); // for future messages; this one goes over REST
      sendRest(text);
      return;
    }
    if (socket.readyState === WebSocket.OPEN) {
      if (!humanControlled) setThinking(true);
      socket.send(JSON.stringify({ content: text }));
      return;
    }
    // CONNECTING (page-load race): send on open, or fall back to REST if it fails.
    const ref = socket;
    const onOpen = () => { ref.removeEventListener('close', onClose); if (!humanControlled) setThinking(true); ref.send(JSON.stringify({ content: text })); };
    const onClose = () => { ref.removeEventListener('open', onOpen); sendRest(text); };
    ref.addEventListener('open', onOpen, { once: true });
    ref.addEventListener('close', onClose, { once: true });
  };
  const deliverRef = useRef(deliver);
  deliverRef.current = deliver;

  const send = () => {
    const text = input.trim();
    if (!text || thinking || text.length > MAX_MESSAGE) return;
    setMessages(m => [...m, { id: uid(), sender: 'user', content: text }]);
    setInput('');
    setSendError('');
    // From the first message on, a reload must come back to THIS chat, not open an empty one.
    // (No router call: that would remount the view.)
    if (!sessionParam && sessionRef.current && !window.location.search.includes('session=')) {
      const url = `/chat?session=${encodeURIComponent(sessionRef.current)}`;
      try { window.history.replaceState({ ...window.history.state, as: url, url }, '', url); } catch { /* keep going */ }
    }
    deliver(text);
  };

  // Enter sends, but never while an input method is composing (Hindi, Kannada, Chinese...):
  // there Enter only confirms the candidate.
  const onKey = (e: KeyboardEvent) => {
    if (e.key !== 'Enter' || e.shiftKey || e.nativeEvent.isComposing) return;
    e.preventDefault(); send();
  };

  // Voice transcript: always auto-send, mark as voice, queue auto-read of reply.
  const onTranscript = useCallback((text: string) => {
    setMessages(m => [...m, { id: uid(), sender: 'user', content: text, isVoice: true }]);
    setInput('');
    deliverRef.current(text);
  }, []);

  // Clinician messages only arrive over the WebSocket; while it's down during a
  // takeover, poll the transcript so a REST-only user still sees them.
  useEffect(() => {
    if (!humanControlled || connected || !sessionRef.current) return;
    const sid = sessionRef.current;
    const poll = () => syncPro(sid);
    poll();
    const t = setInterval(poll, 5000);
    return () => clearInterval(t);
  }, [humanControlled, connected]);

  const startSkill = async (m: Msg) => {
    if (!m.skill) return;
    setOpenSkill({ msgId: m.id, skill: m.skill, serverId: m.serverId });
    if (!skillModules) {
      try { setSkillModules((await getSkillModules()).modules); } catch { setOpenSkill(null); }
    }
  };
  const skillPanelRef = useRef<HTMLDivElement>(null);
  const skillOpen = !!openSkill;
  useEffect(() => {
    if (!skillOpen) return;
    const opener = document.activeElement as HTMLElement | null; // the "Try a skill" button
    skillPanelRef.current?.focus();
    return () => { if (opener?.isConnected) opener.focus(); };
  }, [skillOpen]);
  useEffect(() => {
    if (!openSkill) return;
    const esc = (e: globalThis.KeyboardEvent) => { if (e.key === 'Escape') setOpenSkill(null); };
    window.addEventListener('keydown', esc);
    return () => window.removeEventListener('keydown', esc);
  }, [openSkill]);
  const openModule = openSkill && skillModules?.find(mod => mod.id === openSkill.skill.module_id);
  const openSkillDef = openModule?.skills.find(s => s.id === openSkill?.skill.id);

  const onBooked = (name: string) => {
    setShowConsult(false);
    setMessages(m => [...m, {
      id: uid(), sender: 'agent',
      content: `Done — I've requested a session with ${name} and shared a short summary so they're already up to speed. They'll confirm a time with you soon. I'm still right here with you in the meantime. 💛`,
    }]);
  };

  // The number behind the banner's call button: the regional line once the server has told us, else Tele-MANAS / the emergency number.
  const firstLine = handoff?.resources?.[0]?.contact.match(/\+?\d[\d\s-]{2,}\d/)?.[0]?.replace(/[\s-]/g, '');
  const crisisNumber = region === 'india' ? '14416' : (firstLine || handoff?.emergency || '112');
  const crisisBanner = (
        <Banner tone="signal" className="mb-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <strong>You don't have to handle this alone.</strong> A real person can help right now. In immediate
              danger, call your local emergency number.{' '}
              {region === 'india'
                ? <>In India, call <a href="tel:14416" className="font-bold underline underline-offset-2">Tele-MANAS 14416</a>, free and open 24 hours.</>
                : <>The helplines in Aria&apos;s message above are for your region.</>}
            </div>
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
              <a href={`tel:${crisisNumber}`}
                className="inline-flex min-h-[44px] items-center gap-2 rounded-ctl bg-signal px-4 text-[15px] font-semibold text-surface hover:opacity-90">
                <Icon name="phone" />Call {crisisNumber} now
              </a>
              <a href="/safety-plan" className="font-semibold underline underline-offset-2">Open my safety plan</a>
              <button onClick={() => setShowConsult(true)} className="font-semibold underline underline-offset-2">Book a session</button>
            </div>
          </div>
        </Banner>
  );

  return (
    <Shell fullHeight mainClassName="mx-auto flex w-full min-h-0 max-w-[1120px] flex-1 flex-col px-3 pb-3 pt-4 sm:px-6">
      {/* Which chat this is, plus the way into past chats and a fresh one */}
      <div className="mb-3 flex items-center gap-2">
        <button onClick={() => setChatsOpen(true)}
          className="inline-flex h-9 items-center gap-2 rounded-full border border-line-2 bg-surface px-3.5 text-[14px] font-semibold text-ink transition-colors hover:bg-surface-2">
          <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden><path d="M4 6h16M4 12h16M4 18h10" /></svg>
          Your chats
        </button>
        <p className="min-w-0 flex-1 truncate px-1 text-[14px] text-muted">
          {continuing
            ? <>Continuing <span className="font-semibold text-ink-2">{continuing.title}</span>{continuing.when && <span> ({continuing.when})</span>}</>
            : null}
        </p>
        <button onClick={onNewChat} disabled={!continuing && messages.filter(m => m.sender === 'user').length === 0}
          className="inline-flex h-9 flex-none items-center gap-1.5 rounded-full px-3 text-[14px] font-semibold text-ink transition-colors hover:bg-canvas-2 disabled:pointer-events-none disabled:opacity-40">
          <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden><path d="M12 5v14M5 12h14" /></svg>
          New chat
        </button>
      </div>
      {openNotice && !messages.some(m => m.sender === 'user') && <Banner tone="warm" className="mb-3">{openNotice}</Banner>}
      {/* The helpline fallback banner below already carries the lines and the safety plan: don't stack two crimson banners. */}
      {escalated && !(handoff && !humanControlled && handoff.state === 'fallback') && crisisBanner}
      {consultSuggested && !escalated && (
        <Banner tone="warm" className="mb-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              Talking with a counsellor can help more than I can on my own. You can book a session with one
              whenever you&apos;re ready.
              <span className="mt-1.5 block text-[14px] opacity-90">
                {region === 'india'
                  ? <>Need someone right now? Call <a href="tel:14416" className="font-bold underline underline-offset-2">Tele-MANAS 14416</a> or <a href="tel:18602662345" className="font-bold underline underline-offset-2">Vandrevala 1860-2662-345</a>, both open 24 hours.</>
                  : <>Need someone right now? Call your local emergency number or crisis line.</>}
              </span>
            </div>
            <Button size="sm" variant="warm" onClick={() => setShowConsult(true)}>Book a session</Button>
          </div>
        </Banner>
      )}
      {/* During a call the call strip / video says who you're with: skip this to keep the chat in view. */}
      {humanControlled && (call.state === 'idle' || call.state === 'ended') && (
        <Banner tone="warm" className="mb-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>A counsellor has joined this conversation and is replying personally.</span>
            <span className="flex gap-2">
              <Button size="sm" variant="ok" onClick={() => sessionRef.current && call.start(sessionRef.current)}><Icon name="phone" />Voice call</Button>
              <Button size="sm" variant="mind" onClick={() => sessionRef.current && call.start(sessionRef.current, true)}><Icon name="video" />Video call</Button>
            </span>
          </div>
        </Banner>
      )}
      <CallBar call={call} peer="Your counsellor" />
      <CallVideo call={call} peer="Your counsellor" className="shrink-0" />
      {handoffElsewhere && handoffElsewhere.state !== 'fallback' && (
        <Banner tone="warm" className="mb-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>
              {handoffElsewhere.state === 'joined'
                ? <>{handoffElsewhere.counsellor_name || 'A counsellor'} has joined your earlier chat and is with you there.</>
                : handoffElsewhere.state === 'acknowledged'
                  ? <>{handoffElsewhere.counsellor_name || 'A counsellor'} is on the way to your earlier chat.</>
                  : <>A counsellor has been alerted and will join your earlier chat.</>}
            </span>
            <Button size="sm" onClick={() => onOpenChat(handoffElsewhere.session_id!)}>Go to that chat</Button>
          </div>
        </Banner>
      )}
      {handoff && !humanControlled && handoff.state !== 'joined' && (
        handoff.state === 'fallback' ? (
          <Banner tone="signal" className="mb-3">
            <strong className="block text-base">Talk to someone right now</strong>
            <span className="block">Our counsellor is delayed. These lines are free and answered now. I&apos;m still here with you.</span>
            <ul className="mt-2 space-y-1">
              <li>Emergency: <a className="font-bold underline" href={`tel:${handoff.emergency}`}>{handoff.emergency}</a></li>
              {handoff.resources.slice(0, 4).map(r => {
                const num = r.contact.match(/\+?\d[\d\s-]{2,}\d/)?.[0];
                return (
                  <li key={r.name}>{r.name}:{' '}
                    {num ? <a className="font-bold underline" href={`tel:${num.replace(/[\s-]/g, '')}`}>{r.contact}</a> : r.contact}
                  </li>
                );
              })}
            </ul>
            <a className="mt-2 inline-block underline" href="/safety-plan">Open my safety plan</a>
            {handoffElsewhere && <button className="ml-4 mt-2 inline-block font-semibold underline" onClick={() => onOpenChat(handoffElsewhere.session_id!)}>Go to your earlier chat</button>}
          </Banner>
        ) : !handoffElsewhere && (
          <Banner tone="warm" className="mb-3">
            {handoff.state === 'acknowledged'
              ? <>{handoff.counsellor_name || 'A counsellor'} is on the way. I&apos;m staying with you until they join.</>
              : <>A counsellor has been alerted and will join you here. I&apos;m staying with you until they do.</>}
          </Banner>
        )
      )}
      {reconnecting && !fatal && (
        <Banner tone="warm" className="mb-3">Connection lost. Reconnecting…</Banner>
      )}
      {fatal && (
        <Banner tone="warm" className="mb-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>{fatal}</span>
            {sessionRef.current && <Button size="sm" variant="outline" onClick={reconnect}>Try again</Button>}
          </div>
        </Banner>
      )}

      <div className="grid min-h-0 flex-1 grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
        {/* Conversation */}
        <div className="flex min-h-0 min-w-0 flex-col">
          <div ref={scrollerRef} onScroll={onScroll} className="scroll-soft flex-1 space-y-5 overflow-y-auto px-1 pb-2" role="log" aria-label="Conversation" aria-busy={messages.some(m => m.streaming)}>
            {messages.map(m => (
              <div key={m.id} className={cx('flex', m.sender === 'user' ? 'flex-col items-end' : 'justify-start')}>
                <div className={cx('msg-in max-w-[86%] sm:max-w-[78%]', m.sender === 'user' ? 'origin-bottom-right' : 'origin-bottom-left', m.failed && 'opacity-70',
                  m.sender === 'user' && 'rounded-card rounded-br-md bg-pill px-4 py-3 text-[16px] leading-[1.5] text-pill-on',
                  m.sender === 'agent' && 'rounded-card rounded-bl-md border border-line bg-surface px-5 py-4 font-display text-[17.5px] leading-[1.55] text-ink shadow-warm-1',
                  m.sender === 'professional' && 'rounded-card rounded-bl-md border border-warm/30 bg-warm-soft px-5 py-4 text-[16px] leading-[1.55] text-ink')}>
                  {m.sender === 'professional' && <div className="mb-1 text-[13px] font-semibold text-warm-deep">Your counsellor</div>}
                  {m.sender === 'user'
                    ? (
                      <p className="whitespace-pre-wrap">
                        {m.isVoice && (
                          <span className="mr-1.5 inline-flex items-center gap-1 rounded-full bg-pill-on/15 px-2 py-0.5 text-[12px] font-semibold align-middle">
                            <svg className="h-2.5 w-2.5" viewBox="0 0 24 24" fill="currentColor"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z"/></svg>
                            voice
                          </span>
                        )}
                        {m.content}
                      </p>
                    )
                    : (
                      <div>
                        <RichText text={m.content} />
                        {m.skill && !escalated && !humanControlled && (
                          <button
                            onClick={() => startSkill(m)}
                            disabled={m.practised}
                            className="mt-3 flex w-full items-center justify-between gap-3 rounded-ctl border border-line-2 bg-tint-sage/50 px-3.5 py-2.5 text-left font-sans text-[14.5px] transition-colors hover:bg-tint-sage disabled:opacity-60"
                          >
                            <span>
                              <span className="font-semibold text-ink">{m.practised ? 'Practised: ' : 'Try a skill: '}</span>
                              <span className="text-ink-2">{m.skill.title}</span>
                            </span>
                          </button>
                        )}
                        {m.streaming ? (
                          <span aria-hidden className="ml-0.5 inline-block h-[1.05em] w-[2px] translate-y-[3px] animate-pulse bg-thread motion-reduce:animate-none" />
                        ) : (
                          <div className="mt-2 flex justify-end font-sans">
                          <ReadAloud text={m.content} mood={m.mood} />
                        </div>
                        )}
                      </div>
                    )}
                </div>
                {m.failed && (
                  <button onClick={() => retry(m)} disabled={thinking}
                    className="mt-1.5 inline-flex min-h-[36px] items-center gap-1.5 rounded-full px-2 text-[14px] font-semibold text-warm-deep underline underline-offset-2 disabled:opacity-50">
                    Not sent. Tap to try again
                  </button>
                )}
              </div>
            ))}
            {(thinking || (greetingLoading && !fatal)) && !messages.some(m => m.streaming) && (
              <div className="flex justify-start">
                <div className="msg-in flex min-h-[52px] origin-bottom-left items-center gap-3 rounded-card rounded-bl-md border border-line bg-surface px-5 py-3.5 shadow-warm-1">
                  <TypingThread />
                  {thinking && liveLabel(live) && (
                    <span key={liveLabel(live)} className="animate-rise font-display text-[16px] italic text-muted">{liveLabel(live)}</span>
                  )}
                </div>
              </div>
            )}
          </div>

          {/* Composer */}
          <div className="mt-3">
            <div className="flex items-end gap-2 rounded-card border border-line-2 bg-surface p-2 shadow-warm-2 transition-[border-color,box-shadow] focus-within:border-thread focus-within:shadow-focus">
              <textarea
                aria-label="Message text"
                value={input} onChange={e => setInput(e.target.value)} onKeyDown={onKey}
                onFocus={reconnect}
                rows={1} placeholder={
                  connected
                    ? 'Share what is on your mind…'
                    : (reconnecting ? 'Reconnecting…' : 'Connecting…')
                }
                disabled={!sessionRef.current && !!fatal}
                className="max-h-32 min-w-0 flex-1 resize-none bg-transparent px-2 py-2.5 [field-sizing:content] sm:px-3 text-[16px] text-ink placeholder:text-muted focus:outline-none focus-visible:outline-none"
              />
              <VoiceConversation
                onTranscript={onTranscript}
                ariaReply={ariaReply}
                disabled={!sessionRef.current && !!fatal}
                banner={escalated ? crisisBanner : null}
              />
              <Button onClick={send} disabled={!input.trim() || thinking || (!sessionRef.current && !!fatal) || input.trim().length > MAX_MESSAGE} aria-label="Send">Send</Button>
            </div>
            {sendError && <p role="status" className="mt-1.5 px-1 text-[14px] font-semibold text-warm-deep">{sendError}</p>}
            {input.length > MAX_MESSAGE - 500 && (
              <p role="status" className={cx('mt-1 text-right text-[13px]', input.trim().length > MAX_MESSAGE ? 'font-semibold text-warm-deep' : 'text-muted')}>
                {input.trim().length} / {MAX_MESSAGE} characters{input.trim().length > MAX_MESSAGE ? ': please shorten it a little, or send it in two parts' : ''}
              </p>
            )}
            <p className="mt-2 text-center text-[13px] text-muted">
              Private to you. Aria offers support, not medical advice or diagnosis.
            </p>
          </div>
        </div>

        {/* Insight rail */}
        <aside className="hidden min-h-0 flex-col gap-4 overflow-y-auto lg:flex">
          <AgentOrchestra trace={trace} live={live} thinking={thinking} />
          <div className="rounded-card border border-line bg-surface-2 p-4">
            <h2 className="text-[14px] font-semibold text-muted">How Aria read this</h2>
            <div className="mt-3 flex flex-wrap gap-2">
              {insight.mood && <Chip tone="mind">Mood: {insight.mood}</Chip>}
              {insight.intent && <Chip tone="neutral">Intent: {insight.intent}</Chip>}
              {/* Member-facing wording: no clinical risk labels here (clinicians see the real level). */}
              {insight.crisis_level && !['none', 'low'].includes(insight.crisis_level) && (
                <Chip tone="warm">{insight.crisis_level === 'medium' ? 'Checking in on you' : 'Taking extra care'}</Chip>
              )}
            </div>
            {insight.clinical_categories && insight.clinical_categories.length > 0 && (
              <div className="mt-3">
                <div className="text-[13px] font-semibold text-muted">Themes</div>
                <div className="mt-1 flex flex-wrap gap-1.5">
                  {insight.clinical_categories.map(c => <Chip key={c} tone="neutral">{c}</Chip>)}
                </div>
              </div>
            )}
            {insight.triage_rationale && (
              <div className="mt-3 border-t border-line pt-3">
                <div className="text-[13px] font-semibold text-muted">Why Aria replied this way</div>
                {/* The internal reason is written for clinicians ("quietly flagged", "acute risk"): a member
                    at raised risk reads a plain, kind line instead. */}
                <p className="mt-1 text-[14.5px] leading-relaxed text-ink">
                  {insight.crisis_level && !['none', 'low'].includes(insight.crisis_level)
                    ? 'Aria is taking extra care with this conversation, and making sure you can reach a person.'
                    : insight.triage_rationale}
                </p>
              </div>
            )}
            {!insight.mood && !insight.triage_rationale && (
              <p className="mt-2 text-[14.5px] leading-relaxed text-muted">
                As you talk, this shows the mood, intent and level of care Aria picked up.
              </p>
            )}
          </div>
        </aside>
      </div>

      <ChatsDrawer open={chatsOpen} onClose={closeChats} currentId={sessionRef.current}
        onOpen={onOpenChat} onNew={onNewChat}
        onRenamed={(id, title) => { if (id === sessionRef.current) setContinuing(c => (c ? { ...c, title } : c)); }} />
      <ConsultModal open={showConsult} onClose={() => setShowConsult(false)} onBooked={onBooked} sessionId={sessionRef.current} />
      {openSkill && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-label={openSkill.skill.title}>
          <div className="absolute inset-0 bg-scrim/50 backdrop-blur-sm" onClick={() => setOpenSkill(null)} />
          <div ref={skillPanelRef} tabIndex={-1} className="relative max-h-full w-full max-w-xl overflow-y-auto animate-rise focus:outline-none">
            {openModule && openSkillDef ? (
              <SkillExercise
                skill={openSkillDef}
                moduleId={openModule.id}
                moduleTitle={openModule.title}
                messageId={openSkill.serverId}
                onDone={() => {
                  setMessages(ms => ms.map(x => x.id === openSkill.msgId ? { ...x, practised: true } : x));
                  setOpenSkill(null);
                }}
                onCancel={() => setOpenSkill(null)}
              />
            ) : (
              <div className="card flex items-center gap-2 p-6 text-muted"><TypingThread label="Loading the exercise" /></div>
            )}
          </div>
        </div>
      )}
    </Shell>
  );
}
