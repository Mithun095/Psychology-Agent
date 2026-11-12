import { useEffect, useRef, useState, useCallback } from 'react';
import { Shell } from '../components/Shell';
import { Button, Card, Chip, Banner, Spinner, cx } from '../components/ui';
import { RichText } from '../components/RichText';
import { LoadError } from '../components/LoadError';
import { useRequireAuth } from '../lib/auth';
import * as api from '../lib/api';
import type { ScreenerDef, ScreenerResult } from '../lib/api';

/* ---------------------------------------------------------------- helpers */
type Tone = 'neutral' | 'ok' | 'warm' | 'signal';
const SEVERITY_TONE: Record<string, Tone> = {
  // PHQ-9 / GAD-7
  minimal: 'ok', mild: 'neutral', moderate: 'warm',
  'moderately severe': 'signal', severe: 'signal',
  // C-SSRS
  none: 'ok', low: 'neutral', high: 'signal',
  // EMA
  recorded: 'neutral',
};

// One soft tint per screener so the cards are easy to tell apart.
const SCREENER_TINT: Record<string, string> = { phq9: 'bg-tint-sage', gad7: 'bg-tint-sky', cssrs: 'bg-tint-ochre' };

function pct(n: number, max: number) { return Math.round((n / max) * 100); }
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const day = (d?: string) => (d ? new Date(d).toLocaleDateString() : '');

/* ---------------------------------------------------------------- components */

