import { ReactNode, useEffect, useLayoutEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/router';
import { Brand } from './Brand';
import { ThemeToggle } from './ThemeToggle';
import { Avatar, Chip, cx } from './ui';
import { useAuth, homeForRole } from '../lib/auth';
import type { Role } from '../lib/api';

interface NavItem { href: string; label: string; roles: Role[] }
// Each role sees only its own pages: members the self-help app, clinicians their queue and
// history, admins the Admin dashboard.
const NAV: NavItem[] = [
  { href: '/chat', label: 'Talk', roles: ['user'] },
  { href: '/profile', label: 'My card', roles: ['user'] },
  { href: '/screeners', label: 'Check-in', roles: ['user'] },
  { href: '/safety-plan', label: 'Safety Plan', roles: ['user'] },
  { href: '/skills', label: 'Skills', roles: ['user'] },
  { href: '/appointments', label: 'Appointments', roles: ['user'] },
  { href: '/pro', label: 'Queue', roles: ['professional'] },
  { href: '/pro/history', label: 'History', roles: ['professional'] },
  { href: '/admin', label: 'Admin', roles: ['admin'] },
];

// Where the active-nav thread sat on the previous page. Every page mounts its own Shell,
// so this module-level memory is what lets the thread glide from the old item to the new.
let lastMark: { x: number; w: number } | null = null;
const useIsoLayoutEffect = typeof window === 'undefined' ? useEffect : useLayoutEffect;

const ROLE_LABEL: Record<Role, string> = { user: 'Member', professional: 'Clinician', admin: 'Admin' };

export function Shell({ children, mainClassName, fullHeight }: { children: ReactNode; mainClassName?: string; fullHeight?: boolean }) {
  const { user, logout } = useAuth();
  const router = useRouter();
  const [menu, setMenu] = useState(false);
  const items = NAV.filter(n => user && n.roles.includes(user.role));
  const isActive = (href: string) => router.pathname === href;  // exact: /pro must not light up on /pro/history

  useEffect(() => {
    if (!menu) return;
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') setMenu(false); };
    window.addEventListener('keydown', esc);
    return () => window.removeEventListener('keydown', esc);
  }, [menu]);

  // Active-nav thread: start where the last page left it, then glide to this page's item.
  const navRef = useRef<HTMLElement>(null);
  const [mark, setMark] = useState<{ x: number; w: number; glide: boolean } | null>(null);
  const activeHref = items.find(n => isActive(n.href))?.href;
  useIsoLayoutEffect(() => {
    const a = navRef.current?.querySelector<HTMLElement>('[aria-current="page"]');
    if (!a || !a.offsetParent) { setMark(null); return undefined; } // nav hidden (< lg) or no active item
    const to = { x: a.offsetLeft + a.offsetWidth / 2 - 15, w: 30 };
    if (lastMark && lastMark.x !== to.x) {
      const from = lastMark;
      setMark({ ...from, glide: false });
      lastMark = to;
      let started = false, id = requestAnimationFrame(() => {
        id = requestAnimationFrame(() => { started = true; setMark({ ...to, glide: true }); });
      });
      // Cancelled before it began (e.g. StrictMode's double effect run): let the rerun glide too.
      return () => { cancelAnimationFrame(id); if (!started) lastMark = from; };
    }
    setMark({ ...to, glide: false });
    lastMark = to;
    return undefined;
  }, [activeHref]);

  // Re-seat without gliding when layout shifts under it: late web fonts, or a resize
  // that shows/hides the desktop nav.
  useEffect(() => {
    let live = true;
    const seat = () => {
      const a = navRef.current?.querySelector<HTMLElement>('[aria-current="page"]');
      if (!live) return;
      if (!a || !a.offsetParent) { setMark(null); return; }
      lastMark = { x: a.offsetLeft + a.offsetWidth / 2 - 15, w: 30 };
      setMark({ ...lastMark, glide: false });
    };
    if (document.fonts && document.fonts.status !== 'loaded') document.fonts.ready.then(seat); // first load only; never cut a glide
    window.addEventListener('resize', seat);
    return () => { live = false; window.removeEventListener('resize', seat); };
  }, []);

  return (
    <div className={cx('flex flex-col', fullHeight ? 'h-screen h-[100dvh] overflow-hidden' : 'min-h-screen')}>
      <a href="#main" className="sr-only z-50 rounded-ctl bg-pill px-4 py-2 font-semibold text-pill-on focus:not-sr-only focus:fixed focus:left-4 focus:top-4">Skip to content</a>
      <header className="sticky top-3 z-30 mx-auto mt-3 w-[min(1120px,100%-24px)] sm:w-[min(1120px,100%-48px)]">
        <div className="mx-auto flex max-w-[1040px] items-center gap-1 rounded-full border border-line bg-surface-2/95 py-[6px] pl-4 pr-[6px] shadow-warm-2 backdrop-blur">
          <div className="mr-auto"><Brand href={user ? homeForRole(user.role) : '/'} /></div>

          <nav ref={navRef} aria-label="Main" className="relative hidden items-center lg:flex">
            {items.map(n => {
              const active = isActive(n.href);
              return (
                <Link key={n.href} href={n.href} aria-current={active ? 'page' : undefined}
                  className={cx('relative rounded-full px-3 py-2 text-[15px] font-medium transition-colors',
                    active ? 'text-ink' : 'text-muted hover:text-ink')}>
                  {n.label}
                </Link>
              );
            })}
            {mark && (
              <svg viewBox="0 0 30 7" aria-hidden
                className={cx('pointer-events-none absolute bottom-0 left-0 h-[7px] w-[30px]', mark.glide && 'transition-transform duration-500 ease-[cubic-bezier(.3,.7,.2,1)]')}
                style={{ transform: `translateX(${mark.x}px)` }}>
                <path d="M2 4.5 Q5.5 0 9 3.5 T16 3.5 T23 3.5 T28 2.5" className="thread-line" style={{ strokeWidth: 2 }} />
              </svg>
            )}
          </nav>

          <ThemeToggle />
          {user ? (
            <div className="relative">
              <button onClick={() => setMenu(v => !v)} aria-expanded={menu} aria-haspopup="menu" aria-label="Menu and account"
                className="flex items-center gap-2 rounded-full border border-line-2 bg-surface p-[3px] pr-3 transition-colors hover:bg-surface-2 active:bg-canvas-2">
                <Avatar name={user.display_name || user.username} tone={user.role === 'professional' ? 'warm' : user.role === 'admin' ? 'mind' : 'primary'} />
                <span className="hidden text-left sm:block">
                  <span className="block max-w-[9rem] truncate text-[14px] font-semibold leading-tight text-ink">{user.display_name || user.username}</span>
                  <span className="block text-[12px] leading-tight text-muted">{ROLE_LABEL[user.role]}{user.is_anonymous ? ', guest' : ''}</span>
                </span>
              </button>
              {menu && <div className="fixed inset-0 z-10" onClick={() => setMenu(false)} />}
              {/* Stays mounted so it can ease open/closed; invisible (not just transparent) when closed. */}
              <div role="menu" aria-hidden={!menu}
                className={cx('absolute right-0 z-20 mt-2 w-60 origin-top-right overflow-hidden rounded-card border border-line bg-surface shadow-warm-3 transition-[opacity,transform,visibility] duration-200 ease-out',
                  menu ? 'visible translate-y-0 scale-100 opacity-100' : 'invisible -translate-y-1 scale-[0.98] opacity-0')}>
                    <div className="flex items-center gap-2 border-b border-line px-4 py-3">
                      <span className="text-[14px] font-semibold text-ink">{ROLE_LABEL[user.role]}</span>
                      {user.role === 'professional' && (
                        <Chip tone={user.is_verified ? 'ok' : 'warm'}>{user.is_verified ? 'Verified' : 'Pending review'}</Chip>
                      )}
                    </div>
                    <nav aria-label="Pages" className="flex flex-col p-1.5 lg:hidden">
                      {items.map(n => (
                        <Link key={n.href} href={n.href} onClick={() => setMenu(false)}
                          className={cx('rounded-ctl px-3 py-2.5 text-[15px] hover:bg-surface-2',
                            router.pathname === n.href ? 'font-semibold text-ink' : 'text-ink-2')}>{n.label}</Link>
                      ))}
                    </nav>
                    <button onClick={() => {
                      // A guest has no password: signing out loses these chats for good.
                      if (user.is_anonymous && !window.confirm('Sign out of this guest session? Guests have no password, so you won’t be able to come back to these chats.')) return;
                      logout(); router.push('/');
                    }} className="w-full border-t border-line px-4 py-3 text-left text-[15px] font-medium text-ink-2 hover:bg-surface-2">
                      Sign out
                    </button>
              </div>
            </div>
          ) : (
            <Link href="/login" className="inline-flex h-10 items-center rounded-full bg-pill px-4 text-[15px] font-semibold text-pill-on hover:bg-pill-2">Sign in</Link>
          )}
        </div>
      </header>

      <main id="main" tabIndex={-1} className={cx('flex-1 focus:outline-none', mainClassName ?? 'mx-auto w-full max-w-[1120px] px-4 pb-16 pt-8 sm:px-6 sm:pt-10')}>{children}</main>
    </div>
  );
}
