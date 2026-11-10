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
    if (saving) return; // a double-click must not log the practice twice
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
    <Card className="p-5 shadow-warm-2 sm:p-8">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <p className="eyebrow">{moduleTitle || 'DBT skill'}</p>
          <h2 className="mt-1 font-display text-[1.6rem] font-medium leading-tight tracking-[-0.015em] text-ink">{skill.title}</h2>
          <p className="mt-1 text-[15px] text-muted">
            {rating_screen ? 'All steps done' : `Step ${stepIndex + 1} of ${total}`}, about {skill.duration_minutes} min
          </p>
        </div>
        <Button variant="ghost" size="sm" onClick={onCancel} disabled={saving}>Close</Button>
      </div>
      <div className="mt-4 h-1.5 w-full overflow-hidden rounded-full bg-line"
        role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={progress} aria-label="Exercise progress">
        <div className="h-full rounded-full bg-thread transition-all duration-500 ease-out" style={{ width: `${progress}%` }} />
      </div>

      {error && <Banner tone="signal" className="mt-4">{error}</Banner>}

      {!rating_screen ? (
        <>
          {stepIndex === 0 && (
            <p className="mt-6 max-w-[62ch] rounded-ctl bg-surface-2 px-4 py-3 text-[15px] leading-relaxed text-ink-2">
              <span className="font-semibold text-ink">When it helps: </span>{skill.when_to_use}
            </p>
          )}
          <p key={stepIndex} className="mt-7 max-w-[60ch] animate-rise font-display text-[1.35rem] leading-[1.45] text-ink" aria-live="polite">
            {skill.steps[stepIndex]}
          </p>
          <div className="mt-8 flex items-center justify-between gap-3 border-t border-line pt-5">
            <Button variant="ghost" onClick={() => setStepIndex(stepIndex - 1)} disabled={stepIndex === 0}>Back</Button>
            <Button onClick={() => setStepIndex(stepIndex + 1)}>{stepIndex + 1 === total ? 'Finish' : 'Next step'}</Button>
          </div>
        </>
      ) : saving ? (
        <div className="mt-8 flex items-center gap-2 text-muted"><Spinner /> Saving…</div>
      ) : (
        <>
          <p className="mt-7 font-display text-[1.35rem] font-medium leading-snug text-ink">Nice work. Did this help?</p>
          <p className="mt-1 max-w-[60ch] text-[15px] leading-relaxed text-muted">Optional, and there&apos;s no wrong answer. Some skills feel hard the first few times.</p>
          <div className="mt-5 grid grid-cols-5 gap-1.5 sm:gap-2" role="radiogroup" aria-label="How much did this help?">
            {RATINGS.map(r => {
              const on = rating === r.value;
              return (
                <button
                  key={r.value}
                  type="button"
                  role="radio"
                  aria-checked={on}
                  onClick={() => setRating(r.value)}
                  className={cx('relative flex flex-col items-center rounded-ctl border px-1 pb-2.5 pt-3 text-center transition-colors sm:px-2',
                    on ? 'border-thread bg-primary-soft text-primary-deep' : 'border-line-2 bg-surface text-ink hover:border-thread')}
                >
                  <span aria-hidden className={cx('absolute right-1.5 top-1.5 grid h-4 w-4 place-items-center rounded-full transition-opacity',
                    on ? 'bg-thread opacity-100' : 'opacity-0')}>
                    <svg viewBox="0 0 12 12" className="h-2.5 w-2.5"><path d="M2.5 6.2l2.3 2.3 4.7-5" fill="none" stroke="rgb(var(--surface))" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></svg>
                  </span>
                  <span className="font-display text-[1.4rem] font-medium leading-none">{r.value}</span>
                  <span className={cx('mt-1.5 text-[11px] leading-tight sm:text-[13px]', on ? 'text-primary-deep' : 'text-muted')}>{r.label}</span>
                </button>
              );
            })}
          </div>
          <div className="mt-8 flex items-center justify-between gap-3 border-t border-line pt-5">
            <Button variant="ghost" onClick={() => finish(undefined)}>Skip rating</Button>
            <Button onClick={() => finish(rating)} disabled={rating === undefined}>Save</Button>
          </div>
        </>
      )}
    </Card>
  );
}
