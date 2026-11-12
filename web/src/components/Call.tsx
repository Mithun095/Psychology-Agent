import { useCallback, useEffect, useRef, useState } from 'react';
import { Banner, Button, cx } from './ui';
import { CallSignal, CallSignalKind, saveCareNote, sendCallSignal, transcribeAudio } from '../lib/api';

/*
 * Browser-to-browser voice / video call between a member and the counsellor holding their
 * chat. Signals go through POST /api/v1/calls/{session}/signal and come back on each side's
 * existing WebSocket as `call_signal`; pages hand those to `onSignal`.
 */

export type CallState = 'idle' | 'calling' | 'ringing' | 'connecting' | 'live' | 'ended';
/** Your camera in a video call: none = audio-only (no camera, blocked, or answered audio-only). */
export type CamState = 'on' | 'off' | 'none';

// ponytail: STUN only. Two strict NATs / corporate networks can fail to connect (we say so
// on screen); add a TURN server (e.g. coturn) here when that shows up in practice.
const ICE_SERVERS: RTCIceServer[] = [{ urls: 'stun:stun.l.google.com:19302' }];
const RING_TIMEOUT_MS = 45_000;
const MIC_BLOCKED = 'Calls need your microphone. Allow it in the browser (and use https or localhost).';
// Plain boolean on purpose: an inferred type guard would wrongly narrow stateRef.current across awaits.
const active = (s: CallState): boolean => s !== 'idle' && s !== 'ended';

function tone(freq = 520) {
  try {
    const ctx = new AudioContext(); const o = ctx.createOscillator(); const g = ctx.createGain();
    o.frequency.value = freq; g.gain.value = 0.08; o.connect(g); g.connect(ctx.destination);
    o.start(); o.stop(ctx.currentTime + 0.35); o.onended = () => ctx.close();
  } catch { /* no audio output: the banner still shows */ }
}

export interface Call {
  state: CallState; error: string; seconds: number; muted: boolean; peerName: string; sessionId: string | null;
  video: boolean; cam: CamState;
  start: (sessionId: string, video?: boolean) => void; accept: (withVideo?: boolean) => void;
  decline: () => void; hangup: () => void; toggleMute: () => void; toggleCamera: () => void;
  drop: (why: string) => void; onSignal: (s: CallSignal) => void;
  remoteRef: React.RefObject<HTMLVideoElement>; localRef: React.RefObject<HTMLVideoElement>;
}

