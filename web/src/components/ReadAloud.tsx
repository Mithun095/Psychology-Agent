import { useState, useEffect, useRef } from 'react';

export function ReadAloud({ text }: { text: string }) {
  const [playing, setPlaying]     = useState(false);
  const [supported, setSupported] = useState(false);
  const playingRef                = useRef(false);
  const utterRef                  = useRef<SpeechSynthesisUtterance | null>(null);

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

  const toggle = () => {
    if (playing) {
      window.speechSynthesis.cancel();
      playingRef.current = false;
      setPlaying(false);
      utterRef.current = null;
      return;
    }

    window.speechSynthesis.cancel();

    const cleanText = text.replace(/[#*`_~]/g, '');
    const u = new SpeechSynthesisUtterance(cleanText);

    // Guard: only call speak() once even if voiceschanged fires many times (Brave loads
    // voices one-by-one and fires the event for each).
    let spoken = false;
    const speak = () => {
      if (spoken) return;
      spoken = true;

      u.onend = () => {
        playingRef.current = false;
        utterRef.current   = null;
        setPlaying(false);
      };
      u.onerror = (e) => {
        if (e.error === 'interrupted') {
          // Expected when cancelled — not an error.
        } else if (e.error === 'not-allowed' || e.error === 'synthesis-unavailable') {
          // Brave (Aggressive shields) blocks TTS. Hide button so it doesn't reappear.
          setSupported(false);
        }
        playingRef.current = false;
        utterRef.current   = null;
        setPlaying(false);
      };
      playingRef.current = true;
      utterRef.current   = u;
      setPlaying(true);
      window.speechSynthesis.speak(u);
    };

    const voices = window.speechSynthesis.getVoices();
    if (voices.length > 0) {
      speak();
    } else {
      // { once: true } ensures onVoices is called exactly once even if voiceschanged
      // fires repeatedly (Chrome/Brave emit it per-voice as voices load).
      window.speechSynthesis.addEventListener('voiceschanged', speak, { once: true });
      // Fallback if voiceschanged never fires (some Brave configs).
      setTimeout(() => speak(), 400);
    }
  };

  return (
    <button
      onClick={toggle}
      className={`flex items-center gap-1 rounded bg-transparent px-2 py-1 text-[11px] font-medium tracking-wide transition-colors ${
        playing ? 'bg-primary/5 text-primary' : 'text-muted hover:bg-surface-hover hover:text-ink'
      }`}
      title={playing ? 'Stop reading' : 'Read aloud'}
      aria-label={playing ? 'Stop reading aloud' : 'Read message aloud'}
    >
      {playing ? '⏹ Stop' : '▶ Listen'}
    </button>
  );
}
