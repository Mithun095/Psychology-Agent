/**
 * Aria's voice. Expressive Groq Orpheus speech (server /chat/speak picks a vocal
 * direction from the reply's mood), played sentence-chunk by chunk; falls back to the
 * browser's own voice — with mood-tuned rate/pitch — when Orpheus isn't available.
 */
import { getToken } from './api';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
const MAX_CHUNK = 170; // server cap is 200 chars including the vocal-direction tags
// Orpheus time grows with length (~0.7 s for a short phrase vs ~1.5 s at 150 chars), so
// the first chunk is kept short: Aria starts talking sooner while the rest generates.
const FIRST_CHUNK = 80;

// Browser-voice delivery per mood: slower and lower when they're low, calmer when
// anxious, a touch brighter when they're doing well.
const PROSODY: Record<string, { rate: number; pitch: number }> = {
  sad: { rate: 0.9, pitch: 0.95 }, lonely: { rate: 0.9, pitch: 0.95 }, overwhelmed: { rate: 0.88, pitch: 0.95 },
  anxious: { rate: 0.88, pitch: 0.97 }, angry: { rate: 0.92, pitch: 0.96 }, confused: { rate: 0.95, pitch: 1 },
  happy: { rate: 1.05, pitch: 1.08 }, hopeful: { rate: 1.0, pitch: 1.05 }, content: { rate: 1.0, pitch: 1.03 },
};

// Off for the rest of the visit once the server says Orpheus isn't available (e.g. the
// Groq model terms haven't been accepted) — no point paying a failed request per reply.
let orpheusOff = false;
let current: { stop: () => void } | null = null;

export function cleanForSpeech(text: string): string {
  // Drop link targets first, so "[14416](tel:14416)" is read as "14416", not with its address.
  return text.replace(/\]\((?:tel|sms|mailto|https?):[^)]*\)/gi, ']').replace(/[#*`_~\[\]>]/g, '').replace(/\(?https?:\/\/\S+\)?/g, '').replace(/\s+/g, ' ').trim();
}

/** Split into sentence chunks of at most MAX_CHUNK chars (FIRST_CHUNK for the first one);
 *  long sentences split at a comma when there is one, else at a space. */
export function chunkText(text: string): string[] {
  const sentences = text.match(/[^.!?…]+[.!?…]*["')\]]*\s*/g) || [text];
  const out: string[] = [];
  let buf = '';
  const push = (s: string) => { if (s.trim()) out.push(s.trim()); };
  const cap = () => (out.length ? MAX_CHUNK : FIRST_CHUNK);
  for (const s of sentences) {
    if ((buf + s).length <= cap()) { buf += s; continue; }
    push(buf); buf = '';
    let rest = s;
    while (rest.length > cap()) {
      const max = cap();
      const comma = rest.lastIndexOf(', ', max);
      const cut = comma > max / 3 ? comma + 1 : rest.lastIndexOf(' ', max);
      push(rest.slice(0, cut > 0 ? cut : max));
      rest = rest.slice(cut > 0 ? cut : max);
    }
    buf = rest;
  }
  push(buf);
  return out;
}

export function stopSpeaking() {
  current?.stop();
  current = null;
  if (typeof window !== 'undefined') window.speechSynthesis?.cancel();
}

function browserSpeak(text: string, mood: string | undefined, isStopped: () => boolean, onStart?: () => void): Promise<void> {
  return new Promise((resolve, reject) => {
    if (typeof window === 'undefined' || !window.speechSynthesis || isStopped()) { resolve(); return; }
    const u = new SpeechSynthesisUtterance(text);
    const p = PROSODY[mood || ''] || { rate: 1, pitch: 1 };
    u.rate = p.rate; u.pitch = p.pitch;
    u.onstart = () => onStart?.();
    u.onend = () => resolve();
    u.onerror = e => (e.error === 'interrupted' || e.error === 'canceled' ? resolve() : reject(new Error(e.error)));
    // Brave/Chrome can return no voices on first call; speak once they load (or after 600ms anyway).
    let spoken = false;
    const go = () => { if (!spoken && !isStopped()) { spoken = true; window.speechSynthesis.speak(u); } };
    if (window.speechSynthesis.getVoices().length) go();
    else { window.speechSynthesis.addEventListener('voiceschanged', go, { once: true }); setTimeout(go, 600); }
  });
}

async function fetchChunk(text: string, mood: string | undefined, signal: AbortSignal): Promise<string> {
  const res = await fetch(`${API_BASE}/api/v1/chat/speak`, {
    method: 'POST', signal,
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${getToken() || ''}` },
    body: JSON.stringify({ text, mood }),
  });
  if (!res.ok) {
    if (res.status === 501) orpheusOff = true;
    throw new Error(`tts ${res.status}`);
  }
  return URL.createObjectURL(await res.blob());
}

function play(url: string, register: (a: HTMLAudioElement) => void, onStart?: () => void): Promise<void> {
  return new Promise((resolve, reject) => {
    const a = new Audio(url);
    register(a);
    a.onplaying = () => onStart?.();
    a.onended = () => resolve();
    a.onpause = () => resolve(); // stop() pauses
    a.onerror = () => reject(new Error('audio playback failed'));
    a.play().catch(reject);
  });
}

/**
 * Speak `text` in Aria's voice. Resolves when finished or stopped; rejects only if the
 * browser fallback voice is blocked too. Starting a new speech stops the previous one.
 * `onStart` fires once, when sound actually begins (not when generation starts).
 */
export async function speak(text: string, mood?: string, onStart?: () => void): Promise<void> {
  stopSpeaking();
  const clean = cleanForSpeech(text).slice(0, 2500);
  if (!clean) return;

  let stopped = false;
  let audio: HTMLAudioElement | null = null;
  const ctrl = new AbortController();
  const handle = { stop: () => { stopped = true; ctrl.abort(); audio?.pause(); window.speechSynthesis?.cancel(); } };
  current = handle;
  const isStopped = () => stopped;
  let started = false;
  const begin = () => { if (!started && !stopped) { started = true; onStart?.(); } };

  const chunks = chunkText(clean);
  if (!orpheusOff) {
    // Fetch every chunk at once (they spread over the Groq key pool), play in order:
    // the first sentence starts as soon as it's ready while the rest keep generating.
    const urls = chunks.map(c => fetchChunk(c, mood, ctrl.signal));
    urls.forEach(p => p.catch(() => { /* handled when reached */ }));
    let i = 0;
    try {
      for (; i < chunks.length; i++) {
        if (stopped) break;
        const url = await urls[i];
        if (stopped) { URL.revokeObjectURL(url); break; }
        await play(url, a => { audio = a; }, begin);
        URL.revokeObjectURL(url);
      }
      if (current === handle) current = null;
      return;
    } catch {
      if (stopped) return;
      // Orpheus failed mid-reply: say the rest in the browser voice.
      await browserSpeak(chunks.slice(i).join(' '), mood, isStopped, begin);
      if (current === handle) current = null;
      return;
    }
  }
  await browserSpeak(clean, mood, isStopped, begin);
  if (current === handle) current = null;
}
