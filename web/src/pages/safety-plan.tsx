import { useEffect, useState, useCallback } from 'react';
import { Shell } from '../components/Shell';
import { Button, Card, Chip, Banner, Spinner, Input, cx } from '../components/ui';
import { useRequireAuth } from '../lib/auth';
import { LoadError } from '../components/LoadError';
import * as api from '../lib/api';
import type { SafetyPlan, SafetyPlanStep, SafetyPlanStepTemplate } from '../lib/api';

/* ---------------------------------------------------------------- Wizard */
function PlanWizard({
  template, existing, onDone, onCancel,
}: {
  template: SafetyPlanStepTemplate[];
  existing: SafetyPlan | null;
  onDone: (plan: SafetyPlan) => void;
  onCancel: () => void;
}) {
  const [stepIndex, setStepIndex] = useState(0);
  const [steps, setSteps] = useState<SafetyPlanStep[]>(
    template.map(t => {
      const existingStep = existing?.steps.find(s => s.step_number === t.step_number);
      return {
        step_number: t.step_number,
        title: t.title,
        items: existingStep ? [...existingStep.items] : [''],
      };
    })
  );
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const currentTpl = template[stepIndex];
  const currentStep = steps[stepIndex];
  const total = template.length;
  const progress = Math.round((stepIndex / total) * 100);

  const updateItem = (itemIndex: number, value: string) => {
    const nextSteps = [...steps];
    nextSteps[stepIndex].items[itemIndex] = value;
    setSteps(nextSteps);
  };

  const addItem = () => {
    const nextSteps = [...steps];
    nextSteps[stepIndex].items.push('');
    setSteps(nextSteps);
  };

  const removeItem = (itemIndex: number) => {
    const nextSteps = [...steps];
    nextSteps[stepIndex].items.splice(itemIndex, 1);
    if (nextSteps[stepIndex].items.length === 0) {
      nextSteps[stepIndex].items.push('');
    }
    setSteps(nextSteps);
  };

  const next = async () => {
    if (submitting) return;
    if (stepIndex + 1 < total) {
      setStepIndex(stepIndex + 1);
    } else {
      setSubmitting(true);
      setError('');
      try {
        // Clean up empty items before saving
        const cleanedSteps = steps.map(s => ({
          ...s,
          items: s.items.filter(i => i.trim() !== '')
        }));
        const res = await api.saveSafetyPlan(cleanedSteps);
        onDone(res.plan);
      } catch (e: unknown) {
        setError(e instanceof Error ? e.message : 'Submission failed');
        setSubmitting(false);
      }
    }
  };

  const back = () => {
    if (stepIndex > 0) setStepIndex(stepIndex - 1);
  };

  if (submitting) {
    return (
      <Card className="mx-auto max-w-xl animate-rise p-8 text-center">
        <Spinner className="!h-8 !w-8" />
        <p className="mt-4 text-muted">Saving your safety plan…</p>
      </Card>
    );
  }

  return (
    <div className="mx-auto max-w-2xl animate-rise">
      <div className="mb-5">
        <div className="flex items-start justify-between gap-4">
          <div>
            <p className="eyebrow">Building your safety plan</p>
            <p className="mt-1 text-[15px] text-muted">Step {stepIndex + 1} of {total}</p>
          </div>
          <Button variant="ghost" size="sm" onClick={onCancel}>Cancel</Button>
        </div>
        <ol aria-label="Steps" className="mt-4 flex gap-1.5">
          {template.map((t, i) => (
            <li key={t.step_number} aria-current={i === stepIndex ? 'step' : undefined}
              className={cx('h-1.5 flex-1 rounded-full transition-colors duration-500',
                i < stepIndex ? 'bg-thread' : i === stepIndex ? 'bg-thread/50' : 'bg-line')}>
              <span className="sr-only">{t.title}{i < stepIndex ? ', done' : ''}</span>
            </li>
          ))}
        </ol>
        <span className="sr-only" aria-live="polite">{progress}% done</span>
      </div>

      {error && <Banner tone="warm" className="mb-4">{error}</Banner>}

      <Card className="p-5 shadow-warm-2 sm:p-8">
        <div className="flex items-start gap-4">
          <span aria-hidden className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-primary-soft font-display text-[1.2rem] font-medium text-primary-deep">
            {currentTpl.step_number}
          </span>
          <div className="min-w-0">
            <h2 className="font-display text-[1.6rem] font-medium leading-tight tracking-[-0.015em] text-ink">
              {currentTpl.title}
            </h2>
            <p className="mt-2 max-w-[62ch] text-[15px] leading-relaxed text-muted">{currentTpl.description}</p>
          </div>
        </div>

        <div className="mt-6 rounded-ctl bg-surface-2 p-4">
          <p className="text-[16px] leading-relaxed text-ink">{currentTpl.prompt}</p>
          <p className="mt-2 text-[14px] leading-relaxed text-muted">
            For example: {currentTpl.examples.join(', ')}
          </p>
        </div>

        <div className="mt-6 space-y-2.5">
          {currentStep.items.map((item, idx) => (
            <div key={idx} className="flex items-center gap-2">
              <Input
                value={item}
                onChange={e => updateItem(idx, e.target.value)}
                placeholder="Write it in your own words"
                aria-label={`${currentTpl.title}, item ${idx + 1}`}
                className="min-w-0 flex-1"
                autoFocus={idx === currentStep.items.length - 1 && idx > 0}
              />
              <button
                type="button"
                onClick={() => removeItem(idx)}
                className="grid h-11 w-11 shrink-0 place-items-center rounded-ctl text-muted transition-colors hover:bg-ink/5 hover:text-ink"
                aria-label={`Remove item ${idx + 1}`}
                title="Remove"
              >
                <svg viewBox="0 0 16 16" aria-hidden className="h-4 w-4"><path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" /></svg>
              </button>
            </div>
          ))}
          <Button variant="ghost" size="sm" onClick={addItem} className="-ml-3.5">
            <svg viewBox="0 0 16 16" aria-hidden className="h-4 w-4"><path d="M8 3v10M3 8h10" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" /></svg>
            Add another
          </Button>
        </div>

        <div className="mt-7 flex items-center justify-between gap-3 border-t border-line pt-5">
          <Button variant="ghost" onClick={back} disabled={stepIndex === 0}>
            Back
          </Button>
          <Button onClick={next}>
            {stepIndex + 1 === total ? 'Save my plan' : 'Next step'}
          </Button>
        </div>
      </Card>
    </div>
  );
}