/** `polite`: when both sides press Call at once, the polite side answers instead (the member). */
export function useCall(polite: boolean, onEnded?: (seconds: number, sessionId: string) => void): Call {
  const [state, setStateRaw] = useState<CallState>('idle');
  const [error, setError] = useState('');
  const [seconds, setSeconds] = useState(0);
  const [muted, setMuted] = useState(false);
  const [peerName, setPeerName] = useState('');
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [video, setVideoRaw] = useState(false);
  const [cam, setCam] = useState<CamState>('none');
  const stateRef = useRef<CallState>('idle');
  const videoRef = useRef(false);
  const sid = useRef<string | null>(null);
  const pc = useRef<RTCPeerConnection | null>(null);
  const local = useRef<MediaStream | null>(null);
  const pendingIce = useRef<RTCIceCandidateInit[]>([]);
  const startedAt = useRef(0);
  const ringTimer = useRef<ReturnType<typeof setTimeout>>();
  const remoteRef = useRef<HTMLVideoElement>(null);
  const localRef = useRef<HTMLVideoElement>(null);
  const onEndedRef = useRef(onEnded);
  onEndedRef.current = onEnded;

  const setState = (s: CallState) => { stateRef.current = s; setStateRaw(s); };
  const setVideo = (v: boolean) => { videoRef.current = v; setVideoRaw(v); };
  const signal = (kind: CallSignalKind, data?: unknown) =>
    sid.current ? sendCallSignal(sid.current, kind, data).catch(() => null) : Promise.resolve(null);

  const end = useCallback((why: string) => {
    if (!active(stateRef.current)) return;
    clearTimeout(ringTimer.current);
    pc.current?.close(); pc.current = null;
    local.current?.getTracks().forEach(t => t.stop()); local.current = null;
    for (const el of [remoteRef.current, localRef.current]) if (el) el.srcObject = null;
    pendingIce.current = [];
    const secs = startedAt.current ? Math.round((Date.now() - startedAt.current) / 1000) : 0;
    startedAt.current = 0;
    setMuted(false); setCam('none'); setError(why); setState('ended');
    if (sid.current) onEndedRef.current?.(secs, sid.current);
    setTimeout(() => { if (stateRef.current === 'ended') setState('idle'); }, 6000);
  }, []);

  const getMedia = async (wantVideo: boolean) => {
    if (local.current) return true;
    try {
      local.current = await navigator.mediaDevices.getUserMedia({ audio: true, video: wantVideo });
    } catch {
      if (!wantVideo) { setError(MIC_BLOCKED); return false; }
      // No camera, or it's blocked: join with audio only (you still see them).
      try { local.current = await navigator.mediaDevices.getUserMedia({ audio: true }); }
      catch { setError(MIC_BLOCKED); return false; }
    }
    setCam(local.current.getVideoTracks().length ? 'on' : 'none');
    if (localRef.current) localRef.current.srcObject = local.current;
    return true;
  };

  const newPeer = () => {
    const p = new RTCPeerConnection({ iceServers: ICE_SERVERS });
    local.current?.getTracks().forEach(t => p.addTrack(t, local.current as MediaStream));
    p.onicecandidate = e => { if (e.candidate) signal('ice', e.candidate.toJSON()); };
    p.ontrack = e => {
      const el = remoteRef.current;  // one element carries their voice and, in a video call, their camera
      if (el && el.srcObject !== e.streams[0]) { el.srcObject = e.streams[0]; el.play().catch(() => {}); }
    };
    p.onconnectionstatechange = () => {
      if (p !== pc.current) return;
      if (p.connectionState === 'connected' && stateRef.current !== 'live') {
        clearTimeout(ringTimer.current); startedAt.current = Date.now(); setSeconds(0); setState('live');
      } else if (p.connectionState === 'failed') {
        signal('hangup'); end("Couldn't connect the call on this network. You can keep chatting here.");
      }
    };
    pc.current = p;
    return p;
  };

  const flushIce = async () => {
    const p = pc.current;
    if (!p?.remoteDescription) return;
    for (const c of pendingIce.current.splice(0)) await p.addIceCandidate(c).catch(() => {});
  };

  const start = async (sessionIdArg: string, wantVideo = false) => {
    if (active(stateRef.current)) return;
    sid.current = sessionIdArg; setSessionId(sessionIdArg); setError(''); setPeerName(''); setVideo(wantVideo);
    if (!await getMedia(wantVideo)) return;
    setState('calling');
    const r = await signal('ring', { video: wantVideo });
    if (stateRef.current !== 'calling') return;
    if (!r) { end('Could not start the call.'); return; }
    if (!r.delivered) { end("They aren't connected right now. You can keep chatting here."); return; }
    ringTimer.current = setTimeout(() => {
      if (stateRef.current === 'calling') { signal('hangup'); end('No answer.'); }
    }, RING_TIMEOUT_MS);
  };

  /** `withVideo=false` answers a video call audio-only: you still see them, they don't see you. */
  const accept = async (withVideo = true) => {
    if (stateRef.current !== 'ringing') return;
    clearTimeout(ringTimer.current);
    if (!await getMedia(videoRef.current && withVideo)) { signal('decline'); end(MIC_BLOCKED); return; }
    setState('connecting');
    newPeer();
    await signal('accept');
  };

  const onSignal = useCallback(async (s: CallSignal) => {
    const st = stateRef.current;
    if (s.kind === 'ring') {
      if (st === 'calling' && polite && s.session_id === sid.current) {  // both pressed Call
        clearTimeout(ringTimer.current); setPeerName(s.from_name || ''); setState('ringing'); accept();
        return;
      }
      if (active(st)) return;  // busy (or our own ring echoed on another tab)
      sid.current = s.session_id; setSessionId(s.session_id); setPeerName(s.from_name || ''); setError('');
      setVideo(Boolean((s.data as { video?: boolean } | null)?.video));
      setState('ringing');
      ringTimer.current = setTimeout(() => end('Missed call.'), RING_TIMEOUT_MS);
      return;
    }
    if (s.session_id !== sid.current || !active(st)) return;
    const p = pc.current;
    try {
      if (s.kind === 'accept' && st === 'calling') {
        clearTimeout(ringTimer.current); setPeerName(n => n || s.from_name || ''); setState('connecting');
        const peer = newPeer();
        const offer = await peer.createOffer();
        await peer.setLocalDescription(offer);
        await signal('offer', { type: offer.type, sdp: offer.sdp });
      } else if (s.kind === 'offer' && p) {
        await p.setRemoteDescription(s.data as RTCSessionDescriptionInit);
        await flushIce();
        const answer = await p.createAnswer();
        await p.setLocalDescription(answer);
        await signal('answer', { type: answer.type, sdp: answer.sdp });
      } else if (s.kind === 'answer' && p) {
        await p.setRemoteDescription(s.data as RTCSessionDescriptionInit);
        await flushIce();
      } else if (s.kind === 'ice') {
        // Signals are separate POSTs and can overtake the offer/answer: queue until ready.
        if (p?.remoteDescription) await p.addIceCandidate(s.data as RTCIceCandidateInit).catch(() => {});
        else pendingIce.current.push(s.data as RTCIceCandidateInit);
      } else if (s.kind === 'decline') {
        end("They can't take a call right now. You can keep chatting here.");
      } else if (s.kind === 'hangup') {
        end(st === 'ringing' ? 'Missed call.' : 'Call ended.');
      }
    } catch {
      signal('hangup'); end("Couldn't set up the call. You can keep chatting here.");
    }
  }, [polite, end]);

  // Ringtone while ringing; call timer while live.
  useEffect(() => {
    if (state === 'ringing') { tone(); const t = setInterval(() => tone(), 2000); return () => clearInterval(t); }
    if (state === 'live') { const t = setInterval(() => setSeconds(Math.round((Date.now() - startedAt.current) / 1000)), 1000); return () => clearInterval(t); }
  }, [state]);

  // Leaving the page ends the call for the other side too.
  useEffect(() => () => { if (active(stateRef.current)) { signal('hangup'); end(''); } },
    []);

  return {
    state, error, seconds, muted, peerName, sessionId, video, cam, remoteRef, localRef, onSignal, start, accept,
    decline: () => { if (active(stateRef.current)) { signal('decline'); end(''); } },
    hangup: () => { if (active(stateRef.current)) { signal('hangup'); end(''); } },
    drop: (why: string) => end(why),
    toggleMute: () => {
      const on = !muted;
      local.current?.getAudioTracks().forEach(t => { t.enabled = !on; });
      setMuted(on);
    },
    toggleCamera: () => {
      if (cam === 'none') return;
      const on = cam === 'off';
      local.current?.getVideoTracks().forEach(t => { t.enabled = on; });
      setCam(on ? 'on' : 'off');
    },
  };
}

