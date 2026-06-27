import { useCallback, useEffect, useRef, useState } from 'react';
import { Spinner } from './ui';
import { getToken } from '../lib/api';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
const BAR_COUNT = 28;

function bestMimeType(): string {
  for (const t of ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4']) {
    if (typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported(t)) return t;
  }
  return 'audio/webm';
}

type VS = 'idle' | 'recording' | 'processing' | 'transcript';

interface Props {
  onTranscript: (text: string) => void;
  disabled?: boolean;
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

export function VoiceInput({ onTranscript, disabled }: Props) {
  const [vs, setVs] = useState<VS>('idle');
  const [bars, setBars] = useState<number[]>(Array(BAR_COUNT).fill(0));
  const [error, setError] = useState('');
  const [transcript, setTranscript] = useState('');
  const [supported, setSupported] = useState(false);

  const mrRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const animRef = useRef<number>(0);
  const streamRef = useRef<MediaStream | null>(null);
  const ctxRef = useRef<AudioContext | null>(null);
  const cancelledRef = useRef(false);

  useEffect(() => {
    setSupported(
      typeof navigator !== 'undefined' &&
        !!navigator.mediaDevices &&
        typeof MediaRecorder !== 'undefined',
    );
  }, []);

  const cleanup = useCallback(() => {
    cancelAnimationFrame(animRef.current);
    streamRef.current?.getTracks().forEach(t => t.stop());
    streamRef.current = null;
    ctxRef.current?.close().catch(() => {});
    ctxRef.current = null;
    analyserRef.current = null;
    setBars(Array(BAR_COUNT).fill(0));
  }, []);

  const cancelRecording = useCallback(() => {
    cancelledRef.current = true;
    if (mrRef.current) { mrRef.current.stop(); mrRef.current = null; }
    cleanup();
    setVs('idle');
    setError('');
  }, [cleanup]);

  // Escape key cancels recording
  useEffect(() => {
    if (vs !== 'recording') return;
    const h = (e: KeyboardEvent) => { if (e.key === 'Escape') cancelRecording(); };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, [vs, cancelRecording]);

  const animateBars = useCallback(() => {
    if (!analyserRef.current) return;
    const data = new Uint8Array(analyserRef.current.frequencyBinCount);
    analyserRef.current.getByteFrequencyData(data);
    setBars(
      Array.from({ length: BAR_COUNT }, (_, i) => {
        const idx = Math.floor((i / BAR_COUNT) * data.length * 0.65);
        return data[idx] / 255;
      }),
    );
    animRef.current = requestAnimationFrame(animateBars);
  }, []);

  const startRecording = useCallback(async () => {
    if (vs !== 'idle' || disabled) return;
    setError('');
    cancelledRef.current = false;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;

      const ctx = new AudioContext();
      ctxRef.current = ctx;
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 128;
      ctx.createMediaStreamSource(stream).connect(analyser);
      analyserRef.current = analyser;

      const mime = bestMimeType();
      const mr = new MediaRecorder(stream, { mimeType: mime });
      chunksRef.current = [];
      mr.ondataavailable = e => {
        if (e.data.size > 0 && !cancelledRef.current) chunksRef.current.push(e.data);
      };

      mr.onstop = async () => {
        cleanup();
        if (cancelledRef.current) {
          cancelledRef.current = false;
          setVs('idle');
          return;
        }
        if (chunksRef.current.length === 0) {
          setError("Didn't capture any audio — please try again");
          setVs('idle');
          return;
        }

        setVs('processing');
        try {
          const blob = new Blob(chunksRef.current, { type: mime });
          const fd = new FormData();
          fd.append('file', blob, mime.includes('ogg') ? 'audio.ogg' : 'audio.webm');
          const res = await fetch(`${API_BASE}/api/v1/chat/transcribe`, {
            method: 'POST',
            headers: { Authorization: `Bearer ${getToken() || ''}` },
            body: fd,
          });
          if (res.ok) {
            const { text } = (await res.json()) as { text: string };
            const trimmed = text?.trim();
            if (trimmed) {
              // Show transcript preview for 1.2s so the user can see what was heard.
              setTranscript(trimmed);
              setVs('transcript');
              await new Promise(r => setTimeout(r, 1200));
              onTranscript(trimmed);
            } else {
              setError("Couldn't hear anything — please speak clearly and try again");
            }
          } else {
            const body = (await res.json().catch(() => ({}))) as { detail?: string };
            setError(body.detail || 'Transcription failed — please try again');
          }
        } catch {
          setError('Network error — please try again');
        } finally {
          setTranscript('');
          setVs('idle');
        }
      };

      mr.start();
      mrRef.current = mr;
      setVs('recording');
      animateBars();
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : '';
      setError(
        msg.toLowerCase().includes('denied') || msg.toLowerCase().includes('permission')
          ? 'Microphone access denied — check browser settings'
          : 'Could not access microphone',
      );
    }
  }, [vs, disabled, onTranscript, animateBars, cleanup]);

  const stopRecording = useCallback(() => {
    if (vs !== 'recording' || !mrRef.current) return;
    mrRef.current.stop();
    mrRef.current = null;
  }, [vs]);

  // Auto-clear idle errors
  useEffect(() => {
    if (!error || vs !== 'idle') return;
    const t = setTimeout(() => setError(''), 6000);
    return () => clearTimeout(t);
  }, [error, vs]);

  if (!supported) return null;

  const isOverlay = vs === 'recording' || vs === 'processing' || vs === 'transcript';
  const amp = bars.reduce((s, v) => s + v, 0) / bars.length;

  return (
    <>
      {/* ── Composer mic button ── */}
      <div className="relative flex-shrink-0">
        <button
          type="button"
          onClick={vs === 'idle' ? startRecording : vs === 'recording' ? stopRecording : undefined}
          disabled={disabled || vs === 'processing' || vs === 'transcript'}
          aria-label={vs === 'recording' ? 'Stop recording' : 'Start voice input'}
          title={vs === 'recording' ? 'Click to stop' : 'Click to speak'}
          className={[
            'flex h-9 w-9 items-center justify-center rounded-full transition-all duration-150',
            vs === 'recording'
              ? 'scale-110 bg-red-500 text-white shadow-md shadow-red-500/40'
              : (vs === 'processing' || vs === 'transcript')
                ? 'bg-primary/10 text-primary'
                : 'border border-line bg-surface text-muted hover:border-primary hover:text-primary',
            disabled || vs === 'processing' || vs === 'transcript' ? 'cursor-not-allowed opacity-50' : 'cursor-pointer',
          ].join(' ')}
        >
          {(vs === 'processing' || vs === 'transcript') ? (
            <Spinner className="!h-4 !w-4" />
          ) : vs === 'recording' ? (
            <span className="relative flex h-3.5 w-3.5">
              <span className="absolute inset-0 animate-ping rounded-sm bg-white/60" />
              <span className="h-3.5 w-3.5 rounded-sm bg-white" />
            </span>
          ) : (
            <MicIcon className="h-[18px] w-[18px]" />
          )}
        </button>

        {/* Error tooltip (idle only) */}
        {vs === 'idle' && error && (
          <div className="pointer-events-none absolute bottom-full left-1/2 z-20 mb-2 -translate-x-1/2 whitespace-nowrap rounded-lg border border-red-200 bg-red-50 px-3 py-1.5 text-[11px] text-red-600 shadow-sm">
            {error}
          </div>
        )}
      </div>

      {/* ── Full-screen voice overlay ── */}
      {isOverlay && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={vs === 'recording' ? 'Voice recording' : 'Processing voice'}
          className="fixed inset-0 z-50 flex flex-col items-center justify-center select-none"
          style={{
            background: 'rgba(6,6,10,0.88)',
            backdropFilter: 'blur(18px)',
            WebkitBackdropFilter: 'blur(18px)',
          }}
        >
          {vs === 'recording' ? (
            <>
              {/* Pulsing rings + orb */}
              <div className="relative mb-12 flex items-center justify-center">
                {[180, 130, 90].map((base, i) => (
                  <span
                    key={i}
                    className="absolute rounded-full border border-white/[0.07]"
                    style={{
                      width: `${base + amp * 32}px`,
                      height: `${base + amp * 32}px`,
                      transition: 'width 0.08s ease, height 0.08s ease',
                    }}
                  />
                ))}

                {/* Clickable orb = stop + send */}
                <button
                  onClick={stopRecording}
                  title="Stop and send"
                  aria-label="Stop recording and send"
                  className="relative z-10 flex h-20 w-20 items-center justify-center rounded-full transition-transform active:scale-95 hover:opacity-90 focus:outline-none"
                  style={{
                    background:
                      'radial-gradient(circle at 38% 36%, rgba(255,110,110,1) 0%, rgba(220,38,38,1) 100%)',
                    boxShadow: `0 0 0 2px rgba(239,68,68,0.25), 0 0 ${28 + amp * 60}px rgba(239,68,68,${0.4 + amp * 0.45})`,
                    transform: `scale(${1 + amp * 0.1})`,
                    transition: 'transform 0.07s ease, box-shadow 0.07s ease',
                  }}
                >
                  <MicIcon className="h-8 w-8 text-white" />
                </button>
              </div>

              {/* Live waveform */}
              <div className="mb-10 flex h-[52px] items-center gap-[2.5px]">
                {bars.map((h, i) => (
                  <div
                    key={i}
                    className="w-[2px] rounded-full bg-white"
                    style={{
                      height: `${Math.max(3, h * 44 + 3)}px`,
                      opacity: Math.max(0.18, h * 0.82 + 0.18),
                      transition: 'height 0.05s ease, opacity 0.05s ease',
                    }}
                  />
                ))}
              </div>

              <p className="mb-10 text-[17px] font-light tracking-[0.07em] text-white/80">
                Listening&hellip;
              </p>

              {/* Controls */}
              <div className="flex items-center gap-10">
                <button
                  onClick={cancelRecording}
                  className="text-sm font-medium text-white/40 transition-colors hover:text-white/75 focus:outline-none"
                >
                  Cancel
                </button>

                {/* Stop / send button */}
                <button
                  onClick={stopRecording}
                  aria-label="Stop and send"
                  title="Stop and send"
                  className="flex h-[60px] w-[60px] items-center justify-center rounded-full bg-white shadow-2xl transition-all hover:bg-white/92 active:scale-95 focus:outline-none focus-visible:ring-2 focus-visible:ring-white/40"
                >
                  <span className="h-[18px] w-[18px] rounded-[3px] bg-zinc-900" />
                </button>
              </div>

              <p className="mt-8 text-[11px] uppercase tracking-widest text-white/20">
                Tap stop to send &nbsp;·&nbsp; Esc to cancel
              </p>

              {error && (
                <p className="mt-6 rounded-lg bg-red-500/20 px-4 py-2 text-sm text-red-400">
                  {error}
                </p>
              )}
            </>
          ) : vs === 'transcript' ? (
            /* Transcript preview — show what was heard before sending */
            <div className="flex flex-col items-center gap-6 px-8 text-center">
              <div className="flex h-16 w-16 items-center justify-center rounded-full bg-green-500/20">
                <svg className="h-7 w-7 text-green-400" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z" fill="currentColor" stroke="none" />
                  <path d="M19 10a7 7 0 0 1-14 0" />
                </svg>
              </div>
              <p className="text-[13px] font-medium uppercase tracking-widest text-white/40">Heard</p>
              <p className="max-w-sm text-[20px] font-light leading-snug text-white/90">&ldquo;{transcript}&rdquo;</p>
              <div className="flex items-center gap-2 text-white/30">
                <Spinner className="!h-4 !w-4 !border-white/20 !border-t-white/50" />
                <span className="text-[13px]">Sending…</span>
              </div>
            </div>
          ) : (
            /* Processing / transcribing state */
            <div className="flex flex-col items-center gap-6">
              <div className="flex h-20 w-20 items-center justify-center rounded-full bg-white/10">
                <Spinner className="!h-9 !w-9 !border-white/25 !border-t-white" />
              </div>
              <p className="text-[17px] font-light tracking-wide text-white/80">Transcribing…</p>
              {error && (
                <p className="rounded-lg bg-red-500/20 px-4 py-2 text-sm text-red-400">{error}</p>
              )}
            </div>
          )}
        </div>
      )}
    </>
  );
}
