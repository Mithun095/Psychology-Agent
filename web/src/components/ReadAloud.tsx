import { useState, useEffect } from 'react';

export function ReadAloud({ text }: { text: string }) {
  const [playing, setPlaying] = useState(false);
  const [supported, setSupported] = useState(false);

  useEffect(() => {
    if ('speechSynthesis' in window) {
      setSupported(true);
      // Clean up on unmount
      return () => {
        if (playing) window.speechSynthesis.cancel();
      };
    }
  }, [playing]);

  if (!supported) return null;

  const toggle = () => {
    if (playing) {
      window.speechSynthesis.cancel();
      setPlaying(false);
    } else {
      window.speechSynthesis.cancel();
      // Very basic markdown strip
      const cleanText = text.replace(/[#*`_~]/g, '');
      const u = new SpeechSynthesisUtterance(cleanText);
      u.onend = () => setPlaying(false);
      u.onerror = () => setPlaying(false);
      
      // Try to pick a good English voice if available
      const voices = window.speechSynthesis.getVoices();
      const enVoice = voices.find(v => v.lang.startsWith('en-') && (v.name.includes('Google') || v.name.includes('Samantha') || v.name.includes('Siri')));
      if (enVoice) u.voice = enVoice;
      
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
