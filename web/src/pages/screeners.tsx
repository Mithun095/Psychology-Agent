import { useEffect, useState, useCallback } from 'react';
import { Shell } from '../components/Shell';
import { Button, Card, Chip, Banner, Spinner, cx } from '../components/ui';
import { RichText } from '../components/RichText';
import { useRequireAuth } from '../lib/auth';
import * as api from '../lib/api';
import type { ScreenerDef, ScreenerResult } from '../lib/api';

/* ---------------------------------------------------------------- helpers */
const SEVERITY_TONE: Record<string, 'neutral' | 'primary' | 'mind' | 'warm' | 'signal'> = {
  // PHQ-9 / GAD-7
  minimal: 'primary', mild: 'mind', moderate: 'warm',
  'moderately severe': 'signal', severe: 'signal',
  // C-SSRS
  none: 'primary', low: 'mind', high: 'signal',
  // EMA
  recorded: 'neutral',
};

function pct(n: number, max: number) { return Math.round((n / max) * 100); }

/* ---------------------------------------------------------------- components */

/** Animated circular progress ring. */
function ScoreRing({ score, max, severity }: { score: number; max: number; severity: string }) {
  const r = 54, c = 2 * Math.PI * r;
  const p = pct(score, max);
  const offset = c - (p / 100) * c;
  const color = severity === 'severe' || severity === 'moderately severe' || severity === 'high' ? 'rgb(var(--signal))'
    : severity === 'moderate' ? 'rgb(var(--warm))'
    : severity === 'mild' || severity === 'low' ? 'rgb(var(--mind))' : 'rgb(var(--primary))';
  return (
    <div className="relative mx-auto h-36 w-36">
      <svg viewBox="0 0 120 120" className="h-full w-full -rotate-90">
        <circle cx="60" cy="60" r={r} fill="none" className="stroke-line" strokeWidth="10" />
        <circle cx="60" cy="60" r={r} fill="none" style={{ stroke: color }} strokeWidth="10"
          strokeLinecap="round" strokeDasharray={c} strokeDashoffset={offset}
          className="transition-[stroke-dashoffset] duration-700 ease-out" />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-3xl font-bold" style={{ color }}>{score}</span>
        <span className="text-xs text-muted">/ {max}</span>
      </div>
    </div>
  );
}

