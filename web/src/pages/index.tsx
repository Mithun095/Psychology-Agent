import { useState, useEffect } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/router';
import { Brand } from '../components/Brand';
import { ThemeToggle } from '../components/ThemeToggle';
import { Button, Chip } from '../components/ui';
import { useAuth, homeForRole } from '../lib/auth';

const CREW = [
  { name: 'Safety', desc: 'Watches for crisis and self-harm, every message.' },
  { name: 'Signals', desc: 'Reads mood, tone, sarcasm, and what you actually mean.' },
  { name: 'Triage', desc: 'Decides the right level of care — and when to bring in a person.' },
  { name: 'Composer', desc: 'Writes a warm, grounded reply, not a canned one.' },
  { name: 'Critic', desc: 'Re-reads the reply for safety and empathy before you see it.' },
];

export default function Landing() {
  const { user, loading, startAnonymous } = useAuth();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => { if (!loading && user) router.replace(homeForRole(user.role)); }, [loading, user, router]);

  const start = async () => {
    setBusy(true);
    try { await startAnonymous('Guest'); router.push('/chat'); }
    catch (err) { setError(err instanceof Error ? err.message : 'Could not start — please try again.'); setBusy(false); }
  };

  return (
    <div className="ambient min-h-screen">
      <header className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
        <Brand />
        <div className="flex items-center gap-2">
          <ThemeToggle />
          <Link href="/login" className="rounded-xl px-3 py-2 text-sm font-medium text-muted hover:text-ink">Sign in</Link>
          <Button size="sm" onClick={start} disabled={busy}>Start talking</Button>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 sm:px-6">
        {/* Hero */}
        <section className="grid items-center gap-10 py-12 sm:py-20 lg:grid-cols-[1.05fr_0.95fr]">
          <div className="animate-rise">
            <span className="eyebrow">Before the waiting room</span>
            <h1 className="mt-3 font-display text-4xl font-semibold leading-[1.05] tracking-tight text-ink sm:text-5xl">
              Someone to talk to,<br />the moment it&apos;s heavy.
            </h1>
            <p className="mt-5 max-w-md text-[15px] leading-relaxed text-muted">
              Aria is a first level of mental-health support for the in-between hours — no appointment, no
              judgment. A small crew of thinking agents listens, understands what you really mean, and knows
              when a real person should step in.
            </p>
            <div className="mt-7 flex flex-wrap items-center gap-3">
              <Button size="lg" onClick={start} disabled={busy}>{busy ? 'Opening a space…' : 'Start talking — no sign-up'}</Button>
              <Link href="/register"><Button size="lg" variant="outline">Create an account</Button></Link>
            </div>
            {error && <p role="alert" className="mt-3 text-[13px] text-signal">{error}</p>}
            <p className="mt-4 text-[13px] text-muted">
              Private by default · Anonymous if you want · A human when it matters
            </p>
          </div>

          {/* Signature: the crew converging on one reply */}
          <div className="animate-rise rounded-3xl border border-line bg-surface p-5 shadow-lift" style={{ animationDelay: '80ms' }}>
            <div className="mb-4 flex items-center justify-between">
              <span className="eyebrow">A reply, composed by a crew</span>
              <span className="flex items-center gap-1.5 font-mono text-[11px] text-mind">
                <span className="h-1.5 w-1.5 animate-breathe rounded-full bg-mind" /> live
              </span>
            </div>
            <div className="space-y-2">
              {CREW.map((a, i) => (
                <div key={a.name} className="flex items-start gap-3 rounded-xl border border-line/70 bg-canvas/60 px-3 py-2.5 animate-rise"
                  style={{ animationDelay: `${120 + i * 70}ms` }}>
                  <span className="mt-0.5 h-2 w-2 shrink-0 animate-thinking rounded-full bg-mind" style={{ animationDelay: `${i * 160}ms` }} />
                  <div>
                    <div className="text-[13px] font-semibold text-ink">{a.name}</div>
                    <div className="text-[12px] leading-snug text-muted">{a.desc}</div>
                  </div>
                </div>
              ))}
            </div>
            <div className="mt-4 rounded-xl bg-primary-soft/70 px-4 py-3 text-[13px] leading-relaxed text-primary-deep">
              “That sounds exhausting to carry alone. What part of it has been weighing on you most today?”
            </div>
          </div>
        </section>

        {/* Reassurance */}
        <section className="grid gap-4 pb-16 sm:grid-cols-3">
          {[
            { t: 'Private by default', d: 'Your conversations and profile are yours. Nothing is shared with a professional unless you choose to.' },
            { t: 'A human when it matters', d: 'If things turn serious, Aria escalates to a real psychologist and surfaces crisis resources immediately.' },
            { t: 'Grounded, not generic', d: 'Replies are shaped by what you actually said and reviewed for safety and warmth before they reach you.' },
          ].map((c) => (
            <div key={c.t} className="card p-5">
              <h3 className="font-display text-[17px] font-semibold text-ink">{c.t}</h3>
              <p className="mt-2 text-[13px] leading-relaxed text-muted">{c.d}</p>
            </div>
          ))}
        </section>
      </main>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-col gap-2 px-4 py-6 text-[12px] text-muted sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <span>Aria is supportive triage, not a medical or emergency service.</span>
          <span>In immediate danger? Call your local emergency number.</span>
        </div>
      </footer>
    </div>
  );
}
