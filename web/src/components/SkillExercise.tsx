import { useState } from 'react';
import { Banner, Button, Card, Spinner, cx } from './ui';
import { logSkillPractice } from '../lib/api';
import type { DbtSkill, SkillPractice } from '../lib/api';

const RATINGS: { value: number; label: string }[] = [
  { value: 1, label: 'Not at all' },
  { value: 2, label: 'A little' },
  { value: 3, label: 'Somewhat' },
  { value: 4, label: 'Quite a bit' },
  { value: 5, label: 'A lot' },
];

/** Step-by-step DBT exercise, ending with an optional "did this help?" rating.
 *  `messageId` links the practice to the Aria reply that suggested it. */
export function SkillExercise({
  skill, moduleId, moduleTitle, messageId, onDone, onCancel,
}: {
  skill: DbtSkill;
  moduleId: string;
  moduleTitle?: string;
  messageId?: string;
  onDone: (practice: SkillPractice) => void;
  onCancel: () => void;
}) {
  const [stepIndex, setStepIndex] = useState(0);
  const [rating, setRating] = useState<number | undefined>();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const total = skill.steps.length;
  const rating_screen = stepIndex >= total;
  const progress = Math.round((Math.min(stepIndex + 1, total) / total) * 100);

  const finish = async (withRating?: number) => {
    setSaving(true);
    setError('');
    try {
      onDone(await logSkillPractice(moduleId, skill.id, withRating, messageId));
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : 'Could not save your practice');
      setSaving(false);
    }
  };

  return (
    <Card className="p-6 md:p-8">
      <div className="flex items-start justify-between gap-4">
        <div>
          <span className="eyebrow">{moduleTitle || 'DBT skill'}</span>
          <h2 className="mt-1 font-display text-2xl font-semibold leading-snug text-ink">{skill.title}</h2>
          <p className="mt-1 text-[13px] text-muted">
            {rating_screen ? 'All steps done' : `Step ${stepIndex + 1} of ${total}`} · about {skill.duration_minutes} min
          </p>
        </div>
        <button onClick={onCancel} disabled={saving} className="text-[13px] text-muted hover:text-ink">Close</button>
      </div>
      <div className="mt-4 h-1.5 w-full overflow-hidden rounded-full bg-line">
        <div className="h-full rounded-full bg-primary transition-all duration-500 ease-out" style={{ width: `${progress}%` }} />
      </div>

      {error && <Banner tone="signal" className="mt-4">{error}</Banner>}

      {!rating_screen ? (
        <>
          {stepIndex === 0 && (
            <p className="mt-6 rounded-xl border border-mind/20 bg-mind-soft/30 p-4 text-[13px] leading-relaxed text-ink">
              <span className="font-medium text-mind">When it helps: </span>{skill.when_to_use}
            </p>
          )}
          <p className="mt-6 text-[16px] leading-relaxed text-ink" aria-live="polite">{skill.steps[stepIndex]}</p>
          <div className="mt-8 flex items-center justify-between border-t border-line pt-6">
            <Button variant="ghost" onClick={() => setStepIndex(stepIndex - 1)} disabled={stepIndex === 0}>← Back</Button>
            <Button onClick={() => setStepIndex(stepIndex + 1)}>{stepIndex + 1 === total ? 'Finish' : 'Next step →'}</Button>
          </div>
        </>
      ) : saving ? (
        <div className="mt-8 flex items-center gap-2 text-muted"><Spinner /> Saving…</div>
      ) : (
        <>
          <p className="mt-6 text-[16px] font-medium text-ink">Nice work. Did this help?</p>
          <p className="mt-1 text-[13px] text-muted">Optional, and there's no wrong answer. Some skills feel hard the first few times.</p>
          <div className="mt-4 grid grid-cols-5 gap-2" role="radiogroup" aria-label="How much did this help?">
            {RATINGS.map(r => (
              <button
                key={r.value}
                role="radio"
                aria-checked={rating === r.value}
                onClick={() => setRating(r.value)}
                className={cx('rounded-xl border px-1 py-3 text-center transition-colors sm:px-2',
                  rating === r.value ? 'border-primary bg-primary-soft text-primary' : 'border-line hover:border-primary/50')}
              >
                <div className="text-lg font-semibold">{r.value}</div>
                <div className="mt-0.5 text-[10px] leading-tight text-muted sm:text-[11px]">{r.label}</div>
              </button>
            ))}
          </div>
          <div className="mt-8 flex items-center justify-between border-t border-line pt-6">
            <Button variant="ghost" onClick={() => finish(undefined)}>Skip rating</Button>
            <Button onClick={() => finish(rating)} disabled={rating === undefined}>Save</Button>
          </div>
        </>
      )}
    </Card>
  );
}
