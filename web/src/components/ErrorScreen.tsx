import Link from 'next/link';
import { Brand, Mark } from './Brand';
import { ThemeToggle } from './ThemeToggle';

/** Shared body for 404 / 500: calm, a way home, and the helplines (people may arrive here in distress). */
export function ErrorScreen({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col bg-canvas">
      <header className="mx-auto flex h-20 w-[min(1120px,100%-32px)] items-center justify-between sm:w-[min(1120px,100%-64px)]"><Brand /><ThemeToggle /></header>
      <main className="flex flex-1 items-start justify-center px-4 pb-16 pt-6 sm:items-center sm:pt-0">
        <div className="w-full max-w-[520px] text-center">
          <div className="flex justify-center"><Mark size={88} draw /></div>
          <h1 className="display mt-6 text-[clamp(2rem,5vw,2.8rem)]">{title}</h1>
          <p className="mx-auto mt-3 max-w-[46ch] text-[16px] leading-relaxed text-muted">{children}</p>
          <div className="mt-7 flex flex-wrap justify-center gap-3">
            <Link href="/" className="inline-flex h-12 items-center rounded-ctl bg-pill px-[22px] text-[16px] font-semibold text-pill-on hover:bg-pill-2">Back to the start</Link>
            <Link href="/chat" className="inline-flex h-12 items-center rounded-ctl border border-line-2 bg-surface px-[22px] text-[16px] font-semibold text-ink hover:bg-surface-2">Talk with Aria</Link>
          </div>
          <aside aria-label="Crisis helplines" className="mt-10 rounded-card border border-line bg-surface-2 p-5 text-left text-[15px] leading-relaxed text-ink-2">
            If you need someone right now, in India call{' '}
            <a href="tel:14416" className="link">Tele-MANAS 14416</a> (free, 24 hours) or{' '}
            <a href="tel:112" className="link">112</a> for emergencies. Elsewhere, call your local emergency number.
          </aside>
        </div>
      </main>
    </div>
  );
}
