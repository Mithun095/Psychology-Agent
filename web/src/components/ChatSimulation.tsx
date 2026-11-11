import { useEffect, useRef, useState } from 'react';
import { cx } from './ui';

// A scripted three-exchange conversation that plays once when seen. Everything on
// screen is derived from one clock (ms since play started), so Replay = reset the clock.
const AGENTS = [
  { name: 'Safety', tint: 'bg-tint-peach' },
  { name: 'Signals', tint: 'bg-tint-sky' },
  { name: 'Triage', tint: 'bg-tint-sage' },
  { name: 'Composer', tint: 'bg-tint-ochre' },
  { name: 'Critic', tint: 'bg-tint-peach' },
];

const SCRIPT = [
  {
    you: "Placement interviews start Monday and I haven't slept properly all week. My parents keep asking if I'm prepared.",
    aria: "That's a lot to hold at once, the interviews and the questions at home on top. When you lie down, is it the interviews your mind keeps going back to?",
    notes: ['No risk in this message', 'Anxious, running on little sleep', 'Listen and reflect', 'Named the pressure, asked', 'Approved for warmth'],
  },
  {
    you: 'Yes. I keep replaying answers in my head till 2 am.',
    aria: "A busy mind at night is very common before something big. Tonight, try writing tomorrow's three worries on paper before bed, so your mind can set them down.",
    notes: ['No risk in this message', 'Racing thoughts at night', 'Offer one small step', 'Suggested one concrete idea', 'Checked it is gentle'],
  },
  {
    you: 'That actually sounds doable. I feel a little lighter already.',
    aria: "I'm glad. You've been carrying this quietly, and noticing it is a real first step. I'm here tomorrow too, if you want to tell me how it went.",
    notes: ['No risk in this message', 'Some relief', 'Keep listening', 'Encouraged gently', 'Approved for warmth'],
  },
];

const LABEL = 'A sample conversation. A student says placement interviews start Monday, they have not slept all week, and their parents keep asking if they are prepared. Aria reflects the pressure and asks what keeps their mind busy. They say they replay answers until 2 am; Aria suggests writing the three worries on paper before bed. They say they feel a little lighter, and Aria encourages them and offers to hear how it went. Beside the chat, five agents, Safety, Signals, Triage, Composer and Critic, light up in turn for each reply.';

// Timing (ms)
const THINK = 500;   // user message -> Aria starts working
const BEAD = 420;    // per agent
const WORD = 75;     // per streamed word
const PAUSE = 1500;  // after a reply, before the next message

const TIMES = (() => {
  let s = 400;
  return SCRIPT.map(x => {
    const work = s + THINK;                       // first bead lights
    const reply = work + AGENTS.length * BEAD;    // words start streaming
    const words = x.aria.split(' ').length;
    const t = { start: s, work, reply, end: reply + words * WORD };
    s = t.end + PAUSE;
    return t;
  });
})();
const END = TIMES[TIMES.length - 1].end;

