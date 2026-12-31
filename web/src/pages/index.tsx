import { useEffect } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/router';
import { Brand } from '../components/Brand';
import { ChatSimulation } from '../components/ChatSimulation';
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

const LADDER = [
  { when: 'Someone first mentions dark thoughts', what: 'Aria slows down, stays with them, and shares crisis lines gently.', tone: 'bg-surface' },
  { when: 'It comes up again', what: 'Aria checks in directly and keeps a clinician informed in the background.', tone: 'bg-surface' },
  { when: 'A third time, or any sign of a plan', what: 'A real clinician is brought in right away, and the helplines stay on screen.', tone: 'bg-warm-soft' },
];

const FAQ = [
  { q: 'Is Aria a therapist?', a: 'No. Aria is a first level of support for the hours between appointments: someone to talk to, who helps you notice what you need and connects you with a real clinician when it matters. It does not diagnose.' },
  { q: 'Who can see what I write?', a: 'Only you. A clinician sees your conversations or your card only if you choose to share them, and you can take that back at any time.' },
  { q: 'What happens in a crisis?', a: 'The safety check runs on every message. If you might be in danger, Aria shows crisis helplines immediately and brings in a person. In India you can call Tele-MANAS on 14416 at any hour.' },
  { q: 'Do I need an account?', a: 'Yes, a free one. It keeps your conversations private to you, and lets Aria remember what matters to you between visits.' },
  { q: 'Can I write in Hindi or Hinglish?', a: 'Yes. Write the way you talk, and Aria replies in the same language and script.' },
];

export default function Landing() {
  const { user, loading } = useAuth();
  const router = useRouter();

  // Already signed in: go straight home.
  useEffect(() => { if (!loading && user) router.replace(homeForRole(user.role)); }, [loading, user, router]);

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
          <Link href="/register"
            className="inline-flex h-10 items-center whitespace-nowrap rounded-full bg-pill px-4 text-[15px] font-semibold text-pill-on transition-[background-color,box-shadow,transform] hover:bg-pill-2 hover:shadow-warm-2 active:scale-[0.98]">
            Get started
          </Link>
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
              <Link href="/register"
                className="inline-flex h-12 items-center rounded-ctl bg-pill px-[22px] text-[16px] font-semibold text-pill-on transition-[background-color,box-shadow,transform] hover:-translate-y-px hover:bg-pill-2 hover:shadow-warm-2 active:translate-y-0 active:scale-[0.98]">
                Create an account
              </Link>
              <Link href="/login" className="link">Sign in</Link>
            </div>
            <p className="mt-5 text-[15px] text-muted">Free, private, and always on. Not a substitute for emergency care.</p>

            {/* A session with Aria: the reply on the left, what each agent decided on the right */}
            <div className="wash mt-[clamp(40px,5vw,64px)] rounded-hero p-[clamp(10px,4vw,52px)] text-left">
              <ChatSimulation />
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
                  Call <a href="tel:14416" className="font-bold underline underline-offset-2">Tele-MANAS 14416</a> (free, 24 hours) or <a href="tel:112" className="font-bold underline underline-offset-2">112</a> in India, or your local emergency number. Aria shows these the moment you need them.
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
                <Link href="/register"
                  className="inline-flex h-12 items-center rounded-ctl bg-pill px-[22px] text-[16px] font-semibold text-pill-on transition-[background-color,box-shadow,transform] hover:-translate-y-px hover:bg-pill-2 hover:shadow-warm-2 active:translate-y-0 active:scale-[0.98]">
                  Create an account
                </Link>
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
              <li>Tele-MANAS: <a href="tel:14416" className="font-bold underline underline-offset-2">14416</a></li>
              <li>Emergency (India): <a href="tel:112" className="font-bold underline underline-offset-2">112</a></li>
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
