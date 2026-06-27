import { useState, useEffect, useRef } from 'react';

export function ReadAloud({ text }: { text: string }) {
  const [playing, setPlaying] = useState(false);
  const [supported, setSupported] = useState(false);
  const playingRef = useRef(false);

  useEffect(() => {
    if ('speechSynthesis' in window) setSupported(true);
    return () => { if (playingRef.current) window.speechSynthesis.cancel(); };
  }, []);

  if (!supported) return null;

  const toggle = () => {
    if (playing) {
      window.speechSynthesis.cancel();
      playingRef.current = false;
      setPlaying(false);
    } else {
      window.speechSynthesis.cancel();
      const cleanText = text.replace(/[#*`_~]/g, '');
      const u = new SpeechSynthesisUtterance(cleanText);
      u.onend = () => { playingRef.current = false; setPlaying(false); };
      u.onerror = () => { playingRef.current = false; setPlaying(false); };
      playingRef.current = true;
      setPlaying(true);
      window.speechSynthesis.speak(u);
    }
  };

  return (
    <button
      onClick={toggle}
      className={`flex items-center gap-1 rounded bg-transparent px-2 py-1 text-[11px] font-medium tracking-wide transition-colors ${
        playing ? 'text-primary bg-primary/5' : 'text-muted hover:bg-surface-hover hover:text-ink'
      }`}
      title={playing ? "Stop reading" : "Read aloud"}
    >
      {playing ? '⏹ Stop' : '▶ Listen'}
    </button>
  );
}