/* ---------------------------------------------------------------- Dashboard */
export default function SafetyPlanPage() {
  const { user } = useRequireAuth(['user']);
  const [template, setTemplate] = useState<SafetyPlanStepTemplate[]>([]);
  const [plan, setPlan] = useState<SafetyPlan | null>(null);
  const [loading, setLoading] = useState(true);
  const [view, setView] = useState<'dashboard' | 'wizard'>('dashboard');
  const [loadError, setLoadError] = useState('');

  const loadData = useCallback(async () => {
    setLoadError(''); setLoading(true);
    try {
      const [t, p] = await Promise.all([
        api.getSafetyPlanTemplate(),
        api.getActiveSafetyPlan()
      ]);
      setTemplate(t.steps);
      setPlan(p.plan);
    } catch (e) {
      setLoadError(e instanceof Error ? e.message : 'Could not load this page — please refresh.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { if (user) loadData(); }, [user, loadData]);

  if (!user) return null;

  return (
    <Shell>
      {loadError && <LoadError message={loadError} onRetry={loadData} className="mb-4" />}
      {loading ? (
        <div className="flex items-center gap-2 text-muted"><Spinner /> Loading safety plan…</div>
      ) : loadError ? null : view === 'wizard' && template.length > 0 ? (
        <PlanWizard
          template={template}
          existing={plan}
          onDone={(p) => { setPlan(p); setView('dashboard'); }}
          onCancel={() => setView('dashboard')}
        />
      ) : (
        <div className="mx-auto max-w-3xl animate-rise">
          <div className="mb-8 flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
            <div className="max-w-[58ch]">
              <h1 className="display text-[clamp(2rem,4vw,3rem)]">Your safety plan</h1>
              <p className="mt-3 text-[16px] leading-relaxed text-muted">
                A short plan you write for yourself, to reach for when things feel too much.
              </p>
            </div>
            {plan && (
              <Button onClick={() => setView('wizard')} className="self-start sm:self-auto">Update my plan</Button>
            )}
          </div>

          {!plan ? (
            <div className="wash-sage rounded-hero p-6 sm:p-10">
              <h2 className="font-display text-[1.6rem] font-medium leading-tight tracking-[-0.015em] text-ink">You don&apos;t have a safety plan yet</h2>
              <p className="mt-3 max-w-[60ch] text-[16px] leading-relaxed text-ink-2">
                The Stanley-Brown safety plan is a step-by-step guide you make for yourself, with your own
                warning signs, ways to cope and people to call. It is there for the moments when things feel overwhelming.
              </p>
              <Button className="mt-6" onClick={() => setView('wizard')}>Start my plan</Button>
            </div>
          ) : (
            <div>
              <div className="mb-4 flex flex-wrap items-center gap-3">
                <Chip tone="ok">Active, version {plan.version}</Chip>
                <span className="text-[14px] text-muted">
                  Last updated {new Date(plan.updated_at || plan.created_at || '').toLocaleDateString()}
                </span>
              </div>

              <ol className="relative space-y-4">
                <span aria-hidden className="absolute bottom-8 left-[37px] top-8 w-[2px] rounded bg-thread/50 sm:left-[41px]" />
                {plan.steps.map(step => (
                  <li key={step.step_number} className="card relative flex gap-4 p-5 sm:p-6">
                    <span aria-hidden className="relative grid h-9 w-9 shrink-0 place-items-center rounded-full bg-primary-soft font-display text-[1.1rem] font-medium text-primary-deep ring-4 ring-surface">
                      {step.step_number}
                    </span>
                    <div className="min-w-0 flex-1 pt-0.5">
                      <h3 className="font-display text-[1.3rem] font-medium leading-snug tracking-[-0.015em] text-ink">
                        <span className="sr-only">Step {step.step_number}: </span>{step.title}
                      </h3>
                      {step.items.length > 0 ? (
                        <ul className="mt-2 space-y-1.5">
                          {step.items.map((item, idx) => (
                            <li key={idx} className="flex gap-2.5 text-[15px] leading-relaxed text-ink">
                              <span aria-hidden className="mt-[0.6em] h-1.5 w-1.5 shrink-0 rounded-full bg-thread" />
                              <span className="min-w-0 break-words">{item}</span>
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p className="mt-2 text-[15px] text-muted">Nothing added for this step yet.</p>
                      )}
                    </div>
                  </li>
                ))}
              </ol>
            </div>
          )}
        </div>
      )}
    </Shell>
  );
}
