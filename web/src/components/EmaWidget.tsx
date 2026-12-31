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
  const [error, setError] = useState('');

  const submit = async () => {
    if (score === null) return;
    setBusy(true); setError('');
    try {
      await api.submitScreener(q.id, [score]);
      setSubmitted(true);
      // A hard day gets a supportive note with a link to talk: leave it on screen to be read.
      if (score < 4) setTimeout(onComplete, 4000);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not save your check-in. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  if (submitted) {
    const isStruggling = score !== null && score >= 4;
    return (
      <Card className={isStruggling ? 'bg-surface-2 p-6' : 'border-ok/25 bg-ok-soft p-6'}>
        <p role="status" className="font-display text-[1.2rem] font-medium tracking-[-0.015em] text-ink">Thanks for checking in.</p>
        {isStruggling && (
          <div className="mt-2 text-[15px] leading-relaxed text-muted">
            <p>It sounds like things are a bit tough right now.</p>
            <Link href="/chat" className="link mt-3 inline-block">I&apos;m here if you want to talk about it</Link>
          </div>
        )}
      </Card>
    );
  }

  return (
    <Card className="p-6">
      <h2 className="font-display text-[1.3rem] font-medium tracking-[-0.015em] text-ink">Quick check-in</h2>
      <p id={`${q.id}-q`} className="mt-1 text-[15px] text-ink-2">{q.text}</p>

      <div role="group" aria-labelledby={`${q.id}-q`} className="mt-5 flex gap-2">
        {[1, 2, 3, 4, 5].map(val => (
          <button
            key={val}
            type="button"
            onClick={() => setScore(val)}
            aria-pressed={score === val}
            aria-label={`${val} of 5${val === 1 ? `, ${q.left}` : val === 5 ? `, ${q.right}` : ''}`}
            className={`h-11 flex-1 rounded-ctl border text-[15px] font-semibold transition-colors ${score === val ? 'border-primary bg-primary text-on-primary' : 'border-line-2 bg-surface text-ink hover:bg-surface-2'}`}
          >
            {val}
          </button>
        ))}
      </div>

      <div className="mt-2 flex justify-between text-[13px] text-muted" aria-hidden="true">
        <span>{q.left}</span>
        <span>{q.right}</span>
      </div>

      {error && <p role="alert" className="mt-4 text-[14px] text-warm-deep">{error}</p>}
      {score !== null && (
        <div className="mt-5 flex justify-end">
          <Button size="sm" onClick={submit} disabled={busy}>Save reading</Button>
        </div>
      )}
    </Card>
  );
}
