import { useEffect, useRef, useState } from 'react';
import { speak, stopSpeaking } from '../lib/tts';
import { TypingThread } from './ui';

/** "Listen" button under a reply — Aria's expressive voice, tuned to the reply's mood. */
export function ReadAloud({ text, mood }: { text: string; mood?: string }) {
  const [state, setState] = useState<'idle' | 'loading' | 'playing' | 'blocked'>('idle');
  const mine = useRef(false);

  useEffect(() => () => { if (mine.current) stopSpeaking(); }, []);

  if (state === 'blocked') return (
    <span className="rounded-full px-2.5 py-1 text-[13px] text-warm-deep">Voice blocked by this browser</span>
  );

  const toggle = () => {
    if (state !== 'idle') { stopSpeaking(); mine.current = false; setState('idle'); return; }
    mine.current = true;
    setState('loading');
    speak(text, mood, () => setState('playing'))
      .then(() => setState('idle'))
      .catch(() => setState('blocked'))
      .finally(() => { mine.current = false; });
  };

  const playing = state !== 'idle';
  return (
    <button
      onClick={toggle}
      className={`flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[13px] font-medium transition-colors ${
        playing ? 'bg-primary-soft text-primary-deep' : 'text-muted hover:bg-canvas-2 hover:text-ink'}`}
      title={playing ? 'Stop reading' : 'Read aloud'}
      aria-label={state === 'loading' ? 'Preparing voice, click to cancel' : playing ? 'Stop reading aloud' : 'Read message aloud'}
    >
      {state === 'loading' ? <><TypingThread label="Preparing voice" /> Getting ready</> : <>
        {/* Drawn icons: the ⏹/▶ glyphs render as colour emoji on some systems. */}
        <svg className="h-2.5 w-2.5" viewBox="0 0 10 10" fill="currentColor" aria-hidden>
          {playing ? <rect x="1.5" y="1.5" width="7" height="7" rx="1.2" /> : <path d="M2.5 1.3v7.4a.5.5 0 0 0 .76.43l6-3.7a.5.5 0 0 0 0-.86l-6-3.7a.5.5 0 0 0-.76.43z" />}
        </svg>
        {playing ? 'Stop' : 'Listen'}
      </>}
    </button>
  );
}