export function ChatSimulation() {
  const ref = useRef<HTMLDivElement>(null);
  const [t, setT] = useState(-1);        // -1 = not started yet
  const [run, setRun] = useState(0);     // bump to (re)start playback
  const [still, setStill] = useState(false);

  // Start once the card is on screen; reduced motion shows the finished conversation.
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === 'undefined' || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setStill(true); setT(END); return;
    }
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { io.disconnect(); setRun(1); } }, { threshold: 0.35 });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  useEffect(() => {
    if (!run) return;
    const born = performance.now();
    setT(0);
    const id = setInterval(() => {
      const now = performance.now() - born;
      setT(Math.min(now, END));
      if (now >= END) clearInterval(id);
    }, 50);
    return () => clearInterval(id);
  }, [run]);

  const done = t >= END;
  // The latest exchange that has begun drives the beads panel.
  const cur = Math.max(0, TIMES.reduce((c, x, i) => (t >= x.start ? i : c), 0));
  const ct = TIMES[cur];
  const litCount = t < ct.work ? 0 : Math.min(AGENTS.length, Math.floor((t - ct.work) / BEAD) + 1);
  const working = t >= ct.work && t < ct.reply;
  const bead = (i: number) => `${((2 * i + 1) * 100) / (2 * AGENTS.length)}%`;

  return (
    <div ref={ref} className="overflow-hidden rounded-card bg-surface shadow-warm-3">
      <div className="flex items-center gap-3 border-b border-line px-[22px] py-4">
        <b className="mr-auto whitespace-nowrap font-display text-[1.15rem] sm:text-[1.3rem] font-semibold tracking-[-0.01em] text-ink">Sunday, 11:48 pm</b>
        {!still && (
          <button type="button" onClick={() => setRun(r => r + 1)} aria-label="Replay the sample conversation"
            className={cx('rounded-full px-3 py-1 text-[14px] font-semibold text-muted transition-colors hover:bg-canvas-2 hover:text-ink', !done && 'invisible')}>
            Replay
          </button>
        )}
        <span className="inline-flex items-center gap-2 text-[14px] font-semibold text-ok">
          <span className="h-2 w-2 rounded-full bg-ok" aria-hidden />Private
        </span>
      </div>

      <div role="img" aria-label={LABEL} className="grid grid-cols-[minmax(0,1fr)] min-[821px]:grid-cols-[minmax(0,1.45fr)_minmax(0,1fr)]">
        {/* Every bubble is laid out from the start (invisible until its moment), so nothing jumps. */}
        <div className="grid grid-cols-[minmax(0,1fr)] content-start gap-3 p-4 sm:p-6">
          {SCRIPT.map((x, i) => {
            const at = TIMES[i];
            const words = x.aria.split(' ');
            const shown = t < at.reply ? 0 : Math.min(words.length, Math.floor((t - at.reply) / WORD) + 1);
            const typing = t >= at.work && t < at.reply;
            return (
              <div key={i} className="grid grid-cols-[minmax(0,1fr)] gap-3">
                <p className={cx('ml-auto max-w-[82%] rounded-card rounded-br-md bg-pill px-4 py-2.5 text-[0.98rem] leading-[1.45] text-pill-on transition-opacity duration-300',
                  t >= at.start ? 'opacity-100' : 'opacity-0')}>
                  {x.you}
                </p>
                <div className={cx('relative max-w-[88%] rounded-card rounded-bl-md border border-line bg-surface-2 px-5 py-3 transition-opacity duration-300',
                  t >= at.work ? 'opacity-100' : 'opacity-0')}>
                  <p className="font-display text-[1.12rem] leading-[1.42] text-ink">
                    {words.map((w, j) => (
                      <span key={j} className={j < shown ? undefined : 'invisible'}>{w}{j < words.length - 1 ? ' ' : ''}</span>
                    ))}
                  </p>
                  {typing && (
                    <span className="absolute left-5 top-4 flex gap-1.5">
                      {[0, 1, 2].map(d => <span key={d} className="h-2 w-2 animate-dot rounded-full bg-muted" style={{ animationDelay: `${d * 160}ms` }} />)}
                    </span>
                  )}
                </div>
              </div>
            );
          })}
        </div>

        <div className="border-t border-line bg-surface-2 px-5 py-5 min-[821px]:border-l min-[821px]:border-t-0 sm:px-6">
          <h3 className="mb-3 text-[14px] font-semibold text-muted">{working ? 'Working on the reply' : 'Behind this reply'}</h3>
          <ol className="relative">
            <span className="absolute left-[7px] w-[2px] rounded bg-thread/25" style={{ top: bead(0), bottom: bead(0) }} />
            <span className={cx('absolute left-[7px] w-[2px] rounded bg-thread/70', !still && 'transition-[height] duration-300 ease-out')}
              style={{ top: bead(0), height: `calc(${bead(Math.max(litCount - 1, 0))} - ${bead(0)})` }} />
            {AGENTS.map((a, i) => {
              const lit = i < litCount;
              const live = lit && i === litCount - 1 && working;
              return (
                <li key={a.name} className="relative flex items-center gap-3 py-2">
                  <span className={cx('relative z-[1] h-4 w-4 flex-none rounded-full ring-2 transition-[background-color,box-shadow] duration-300',
                    live ? 'bg-surface ring-thread bead-live' : lit ? cx('ring-thread', a.tint) : 'bg-surface ring-line-2')} />
                  <span className={cx('w-[5.5rem] flex-none text-[15px] font-semibold', lit ? 'text-ink' : 'text-muted')}>{a.name}</span>
                  <span className={cx('min-w-0 flex-1 truncate text-[14.5px] text-muted transition-opacity duration-300', lit && !live ? 'opacity-100' : 'opacity-0')}>
                    {SCRIPT[cur].notes[i]}
                  </span>
                </li>
              );
            })}
          </ol>
        </div>
      </div>
    </div>
  );
}
