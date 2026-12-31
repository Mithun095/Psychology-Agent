/**
 * VoiceConversation — continuous voice mode (Claude/ChatGPT style).
 *
 * Flow:  ready → [voice] → listening → [silence 0.9s] → processing (Groq Whisper)
 *     → waiting (Aria thinks) → preparing (first audio chunk generating)
 *     → aria (audible) → [TTS ends | user interrupts] → ready  (loops)
 *
 * MediaRecorder + a small hand-rolled VAD (no SpeechRecognition API, so Brave-safe).
 * The VAD only counts sound as speech when it is (1) clearly above the room's own
 * noise floor, which it keeps learning, (2) voice-shaped — energy in the 250–3400 Hz
 * band well above the 4.5–9 kHz band, which clicks, taps and hiss fill evenly — and
 * (3) sustained for ONSET_MS. A take with too little voiced time is thrown away.
 */
import { ReactNode, useCallback, useEffect, useRef, useState } from 'react';
import { TypingThread } from './ui';
import { getToken } from '../lib/api';
import { speak, stopSpeaking } from '../lib/tts';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

/* ── VAD tuning (levels are getByteFrequencyData's 0–255, i.e. dB-scaled) ───── */
// ponytail: amplitude + spectral-shape heuristic; swap for a Silero/WebRTC VAD model
// if rooms with TV/music in the background still trip it.
const BASE_START        = 26;   // never treat anything quieter than this as voice
const START_MARGIN      = 16;   // must be this far above the learned noise floor to start
const KEEP_MARGIN       = 9;    // …and this far to count as still talking (hysteresis)
const SPECTRAL_MARGIN   = 6;    // speech band must beat the high band by this much
const ONSET_MS          = 160;  // sustained voice before a take counts as speech
const ONSET_GAP_MS      = 120;  // a break this long during onset = it was a noise
const INTERRUPT_MARGIN  = 24;   // talking over Aria needs a clearly louder voice…
const INTERRUPT_MS      = 320;  // …held this long (ignores echo blips and coughs)
const SILENCE_MS        = 900;  // pause this long → stop + transcribe
const MIN_VOICED_MS     = 400;  // less voiced time than this in a take = noise, discard
const BAR_COUNT         = 32;

/* ── State machine ─────────────────────────────────────────────────────────── */
type CVS = 'idle' | 'ready' | 'listening' | 'processing' | 'waiting' | 'preparing' | 'aria';
const THINKING: CVS[] = ['processing', 'waiting', 'preparing'];

// Rotating "what Aria is doing" lines, picked at random (never the same twice in a row).
const PHRASES: Partial<Record<CVS, string[]>> = {
  processing: ['Catching that', 'Taking that in', 'Listening back'],
  waiting: [
    'Thinking it over', 'Gathering my thoughts', 'Reflecting', 'Mulling it over',
    'Sitting with that', 'Finding the right words', 'Considering', 'Pondering',
    'Turning it over gently', 'Piecing it together',
  ],
  preparing: ['Finding my voice', 'Clearing my throat', 'Warming up', 'Here goes'],
};

/* ── Props ─────────────────────────────────────────────────────────────────── */
export interface AriaReply { text: string; id: string; mood?: string }

interface Props {
  onTranscript: (text: string) => void;
  ariaReply: AriaReply | null;   // parent sets this when Aria sends a new message
  disabled?: boolean;
  banner?: ReactNode;            // shown over the voice overlay (e.g. crisis hotlines)
}

const WAIT_TIMEOUT_MS = 90_000;  // no reply this long → back to listening

function bestMime(): string {
  for (const t of ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4']) {
    if (typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported(t)) return t;
  }
  return 'audio/webm';
}

const pick = (list: string[], not?: string) => {
  const pool = list.length > 1 ? list.filter(p => p !== not) : list;
  return pool[Math.floor(Math.random() * pool.length)];
};

