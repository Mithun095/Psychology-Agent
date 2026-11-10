import { useState, useEffect, useRef } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/router';
import { Brand } from '../components/Brand';
import { ThemeToggle } from '../components/ThemeToggle';
import { cx } from '../components/ui';
import { useAuth, homeForRole } from '../lib/auth';

// The five agents a reply passes through, in order. Tints match the chat's agent panel.
const CREW = [
  { name: 'Safety', tint: 'bg-tint-peach', desc: 'Checks every message for crisis or self-harm before anything else happens.' },
  { name: 'Signals', tint: 'bg-tint-sky', desc: 'Reads mood, tone and sarcasm, so it hears what you mean, not only what you typed.' },
  { name: 'Triage', tint: 'bg-tint-sage', desc: 'Decides how much care the moment needs, and when a person should join.' },
  { name: 'Composer', tint: 'bg-tint-ochre', desc: 'Writes back in plain, warm words, grounded in what you said.' },
  { name: 'Critic', tint: 'bg-tint-peach', desc: 'Re-reads the reply for safety and kindness before you see it.' },
];

const DECIDED = [
  { name: 'Safety', tint: 'bg-tint-peach', note: 'No risk in this message' },
  { name: 'Signals', tint: 'bg-tint-sky', note: 'Drained, wants to vent' },
  { name: 'Triage', tint: 'bg-tint-sage', note: 'Keep listening' },
  { name: 'Composer', tint: 'bg-tint-ochre', note: 'Wrote a reply' },
  { name: 'Critic', tint: 'bg-tint-peach', note: 'Approved for warmth' },
];

const LADDER = [
  { when: 'Someone first mentions dark thoughts', what: 'Aria slows down, stays with them, and shares crisis lines gently.', tone: 'bg-surface' },
  { when: 'It comes up again', what: 'Aria checks in directly and keeps a clinician informed in the background.', tone: 'bg-surface' },
  { when: 'A third time, or any sign of a plan', what: 'A real clinician is brought in right away, and the helplines stay on screen.', tone: 'bg-warm-soft' },
];

const FAQ = [
  { q: 'Is Aria a therapist?', a: 'No. Aria is a first level of support for the hours between appointments: someone to talk to, who helps you notice what you need and connects you with a real clinician when it matters. It does not diagnose.' },
  { q: 'Who can see what I write?', a: 'Only you. A clinician sees your conversations or your card only if you choose to share them, and you can take that back at any time.' },
  { q: 'What happens in a crisis?', a: 'The safety check runs on every message. If you might be in danger, Aria shows crisis helplines immediately and brings in a person. In India you can call Tele-MANAS on 14416 at any hour.' },
  { q: 'Do I need an account?', a: 'No. You can start talking as a guest. Create an account if you want Aria to remember you between visits.' },
  { q: 'Can I write in Hindi or Hinglish?', a: 'Yes. Write the way you talk, and Aria replies in the same language and script.' },
];

