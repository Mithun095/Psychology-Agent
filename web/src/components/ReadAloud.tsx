import { useEffect, useRef, useState } from 'react';
import { speak, stopSpeaking } from '../lib/tts';

/** "Listen" button under a reply — Aria's expressive voice, tuned to the reply's mood. */
export function ReadAloud({ text, mood }: { text: string; mood?: string }) {
  const [state, setState] = useState<'idle' | 'playing' | 'blocked'>('idle');
  const mine = useRef(false);

  useEffect(() => () => { if (mine.current) stopSpeaking(); }, []);

  if (state === 'blocked') return (
    <span className="rounded px-2 py-1 text-[11px] text-warm-deep">Voice blocked by this browser</span>
  );

  const toggle = () => {
    if (state === 'playing') { stopSpeaking(); mine.current = false; setState('idle'); return; }
    mine.current = true;
    setState('playing');
    speak(text, mood)
      .then(() => setState('idle'))
      .catch(() => setState('blocked'))
      .finally(() => { mine.current = false; });
  };

  const playing = state === 'playing';
  return (
    <button
      onClick={toggle}
      className={`flex items-center gap-1 rounded px-2 py-1 text-[11px] font-medium tracking-wide transition-colors ${
        playing ? 'bg-primary/5 text-primary' : 'text-muted hover:bg-ink/5 hover:text-ink'}`}
      title={playing ? 'Stop reading' : 'Read aloud'}
      aria-label={playing ? 'Stop reading aloud' : 'Read message aloud'}
    >
      {playing ? '⏹ Stop' : '▶ Listen'}
    </button>
  );
}