/* ── Component ─────────────────────────────────────────────────────────────── */
export function VoiceConversation({ onTranscript, ariaReply, disabled, banner }: Props) {
  const [cvs, setCvs]           = useState<CVS>('idle');
  const [bars, setBars]         = useState<number[]>(Array(BAR_COUNT).fill(0));
  const [ttsError, setTtsError] = useState(false);
  // The recording could not be turned into text (server busy, signed out, offline): say so,
  // or the person just sees "listening" again and concludes Aria cannot hear them.
  const [sttError, setSttError] = useState(false);
  const [supported, setSupported] = useState(false);
  const [muted, setMuted]       = useState(false);
  const [phrase, setPhrase]     = useState('');

  const cvsRef         = useRef<CVS>('idle');
  const mutedRef       = useRef(false);
  const floorRef       = useRef(-1);           // learned room-noise level (-1 = not yet)
  const streamRef      = useRef<MediaStream | null>(null);
  const ctxRef         = useRef<AudioContext | null>(null);
  const analyserRef    = useRef<AnalyserNode | null>(null);
  const animRef        = useRef<number>(0);
  const mrRef          = useRef<MediaRecorder | null>(null);
  const silTimerRef    = useRef<ReturnType<typeof setTimeout> | null>(null);
  const lastAriaIdRef  = useRef<string | null>(null);
  const startVADRef    = useRef<(() => void) | null>(null);

  const setC = (s: CVS) => { setCvs(s); cvsRef.current = s; };

  useEffect(() => {
    setSupported(
      typeof navigator !== 'undefined' &&
      !!navigator.mediaDevices?.getUserMedia &&
      typeof MediaRecorder !== 'undefined' &&
      typeof AudioContext !== 'undefined',
    );
  }, []);

  const clearSil = () => {
    if (silTimerRef.current) { clearTimeout(silTimerRef.current); silTimerRef.current = null; }
  };

  /* ── full teardown ──────────────────────────────────────────────────────── */
  const stopAll = useCallback(() => {
    cancelAnimationFrame(animRef.current);
    clearSil();
    if (mrRef.current) { try { mrRef.current.stop(); } catch { /* */ } mrRef.current = null; }
    streamRef.current?.getTracks().forEach(t => t.stop());
    streamRef.current = null;
    ctxRef.current?.close().catch(() => {});
    ctxRef.current = null;
    analyserRef.current = null;
    stopSpeaking();
    setBars(Array(BAR_COUNT).fill(0));
  }, []);

  /* ── TTS: speak Aria's reply ────────────────────────────────────────────── */
  const speakAria = useCallback((text: string, mood?: string) => {
    // The interrupt handler may already have moved us to 'ready' — only finish our own turn.
    const done = () => { if (cvsRef.current === 'aria' || cvsRef.current === 'preparing') setC('ready'); };
    const audible = () => { if (cvsRef.current === 'preparing') setC('aria'); };
    speak(text, mood, audible).then(done).catch(() => { setTtsError(true); done(); });
  }, []);

  /* ── transcription → send ───────────────────────────────────────────────── */
  const transcribeAndSend = useCallback(async (chunks: Blob[], mime: string) => {
    try {
      const fd = new FormData();
      fd.append('file', new Blob(chunks, { type: mime }), mime.includes('ogg') ? 'audio.ogg' : 'audio.webm');
      const res = await fetch(`${API_BASE}/api/v1/chat/transcribe`, {
        method: 'POST', headers: { Authorization: `Bearer ${getToken() || ''}` }, body: fd,
      });
      if (res.ok) {
        const { text } = (await res.json()) as { text: string };
        if (cvsRef.current !== 'processing') return; // closed while transcribing
        setSttError(false);
        const trimmed = text?.trim();
        if (trimmed) { setC('waiting'); onTranscript(trimmed); return; }
      } else setSttError(true);
    } catch { setSttError(true); }
    if (cvsRef.current === 'processing') setC('ready'); // empty / error → keep listening
  }, [onTranscript]);

  /* ── VAD loop ───────────────────────────────────────────────────────────── */
  const startVAD = useCallback(() => {
    const analyser = analyserRef.current;
    const stream   = streamRef.current;
    const ctx      = ctxRef.current;
    if (!analyser || !stream || !ctx) return;

    const mime  = bestMime();
    const freq  = new Uint8Array(analyser.frequencyBinCount);
    const binHz = ctx.sampleRate / analyser.fftSize;
    const bin   = (hz: number) => Math.min(freq.length, Math.round(hz / binHz));
    const [lo, hi, hLo, hHi] = [bin(250), bin(3400), bin(4500), bin(9000)];
    const mean  = (a: number, b: number) => { let s = 0; for (let k = a; k < b; k++) s += freq[k]; return s / Math.max(1, b - a); };

    let mr: MediaRecorder | null = null;
    let takeChunks: Blob[] = [];
    let candidate = false;           // recording, but not yet confirmed as speech
    let onsetMs = 0, gapMs = 0, voicedMs = 0, interruptMs = 0;
    let last = performance.now();

    const drop = () => {
      clearSil();
      if (mr) { try { mr.stop(); } catch { /* */ } }
      mr = null; mrRef.current = null; takeChunks = []; candidate = false;
    };

    const finalize = () => {
      clearSil();
      const rec = mr, chunks = takeChunks;
      mr = null; mrRef.current = null; takeChunks = [];
      setC('processing');
      setBars(Array(BAR_COUNT).fill(0));
      // Wait for the recorder's last slice before uploading, so the end of the sentence isn't cut.
      if (rec && rec.state !== 'inactive') { rec.onstop = () => transcribeAndSend(chunks, mime); rec.stop(); }
      else transcribeAndSend(chunks, mime);
    };

    const loop = () => {
      const state = cvsRef.current;
      if (state === 'processing' || state === 'waiting' || state === 'idle') return;
      const now = performance.now();
      const dt = Math.min(100, now - last);
      last = now;

      if (mutedRef.current) {
        if (mr) { drop(); if (state === 'listening') setC('ready'); }
        setBars(b => (b.some(v => v) ? Array(BAR_COUNT).fill(0) : b));
        animRef.current = requestAnimationFrame(loop);
        return;
      }

      analyser.getByteFrequencyData(freq);
      const level = mean(lo, hi);
      const voiceShaped = level - mean(hLo, hHi) > SPECTRAL_MARGIN;
      if (floorRef.current < 0) floorRef.current = level;
      const floor = floorRef.current;
      const startOK = voiceShaped && level > Math.max(BASE_START, floor + START_MARGIN);
      const keepOK  = voiceShaped && level > Math.max(BASE_START - 6, floor + KEEP_MARGIN);

      setBars(Array.from({ length: BAR_COUNT }, (_, i) => freq[lo + Math.floor((i / BAR_COUNT) * (hi - lo))] / 255));

      /* ── Aria talking (or about to): only a clear, held voice interrupts ── */
      if (state === 'aria' || state === 'preparing') {
        interruptMs = startOK && level > floor + INTERRUPT_MARGIN ? interruptMs + dt : Math.max(0, interruptMs - dt);
        if (interruptMs >= INTERRUPT_MS) {
          setC('ready');            // before stopSpeaking so speakAria's done() is a no-op
          stopSpeaking();
          return;                   // the [cvs] effect restarts the loop for 'ready'
        }
        animRef.current = requestAnimationFrame(loop);
        return;
      }

      /* ── keep learning the room while nobody's talking ── */
      if (state === 'ready' && !candidate && !startOK) {
        floorRef.current += (level - floor) * (level < floor ? 0.1 : 0.02);
      }

      if (state === 'ready') {
        if (candidate) {
          if (keepOK) { onsetMs += dt; gapMs = 0; } else gapMs += dt;
          if (gapMs > ONSET_GAP_MS) drop();                       // a click/tap, not speech
          else if (onsetMs >= ONSET_MS) { candidate = false; voicedMs = onsetMs; setC('listening'); }
        } else if (startOK) {
          // Start recording right away so the first syllable is kept; confirm it's speech after.
          const buf: Blob[] = [];
          takeChunks = buf;
          try { mr = new MediaRecorder(stream, { mimeType: mime }); } catch { mr = new MediaRecorder(stream); }
          mr.ondataavailable = e => { if (e.data.size > 0) buf.push(e.data); };
          mr.start(80);
          mrRef.current = mr;
          candidate = true; onsetMs = dt; gapMs = 0;
        }
      } else if (state === 'listening') {
        if (keepOK) { voicedMs += dt; clearSil(); }
        else if (!silTimerRef.current) {
          silTimerRef.current = setTimeout(() => {
            silTimerRef.current = null;
            if (voicedMs < MIN_VOICED_MS) { drop(); setC('ready'); } else finalize();
          }, SILENCE_MS);
        }
      }

      animRef.current = requestAnimationFrame(loop);
    };

    cancelAnimationFrame(animRef.current);
    animRef.current = requestAnimationFrame(loop);
  }, [transcribeAndSend]);

  useEffect(() => { startVADRef.current = startVAD; }, [startVAD]);

  /* ── (re)start the loop for listening and for interrupt detection ─────── */
  useEffect(() => {
    if (cvs !== 'ready' && cvs !== 'aria' && cvs !== 'preparing') return;
    if (!analyserRef.current || !streamRef.current) return;
    startVADRef.current?.();
  }, [cvs]);

  /* ── never strand the user on "thinking" if no reply ever arrives ──────── */
  useEffect(() => {
    if (cvs !== 'waiting') return;
    const t = setTimeout(() => { if (cvsRef.current === 'waiting') setC('ready'); }, WAIT_TIMEOUT_MS);
    return () => clearTimeout(t);
  }, [cvs]);

  /* ── rotating thinking phrase ───────────────────────────────────────────── */
  useEffect(() => {
    const list = PHRASES[cvs];
    if (!list) return;
    let cur = pick(list);
    setPhrase(cur);
    const t = setInterval(() => { cur = pick(list, cur); setPhrase(cur); }, 2600);
    return () => clearInterval(t);
  }, [cvs]);

  /* ── handle Aria's reply: speak it ─────────────────────────────────────── */
  useEffect(() => {
    if (!ariaReply || cvsRef.current === 'idle') return;
    if (ariaReply.id === lastAriaIdRef.current) return;
    lastAriaIdRef.current = ariaReply.id;
    if (cvsRef.current === 'waiting' || cvsRef.current === 'aria' || cvsRef.current === 'preparing') {
      setC('preparing');
      speakAria(ariaReply.text, ariaReply.mood);
    }
  }, [ariaReply, speakAria]);

  const toggleMute = useCallback(() => {
    const m = !mutedRef.current;
    mutedRef.current = m;
    setMuted(m);
    // A disabled track sends silence: nothing reaches the recorder while muted.
    streamRef.current?.getAudioTracks().forEach(t => { t.enabled = !m; });
  }, []);

  const close = useCallback(() => {
    stopAll();
    setC('idle');
  }, [stopAll]);

  /* ── keyboard: Esc ends, M mutes ────────────────────────────────────────── */
  useEffect(() => {
    if (cvs === 'idle') return;
    const h = (e: KeyboardEvent) => {
      if (e.key === 'Escape') close();
      else if ((e.key === 'm' || e.key === 'M') && !e.metaKey && !e.ctrlKey && !e.altKey) toggleMute();
    };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, [cvs, close, toggleMute]);

  useEffect(() => () => stopAll(), [stopAll]);

  /* ── open: request mic, start AudioContext ─────────────────────────────── */
  const open = useCallback(async () => {
    if (disabled) return;
    setTtsError(false);
    mutedRef.current = false; setMuted(false);
    floorRef.current = -1;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      streamRef.current = stream;
      const ctx      = new AudioContext();
      ctxRef.current = ctx;
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 1024;
      analyser.smoothingTimeConstant = 0.6;
      ctx.createMediaStreamSource(stream).connect(analyser);
      analyserRef.current = analyser;
      setC('ready');
    } catch (e: unknown) {
      const msg = (e instanceof Error ? e.message : '').toLowerCase();
      alert(
        msg.includes('denied') || msg.includes('permission')
          ? 'Voice needs your microphone. Allow it for this site in your browser settings, then try again. You can keep typing meanwhile.'
          : 'The microphone could not be opened. You can keep typing instead.',
      );
    }
  }, [disabled]);

  if (!supported) return null;

  /* ── IDLE: just a mic button in the composer ─────────────────────────────── */
  if (cvs === 'idle') {
    return (
      <button
        type="button"
        onClick={open}
        disabled={disabled}
        title="Voice conversation"
        aria-label="Start voice conversation with Aria"
        className={[
          'flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-full transition-all duration-150',
          'border border-line bg-surface text-muted hover:border-primary hover:text-primary',
          disabled ? 'cursor-not-allowed opacity-50' : 'cursor-pointer',
        ].join(' ')}
      >
        <MicIcon className="h-[18px] w-[18px]" />
      </button>
    );
  }

  /* ── ACTIVE: full-screen overlay in the app's own theme ─────────────────── */
  const amp      = bars.reduce((s, v) => s + v, 0) / bars.length;
  const thinking = THINKING.includes(cvs);
  const hearing  = cvs === 'listening';
  // Theme tokens: primary for listening/speaking, mind (the app's "thinking" accent) while Aria thinks.
  const tone = thinking ? '--mind' : '--primary';
  const c = (a: number) => `rgb(var(${tone}) / ${a})`;

  const title =
    muted && !thinking && cvs !== 'aria' ? 'You’re muted'
    : cvs === 'ready' ? 'I’m listening'
    : cvs === 'listening' ? 'Listening…'
    : cvs === 'aria' ? 'Aria is speaking'
    : phrase;

  const hint =
    muted ? 'Aria can’t hear you · press M or the mic to unmute'
    : cvs === 'aria' || cvs === 'preparing' ? 'Just start talking to interrupt'
    : cvs === 'ready' || cvs === 'listening' ? 'Take your time · pause when you’re done'
    : '';

  return (
    <div
      className="fixed inset-0 z-50 flex select-none flex-col items-center justify-between bg-canvas/95 text-ink backdrop-blur-xl"
      role="dialog"
      aria-modal="true"
      aria-label="Voice conversation with Aria"
    >
      {/* soft state-coloured glow behind everything */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 transition-[background] duration-700"
        style={{ background: `radial-gradient(60% 45% at 50% 45%, ${c(cvs === 'ready' ? 0.08 : 0.16)}, transparent 70%)` }}
      />

      {banner && <div className="absolute inset-x-4 top-20 z-10 mx-auto max-w-2xl">{banner}</div>}

      {/* ── Top bar ── */}
      <div className="relative flex w-full max-w-3xl items-center justify-between px-5 pt-6 sm:px-8">
        <div className="flex items-center gap-2.5">
          <span
            className={`h-2 w-2 rounded-full ${thinking ? 'animate-thinking' : ''}`}
            style={{ backgroundColor: muted ? 'rgb(var(--muted))' : c(1), boxShadow: `0 0 10px ${c(0.7)}` }}
          />
          <span className="font-display text-[15px] font-semibold tracking-tight">Aria</span>
          <span className="text-[13px] text-muted">· voice</span>
        </div>
        <button
          onClick={close}
          className="rounded-full p-2 text-muted transition-colors hover:bg-ink/5 hover:text-ink focus:outline-none focus-visible:shadow-focus"
          aria-label="Close voice mode"
        >
          <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
            <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
          </svg>
        </button>
      </div>

      {/* ── Center: orb + activity + label ── */}
      <div className="relative flex flex-col items-center gap-9 px-4">
        <div className="relative flex h-60 w-60 items-center justify-center">
          {/* halo rings */}
          {[1, 0.72].map((s, i) => (
            <span
              key={i}
              aria-hidden
              className={`absolute rounded-full ${cvs === 'ready' || cvs === 'aria' ? 'animate-breathe' : ''}`}
              style={{
                width: `${(s * 100) + amp * 14}%`, height: `${(s * 100) + amp * 14}%`,
                border: `1px solid ${c(hearing ? 0.35 - i * 0.1 : 0.18 - i * 0.05)}`,
                animationDelay: `${i * 1.2}s`,
                transition: 'width 90ms ease, height 90ms ease, border-color 400ms ease',
              }}
            />
          ))}

          {/* thinking: a slowly turning dashed "doodle" ring */}
          {thinking && (
            <span
              aria-hidden
              className="absolute h-[86%] w-[86%] animate-spin-slow rounded-full"
              style={{ border: `2px dashed ${c(0.35)}` }}
            />
          )}

          {/* the orb */}
          <div
            className={`relative z-10 flex h-32 w-32 items-center justify-center ${thinking ? 'animate-morph' : 'rounded-full'}`}
            style={{
              background: cvs === 'ready'
                ? 'rgb(var(--surface))'
                : `radial-gradient(circle at 35% 30%, ${c(0.55)}, ${c(1)} 70%)`,
              border: cvs === 'ready' ? `2px solid ${c(0.45)}` : 'none',
              transform: `scale(${1 + (hearing ? amp * 0.22 : 0)})`,
              boxShadow: `0 0 ${30 + amp * 80}px ${c(hearing ? 0.35 + amp * 0.4 : 0.25)}, 0 12px 30px -12px rgb(var(--scrim) / 0.35)`,
              transition: 'transform 90ms ease, background 500ms ease, box-shadow 200ms ease',
            }}
          >
            {thinking ? (
              <TypingDotsOnOrb />
            ) : cvs === 'aria' ? (
              <SpeakingBars />
            ) : muted ? (
              <MicOffIcon className="h-9 w-9 text-muted" />
            ) : (
              <MicIcon className={`h-9 w-9 ${cvs === 'ready' ? 'text-primary' : 'text-on-primary'}`} />
            )}
          </div>
        </div>

        {/* live mic level (only while it's the user's turn) */}
        <div className={`flex h-10 items-center gap-[3px] transition-opacity duration-300 ${cvs === 'ready' || hearing ? 'opacity-100' : 'opacity-0'}`} aria-hidden>
          {bars.map((h, i) => (
            <span
              key={i}
              className="w-[3px] rounded-full"
              style={{
                height: `${Math.max(4, (cvs === 'ready' || hearing) && !muted ? h * 38 + 4 : 4)}px`,
                backgroundColor: c(hearing ? 0.9 : 0.35),
                transition: 'height 60ms ease, background-color 300ms ease',
              }}
            />
          ))}
        </div>

        {/* state label — thinking phrases fade in each time they change */}
        <div className="flex min-h-[64px] flex-col items-center gap-2 text-center" aria-live="polite">
          <p key={title} className="flex animate-fadein items-center gap-2 font-display text-[22px] font-medium tracking-tight">
            {title}
            {thinking && <TypingThread label="Aria is thinking" />}
          </p>
          {hint && <p className="text-[13px] text-muted">{hint}</p>}
        </div>

        {sttError && (
          <p role="status" className="max-w-sm rounded-xl bg-warm-soft px-4 py-2 text-center text-[13px] text-warm-deep">
            I couldn&apos;t catch that. Try once more, or close voice and type instead.
          </p>
        )}
        {ttsError && (
          <p className="max-w-sm rounded-xl bg-warm-soft px-4 py-2 text-center text-[12px] text-warm-deep">
            Voice reply unavailable — your browser is blocking audio. Aria will still reply in text.
          </p>
        )}
      </div>

      {/* ── Bottom controls: mute + end ── */}
      <div className="relative flex items-center gap-5 pb-10 sm:pb-12">
        <button
          onClick={toggleMute}
          aria-pressed={muted}
          aria-label={muted ? 'Unmute microphone' : 'Mute microphone'}
          title={muted ? 'Unmute (M)' : 'Mute (M)'}
          className={[
            'flex h-14 w-14 items-center justify-center rounded-full border shadow-card transition-all duration-200 focus:outline-none focus-visible:shadow-focus',
            muted
              ? 'border-signal/40 bg-signal-soft text-signal'
              : 'border-line bg-surface text-ink hover:border-primary hover:text-primary',
          ].join(' ')}
        >
          {muted ? <MicOffIcon className="h-6 w-6" /> : <MicIcon className="h-6 w-6" />}
        </button>
        <button
          onClick={close}
          aria-label="End voice conversation"
          title="End (Esc)"
          className="flex h-14 items-center gap-2 rounded-full bg-signal px-6 text-[14px] font-semibold text-canvas shadow-card transition-all duration-200 hover:brightness-110 focus:outline-none focus-visible:shadow-focus"
        >
          <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
            <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
          </svg>
          End
        </button>
      </div>
    </div>
  );
}

/* ── Bits ──────────────────────────────────────────────────────────────────── */
function TypingDotsOnOrb() {
  return (
    <span className="inline-flex items-end gap-1.5">
      {[0, 1, 2].map(i => (
        <span key={i} className="h-2.5 w-2.5 animate-dot rounded-full bg-white/90" style={{ animationDelay: `${i * 160}ms` }} />
      ))}
    </span>
  );
}

function SpeakingBars() {
  // Aria's audio isn't routed through the analyser, so this is a calm, steady "talking" motion.
  return (
    <span className="flex h-10 items-center gap-1.5">
      {[0.55, 0.9, 1, 0.8, 0.5].map((h, i) => (
        <span
          key={i}
          className="w-1.5 animate-thinking rounded-full bg-white/90"
          style={{ height: `${h * 100}%`, animationDelay: `${i * 140}ms`, animationDuration: '0.9s' }}
        />
      ))}
    </span>
  );
}

function MicIcon({ className = 'h-5 w-5' }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z" fill="currentColor" stroke="none" />
      <path d="M19 10a7 7 0 0 1-14 0" />
      <line x1="12" y1="17" x2="12" y2="22" />
      <line x1="8" y1="22" x2="16" y2="22" />
    </svg>
  );
}

function MicOffIcon({ className = 'h-5 w-5' }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <line x1="2" y1="2" x2="22" y2="22" />
      <path d="M18.9 13.4A7 7 0 0 0 19 12v-2" />
      <path d="M5 10v2a7 7 0 0 0 12 5" />
      <path d="M15 9.3V5a3 3 0 0 0-5.7-1.3" />
      <path d="M9 9v3a3 3 0 0 0 5.1 2.1" />
      <line x1="12" y1="19" x2="12" y2="22" />
    </svg>
  );
}
