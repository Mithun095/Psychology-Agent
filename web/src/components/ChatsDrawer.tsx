import { useEffect, useRef, useState } from 'react';
import { listSessions, type ChatSummary } from '../lib/api';
import { Button, cx } from './ui';

/** "Today, 4:12 pm" / "Yesterday" / "12 Nov" — how people say when a chat happened. */
export function chatWhen(iso?: string | null): string {
  if (!iso) return '';
  const d = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + 'Z'); // API times are UTC
  if (Number.isNaN(d.getTime())) return '';
  const now = new Date();
  const day = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diff = Math.round((day(now) - day(d)) / 86_400_000);
  const time = d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }).toLowerCase();
  if (diff === 0) return `Today, ${time}`;
  if (diff === 1) return 'Yesterday';
  if (diff < 7) return d.toLocaleDateString([], { weekday: 'long' });
  return d.toLocaleDateString([], { day: 'numeric', month: 'short', year: d.getFullYear() === now.getFullYear() ? undefined : 'numeric' });
}

/** Slide-over list of the person's past chats. Picking one continues it with its context. */
export function ChatsDrawer({ open, onClose, currentId, onOpen, onNew }: {
  open: boolean; onClose: () => void; currentId: string | null;
  onOpen: (id: string) => void; onNew: () => void;
}) {
  const [chats, setChats] = useState<ChatSummary[] | null>(null);
  const [error, setError] = useState('');
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    setError('');
    listSessions(40, true).then(setChats).catch(() => setError("Your chats couldn't be loaded. Try again in a moment."));
    const opener = document.activeElement as HTMLElement | null; // focus goes back here on close
    panelRef.current?.focus();
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => { window.removeEventListener('keydown', onKey); if (opener?.isConnected) opener.focus(); };
  }, [open, onClose]);

  return (
    <div className={cx('fixed inset-0 z-40 transition-[visibility] duration-0', open ? 'visible' : 'pointer-events-none invisible delay-300')} aria-hidden={!open}>
      <div onClick={onClose}
        className={cx('absolute inset-0 bg-scrim/40 backdrop-blur-[2px] transition-opacity duration-200', open ? 'opacity-100' : 'opacity-0')} />
      <div ref={panelRef} tabIndex={-1} role="dialog" aria-modal="true" aria-label="Your chats"
        className={cx('absolute inset-y-0 left-0 flex w-[min(380px,88vw)] flex-col border-r border-line bg-surface-2 shadow-warm-3 outline-none transition-transform duration-300 ease-[cubic-bezier(.16,1,.3,1)] motion-reduce:transition-none',
          open ? 'translate-x-0' : '-translate-x-full')}>
        <div className="flex items-center justify-between gap-3 border-b border-line px-5 py-4">
          <h2 className="font-display text-[1.45rem] font-medium tracking-[-0.015em]">Your chats</h2>
          <button onClick={onClose} aria-label="Close your chats"
            className="grid h-9 w-9 place-items-center rounded-full text-muted hover:bg-canvas-2 hover:text-ink">
            <svg viewBox="0 0 24 24" className="h-[18px] w-[18px]" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden><path d="M6 6l12 12M18 6L6 18" /></svg>
          </button>
        </div>
        <div className="px-5 pt-4">
          <Button className="w-full" onClick={() => { onClose(); onNew(); }}>Start a new chat</Button>
          <p className="mt-3 text-[13.5px] leading-snug text-muted">
            Every chat already knows what&apos;s on your card. Open an old one to pick up exactly where it left off.
          </p>
        </div>
        <div className="scroll-soft mt-3 flex-1 overflow-y-auto px-3 pb-6">
          {error && <p role="alert" className="px-2 py-3 text-[14.5px] text-warm-deep">{error}</p>}
          {!error && chats === null && (
            <ul aria-label="Loading your chats" className="space-y-2 px-2 pt-1">
              {[0, 1, 2].map(i => <li key={i} className="h-[62px] animate-pulse rounded-ctl bg-canvas-2/70 motion-reduce:animate-none" />)}
            </ul>
          )}
          {chats && chats.length === 0 && (
            <p className="px-2 py-3 text-[15px] text-muted">Your past chats will appear here once you&apos;ve talked with Aria.</p>
          )}
          {chats && chats.length > 0 && (
            <ul className="space-y-1">
              {chats.map(c => {
                const active = c.session_id === currentId;
                return (
                  <li key={c.session_id}>
                    <button onClick={() => { onClose(); if (!active) onOpen(c.session_id); }} aria-current={active ? 'true' : undefined}
                      className={cx('w-full rounded-ctl border px-3.5 py-3 text-left transition-colors',
                        active ? 'border-thread/50 bg-primary-soft' : 'border-transparent hover:border-line hover:bg-surface')}>
                      <span className="flex items-baseline justify-between gap-3">
                        <span className="min-w-0 truncate text-[15px] font-semibold text-ink">{c.title || 'Untitled chat'}</span>
                        <span className="flex-none text-[12.5px] text-muted">{chatWhen(c.updated_at)}</span>
                      </span>
                      {c.last_preview && <span className="mt-0.5 block truncate text-[13.5px] text-muted">{c.last_preview}</span>}
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