const mmss = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;

/** Ringing / calling / live call strip, plus the video panel in a video call. */
export function CallBar({ call, peer, className }: { call: Call; peer: string; className?: string }) {
  const name = call.peerName || peer;
  const { state, video } = call;
  const showVideo = video && (state === 'connecting' || state === 'live');
  return (
    <div data-call-state={state} data-call-video={video ? 'yes' : 'no'} className={className}>
      {state === 'ringing' && (
        <Banner tone="warm" className="mb-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span><b>{name}</b> is {video ? 'video calling' : 'calling'} you</span>
            <span className="flex flex-wrap gap-2">
              <Button size="sm" onClick={() => call.accept(true)}>{video ? 'Accept with video' : 'Accept'}</Button>
              {video && <Button size="sm" variant="outline" onClick={() => call.accept(false)}>Audio only</Button>}
              <Button size="sm" variant="outline" onClick={call.decline}>Decline</Button>
            </span>
          </div>
        </Banner>
      )}
      {(state === 'calling' || state === 'connecting' || state === 'live') && (
        <Banner tone="info" className="mb-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span aria-live="polite">
              {state === 'calling' && <>{video ? 'Video calling' : 'Calling'} {name}…</>}
              {state === 'connecting' && <>Connecting…</>}
              {state === 'live' && <>On {video ? 'video ' : ''}call with <b>{name}</b> · <span className="tabular-nums">{mmss(call.seconds)}</span>{call.muted && ' · muted'}</>}
            </span>
            <span className="flex flex-wrap gap-2">
              {state === 'live' && <Button size="sm" variant="outline" onClick={call.toggleMute}>{call.muted ? 'Unmute' : 'Mute'}</Button>}
              {state === 'live' && video && call.cam !== 'none' && (
                <Button size="sm" variant="outline" onClick={call.toggleCamera}>{call.cam === 'on' ? 'Camera off' : 'Camera on'}</Button>
              )}
              <Button size="sm" variant="danger" onClick={call.hangup}>{state === 'calling' ? 'Cancel' : 'Hang up'}</Button>
            </span>
          </div>
        </Banner>
      )}
      {/* Always mounted: the remote element also carries the audio of a voice call (hidden then). */}
      <div className={cx('relative mb-3 overflow-hidden rounded-card bg-[#111]', !showVideo && 'hidden')}>
        <video ref={call.remoteRef} autoPlay playsInline data-call-audio aria-label={`${name}'s camera`}
          className="block aspect-video max-h-[55vh] w-full object-contain" />
        <video ref={call.localRef} autoPlay playsInline muted aria-label="Your camera" data-call-local
          className={cx('absolute bottom-3 right-3 w-[28%] max-w-[180px] rounded-ctl border border-white/40 object-cover shadow-lg [transform:scaleX(-1)]',
            call.cam !== 'on' && 'hidden')} />
        {showVideo && call.cam === 'none' && (
          <span className="absolute bottom-3 left-3 rounded-full bg-black/60 px-3 py-1 text-[13px] text-white">You&apos;re on audio only</span>
        )}
      </div>
      {state === 'ended' && call.error && <Banner tone="info" className="mb-3">{call.error}</Banner>}
    </div>
  );
}