/** Animated circular progress ring. */
function ScoreRing({ score, max, severity }: { score: number; max: number; severity: string }) {
  const r = 54, c = 2 * Math.PI * r;
  const p = pct(score, max);
  const offset = c - (p / 100) * c;
  const color = severity === 'severe' || severity === 'moderately severe' || severity === 'high' ? 'rgb(var(--signal))'
    : severity === 'moderate' ? 'rgb(var(--warm))'
    : severity === 'mild' || severity === 'low' ? 'rgb(var(--ink-2))' : 'rgb(var(--ok))';
  return (
    <div className="relative h-32 w-32 shrink-0">
      <svg viewBox="0 0 120 120" className="h-full w-full -rotate-90" aria-hidden>
        <circle cx="60" cy="60" r={r} fill="none" className="stroke-line" strokeWidth="8" />
        <circle cx="60" cy="60" r={r} fill="none" style={{ stroke: color }} strokeWidth="8"
          strokeLinecap="round" strokeDasharray={c} strokeDashoffset={offset}
          className="transition-[stroke-dashoffset] duration-700 ease-out" />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="font-display text-[2.4rem] font-medium leading-none text-ink">{score}</span>
        <span className="mt-1 text-[13px] text-muted">of {max}</span>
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
  const sending = useRef(false);
  const questionRef = useRef<HTMLHeadingElement>(null);
  // Move focus to each new question so keyboard and screen-reader users hear it.
  useEffect(() => { if (step > 0) questionRef.current?.focus(); }, [step]);

  const total = def.questions.length;
  const progress = Math.round(((step) / total) * 100);

  const pick = async (value: number) => {
    // Slice to this step so a retry after a failed submit (or going back) can't over-fill.
    const next = [...answers.slice(0, step), value];
    setAnswers(next);
    if (step + 1 < total) {
      setStep(step + 1);
    } else {
      // All answered — submit (once: a fast double tap on the last answer must not score twice)
      if (sending.current) return;
      sending.current = true;
      setSubmitting(true);
      setError('');
      try {
        const result = await api.submitScreener(def.id, next);
        onDone(result);
      } catch (e: unknown) {
        setError(e instanceof Error ? e.message : 'Submission failed');
        setSubmitting(false);
        sending.current = false;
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
      <div className="mb-5">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <h1 className="font-display text-[1.6rem] font-medium leading-tight tracking-[-0.015em] text-ink">{def.title}</h1>
            <p className="mt-0.5 text-[15px] text-muted">{def.subtitle}</p>
          </div>
          <Button variant="ghost" size="sm" onClick={onCancel}>Cancel</Button>
        </div>
        <div className="mt-4 flex items-center gap-3">
          <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-line"
            role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={step} aria-label="Questions answered">
            <div className="h-full rounded-full bg-thread transition-all duration-500 ease-out"
              style={{ width: `${progress}%` }} />
          </div>
          <span className="shrink-0 text-[14px] text-muted">Question {step + 1} of {total}</span>
        </div>
      </div>

      {error && <Banner tone="warm" className="mb-4">{error}</Banner>}

      {/* Question card */}
      <Card className="p-5 sm:p-7 shadow-warm-2">
        <p className="text-[14px] leading-relaxed text-muted">{def.intro}</p>
        <h2 id="screener-q" ref={questionRef} tabIndex={-1} className="mt-3 focus:outline-none font-display text-[1.4rem] font-medium leading-snug tracking-[-0.015em] text-ink">
          {def.questions[step]}
        </h2>

        <div className="mt-6 grid gap-2" role="group" aria-labelledby="screener-q">
          {def.options.map(opt => (
            <button key={opt.value} type="button" onClick={() => pick(opt.value)}
              className={cx(
                'group flex w-full items-center gap-3 rounded-ctl border border-line-2 bg-surface px-4 py-3.5 text-left text-[15px] font-medium text-ink transition-colors',
                'hover:border-thread hover:bg-primary-soft focus-visible:border-thread',
              )}>
              <span aria-hidden className="grid h-5 w-5 shrink-0 place-items-center rounded-full border-2 border-line-2 transition-colors group-hover:border-thread">
                <span className="h-2 w-2 rounded-full bg-thread opacity-0 transition-opacity group-hover:opacity-100" />
              </span>
              <span className="flex-1">{opt.label}</span>
            </button>
          ))}
        </div>

        {step > 0 && (
          <Button variant="ghost" size="sm" onClick={goBack} className="-ml-3.5 mt-4">
            Previous question
          </Button>
        )}
      </Card>
    </div>
  );
}

/** Results screen shown after completion. */
function ResultScreen({
  result, onRetake, onBack,
}: { result: ScreenerResult; onRetake: () => void; onBack: () => void }) {
  const headingRef = useRef<HTMLHeadingElement>(null);
  useEffect(() => { headingRef.current?.focus(); }, []);
  return (
    <div className="mx-auto max-w-xl animate-rise space-y-4">
      <Card className="p-5 sm:p-7">
        <p className="eyebrow">Your result</p>
        <h1 ref={headingRef} tabIndex={-1} className="mt-1 focus:outline-none font-display text-[1.6rem] font-medium leading-tight tracking-[-0.015em] text-ink">{result.title}</h1>
        <div className="mt-5 flex flex-wrap items-center gap-5">
          <ScoreRing score={result.score} max={result.max_score} severity={result.severity} />
          <div className="min-w-0 flex-1">
            <Chip tone={SEVERITY_TONE[result.severity] || 'neutral'} className="text-[14px]">
              {cap(result.severity)}
            </Chip>
            <p className="mt-3 max-w-[60ch] text-[16px] leading-relaxed text-ink">{result.interpretation}</p>
          </div>
        </div>
        <p className="mt-5 rounded-ctl bg-surface-2 px-4 py-3 text-[14px] leading-relaxed text-muted">
          This is a screening tool, not a diagnosis. Please talk your results through with a qualified professional.
        </p>
      </Card>

      {result.flagged && result.crisis_resources && (
        <Banner tone="signal">
          <div className="space-y-1">
            <strong>We noticed something important.</strong>
            {result.escalated && (
              <p>We&apos;ve let our care team know. A clinician will reach out to you in your chat with Aria. Please stay safe; if you&apos;re in danger right now, call the numbers below.</p>
            )}
            <RichText text={result.crisis_resources} />
          </div>
        </Banner>
      )}

      {result.flagged && !result.crisis_resources && (
        <Banner tone="signal">
          <strong>Your responses indicate you may be going through a very difficult time.</strong>{' '}
          Please reach out to a crisis helpline or a trusted person. You don&apos;t have to face this alone.
        </Banner>
      )}

      <div className="flex flex-wrap gap-3">
        <Button className="flex-1" onClick={onBack}>All check-ins</Button>
        <Button variant="outline" className="flex-1" onClick={onRetake}>Take it again</Button>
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
      <div className="mb-8 max-w-[62ch]">
        <h1 className="display text-[clamp(2rem,4vw,3rem)]">Check in with yourself</h1>
        <p className="mt-3 text-[16px] leading-relaxed text-muted">
          Short questionnaires that clinicians use around the world. Private, scored straight away, and never a diagnosis.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        {screeners.map(s => {
          const lastResult = history.find(r => r.screener === s.id);
          return (
            <button type="button" key={s.id}
              className={cx('group flex w-full flex-col rounded-card p-5 text-left text-ink transition-[box-shadow,transform] hover:-translate-y-px hover:shadow-warm-2 sm:p-6',
                SCREENER_TINT[s.id] || 'bg-tint-peach')}
              onClick={() => onSelect(s)}>
              <span className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                <span className="font-display text-[1.45rem] font-medium tracking-[-0.015em]">{s.title}</span>
                <span className="text-[14px] text-ink-2">{s.questions.length} {s.questions.length === 1 ? 'question' : 'questions'}</span>
              </span>
              <span className="mt-0.5 text-[15px] font-medium text-ink-2">{s.subtitle}</span>
              <span className="mt-3 max-w-[60ch] text-[15px] leading-relaxed text-ink-2">{s.intro}</span>
              {lastResult && (
                <span className="mt-4 flex flex-wrap items-center gap-2 border-t border-ink/10 pt-3 text-[14px] text-ink-2">
                  <Chip tone={SEVERITY_TONE[lastResult.severity] || 'neutral'}>
                    Last time {lastResult.score}{lastResult.max_score ? ` of ${lastResult.max_score}` : ''}, {lastResult.severity}
                  </Chip>
                  {lastResult.created_at && <span>{day(lastResult.created_at)}</span>}
                </span>
              )}
              <span className="mt-4 text-[15px] font-semibold underline decoration-thread decoration-2 underline-offset-[5px]">
                {lastResult ? 'Check in again' : 'Start'}
              </span>
            </button>
          );
        })}
      </div>

      {/* Past results */}
      {!loadingHistory && history.length > 0 && (
        <section className="mt-10">
          <h2 className="font-display text-[1.35rem] font-medium tracking-[-0.015em] text-ink">Your history</h2>
          <ul className="card mt-3 divide-y divide-line">
            {history.slice(0, 10).map((r, i) => (
              <li key={r.id || i} className="flex flex-wrap items-center gap-x-3 gap-y-1.5 px-4 py-3 sm:px-5">
                <span className="text-[15px] font-semibold text-ink">{r.title || r.screener.toUpperCase()}</span>
                <Chip tone={SEVERITY_TONE[r.severity] || 'neutral'}>
                  {r.score}{r.max_score ? ` of ${r.max_score}` : ''}, {r.severity}
                </Chip>
                {r.flagged && <Chip tone="signal">Flagged</Chip>}
                <span className="ml-auto text-[14px] text-muted">{day(r.created_at)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- page */

type View = 'picker' | 'wizard' | 'result';
const isEma = (id: string) => id.startsWith('ema_');

export default function ScreenersPage() {
  const { user } = useRequireAuth(['user']);
  const [screeners, setScreeners] = useState<ScreenerDef[]>([]);
  const [history, setHistory] = useState<ScreenerResult[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [view, setView] = useState<View>('picker');
  const [activeDef, setActiveDef] = useState<ScreenerDef | null>(null);
  const [lastResult, setLastResult] = useState<ScreenerResult | null>(null);
  const [loadError, setLoadError] = useState('');

  const loadData = useCallback(async () => {
    setLoadError(''); setLoading(true);
    try {
      const [s, h] = await Promise.all([api.getScreeners(), api.getScreenerResults()]);
      // EMA items are the one-tap check-ins on My card, not questionnaires to pick here.
      setScreeners(s.screeners.filter(d => !isEma(d.id)));
      setHistory(h.results.filter(r => !isEma(r.screener)));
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
    api.getScreenerResults().then(h => setHistory(h.results.filter(r => !isEma(r.screener)))).catch(() => {});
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
      {loadError && <LoadError message={loadError} onRetry={loadData} className="mb-4" />}
      {loading ? (
        <div className="flex items-center gap-2 text-muted"><Spinner /> Loading screeners…</div>
      ) : loadError ? null : view === 'picker' ? (
        <ScreenerPicker screeners={screeners} history={history} onSelect={startScreener} loadingHistory={loadingHistory} />
      ) : view === 'wizard' && activeDef ? (
        <ScreenerWizard def={activeDef} onDone={handleDone} onCancel={handleBack} />
      ) : view === 'result' && lastResult ? (
        <ResultScreen result={lastResult} onRetake={handleRetake} onBack={handleBack} />
      ) : null}
    </Shell>
  );
}