export default function Landing() {
  const { user, loading, startAnonymous } = useAuth();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  // Skip while start() is navigating to /chat itself, or the two navigations race.
  useEffect(() => { if (!loading && user && !busy) router.replace(homeForRole(user.role)); }, [loading, user, router, busy]);

  // "Behind this reply" lights bead by bead, once, when it is actually seen — and never
  // before the hero thread has finished drawing, so the two moments don't overlap.
  const beadsRef = useRef<HTMLOListElement>(null);
  const [lit, setLit] = useState(false);
  useEffect(() => {
    const el = beadsRef.current;
    if (!el || typeof IntersectionObserver === 'undefined' || window.matchMedia('(prefers-reduced-motion: reduce)').matches) { setLit(true); return; }
    let timer: ReturnType<typeof setTimeout> | undefined;
    const born = performance.now();
    const io = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting) return;
      io.disconnect();
      timer = setTimeout(() => setLit(true), Math.max(0, 1800 - (performance.now() - born)));
    }, { threshold: 0.6 });
    io.observe(el);
    return () => { io.disconnect(); clearTimeout(timer); };
  }, []);

  const start = async () => {
    setBusy(true);
    try { await startAnonymous('Guest'); router.push('/chat'); }
    catch (err) { setError(err instanceof Error ? err.message : 'Could not open a conversation. Try again in a moment.'); setBusy(false); }
  };

  const wrap = 'mx-auto w-[min(1120px,100%-32px)] sm:w-[min(1120px,100%-64px)]';

  return (
    <div className="min-h-screen overflow-x-clip bg-canvas">
      {/* Floating pill navigation */}
      <header className={cx('sticky top-3 z-30 mt-3', wrap)}>
        <div className="mx-auto flex max-w-[960px] items-center gap-1 rounded-full border border-line bg-surface-2/95 py-[6px] pl-4 pr-[6px] shadow-warm-2 backdrop-blur">
          <div className="mr-auto"><Brand /></div>
          <nav aria-label="Sections" className="hidden items-center md:flex">
            {[['#how', 'How it works'], ['#safety', 'Safety'], ['#questions', 'Questions']].map(([h, l]) => (
              <a key={h} href={h} className="rounded-full px-3 py-2 text-[15px] font-medium text-muted transition-colors hover:text-ink">{l}</a>
            ))}
          </nav>
          <ThemeToggle />
          <Link href="/login" className="whitespace-nowrap px-2 py-2 text-[15px] font-semibold text-ink hover:text-primary sm:px-3">Sign in</Link>
          <button onClick={start} disabled={busy}
            className="inline-flex h-10 items-center whitespace-nowrap rounded-full bg-pill px-4 text-[15px] font-semibold text-pill-on transition-[background-color,box-shadow,transform] hover:bg-pill-2 hover:shadow-warm-2 active:scale-[0.98] disabled:opacity-60">
            <span className="sm:hidden">Start</span><span className="hidden sm:inline">Start talking</span>
          </button>
        </div>
      </header>

      <main>
        {/* Hero */}
        <section className="pb-[clamp(64px,9vw,112px)] pt-[clamp(48px,6vw,80px)] text-center">
          <div className={wrap}>
            <h1 className="display mx-auto text-[clamp(2.7rem,7vw,5.4rem)] leading-[0.98] tracking-[-0.03em]">
              <span className="block">Someone to talk to,</span>
              <span className="block">the moment it&apos;s heavy.</span>
            </h1>
            <svg viewBox="0 0 640 40" aria-hidden className="mx-auto mt-5 h-auto w-[min(520px,80%)] overflow-visible">
              <path pathLength={1} className="thread-line thread-draw" style={{ strokeWidth: 2.6 }}
                d="M6 26 C 70 26 96 10 160 10 S 250 32 320 30 S 420 8 490 12 S 590 30 634 22" />
              <circle cx="634" cy="22" r="6" className="fill-thread" />
            </svg>
            <p className="mx-auto mt-7 max-w-[52ch] text-[clamp(1.1rem,1.6vw,1.28rem)] leading-relaxed text-muted">
              Aria listens at any hour, with no appointment and no judgement. A small team of AI agents
              works out what you need, and brings in a real person when it matters.
            </p>
            <div className="mt-7 flex flex-wrap items-center justify-center gap-x-7 gap-y-4">
              <button onClick={start} disabled={busy}
                className="inline-flex h-12 items-center rounded-ctl bg-pill px-[22px] text-[16px] font-semibold text-pill-on transition-[background-color,box-shadow,transform] hover:-translate-y-px hover:bg-pill-2 hover:shadow-warm-2 active:translate-y-0 active:scale-[0.98] disabled:opacity-60">
                {busy ? 'Opening your conversation…' : 'Start talking, no sign-up'}
              </button>
              <Link href="/register" className="link">Create an account</Link>
            </div>
            {error && <p role="alert" className="mt-4 text-[15px] font-medium text-signal">{error}</p>}
            <p className="mt-5 text-[15px] text-muted">Free and anonymous. Not a substitute for emergency care.</p>

            {/* A session with Aria: the reply on the left, what each agent decided on the right */}
            <div className="wash mt-[clamp(40px,5vw,64px)] rounded-hero p-[clamp(10px,4vw,52px)] text-left">
              <div role="img" aria-label="A sample conversation. Someone says work has drained them. Aria replies warmly and asks what has weighed on them most. Beside it, the five agents show what they decided."
                className="overflow-hidden rounded-card bg-surface shadow-warm-3">
                <div className="flex items-center gap-3 border-b border-line px-[22px] py-4">
                  <b className="mr-auto font-display text-[1.3rem] font-semibold tracking-[-0.01em] text-ink">Tuesday, 11:48 pm</b>
                  <span className="inline-flex items-center gap-2 text-[14px] font-semibold text-ok">
                    <span className="h-2 w-2 rounded-full bg-ok" aria-hidden />Private
                  </span>
                </div>
                <div className="grid min-[821px]:grid-cols-[minmax(0,1.45fr)_minmax(0,1fr)]">
                  <div className="grid content-start gap-4 p-4 sm:p-6">
                    <p className="ml-auto max-w-[80%] rounded-card rounded-br-md bg-pill px-4 py-3 text-[1.02rem] leading-[1.45] text-pill-on">
                      Work has completely drained me this week. I can&apos;t even switch off at night.
                    </p>
                    <div className="max-w-[88%] rounded-card rounded-bl-md border border-line bg-surface-2 px-5 py-4">
                      <p className="font-display text-[1.22rem] leading-[1.42] text-ink">
                        That sounds exhausting to carry, especially when even the nights don&apos;t give you a break.
                        What part of this week has weighed on you the most?
                      </p>
                    </div>
                    <div className="flex items-center justify-between gap-3 rounded-ctl border border-line-2 bg-surface py-2.5 pl-4 pr-3 text-[15px] text-muted">
                      Share what is on your mind…
                      <span className="rounded-ctl bg-pill px-3 py-1.5 text-[14px] font-semibold text-pill-on">Send</span>
                    </div>
                  </div>
                  <div className="border-t border-line bg-surface-2 px-5 py-5 min-[821px]:border-l min-[821px]:border-t-0 sm:px-6">
                    <h3 className="mb-3 text-[14px] font-semibold text-muted">Behind this reply</h3>
                    <ol ref={beadsRef} className="relative">
                      <span aria-hidden className="absolute bottom-3 left-[7px] top-3 w-[2px] rounded bg-thread/25" />
                      <span aria-hidden className={cx('absolute bottom-3 left-[7px] top-3 w-[2px] origin-top rounded bg-thread/70 transition-transform duration-[1300ms] ease-out', lit ? 'scale-y-100' : 'scale-y-0')} />
                      {DECIDED.map((d, i) => (
                        <li key={d.name} className="relative flex items-center gap-3 py-2">
                          <span aria-hidden style={{ transitionDelay: `${i * 260}ms` }}
                            className={cx('relative h-4 w-4 flex-none rounded-full ring-2 transition-[background-color,box-shadow] duration-500', lit ? cx('ring-thread', d.tint) : 'bg-surface ring-line-2')} />
                          <span className="w-[5.5rem] flex-none text-[15px] font-semibold text-ink">{d.name}</span>
                          <span className="text-[14.5px] text-muted">{d.note}</span>
                        </li>
                      ))}
                    </ol>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* How a reply is made */}
        <section id="how" className="scroll-mt-24 py-[clamp(56px,8vw,104px)]">
          <div className={wrap}>
            <header className="mb-[clamp(32px,4vw,52px)] grid items-end gap-x-14 gap-y-4 md:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
              <h2 className="display max-w-[16ch] text-[clamp(2.1rem,4.4vw,3.4rem)]">Every reply passes through five careful hands.</h2>
              <p className="max-w-[50ch] text-[clamp(1.05rem,1.4vw,1.18rem)] leading-relaxed text-muted">
                Each agent has one job. Together they make sure the reply is safe, understands you, and sounds like a person who cares.
              </p>
            </header>
            <ol className="relative grid gap-6 md:grid-cols-5 md:gap-5">
              <svg aria-hidden viewBox="0 0 1000 40" preserveAspectRatio="none" className="pointer-events-none absolute left-0 right-0 top-[10px] hidden h-10 w-full md:block">
                <path className="thread-line" d="M20 20 C 120 4 180 36 260 20 S 400 4 500 20 S 640 36 740 20 S 880 4 980 20" />
              </svg>
              {CREW.map(a => (
                <li key={a.name} className="relative flex gap-4 md:block">
                  <span aria-hidden className={cx('relative z-[1] mt-1 block h-5 w-5 flex-none rounded-full ring-[3px] ring-thread md:mx-0 md:mt-[19px]', a.tint)} />
                  <div className="md:mt-5">
                    <h3 className="font-display text-[1.5rem] font-medium tracking-[-0.015em]">{a.name}</h3>
                    <p className="mt-1.5 text-[15.5px] leading-normal text-muted">{a.desc}</p>
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* Safety ladder */}
        <section id="safety" className="scroll-mt-24 py-[clamp(56px,8vw,104px)]">
          <div className={wrap}>
            <header className="mb-[clamp(32px,4vw,52px)] grid items-end gap-x-14 gap-y-4 md:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
              <h2 className="display max-w-[16ch] text-[clamp(2.1rem,4.4vw,3.4rem)]">When it&apos;s serious, a person steps in.</h2>
              <p className="max-w-[50ch] text-[clamp(1.05rem,1.4vw,1.18rem)] leading-relaxed text-muted">
                Aria never handles danger alone. Care grows step by step, and any sign of a plan skips straight to a real clinician.
              </p>
            </header>
            <div className="wash-sage rounded-hero p-[clamp(12px,4vw,48px)]">
              <div className="grid gap-3 md:grid-cols-3">
                {LADDER.map(s => (
                  <div key={s.when} className={cx('rounded-card border border-line p-5 shadow-warm-1', s.tone)}>
                    <h3 className="font-display text-[1.3rem] font-medium leading-snug tracking-[-0.01em]">{s.when}</h3>
                    <p className="mt-2 text-[15.5px] leading-relaxed text-ink-2">{s.what}</p>
                  </div>
                ))}
              </div>
              <div className="mt-3 flex flex-col gap-3 rounded-card border border-signal/30 bg-signal-soft px-5 py-4 sm:flex-row sm:items-center">
                <span className="inline-flex flex-none items-center gap-2 text-[15px] font-bold text-signal">
                  <span aria-hidden className="h-2.5 w-2.5 rounded-full bg-signal" />In danger right now?
                </span>
                <p className="text-[15.5px] text-ink">
                  Call <b>Tele-MANAS 14416</b> (free, 24 hours) or <b>112</b> in India, or your local emergency number. Aria shows these the moment you need them.
                </p>
              </div>
            </div>
          </div>
        </section>

        {/* Privacy */}
        <section className="py-[clamp(48px,6vw,80px)]">
          <div className={cx(wrap, 'grid gap-x-12 gap-y-8 border-y border-line-2 py-10 md:grid-cols-3')}>
            {[
              { t: 'Yours by default', d: 'Your conversations and your card stay private. Nothing reaches a clinician unless you share it.' },
              { t: 'Remembers, gently', d: 'With an account, Aria keeps a short card of what matters to you, so you never start from zero.' },
              { t: 'Tools between talks', d: 'Check-ins, a safety plan and short DBT skills are there whenever you want them.' },
            ].map(c => (
              <div key={c.t}>
                <h3 className="font-display text-[1.45rem] font-medium tracking-[-0.015em]">{c.t}</h3>
                <p className="mt-2 text-[15.5px] leading-relaxed text-muted">{c.d}</p>
              </div>
            ))}
          </div>
        </section>

        {/* Questions */}
        <section id="questions" className="scroll-mt-24 py-[clamp(48px,7vw,96px)]">
          <div className={cx(wrap, 'grid items-start gap-x-16 gap-y-7 min-[821px]:grid-cols-[minmax(0,.8fr)_minmax(0,1.2fr)]')}>
            <div>
              <h2 className="display max-w-[14ch] text-[clamp(2.1rem,4.4vw,3.4rem)]">Questions people ask first.</h2>
              <p className="mt-4 max-w-[44ch] text-[clamp(1.05rem,1.4vw,1.18rem)] leading-relaxed text-muted">What Aria is, who sees what, and what happens on a hard night.</p>
            </div>
            <div className="border-t border-line-2">
              {FAQ.map((f, i) => (
                <details key={f.q} open={i === 0} className="faq group border-b border-line-2">
                  <summary className="flex cursor-pointer list-none items-center justify-between gap-6 py-5 font-display text-[1.35rem] font-medium leading-[1.2] tracking-[-0.012em] text-ink transition-colors hover:text-primary [&::-webkit-details-marker]:hidden">
                    {f.q}
                    <span aria-hidden className="flex-none text-[1.4rem] text-muted transition-transform duration-300 group-open:rotate-45">+</span>
                  </summary>
                  <p className="max-w-[62ch] pb-6 pr-10 text-[16px] leading-relaxed text-muted">{f.a}</p>
                </details>
              ))}
            </div>
          </div>
        </section>

        {/* Closing */}
        <section className="pb-[clamp(56px,7vw,96px)]">
          <div className={wrap}>
            <div className="wash rounded-hero px-6 py-[clamp(48px,7vw,88px)] text-center">
              <h2 className="display mx-auto max-w-[14ch] text-[clamp(2.4rem,6vw,4.6rem)] leading-[0.98]">You don&apos;t have to carry it alone.</h2>
              <p className="mx-auto mt-5 max-w-[42ch] text-[clamp(1.05rem,1.5vw,1.22rem)] leading-relaxed text-ink-2">Start with one sentence. Aria will meet you there.</p>
              <div className="mt-7 flex flex-wrap items-center justify-center gap-x-7 gap-y-4">
                <button onClick={start} disabled={busy}
                  className="inline-flex h-12 items-center rounded-ctl bg-pill px-[22px] text-[16px] font-semibold text-pill-on transition-[background-color,box-shadow,transform] hover:-translate-y-px hover:bg-pill-2 hover:shadow-warm-2 active:translate-y-0 active:scale-[0.98] disabled:opacity-60">
                  Start talking, no sign-up
                </button>
                <Link href="/login" className="link">Sign in</Link>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="rounded-t-hero bg-canvas-2 pt-14">
        <div className={cx(wrap, 'grid gap-8 pb-10 md:grid-cols-[1.4fr_1fr_1fr]')}>
          <div>
            <Brand />
            <p className="mt-4 max-w-[30ch] font-display text-[1.25rem] italic leading-snug text-muted">A first level of support, and a line to a real person.</p>
          </div>
          <div>
            <h3 className="mb-3 text-[14px] font-semibold text-muted">Aria</h3>
            <ul className="space-y-2.5 text-[15.5px] font-medium">
              <li><a href="#how" className="text-ink hover:underline hover:decoration-thread hover:decoration-2 hover:underline-offset-[5px]">How it works</a></li>
              <li><a href="#safety" className="text-ink hover:underline hover:decoration-thread hover:decoration-2 hover:underline-offset-[5px]">Safety</a></li>
              <li><Link href="/register" className="text-ink hover:underline hover:decoration-thread hover:decoration-2 hover:underline-offset-[5px]">Create an account</Link></li>
              <li><Link href="/login" className="text-ink hover:underline hover:decoration-thread hover:decoration-2 hover:underline-offset-[5px]">Clinician sign in</Link></li>
            </ul>
          </div>
          <div>
            <h3 className="mb-3 text-[14px] font-semibold text-muted">Need help now</h3>
            <ul className="space-y-2.5 text-[15.5px] text-ink">
              <li>Tele-MANAS: <b>14416</b></li>
              <li>Emergency (India): <b>112</b></li>
              <li className="text-muted">Elsewhere, call your local emergency number.</li>
            </ul>
          </div>
        </div>
        <div className={cx(wrap, 'border-t border-line-2 py-5 text-[14px] text-muted')}>
          Aria offers supportive conversation, not medical advice, diagnosis or emergency care.
        </div>
      </footer>
    </div>
  );
}
