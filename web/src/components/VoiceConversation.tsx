/**
 * VoiceConversation — Claude/ChatGPT-style continuous voice mode.
 *
 * Flow:  ready → [user speaks] → listening → [silence 0.75s] → processing
 *     → [Groq Whisper] → waiting → [Aria replies] → aria (TTS)
 *     → [TTS ends | user interrupts] → ready  (loops)
 *
 * Works in Chrome, Edge, Firefox, Brave (Brave needs Standard shields for TTS).
 * Uses MediaRecorder + amplitude-based VAD — no SpeechRecognition API, so Brave-safe.
 * echoCancellation: true prevents TTS output from re-triggering VAD.
 */
import { ReactNode, useCallback, useEffect, useRef, useState } from 'react';
import { Spinner } from './ui';
import { getToken } from '../lib/api';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

/* ── VAD constants ─────────────────────────────────────────────────────────── */
// Amplitude is measured ONLY over the speech-band bins (300-3400 Hz) — not the
// full spectrum — so background hum, fan noise, and keyboard clicks (which live
// in sub-bass and ultra-high bins) don't falsely trigger recording.
const SPEAK_THRESHOLD   = 22;    // 0–255 mean amplitude in speech-band to start recording
const INTERRUPT_THRESH  = 30;    // interrupt Aria mid-TTS (must be clear speech, not echo)
const SILENCE_MS        = 900;   // pause this long → stop + transcribe
const MIN_SPEECH_MS     = 500;   // shorter than this = noise burst, discard
const BAR_COUNT         = 36;

/* ── State machine ─────────────────────────────────────────────────────────── */
type CVS = 'idle' | 'ready' | 'listening' | 'processing' | 'waiting' | 'aria';

const LABEL: Record<CVS, string> = {
  idle:       '',
  ready:      'Listening…',
  listening:  'Listening…',
  processing: 'Transcribing…',
  waiting:    'Aria is thinking…',
  aria:       'Aria',
};

/* ── Props ─────────────────────────────────────────────────────────────────── */
export interface AriaReply { text: string; id: string }

interface Props {
  onTranscript: (text: string) => void;
  ariaReply: AriaReply | null;   // parent sets this when Aria sends a new message
  disabled?: boolean;
  banner?: ReactNode;            // shown over the voice overlay (e.g. crisis hotlines)
}

const WAIT_TIMEOUT_MS = 90_000;  // no reply this long → back to listening

/* ── Helper ─────────────────────────────────────────────────────────────────── */
function bestMime(): string {
  for (const t of ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4']) {
    if (typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported(t)) return t;
  }
  return 'audio/webm';
}