/** The question-by-question wizard. */
function ScreenerWizard({
  def, onDone, onCancel,
}: { def: ScreenerDef; onDone: (r: ScreenerResult) => void; onCancel: () => void }) {
  const [step, setStep] = useState(0);
  const [answers, setAnswers] = useState<number[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const total = def.questions.length;
  const progress = Math.round(((step) / total) * 100);

  const pick = async (value: number) => {
    // Slice to this step so a retry after a failed submit (or going back) can't over-fill.
    const next = [...answers.slice(0, step), value];
    setAnswers(next);
    if (step + 1 < total) {
      setStep(step + 1);
    } else {
      // All answered — submit
      setSubmitting(true);
      setError('');
      try {
        const result = await api.submitScreener(def.id, next);
        onDone(result);
      } catch (e: unknown) {
        setError(e instanceof Error ? e.message : 'Submission failed');
        setSubmitting(false);
      }
    }
  };

  const goBack = () => {
    if (step > 0) {
      setAnswers(a => a.slice(0, -1));
      setStep(step - 1);
    }
  };

  if (submitting) {
    return (
      <Card className="mx-auto max-w-xl animate-rise p-8 text-center">
        <Spinner className="!h-8 !w-8" />
        <p className="mt-4 text-muted">Scoring your responses…</p>
      </Card>
    );
  }

  return (
    <div className="mx-auto max-w-xl animate-rise">
      {/* Header + progress */}
      <div className="mb-6">
        <div className="flex items-center justify-between">
          <div>
            <span className="eyebrow">{def.title} — {def.subtitle}</span>
            <p className="mt-1 text-[13px] text-muted">Question {step + 1} of {total}</p>
          </div>
          <button onClick={onCancel} className="text-[13px] text-muted hover:text-ink">Cancel</button>
        </div>
        <div className="mt-3 h-1.5 w-full rounded-full bg-line overflow-hidden">
          <div className="h-full rounded-full bg-primary transition-all duration-500 ease-out"
            style={{ width: `${progress}%` }} />
        </div>
      </div>

      {error && <Banner tone="signal" className="mb-4">{error}</Banner>}

      {/* Question card */}
      <Card className="p-6">
        <p className="text-[11px] text-muted uppercase tracking-widest mb-2">{def.intro}</p>
        <h2 className="text-lg font-semibold text-ink leading-snug">
          {def.questions[step]}
        </h2>

        <div className="mt-6 grid gap-2">
          {def.options.map(opt => (
            <button key={opt.value} onClick={() => pick(opt.value)}
              className={cx(
                'w-full rounded-xl border px-4 py-3.5 text-left text-[14px] font-medium transition',
                'border-line bg-surface hover:border-primary hover:bg-primary-soft/40 hover:text-primary-deep',
                'active:scale-[0.98]',
              )}>
              <span className="mr-2 inline-flex h-6 w-6 items-center justify-center rounded-full bg-ink/5 text-[12px] text-muted">{opt.value}</span>
              {opt.label}
            </button>
          ))}
        </div>

        {step > 0 && (
          <button onClick={goBack}
            className="mt-4 flex items-center gap-1 text-[13px] text-muted hover:text-ink transition">
            ← Previous question
          </button>
        )}
      </Card>
    </div>
  );
}

/** Results screen shown after completion. */
function ResultScreen({
  result, onRetake, onBack,
}: { result: ScreenerResult; onRetake: () => void; onBack: () => void }) {
  return (
    <div className="mx-auto max-w-xl animate-rise space-y-5">
      <Card className="p-6 text-center">
        <span className="eyebrow">{result.title} — Your results</span>
        <div className="mt-4">
          <ScoreRing score={result.score} max={result.max_score} severity={result.severity} />
        </div>
        <div className="mt-3">
          <Chip tone={SEVERITY_TONE[result.severity] || 'neutral'} className="text-sm px-3 py-1.5">
            {result.severity}
          </Chip>
        </div>
        <p className="mt-4 text-[14px] leading-relaxed text-ink">{result.interpretation}</p>
        <p className="mt-3 text-[12px] text-muted">
          This is a screening tool, not a diagnosis. Please discuss your results with a qualified professional.
        </p>
      </Card>

      {result.flagged && result.crisis_resources && (
        <Banner tone="signal">
          <div className="space-y-1">
            <strong>We noticed something important.</strong>
            {result.escalated && (
              <p>We&apos;ve let our care team know — a clinician will reach out to you in your chat with Aria. Please stay safe; if you&apos;re in danger right now, call the numbers below.</p>
            )}
            <RichText text={result.crisis_resources} />
          </div>
        </Banner>
      )}

      {result.flagged && !result.crisis_resources && (
        <Banner tone="signal">
          <strong>Your responses indicate you may be going through a very difficult time.</strong>{' '}
          Please reach out to a crisis helpline or a trusted person. You don't have to face this alone.
        </Banner>
      )}

      <div className="flex gap-3">
        <Button variant="outline" className="flex-1" onClick={onBack}>All screeners</Button>
        <Button variant="soft" className="flex-1" onClick={onRetake}>Retake</Button>
      </div>
    </div>
  );
}

/** The screener picker / dashboard view. */
function ScreenerPicker({
  screeners, history, onSelect, loadingHistory,
}: { screeners: ScreenerDef[]; history: ScreenerResult[]; onSelect: (d: ScreenerDef) => void; loadingHistory: boolean }) {
  return (
    <div className="animate-rise">
      <div className="mb-6">
        <span className="eyebrow">Validated screeners</span>
        <h1 className="mt-1 font-display text-3xl font-semibold tracking-tight">Check in with yourself</h1>
        <p className="mt-1 text-[14px] text-muted">
          Evidence-based questionnaires used by clinicians worldwide. Private, scored instantly, never a diagnosis.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        {screeners.map(s => {
          const lastResult = history.find(r => r.screener === s.id);
          return (
            <button type="button" key={s.id} className="card group relative w-full overflow-hidden p-6 text-left cursor-pointer hover:shadow-lift transition-shadow"
              onClick={() => onSelect(s)}>
              <div className="flex items-start justify-between">
                <div>
                  <h3 className="font-display text-lg font-semibold text-ink group-hover:text-primary transition-colors">
                    {s.title}
                  </h3>
                  <p className="text-[13px] text-muted">{s.subtitle} · {s.questions.length} questions</p>
                </div>
                <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary-soft text-primary text-lg">
                  {s.id === 'phq9' ? '📋' : s.id === 'gad7' ? '📊' : s.id === 'cssrs' ? '🛡️' : '📝'}
                </span>
              </div>
              <p className="mt-3 text-[13px] leading-relaxed text-muted">{s.intro}</p>
              {lastResult && (
                <div className="mt-3 flex items-center gap-2 border-t border-line pt-3">
                  <Chip tone={SEVERITY_TONE[lastResult.severity] || 'neutral'}>
                    Last: {lastResult.score}/{lastResult.max_score} · {lastResult.severity}
                  </Chip>
                  {lastResult.created_at && (
                    <span className="text-[11px] text-muted font-mono">
                      {new Date(lastResult.created_at).toLocaleDateString()}
                    </span>
                  )}
                </div>
              )}
              <div className="absolute bottom-0 left-0 h-1 w-full bg-gradient-to-r from-primary/0 via-primary/40 to-primary/0 opacity-0 group-hover:opacity-100 transition-opacity" />
            </button>
          );
        })}
      </div>

      {/* Past results */}
      {!loadingHistory && history.length > 0 && (
        <div className="mt-8">
          <span className="eyebrow">Your history</span>
          <div className="mt-3 space-y-2">
            {history.slice(0, 10).map((r, i) => (
              <div key={r.id || i}
                className="flex items-center justify-between rounded-xl border border-line bg-surface px-4 py-3">
                <div className="flex items-center gap-3">
                  <span className="font-semibold text-[14px] text-ink">{r.title || r.screener.toUpperCase()}</span>
                  <Chip tone={SEVERITY_TONE[r.severity] || 'neutral'}>
                    {r.score}/{r.max_score} · {r.severity}
                  </Chip>
                  {r.flagged && <Chip tone="signal">flagged</Chip>}
                </div>
                <span className="text-[11px] text-muted font-mono">
                  {r.created_at ? new Date(r.created_at).toLocaleDateString() : ''}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- page */

type View = 'picker' | 'wizard' | 'result';

export default function ScreenersPage() {
  const { user } = useRequireAuth();
  const [screeners, setScreeners] = useState<ScreenerDef[]>([]);
  const [history, setHistory] = useState<ScreenerResult[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [view, setView] = useState<View>('picker');
  const [activeDef, setActiveDef] = useState<ScreenerDef | null>(null);
  const [lastResult, setLastResult] = useState<ScreenerResult | null>(null);
  const [loadError, setLoadError] = useState('');

  const loadData = useCallback(async () => {
    try {
      const [s, h] = await Promise.all([api.getScreeners(), api.getScreenerResults()]);
      setScreeners(s.screeners);
      setHistory(h.results);
    } catch (e) {
      setLoadError(e instanceof Error ? e.message : 'Could not load this page — please refresh.');
    } finally {
      setLoading(false);
      setLoadingHistory(false);
    }
  }, []);

  useEffect(() => { if (user) loadData(); }, [user, loadData]);

  const startScreener = (def: ScreenerDef) => {
    setActiveDef(def);
    setLastResult(null);
    setView('wizard');
  };

  const handleDone = (result: ScreenerResult) => {
    setLastResult(result);
    setView('result');
    // Refresh history in the background
    api.getScreenerResults().then(h => setHistory(h.results)).catch(() => {});
  };

  const handleRetake = () => {
    if (activeDef) {
      setLastResult(null);
      setView('wizard');
    }
  };

  const handleBack = () => {
    setView('picker');
    setActiveDef(null);
    setLastResult(null);
  };

  if (!user) return null;

  return (
    <Shell>
      {loadError && <Banner tone="signal" className="mb-4">{loadError}</Banner>}
      {loading ? (
        <div className="flex items-center gap-2 text-muted"><Spinner /> Loading screeners…</div>
      ) : view === 'picker' ? (
        <ScreenerPicker screeners={screeners} history={history} onSelect={startScreener} loadingHistory={loadingHistory} />
      ) : view === 'wizard' && activeDef ? (
        <ScreenerWizard def={activeDef} onDone={handleDone} onCancel={handleBack} />
      ) : view === 'result' && lastResult ? (
        <ResultScreen result={lastResult} onRetake={handleRetake} onBack={handleBack} />
      ) : null}
    </Shell>
  );
}
