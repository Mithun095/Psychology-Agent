import { useCallback, useEffect, useRef, useState } from 'react';
import { Banner, Button, Icon, IconName, cx } from './ui';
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
// Voice-tuned capture. Chrome turns the first three on for `audio: true`, Firefox/Safari don't
// all; mono 48 kHz is what Opus sends anyway.
export const MIC: MediaTrackConstraints = {
  echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1, sampleRate: 48000,
};
// 720p: the default (640x480) is soft and 4:3, which letterboxes in the 16:9 stage.
const CAM: MediaTrackConstraints = { width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 30 } };
// Opus fmtp params are receive preferences: we ask the other side for ~64 kb/s mono with in-band
// FEC, clearer than the ~32 kb/s default and fewer dropouts on a lossy link. No DTX (it clips soft speech).
const OPUS: Record<string, string> = { maxaveragebitrate: '64000', useinbandfec: '1', stereo: '0' };
export function tuneOpus(sdp = ''): string {
  const pt = sdp.match(/a=rtpmap:(\d+) opus\/48000/i)?.[1];
  if (!pt) return sdp;
  return sdp.replace(new RegExp(`(a=fmtp:${pt} )(.*)`), (_m, head: string, params: string) => {
    const kept = params.split(';').filter(kv => kv.trim() && !(kv.split('=')[0].trim() in OPUS));
    return head + [...kept, ...Object.entries(OPUS).map(([k, v]) => `${k}=${v}`)].join(';');
  });
}
const MIC_BLOCKED = 'Calls need your microphone. Allow it for this site in your browser settings, then try again. You can keep chatting here meanwhile.';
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
  video: boolean; cam: CamState; mic: string;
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
  const [mic, setMic] = useState('');  // the input device in use, shown so a wrong default is easy to spot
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
      local.current = await navigator.mediaDevices.getUserMedia({ audio: MIC, video: wantVideo && CAM });
    } catch {
      if (!wantVideo) { setError(MIC_BLOCKED); return false; }
      // No camera, or it's blocked: join with audio only (you still see them).
      try { local.current = await navigator.mediaDevices.getUserMedia({ audio: MIC }); }
      catch { setError(MIC_BLOCKED); return false; }
    }
    const track = local.current.getAudioTracks()[0];
    if (track) { track.contentHint = 'speech'; setMic(track.label); }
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
        await signal('offer', { type: offer.type, sdp: tuneOpus(offer.sdp) });
      } else if (s.kind === 'offer' && p) {
        await p.setRemoteDescription(s.data as RTCSessionDescriptionInit);
        await flushIce();
        const answer = await p.createAnswer();
        await p.setLocalDescription(answer);
        await signal('answer', { type: answer.type, sdp: tuneOpus(answer.sdp) });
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
    state, error, seconds, muted, peerName, sessionId, video, cam, mic, remoteRef, localRef, onSignal, start, accept,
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

/** Round icon-only call control; `label` is its accessible name and tooltip. */
function Ctl({ label, icon, onClick, tone = 'plain', on, hangup }:
  { label: string; icon: IconName; onClick: () => void; tone?: 'plain' | 'glass'; on?: boolean; hangup?: boolean }) {
  return (
    <button type="button" onClick={onClick} aria-label={label} title={label}
      className={cx('grid h-11 w-11 shrink-0 place-items-center rounded-full transition-[background-color,opacity,transform] duration-150 active:scale-95',
        hangup ? 'bg-signal text-surface hover:opacity-90'
          : tone === 'glass' ? (on ? 'bg-white text-[#111]' : 'bg-white/15 text-white backdrop-blur-sm hover:bg-white/25')
            : (on ? 'bg-signal-soft text-signal' : 'border border-line-2 bg-surface text-ink hover:bg-surface-2'))}>
      <Icon name={icon} className={cx('h-5 w-5', hangup && 'rotate-[135deg]')} />
    </button>
  );
}

function controls(call: Call, tone: 'plain' | 'glass') {
  const live = call.state === 'live';
  return <>
    {live && <Ctl tone={tone} label={call.muted ? 'Unmute' : 'Mute'} icon={call.muted ? 'mic-off' : 'mic'} on={call.muted} onClick={call.toggleMute} />}
    {live && call.video && call.cam !== 'none' && (
      <Ctl tone={tone} label={call.cam === 'on' ? 'Camera off' : 'Camera on'} icon={call.cam === 'on' ? 'video' : 'video-off'} on={call.cam === 'off'} onClick={call.toggleCamera} />
    )}
    <Ctl tone={tone} hangup label={call.state === 'calling' ? 'Cancel call' : 'Hang up'} icon="phone" onClick={call.hangup} />
  </>;
}

/** Incoming-call banner, the compact call strip (voice calls, and video calls until they connect),
 * and the "call ended" note. The video itself is `CallVideo`, which must also be on the page. */
export function CallBar({ call, peer, className }: { call: Call; peer: string; className?: string }) {
  const name = call.peerName || peer;
  const { state, video } = call;
  const strip = state === 'calling' || (!video && (state === 'connecting' || state === 'live'));
  const status = state === 'calling' ? (video ? 'Video calling…' : 'Calling…')
    : state === 'connecting' ? 'Connecting…' : 'On call';
  return (
    <div data-call-state={state} data-call-video={video ? 'yes' : 'no'} className={className}>
      {state === 'ringing' && (
        <Banner tone="warm" className="mb-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className="flex items-center gap-2.5">
              <Icon name={video ? 'video' : 'phone'} className="h-5 w-5 animate-pulse motion-reduce:animate-none" />
              <span><b>{name}</b> is {video ? 'video calling' : 'calling'} you</span>
            </span>
            <span className="flex flex-wrap gap-2">
              <Button size="sm" variant="ok" onClick={() => call.accept(true)}><Icon name={video ? 'video' : 'phone'} />{video ? 'Accept with video' : 'Accept'}</Button>
              {video && <Button size="sm" variant="outline" onClick={() => call.accept(false)}><Icon name="phone" />Audio only</Button>}
              <Button size="sm" variant="danger" onClick={call.decline}><Icon name="phone" className="rotate-[135deg]" />Decline</Button>
            </span>
          </div>
        </Banner>
      )}
      {strip && (
        <div className="mb-3 flex items-center gap-3 rounded-card border border-line bg-surface py-2.5 pl-3 pr-2.5 shadow-warm-1">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-ok-soft text-ok">
            <Icon name={video ? 'video' : 'phone'} className="h-[18px] w-[18px]" />
          </span>
          <div className="min-w-0 flex-1">
            <div className="truncate text-[15px] font-semibold text-ink">{name}</div>
            <div className="flex items-center gap-1.5 truncate text-[13px] text-muted">
              {state === 'live' && <span aria-hidden className="h-2 w-2 shrink-0 animate-pulse rounded-full bg-ok motion-reduce:animate-none" />}
              <span className="sr-only" aria-live="polite">{status}</span>
              <span aria-hidden>{status}</span>
              {state === 'live' && <span className="tabular-nums">· {mmss(call.seconds)}</span>}
              {call.muted && <span className="font-semibold text-signal">· muted</span>}
              {state === 'live' && call.mic && <span className="hidden truncate sm:inline" title="Your microphone (change the default input in your browser or system settings)">· Mic: {call.mic}</span>}
            </div>
          </div>
          <div className="flex gap-2">{controls(call, 'plain')}</div>
        </div>
      )}
      {(state === 'ended' || state === 'idle') && call.error && <Banner tone="info" className="mb-3">{call.error}</Banner>}
    </div>
  );
}

/** The video stage: their camera, your preview, controls on top. Always mounted (and hidden
 * outside a video call): its element also plays the other side's voice in a voice call. */
export function CallVideo({ call, peer, className }: { call: Call; peer: string; className?: string }) {
  const name = call.peerName || peer;
  const { state, cam, muted } = call;
  const live = state === 'live';
  const show = call.video && (state === 'connecting' || live);
  return (
    <div data-call-stage className={cx('relative mx-auto mb-3 aspect-video w-full max-w-[calc(36vh*16/9)] overflow-hidden rounded-card bg-[#141312] shadow-warm-2',
      !show && 'hidden', className)}>
      <video ref={call.remoteRef} autoPlay playsInline data-call-audio aria-label={`${name}'s camera`} className="h-full w-full object-contain" />
      {!live && <div className="absolute inset-0 grid place-items-center text-[15px] text-white/80">Connecting…</div>}
      <div className="absolute left-3 top-3 flex max-w-[58%] items-center gap-1.5 rounded-full bg-black/55 px-3 py-1 text-[13px] text-white backdrop-blur-sm">
        <span className="truncate font-semibold">{name}</span>
        {live && <span className="shrink-0 tabular-nums opacity-85">· {mmss(call.seconds)}</span>}
      </div>
      <div className="absolute right-3 top-3 w-[26%] min-w-[96px] max-w-[200px] overflow-hidden rounded-ctl border border-white/25 bg-[#2a2826] shadow-lg">
        <video ref={call.localRef} autoPlay playsInline muted aria-label="Your camera" data-call-local
          className={cx('block aspect-video w-full object-cover [transform:scaleX(-1)]', cam !== 'on' && 'invisible')} />
        {cam !== 'on' && <span className="absolute inset-0 grid place-items-center pb-4 text-white/70"><Icon name="video-off" className="h-5 w-5" /></span>}
        <span className="absolute bottom-1 left-1 rounded-full bg-black/55 px-2 py-0.5 text-[11px] font-semibold text-white">
          You{cam === 'none' ? ' · audio only' : ''}{muted ? ' · muted' : ''}
        </span>
      </div>
      {live && <div className="absolute inset-x-0 bottom-3 flex justify-center gap-2.5">{controls(call, 'glass')}</div>}
    </div>
  );
}

/** Counsellor's note for Aria: typed, or a voice note transcribed to text (audio isn't kept). */
export function CareNotePanel({ sessionId, onClose, onSaved }: { sessionId: string; onClose: () => void; onSaved?: () => void }) {
  const [text, setText] = useState('');
  const [busy, setBusy] = useState<'' | 'rec' | 'transcribing' | 'saving'>('');
  const [msg, setMsg] = useState('');
  const rec = useRef<MediaRecorder | null>(null);

  const record = async () => {
    if (busy === 'rec') { rec.current?.stop(); return; }
    setMsg('');
    let stream: MediaStream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: MIC }); }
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
    try { await saveCareNote(sessionId, text.trim()); setText(''); setMsg('Saved. Aria will use it as background from the next message on.'); onSaved?.(); }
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
