import { useRef, useState, useCallback, useEffect } from 'react';
import { Spinner } from './ui';
import { getToken } from '../lib/api';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

// Preferred MIME type order: webm is universal in Chrome/Edge/Firefox; ogg as fallback.
function bestMimeType(): string {
  const candidates = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4'];
  for (const t of candidates) {
    if (typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported(t)) return t;
  }
  return 'audio/webm';
}

interface Props {
  onTranscript: (text: string) => void;
  voiceMode: boolean;
  disabled?: boolean;
}

export function VoiceInput({ onTranscript, voiceMode, disabled }: Props) {
  const [recording, setRecording] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [amplitude, setAmplitude] = useState(0);
  const [error, setError] = useState('');
  const [supported, setSupported] = useState(false);

  const mediaRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const animRef = useRef<number>(0);
  const streamRef = useRef<MediaStream | null>(null);

  useEffect(() => {
    setSupported(
      typeof navigator !== 'undefined' &&
        !!navigator.mediaDevices &&
        typeof MediaRecorder !== 'undefined'
    );
  }, []);

  // Animate waveform amplitude while recording.
  const animateAmplitude = useCallback(() => {
    if (!analyserRef.current) return;
    const data = new Uint8Array(analyserRef.current.frequencyBinCount);
    analyserRef.current.getByteTimeDomainData(data);
    const rms = Math.sqrt(data.reduce((s, v) => s + (v - 128) ** 2, 0) / data.length);
    setAmplitude(Math.min(1, rms / 40));
    animRef.current = requestAnimationFrame(animateAmplitude);
  }, []);

  const stopTracks = useCallback(() => {
    streamRef.current?.getTracks().forEach(t => t.stop());
    streamRef.current = null;
    cancelAnimationFrame(animRef.current);
    setAmplitude(0);
  }, []);

  const startRecording = useCallback(async () => {
    if (recording || processing || disabled) return;
    setError('');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;

      // Amplitude meter via Web Audio API.
      const ctx = new AudioContext();
      const src = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 256;
      src.connect(analyser);
      analyserRef.current = analyser;

      const mimeType = bestMimeType();
      const mr = new MediaRecorder(stream, { mimeType });
      chunksRef.current = [];
      mr.ondataavailable = e => { if (e.data.size > 0) chunksRef.current.push(e.data); };

      mr.onstop = async () => {
        stopTracks();
        if (chunksRef.current.length === 0) return;
        const blob = new Blob(chunksRef.current, { type: mimeType });
        setProcessing(true);
        try {
          const fd = new FormData();
          fd.append('file', blob, mimeType.includes('ogg') ? 'audio.ogg' : 'audio.webm');
          const res = await fetch(`${API_BASE}/api/v1/chat/transcribe`, {
            method: 'POST',
            headers: { Authorization: `Bearer ${getToken() || ''}` },
            body: fd,
          });
          if (res.ok) {
            const { text } = await res.json() as { text: string };
            if (text) onTranscript(text);
          } else {
            const { detail } = await res.json().catch(() => ({ detail: '' }));
            setError(detail || 'Transcription failed');
          }
        } catch {
          setError('Network error during transcription');
        } finally {
          setProcessing(false);
        }
      };

      mr.start();
      mediaRef.current = mr;
      setRecording(true);
      animateAmplitude();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '';
      setError(msg.includes('denied') || msg.includes('Permission') ? 'Microphone access denied' : 'Could not access microphone');
    }
  }, [recording, processing, disabled, onTranscript, animateAmplitude, stopTracks]);

  const stopRecording = useCallback(() => {
    if (!recording || !mediaRef.current) return;
    mediaRef.current.stop();
    mediaRef.current = null;
    setRecording(false);
  }, [recording]);

  // Clear transient error after 4 s.
  useEffect(() => {
    if (!error) return;
    const t = setTimeout(() => setError(''), 4000);
    return () => clearTimeout(t);
  }, [error]);

  if (!supported) return null;

  const scale = 1 + amplitude * 0.5;
  const isActive = recording || processing;

  return (
    <div className="relative flex items-center gap-1.5">
      <button
        type="button"
        disabled={disabled || processing}
        onMouseDown={startRecording}
        onMouseUp={stopRecording}
        onMouseLeave={recording ? stopRecording : undefined}
        onTouchStart={e => { e.preventDefault(); startRecording(); }}
        onTouchEnd={e => { e.preventDefault(); stopRecording(); }}
        aria-label={recording ? 'Recording — release to transcribe' : voiceMode ? 'Hold to speak' : 'Hold to voice-input'}
        title={recording ? 'Release to transcribe' : 'Hold to speak'}
        style={{ transform: recording ? `scale(${scale})` : undefined, transition: 'transform 0.05s ease' }}
        className={[
          'relative flex h-9 w-9 items-center justify-center rounded-full text-[16px] transition-colors select-none',
          isActive
            ? 'bg-signal text-white shadow-lg'
            : voiceMode
            ? 'bg-primary text-white'
            : 'border border-line bg-surface text-muted hover:border-primary hover:text-primary',
          (disabled || processing) ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer',
        ].join(' ')}
      >
        {processing ? (
          <Spinner className="!h-4 !w-4" />
        ) : recording ? (
          <span className="relative flex h-3 w-3">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-white opacity-75" />
            <span className="relative inline-flex h-3 w-3 rounded-full bg-white" />
          </span>
        ) : (
          '🎙'
        )}
      </button>

      {error && (
        <span className="absolute bottom-full left-1/2 mb-2 -translate-x-1/2 whitespace-nowrap rounded-lg bg-signal/10 px-2.5 py-1 text-[11px] font-medium text-signal">
          {error}
        </span>
      )}
    </div>
  );
}