/** Counsellor's note for Aria: typed, or a voice note transcribed to text (audio isn't kept). */
export function CareNotePanel({ sessionId, onClose }: { sessionId: string; onClose: () => void }) {
  const [text, setText] = useState('');
  const [busy, setBusy] = useState<'' | 'rec' | 'transcribing' | 'saving'>('');
  const [msg, setMsg] = useState('');
  const rec = useRef<MediaRecorder | null>(null);

  const record = async () => {
    if (busy === 'rec') { rec.current?.stop(); return; }
    setMsg('');
    let stream: MediaStream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
    catch { setMsg('Microphone is blocked. You can type the note instead.'); return; }
    const chunks: Blob[] = [];
    const r = new MediaRecorder(stream);
    r.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
    r.onstop = async () => {
      stream.getTracks().forEach(t => t.stop());
      setBusy('transcribing');
      try {
        const said = await transcribeAudio(new Blob(chunks, { type: r.mimeType || 'audio/webm' }));
        if (said) setText(t => (t ? t + ' ' : '') + said);
        else setMsg("Couldn't hear anything in that recording.");
      } catch (e) { setMsg(e instanceof Error ? e.message : 'Could not transcribe that note.'); }
      setBusy('');
    };
    rec.current = r; r.start(); setBusy('rec');
  };

  const save = async () => {
    setBusy('saving'); setMsg('');
    try { await saveCareNote(sessionId, text.trim()); setText(''); setMsg('Saved. Aria will use it as background from the next message on.'); }
    catch (e) { setMsg(e instanceof Error ? e.message : 'Could not save the note.'); }
    setBusy('');
  };

  return (
    <div className="border-t border-line bg-surface p-3" data-care-note>
      <div className="mb-2 flex items-center justify-between">
        <span className="text-[14px] font-semibold">Note for Aria <span className="font-normal text-muted">· the member never sees it; Aria may remind them of agreed next steps</span></span>
        <button className="text-[13px] text-muted underline" onClick={onClose}>Close</button>
      </div>
      <textarea value={text} onChange={e => setText(e.target.value)} rows={3} maxLength={4000} aria-label="Note for Aria"
        placeholder="What did you talk about, and what was agreed? (e.g. safe tonight, will text her sister, follow-up Friday)"
        className="field w-full resize-none py-2.5" />
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <Button size="sm" variant="outline" onClick={record} disabled={busy === 'transcribing' || busy === 'saving'}>
          {busy === 'rec' ? 'Stop recording' : busy === 'transcribing' ? 'Transcribing…' : 'Record voice note'}
        </Button>
        <Button size="sm" onClick={save} disabled={!text.trim() || !!busy}>Save note</Button>
        {msg && <span className="text-[13px] text-muted" role="status">{msg}</span>}
      </div>
    </div>
  );
}