/* ── Component ─────────────────────────────────────────────────────────────── */
export function VoiceConversation({ onTranscript, ariaReply, disabled, banner }: Props) {
  const [cvs, setCvs]         = useState<CVS>('idle');
  const [bars, setBars]       = useState<number[]>(Array(BAR_COUNT).fill(0));
  const [ttsError, setTtsError] = useState(false);
  const [supported, setSupported] = useState(false);

  /* stable refs — don't need re-renders */
  const cvsRef         = useRef<CVS>('idle');
  const streamRef      = useRef<MediaStream | null>(null);
  const ctxRef         = useRef<AudioContext | null>(null);
  const analyserRef    = useRef<AnalyserNode | null>(null);
  const animRef        = useRef<number>(0);
  const mrRef          = useRef<MediaRecorder | null>(null);
  const chunksRef      = useRef<Blob[]>([]);
  const silTimerRef    = useRef<ReturnType<typeof setTimeout> | null>(null);
  const speechStartRef = useRef<number>(0);
  const lastAriaIdRef  = useRef<string | null>(null);
  const startVADRef    = useRef<(() => void) | null>(null); // avoid circular deps

  const setC = (s: CVS) => { setCvs(s); cvsRef.current = s; };

  /* ── browser support check ──────────────────────────────────────────────── */
  useEffect(() => {
    setSupported(
      typeof navigator !== 'undefined' &&
      !!navigator.mediaDevices?.getUserMedia &&
      typeof MediaRecorder !== 'undefined' &&
      typeof AudioContext !== 'undefined',
    );
  }, []);

  /* ── silence timer helpers ──────────────────────────────────────────────── */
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
    if (typeof window !== 'undefined') window.speechSynthesis?.cancel();
    chunksRef.current = [];
    setBars(Array(BAR_COUNT).fill(0));
  }, []);

  /* ── TTS: speak Aria's reply ────────────────────────────────────────────── */
  const speakAria = useCallback((text: string) => {
    if (typeof window === 'undefined' || !window.speechSynthesis) {
      setTtsError(true);
      setC('ready');
      return;
    }
    window.speechSynthesis.cancel();

    const clean = text.replace(/[#*`_~\[\]>]/g, '').replace(/\n+/g, ' ').slice(0, 2500);
    const u = new SpeechSynthesisUtterance(clean);
    u.rate  = 1.1;
    u.pitch = 1.0;

    // Guard: only transition to 'ready' if still in 'aria'.
    // The interrupt handler may have already called setC('ready') before onend fires.
    const done = () => {
      if (cvsRef.current === 'aria') setC('ready');
    };
    u.onend   = done;
    u.onerror = (e) => {
      if (e.error !== 'interrupted') setTtsError(true);
      done();
    };

    // In Brave (and some Chrome profiles), getVoices() returns [] on the first call.
    // Calling speak() immediately causes a silent failure. Wait for voices to load.
    let spoken = false;
    const doSpeak = () => {
      if (spoken) return;
      spoken = true;
      window.speechSynthesis.speak(u);
    };

    const voices = window.speechSynthesis.getVoices();
    if (voices.length > 0) {
      doSpeak();
    } else {
      window.speechSynthesis.addEventListener('voiceschanged', doSpeak, { once: true });
      // Fallback: try anyway after 600ms even if voiceschanged never fires.
      setTimeout(doSpeak, 600);
    }
  }, []);

  /* ── transcription → send ───────────────────────────────────────────────── */
  const transcribeAndSend = useCallback(async (chunks: Blob[], mime: string) => {
    setC('processing');
    cancelAnimationFrame(animRef.current);
    setBars(Array(BAR_COUNT).fill(0));
    try {
      const blob = new Blob(chunks, { type: mime });
      const fd   = new FormData();
      fd.append('file', blob, mime.includes('ogg') ? 'audio.ogg' : 'audio.webm');
      const res = await fetch(`${API_BASE}/api/v1/chat/transcribe`, {
        method:  'POST',
        headers: { Authorization: `Bearer ${getToken() || ''}` },
        body:    fd,
      });
      if (res.ok) {
        const { text } = (await res.json()) as { text: string };
        if (cvsRef.current !== 'processing') return; // closed while transcribing
        const trimmed = text?.trim();
        if (trimmed) {
          setC('waiting');
          onTranscript(trimmed);
          return;
        }
      }
    } catch { /* network error — fall through to ready */ }
    if (cvsRef.current !== 'processing') return;
    setC('ready'); // empty / error → keep listening
  }, [onTranscript]);

  /* ── VAD animation loop ─────────────────────────────────────────────────── */
  const startVAD = useCallback(() => {
    const analyser = analyserRef.current;
    const stream   = streamRef.current;
    if (!analyser || !stream) return;

    const mime  = bestMime();
    const freq  = new Uint8Array(analyser.frequencyBinCount);
    let   mr: MediaRecorder | null  = null;
    let   localChunks: Blob[]       = [];

    const finalize = () => {
      clearSil();
      const saved = [...localChunks];
      localChunks = [];
      if (mr) { try { mr.stop(); } catch { /* */ } mr = null; mrRef.current = null; }
      chunksRef.current = [];
      transcribeAndSend(saved, mime);
    };

    const loop = () => {
      const state = cvsRef.current;
      if (state === 'processing' || state === 'waiting' || state === 'idle') return;

      analyser.getByteFrequencyData(freq);
      // Focus on the speech-frequency band (~300–3400 Hz) instead of the full spectrum.
      // With fftSize=512 → frequencyBinCount=256, each bin ≈ 86 Hz at 44100 Hz.
      // Bins 0-3 are sub-bass rumble (fans, AC). Bins 40+ are hiss / high-freq noise.
      // Using bins 4-39 keeps us squarely in the human-voice range.
      const speechStart = 4;
      const speechEnd   = Math.min(40, Math.floor(freq.length * 0.16));
      let speechSum = 0;
      for (let k = speechStart; k < speechEnd; k++) speechSum += freq[k];
      const avg = speechSum / (speechEnd - speechStart);

      setBars(
        Array.from({ length: BAR_COUNT }, (_, i) => {
          const idx = Math.floor((i / BAR_COUNT) * freq.length * 0.72);
          return freq[idx] / 255;
        }),
      );

      /* ── interrupt Aria mid-TTS ── */
      if (state === 'aria') {
        if (avg > INTERRUPT_THRESH) {
          // Cancel TTS first (this fires speakAria's onerror with 'interrupted').
          // We set cvsRef to 'ready' immediately so speakAria's done() guard skips double-set.
          setC('ready');            // cvsRef = 'ready' synchronously before cancel fires callbacks
          window.speechSynthesis?.cancel();
          cancelAnimationFrame(animRef.current);
          mr = null; localChunks = [];
          // useEffect([cvs]) will restart VAD for the new 'ready' cycle
          return;
        }
        animRef.current = requestAnimationFrame(loop);
        return;
      }

      /* ── ready / listening ── */
      const speaking = avg > SPEAK_THRESHOLD;

      if (speaking) {
        clearSil();
        if (state === 'ready') {
          // Start MediaRecorder
          localChunks = [];
          try {
            mr = new MediaRecorder(stream, { mimeType: mime });
          } catch {
            mr = new MediaRecorder(stream);
          }
          mr.ondataavailable = (e) => { if (e.data.size > 0) localChunks.push(e.data); };
          mr.start(80);
          mrRef.current     = mr;
          speechStartRef.current = Date.now();
          setC('listening');
        }
      } else {
        // Silence
        if (state === 'listening' && !silTimerRef.current) {
          const spokenMs = Date.now() - speechStartRef.current;
          silTimerRef.current = setTimeout(() => {
            silTimerRef.current = null;
            if (spokenMs < MIN_SPEECH_MS) {
              // Too short — noise, discard
              if (mr) { try { mr.stop(); } catch { /* */ } mr = null; mrRef.current = null; }
              localChunks = [];
              setC('ready');
            } else {
              finalize();
            }
          }, SILENCE_MS);
        }
      }

      animRef.current = requestAnimationFrame(loop);
    };

    cancelAnimationFrame(animRef.current);
    animRef.current = requestAnimationFrame(loop);
  }, [transcribeAndSend]);

  // Keep startVAD accessible from effects without dependency chains
  useEffect(() => { startVADRef.current = startVAD; }, [startVAD]);

  /* ── restart VAD on 'ready' (listen cycle) AND 'aria' (interrupt detection) ── */
  useEffect(() => {
    if (cvs !== 'ready' && cvs !== 'aria') return;
    if (!analyserRef.current || !streamRef.current) return;
    startVADRef.current?.();
  }, [cvs]);

  /* ── never strand the user on "thinking" if no reply ever arrives ──────── */
  useEffect(() => {
    if (cvs !== 'waiting') return;
    const t = setTimeout(() => { if (cvsRef.current === 'waiting') setC('ready'); }, WAIT_TIMEOUT_MS);
    return () => clearTimeout(t);
  }, [cvs]);

  /* ── handle Aria's reply: speak it ─────────────────────────────────────── */
  useEffect(() => {
    if (!ariaReply || cvsRef.current === 'idle') return;
    if (ariaReply.id === lastAriaIdRef.current) return;
    lastAriaIdRef.current = ariaReply.id;
    if (cvsRef.current === 'waiting' || cvsRef.current === 'aria') {
      setC('aria');
      speakAria(ariaReply.text);
    }
  }, [ariaReply, speakAria]);

  /* ── Escape to close ────────────────────────────────────────────────────── */
  useEffect(() => {
    if (cvs === 'idle') return;
    const h = (e: KeyboardEvent) => { if (e.key === 'Escape') close(); };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  });

  /* ── cleanup on unmount ─────────────────────────────────────────────────── */
  useEffect(() => () => stopAll(), [stopAll]);

  /* ── open: request mic, start AudioContext ─────────────────────────────── */
  const open = useCallback(async () => {
    if (disabled) return;
    setTtsError(false);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation:  true,   // prevents TTS playback from re-triggering VAD
          noiseSuppression:  true,
          autoGainControl:   true,
        },
      });
      streamRef.current = stream;
      const ctx      = new AudioContext();
      ctxRef.current = ctx;
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 512;  // 256 bins → finer frequency resolution, better speech/noise separation
      ctx.createMediaStreamSource(stream).connect(analyser);
      analyserRef.current = analyser;
      setC('ready'); // triggers the 'ready' useEffect → startVAD
    } catch (e: unknown) {
      const msg = (e instanceof Error ? e.message : '').toLowerCase();
      alert(
        msg.includes('denied') || msg.includes('permission')
          ? 'Microphone access denied — allow mic in browser settings and try again.'
          : 'Could not open microphone.',
      );
    }
  }, [disabled]);

  const close = useCallback(() => {
    stopAll();
    setC('idle');
  }, [stopAll]);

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

  /* ── ACTIVE: full-screen overlay ─────────────────────────────────────────── */
  const amp = bars.reduce((s, v) => s + v, 0) / bars.length;

  const orbColor = {
    ready:      'radial-gradient(circle at 38% 36%, #94a3b8, #475569)',
    listening:  'radial-gradient(circle at 38% 36%, #6ee7b7, #059669)',
    processing: 'radial-gradient(circle at 38% 36%, #93c5fd, #2563eb)',
    waiting:    'radial-gradient(circle at 38% 36%, #93c5fd, #2563eb)',
    aria:       'radial-gradient(circle at 38% 36%, #c4b5fd, #7c3aed)',
    idle:       '',
  }[cvs];

  const orbGlow = {
    ready:      `rgba(148,163,184,${0.1 + amp * 0.2})`,
    listening:  `rgba(16,185,129,${0.3 + amp * 0.4})`,
    processing: `rgba(37,99,235,0.2)`,
    waiting:    `rgba(37,99,235,0.2)`,
    aria:       `rgba(124,58,237,${0.35 + amp * 0.3})`,
    idle:       'transparent',
  }[cvs];

  const barColor = cvs === 'aria' ? 'rgba(196,181,253,0.85)' : cvs === 'listening' ? 'rgba(110,231,183,0.85)' : 'rgba(255,255,255,0.6)';

  return (
    <div
      className="fixed inset-0 z-50 flex select-none flex-col items-center justify-between"
      style={{ background: 'rgba(4,4,8,0.93)', backdropFilter: 'blur(22px)', WebkitBackdropFilter: 'blur(22px)' }}
      role="dialog"
      aria-modal="true"
      aria-label="Voice conversation with Aria"
    >
      {banner && <div className="absolute inset-x-4 top-20 z-10 mx-auto max-w-2xl">{banner}</div>}
      {/* ── Top bar ── */}
      <div className="flex w-full items-center justify-between px-6 pt-8">
        <div className="flex items-center gap-2.5">
          <span
            className="h-2 w-2 rounded-full"
            style={{
              backgroundColor: cvs === 'aria' ? '#a78bfa' : cvs === 'listening' ? '#34d399' : '#64748b',
              boxShadow: `0 0 8px ${cvs === 'aria' ? '#a78bfa' : cvs === 'listening' ? '#34d399' : 'transparent'}`,
            }}
          />
          <span className="text-[13px] font-medium text-white/50">Aria Voice</span>
        </div>
        <button
          onClick={close}
          className="rounded-full p-2 text-white/35 transition-colors hover:text-white/70 focus:outline-none"
          aria-label="Close voice mode"
        >
          <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
          </svg>
        </button>
      </div>

      {/* ── Center: orb + waveform + label ── */}
      <div className="flex flex-col items-center gap-10">
        {/* Concentric rings */}
        <div className="relative flex items-center justify-center">
          {[210, 155, 108].map((base, i) => (
            <span
              key={i}
              className="absolute rounded-full"
              style={{
                width:  `${base + amp * 38}px`,
                height: `${base + amp * 38}px`,
                border: `1px solid ${
                  cvs === 'aria' ? `rgba(167,139,250,${0.11 - i * 0.025})`
                  : cvs === 'listening' ? `rgba(52,211,153,${0.12 - i * 0.03})`
                  : `rgba(255,255,255,${0.055 - i * 0.012})`
                }`,
                transition: 'width 0.07s ease, height 0.07s ease, border-color 0.4s ease',
              }}
            />
          ))}

          {/* Orb */}
          <div
            className="relative z-10 flex h-28 w-28 items-center justify-center rounded-full"
            style={{
              background: orbColor,
              transform:  `scale(${1 + amp * 0.18})`,
              boxShadow:  `0 0 ${32 + amp * 70}px ${orbGlow}, 0 0 0 2px rgba(255,255,255,0.04)`,
              transition: 'transform 0.07s ease, background 0.4s ease',
            }}
          >
            {(cvs === 'processing' || cvs === 'waiting') ? (
              <Spinner className="!h-9 !w-9 !border-white/25 !border-t-white" />
            ) : cvs === 'aria' ? (
              <AriaSpeakIcon />
            ) : (
              <MicIcon className="h-8 w-8 text-white/80" />
            )}
          </div>
        </div>

        {/* Waveform bars */}
        <div className="flex h-12 items-end gap-[2.5px]">
          {bars.map((h, i) => (
            <div
              key={i}
              className="w-[2.5px] rounded-full"
              style={{
                height:          `${Math.max(3, h * 42 + 3)}px`,
                backgroundColor: barColor,
                opacity:         Math.max(0.12, h * 0.88 + 0.12),
                transition:      'height 0.05s ease, opacity 0.05s ease',
              }}
            />
          ))}
        </div>

        {/* State label */}
        <p className="text-[18px] font-light tracking-wide text-white/75" style={{ transition: 'opacity 0.2s' }}>
          {LABEL[cvs]}
        </p>

        {/* TTS not supported notice */}
        {ttsError && (
          <p className="rounded-lg bg-amber-500/15 px-4 py-2 text-[12px] text-amber-300">
            Voice reply unavailable — your browser is blocking audio output.{' '}
            <span className="opacity-70">Aria will still reply in text. Try Chrome or Edge for full voice mode.</span>
          </p>
        )}
      </div>

      {/* ── Bottom hints ── */}
      <div className="flex flex-col items-center gap-2 pb-12">
        {cvs === 'aria' && (
          <p className="text-[11px] uppercase tracking-widest text-white/22">Speak to interrupt</p>
        )}
        {(cvs === 'ready' || cvs === 'listening') && (
          <p className="text-[11px] uppercase tracking-widest text-white/22">
            Pause to send &nbsp;·&nbsp; Esc or ✕ to end
          </p>
        )}
      </div>
    </div>
  );
}

/* ── Icons ─────────────────────────────────────────────────────────────────── */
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

function AriaSpeakIcon() {
  return (
    <svg className="h-8 w-8 text-white/90" viewBox="0 0 24 24" fill="currentColor">
      <path d="M9 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3z" />
      <path d="M5 10a4 4 0 0 0 8 0" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
      <path d="M9 14v3" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
      <path d="M6 17h6" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
      {/* Sound waves */}
      <path d="M17 8c1.1 1 1.8 2.4 1.8 4s-.7 3-1.8 4" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" opacity="0.9"/>
      <path d="M19.5 6c1.8 1.7 3 4.1 3 6.8s-1.2 5.1-3 6.8" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" opacity="0.5"/>
    </svg>
  );
}
