import { useState, useEffect, useRef } from 'react';

export function ReadAloud({ text }: { text: string }) {
  const [state, setState]       = useState<'idle' | 'loading' | 'playing' | 'blocked'>('idle');
  const [supported, setSupported] = useState(false);
  const playingRef              = useRef(false);

  useEffect(() => {
    if (typeof window === 'undefined') return;
    if ('speechSynthesis' in window && typeof window.speechSynthesis.speak === 'function') {
      setSupported(true);
    }
    return () => {
      if (playingRef.current) window.speechSynthesis?.cancel();
    };
  }, []);

  if (!supported) return null;
  if (state === 'blocked') return (
    <span className="rounded px-2 py-1 text-[11px] text-amber-500/80">
      TTS blocked — lower Brave shields for localhost
    </span>
  );

  const stop = () => {
    window.speechSynthesis.cancel();
    playingRef.current = false;
    setState('idle');
  };

  const toggle = () => {
    if (state === 'playing') { stop(); return; }
    if (state === 'loading') return;

    window.speechSynthesis.cancel();
    setState('loading'); // immediate feedback

    const cleanText = text.replace(/[#*`_~\[\]>]/g, '').replace(/\n+/g, ' ');
    const u = new SpeechSynthesisUtterance(cleanText);
    u.rate = 1.0;

    // spoken guard: even if voiceschanged fires many times (Brave loads one voice at a time),
    // we only call speak() once per click.
    let spoken = false;
    const speak = () => {
      if (spoken) return;
      spoken = true;

      u.onend = () => {
        playingRef.current = false;
        setState('idle');
      };
      u.onerror = (e) => {
        playingRef.current = false;
        if (e.error === 'interrupted') {
          setState('idle');
          return;
        }
        // Any other error (not-allowed, synthesis-failed, synthesis-unavailable, network…)
        // means TTS doesn't work in this browser / with current settings.
        setState('blocked');
      };

      playingRef.current = true;
      setState('playing');
      window.speechSynthesis.speak(u);
    };

    const voices = window.speechSynthesis.getVoices();
    if (voices.length > 0) {
      speak();
    } else {
      // Wait for voices to load. { once: true } prevents multiple fires (Brave/Chrome load
      // voices one-by-one and each triggers voiceschanged).
      window.speechSynthesis.addEventListener('voiceschanged', speak, { once: true });
      // Hard fallback: if voiceschanged never fires within 600ms (Brave strict mode),
      // try anyway — speak() will either work or hit onerror → 'blocked' state.
      setTimeout(speak, 600);
    }
  };

  const label  = state === 'loading' ? '…' : state === 'playing' ? '⏹ Stop' : '▶ Listen';
  const active = state === 'playing' || state === 'loading';

  return (
    <button
      onClick={toggle}
      disabled={state === 'loading'}
      className={`flex items-center gap-1 rounded bg-transparent px-2 py-1 text-[11px] font-medium tracking-wide transition-colors ${
        active ? 'bg-primary/5 text-primary' : 'text-muted hover:bg-surface-hover hover:text-ink'
      } disabled:cursor-wait`}
      title={state === 'playing' ? 'Stop reading' : 'Read aloud'}
      aria-label={state === 'playing' ? 'Stop reading aloud' : 'Read message aloud'}
    >
      {label}
    </button>
  );
}
