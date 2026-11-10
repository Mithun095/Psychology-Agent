import { useEffect, useRef, useState } from 'react';
import { deleteChat, listSessions, renameChat, type ChatSummary } from '../lib/api';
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
export function ChatsDrawer({ open, onClose, currentId, onOpen, onNew, onRenamed }: {
  open: boolean; onClose: () => void; currentId: string | null;
  onOpen: (id: string) => void; onNew: () => void;
  onRenamed?: (id: string, title: string) => void;
}) {
  const [chats, setChats] = useState<ChatSummary[] | null>(null);
  const [error, setError] = useState('');
  // Bumped on every open so rows start fresh (no half-finished rename/confirm from last time).
  const [generation, setGeneration] = useState(0);
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    setError('');
    setGeneration(g => g + 1);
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
              {chats.map(c => (
                <ChatRow key={`${c.session_id}:${generation}`} chat={c} active={c.session_id === currentId}
                  onOpen={() => { onClose(); if (c.session_id !== currentId) onOpen(c.session_id); }}
                  onRenamed={title => { setChats(list => list && list.map(x => x.session_id === c.session_id ? { ...x, title } : x)); onRenamed?.(c.session_id, title); }}
                  onDeleted={() => {
                    setChats(list => list && list.filter(x => x.session_id !== c.session_id));
                    if (c.session_id === currentId) { onClose(); onNew(); } // the open chat is gone: start fresh
                  }} />
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}


/** One past chat: open it, or (via ⋯) rename it inline or delete it after a confirm. */
function ChatRow({ chat, active, onOpen, onRenamed, onDeleted }: {
  chat: ChatSummary; active: boolean; onOpen: () => void;
  onRenamed: (title: string) => void; onDeleted: () => void;
}) {
  const [mode, setMode] = useState<'view' | 'menu' | 'rename' | 'confirm'>('view');
  const [draft, setDraft] = useState(chat.title || '');
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');
  const title = chat.title || 'Untitled chat';

  const save = async () => {
    const t = draft.trim();
    if (!t || t === chat.title) { setMode('view'); return; }
    setBusy(true); setNote('');
    try { onRenamed((await renameChat(chat.session_id, t)).title); setMode('view'); }
    catch (e) { setNote(e instanceof Error ? e.message : "Couldn't rename this chat."); }
    finally { setBusy(false); }
  };
  const remove = async () => {
    setBusy(true); setNote('');
    try { await deleteChat(chat.session_id); onDeleted(); }
    catch (e) { setNote(e instanceof Error ? e.message : "Couldn't delete this chat."); setBusy(false); }
  };

  if (mode === 'rename') {
    return (
      <li className="rounded-ctl border border-thread/50 bg-surface px-3 py-2.5">
        <form onSubmit={e => { e.preventDefault(); save(); }} className="flex items-center gap-2">
          <input autoFocus value={draft} maxLength={80} aria-label="Chat title" onChange={e => setDraft(e.target.value)}
            onKeyDown={e => { if (e.key === 'Escape') { e.stopPropagation(); setMode('view'); setDraft(chat.title || ''); } }}
            className="field h-9 min-w-0 flex-1 py-0 text-[15px]" />
          <Button type="submit" size="sm" disabled={busy || !draft.trim()}>Save</Button>
        </form>
        {note && <p role="alert" className="mt-1.5 text-[13.5px] text-warm-deep">{note}</p>}
      </li>
    );
  }

  if (mode === 'confirm') {
    return (
      <li className="rounded-ctl border border-line-2 bg-surface px-3.5 py-3">
        <p className="text-[14.5px] text-ink">Delete <b className="font-semibold">{title}</b>? Its messages are removed for good. What Aria already noted on your card stays (deleting your account removes everything).</p>
        <div className="mt-2.5 flex gap-2">
          <Button size="sm" variant="danger" onClick={remove} disabled={busy}>{busy ? 'Deleting…' : 'Delete chat'}</Button>
          <Button size="sm" variant="ghost" onClick={() => { setMode('view'); setNote(''); }} disabled={busy}>Keep it</Button>
        </div>
        {note && <p role="alert" className="mt-2 text-[13.5px] text-warm-deep">{note}</p>}
      </li>
    );
  }

  return (
    <li className="group relative">
      <button onClick={onOpen} aria-current={active ? 'true' : undefined}
        className={cx('w-full rounded-ctl border py-3 pl-3.5 pr-11 text-left transition-colors',
          active ? 'border-thread/50 bg-primary-soft' : 'border-transparent hover:border-line hover:bg-surface')}>
        <span className="flex items-baseline justify-between gap-3">
          <span className="min-w-0 truncate text-[15px] font-semibold text-ink">{title}</span>
          <span className="flex-none text-[12.5px] text-muted">{chatWhen(chat.updated_at)}</span>
        </span>
        {chat.last_preview && <span className="mt-0.5 block truncate text-[13.5px] text-muted">{chat.last_preview}</span>}
      </button>
      <button onClick={() => setMode(m => (m === 'menu' ? 'view' : 'menu'))} aria-label={`More options for ${title}`} aria-expanded={mode === 'menu'}
        className="absolute right-1.5 top-2 grid h-8 w-8 place-items-center rounded-full text-muted hover:bg-canvas-2 hover:text-ink">
        <svg viewBox="0 0 24 24" className="h-[18px] w-[18px]" fill="currentColor" aria-hidden><circle cx="5" cy="12" r="1.8" /><circle cx="12" cy="12" r="1.8" /><circle cx="19" cy="12" r="1.8" /></svg>
      </button>
      {mode === 'menu' && (
        <div className="absolute right-1.5 top-11 z-10 w-40 overflow-hidden rounded-ctl border border-line bg-surface shadow-warm-2">
          <button onClick={() => { setDraft(chat.title || ''); setMode('rename'); }}
            className="block w-full px-3.5 py-2.5 text-left text-[14.5px] text-ink hover:bg-surface-2">Rename</button>
          <button onClick={() => setMode('confirm')}
            className="block w-full border-t border-line px-3.5 py-2.5 text-left text-[14.5px] text-ink hover:bg-surface-2">Delete</button>
        </div>
      )}
      {note && <p role="alert" className="px-3.5 pb-2 text-[13.5px] text-warm-deep">{note}</p>}
    </li>
  );
}
