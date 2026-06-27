import { useState, useEffect, useRef } from 'react';

export function ReadAloud({ text }: { text: string }) {
  const [playing, setPlaying]     = useState(false);
  const [supported, setSupported] = useState(false);
  const playingRef                = useRef(false);
  const utterRef                  = useRef<SpeechSynthesisUtterance | null>(null);

  useEffect(() => {
    if (typeof window === 'undefined') return;
    // Brave: speechSynthesis may exist but speak() is silently blocked in strict mode.
    // We detect support by checking for the API + a functional speak method.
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

    // Cancel any in-progress speech (e.g., from another ReadAloud instance)
    window.speechSynthesis.cancel();

    const cleanText = text.replace(/[#*`_~]/g, '');
    const u = new SpeechSynthesisUtterance(cleanText);

    // Ensure voices are loaded — Brave and Firefox sometimes need this
    const speak = () => {
      u.onend = () => {
        playingRef.current = false;
        utterRef.current   = null;
        setPlaying(false);
      };
      u.onerror = (e) => {
        // 'interrupted' is expected when cancelled; other errors = real failure
        if (e.error !== 'interrupted') {
          console.warn('ReadAloud TTS error:', e.error);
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

    // If voices aren't ready yet (first call in some browsers), wait for voiceschanged
    const voices = window.speechSynthesis.getVoices();
    if (voices.length > 0) {
      speak();
    } else {
      const onVoices = () => {
        window.speechSynthesis.removeEventListener('voiceschanged', onVoices);
        speak();
      };
      window.speechSynthesis.addEventListener('voiceschanged', onVoices);
      // Fallback: if voiceschanged never fires (Brave strict mode), speak anyway after 300ms
      setTimeout(() => {
        window.speechSynthesis.removeEventListener('voiceschanged', onVoices);
        if (!playingRef.current) speak();
      }, 300);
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
