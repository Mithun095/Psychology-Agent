import { useState } from 'react';
import { Card, Button } from './ui';
import * as api from '../lib/api';
import Link from 'next/link';

const EMA_QUESTIONS = [
  { id: 'ema_sleep', text: 'How have you been sleeping lately?', left: 'Great', right: 'Terrible' },
  { id: 'ema_stress', text: 'How stressed have you felt today?', left: 'Calm', right: 'Overwhelmed' },
  { id: 'ema_energy', text: 'How are your energy levels today?', left: 'High', right: 'Exhausted' }
];

export function EmaWidget({ onComplete }: { onComplete: () => void }) {
  const [q] = useState(() => EMA_QUESTIONS[Math.floor(Math.random() * EMA_QUESTIONS.length)]);
  const [score, setScore] = useState<number | null>(null);
  const [submitted, setSubmitted] = useState(false);
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    if (score === null) return;
    setBusy(true);
    try {
      await api.submitScreener(q.id, [score]);
      setSubmitted(true);
      setTimeout(onComplete, 4000);
    } catch (e) {
      console.error(e);
    } finally {
      setBusy(false);
    }
  };

  if (submitted) {
    const isStruggling = score !== null && score >= 4;
    return (
      <Card className={`animate-fade-in p-5 ${isStruggling ? 'bg-warm/10 border-warm/20' : 'bg-primary/10 border-primary/20'}`}>
        <p className="text-[14px] font-medium text-ink">Thanks for checking in.</p>
        {isStruggling && (
          <div className="mt-2 text-[13px] text-muted">
            <p>It sounds like things are a bit tough right now.</p>
            <Link href="/chat" className="inline-block mt-2 font-medium text-primary hover:underline">
              I'm here if you want to talk about it →
            </Link>
          </div>
        )}
      </Card>
    );
  }

  return (
    <Card className="p-5 border-l-4 border-l-primary shadow-sm">
      <div className="flex items-center gap-2 mb-3">
        <span className="text-xl">👋</span>
        <h3 className="font-semibold text-ink text-[14px]">Quick check-in</h3>
      </div>
      <p className="text-[13px] text-ink mb-5">{q.text}</p>
      
      <div className="flex justify-between items-center gap-2 mb-2">
        {[1, 2, 3, 4, 5].map(val => (
          <button 
            key={val}
            onClick={() => setScore(val)}
            className={`w-10 h-10 rounded-full flex items-center justify-center text-[14px] font-medium transition-colors ${score === val ? 'bg-primary text-white border-primary' : 'bg-surface hover:bg-surface-hover text-ink border border-line'}`}
          >
            {val}
          </button>
        ))}
      </div>
      
      <div className="flex justify-between text-[11px] text-muted uppercase tracking-wider px-1">
        <span>{q.left}</span>
        <span>{q.right}</span>
      </div>
      
      {score !== null && (
        <div className="mt-4 flex justify-end">
          <Button size="sm" onClick={submit} disabled={busy}>Save reading</Button>
        </div>
      )}
    </Card>
  );
}
