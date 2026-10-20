import { useEffect, useState, useCallback } from 'react';
import { Shell } from '../components/Shell';
import { Button, Card, Chip, Banner, Spinner, Input, cx } from '../components/ui';
import { useRequireAuth } from '../lib/auth';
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
      <div className="mb-6">
        <div className="flex items-center justify-between">
          <div>
            <span className="eyebrow">Safety Plan Builder</span>
            <p className="mt-1 text-[13px] text-muted">Step {stepIndex + 1} of {total}</p>
          </div>
          <button onClick={onCancel} className="text-[13px] text-muted hover:text-ink">Cancel</button>
        </div>
        <div className="mt-3 h-1.5 w-full rounded-full bg-line overflow-hidden">
          <div className="h-full rounded-full bg-primary transition-all duration-500 ease-out"
            style={{ width: `${progress}%` }} />
        </div>
      </div>

      {error && <Banner tone="signal" className="mb-4">{error}</Banner>}

      <Card className="p-6 md:p-8">
        <h2 className="font-display text-2xl font-semibold text-ink leading-snug">
          {currentTpl.title}
        </h2>
        <p className="mt-2 text-[14px] leading-relaxed text-muted">{currentTpl.description}</p>
        
        <div className="mt-6 rounded-xl border border-mind/20 bg-mind-soft/30 p-4">
          <span className="text-[13px] font-medium text-mind">Prompt:</span>
          <p className="mt-1 text-[14px] text-ink">{currentTpl.prompt}</p>
          <div className="mt-3 text-[12px] text-muted">
            <span className="font-medium">Examples:</span> {currentTpl.examples.join(' • ')}
          </div>
        </div>

        <div className="mt-8 space-y-3">
          {currentStep.items.map((item, idx) => (
            <div key={idx} className="flex items-center gap-2">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-ink/5 text-[11px] text-muted font-medium">
                {idx + 1}
              </span>
              <Input
                value={item}
                onChange={e => updateItem(idx, e.target.value)}
                placeholder="Type a strategy or sign here..."
                className="flex-1 !py-2.5"
                autoFocus={idx === currentStep.items.length - 1 && idx > 0}
              />
              <button
                onClick={() => removeItem(idx)}
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-muted hover:bg-signal-soft hover:text-signal transition-colors"
                title="Remove"
              >
                ✕
              </button>
            </div>
          ))}
          <button
            onClick={addItem}
            className="flex items-center gap-1.5 text-[13px] font-medium text-primary hover:text-primary-deep"
          >
            <span className="text-lg leading-none">+</span> Add another
          </button>
        </div>

        <div className="mt-8 flex items-center justify-between border-t border-line pt-6">
          <Button variant="ghost" onClick={back} disabled={stepIndex === 0}>
            ← Back
          </Button>
          <Button onClick={next}>
            {stepIndex + 1 === total ? 'Save Safety Plan' : 'Next Step →'}
          </Button>
        </div>
      </Card>
    </div>
  );
}

/* ---------------------------------------------------------------- Dashboard */
export default function SafetyPlanPage() {
  const { user } = useRequireAuth();
  const [template, setTemplate] = useState<SafetyPlanStepTemplate[]>([]);
  const [plan, setPlan] = useState<SafetyPlan | null>(null);
  const [loading, setLoading] = useState(true);
  const [view, setView] = useState<'dashboard' | 'wizard'>('dashboard');
  const [loadError, setLoadError] = useState('');

  const loadData = useCallback(async () => {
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
      {loadError && <Banner tone="signal" className="mb-4">{loadError}</Banner>}
      {loading ? (
        <div className="flex items-center gap-2 text-muted"><Spinner /> Loading safety plan…</div>
      ) : view === 'wizard' && template.length > 0 ? (
        <PlanWizard
          template={template}
          existing={plan}
          onDone={(p) => { setPlan(p); setView('dashboard'); }}
          onCancel={() => setView('dashboard')}
        />
      ) : (
        <div className="animate-rise max-w-3xl mx-auto">
          <div className="mb-6 flex flex-col md:flex-row md:items-end justify-between gap-4">
            <div>
              <span className="eyebrow">Evidence-based tool</span>
              <h1 className="mt-1 font-display text-3xl font-semibold tracking-tight">Your Safety Plan</h1>
              <p className="mt-1 text-[14px] text-muted">
                A brief, co-created plan to help you navigate moments of intense distress.
              </p>
            </div>
            <Button onClick={() => setView('wizard')}>
              {plan ? 'Update Plan' : 'Create Plan'}
            </Button>
          </div>

          {!plan ? (
            <Card className="p-10 text-center flex flex-col items-center">
              <div className="flex h-16 w-16 items-center justify-center rounded-full bg-primary-soft text-primary text-2xl mb-4">
                🛡️
              </div>
              <h2 className="text-lg font-semibold text-ink">You don't have a safety plan yet.</h2>
              <p className="mt-2 max-w-md text-[14px] text-muted leading-relaxed">
                The Stanley-Brown Safety Plan is a step-by-step guide you create for yourself,
                filled with your own warning signs and coping strategies. It acts as a roadmap
                when things feel overwhelming.
              </p>
              <Button className="mt-6" onClick={() => setView('wizard')}>Start Building</Button>
            </Card>
          ) : (
            <div className="space-y-6">
              <div className="flex items-center gap-3">
                <Chip tone="primary">Active · Version {plan.version}</Chip>
                <span className="text-[12px] text-muted font-mono">
                  Last updated {new Date(plan.updated_at || plan.created_at || '').toLocaleDateString()}
                </span>
              </div>
              
              {plan.steps.map(step => (
                <Card key={step.step_number} className="p-6">
                  <div className="flex items-center gap-3 mb-4">
                    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-ink/5 text-[13px] font-semibold text-muted">
                      {step.step_number}
                    </span>
                    <h3 className="font-display text-lg font-semibold text-ink">
                      {step.title}
                    </h3>
                  </div>
                  {step.items.length > 0 ? (
                    <ul className="space-y-2 pl-[44px]">
                      {step.items.map((item, idx) => (
                        <li key={idx} className="relative text-[14px] text-ink leading-relaxed">
                          <span className="absolute -left-4 top-1.5 h-1.5 w-1.5 rounded-full bg-primary/40" />
                          {item}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="pl-[44px] text-[13px] text-muted italic">No items added for this step.</p>
                  )}
                </Card>
              ))}
            </div>
          )}
        </div>
      )}
    </Shell>
  );
}
