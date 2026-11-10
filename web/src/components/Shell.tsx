import { ReactNode, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/router';
import { Brand } from './Brand';
import { ThemeToggle } from './ThemeToggle';
import { Avatar, Chip, cx } from './ui';
import { useAuth, homeForRole } from '../lib/auth';
import type { Role } from '../lib/api';

interface NavItem { href: string; label: string; roles: Role[] }
// Admins get ONLY the Admin dashboard — no chat / card / sessions.
const NAV: NavItem[] = [
  { href: '/chat', label: 'Talk', roles: ['user', 'professional'] },
  { href: '/profile', label: 'My card', roles: ['user', 'professional'] },
  { href: '/screeners', label: 'Check-in', roles: ['user', 'professional'] },
  { href: '/safety-plan', label: 'Safety Plan', roles: ['user', 'professional'] },
  { href: '/skills', label: 'Skills', roles: ['user', 'professional'] },
  { href: '/appointments', label: 'Sessions', roles: ['user'] },
  { href: '/pro', label: 'Dashboard', roles: ['professional'] },
  { href: '/admin', label: 'Admin', roles: ['admin'] },
];

const ROLE_LABEL: Record<Role, string> = { user: 'Member', professional: 'Clinician', admin: 'Admin' };

export function Shell({ children, mainClassName, fullHeight }: { children: ReactNode; mainClassName?: string; fullHeight?: boolean }) {
  const { user, logout } = useAuth();
  const router = useRouter();
  const [menu, setMenu] = useState(false);
  const items = NAV.filter(n => user && n.roles.includes(user.role));

  return (
    <div className={cx('flex flex-col', fullHeight ? 'h-screen overflow-hidden' : 'min-h-screen')}>
      <header className="sticky top-3 z-30 mx-auto mt-3 w-[min(1120px,100%-24px)] sm:w-[min(1120px,100%-48px)]">
        <div className="mx-auto flex max-w-[1040px] items-center gap-1 rounded-full border border-line bg-surface-2/95 py-[6px] pl-4 pr-[6px] shadow-warm-2 backdrop-blur">
          <div className="mr-auto"><Brand href={user ? homeForRole(user.role) : '/'} /></div>

          <nav aria-label="Main" className="hidden items-center lg:flex">
            {items.map(n => {
              const active = router.pathname === n.href || router.pathname.startsWith(n.href + '/');
              return (
                <Link key={n.href} href={n.href} aria-current={active ? 'page' : undefined}
                  className={cx('relative rounded-full px-3 py-2 text-[15px] font-medium transition-colors',
                    active ? 'text-ink' : 'text-muted hover:text-ink')}>
                  {n.label}
                  {active && (
                    <svg viewBox="0 0 30 7" aria-hidden className="pointer-events-none absolute bottom-0 left-1/2 h-[7px] w-[30px] -translate-x-1/2">
                      <path d="M2 4.5 Q5.5 0 9 3.5 T16 3.5 T23 3.5 T28 2.5" className="thread-line" style={{ strokeWidth: 2 }} />
                    </svg>
                  )}
                </Link>
              );
            })}
          </nav>

          <ThemeToggle />
          {user ? (
            <div className="relative">
              <button onClick={() => setMenu(v => !v)} aria-expanded={menu} aria-haspopup="menu"
                className="flex items-center gap-2 rounded-full border border-line-2 bg-surface p-[3px] pr-3 transition-colors hover:bg-surface-2">
                <Avatar name={user.display_name || user.username} tone={user.role === 'professional' ? 'warm' : user.role === 'admin' ? 'mind' : 'primary'} />
                <span className="hidden text-left sm:block">
                  <span className="block max-w-[9rem] truncate text-[14px] font-semibold leading-tight text-ink">{user.display_name || user.username}</span>
                  <span className="block text-[12px] leading-tight text-muted">{ROLE_LABEL[user.role]}{user.is_anonymous ? ', guest' : ''}</span>
                </span>
              </button>
              {menu && (
                <>
                  <div className="fixed inset-0 z-10" onClick={() => setMenu(false)} />
                  <div role="menu" className="absolute right-0 z-20 mt-2 w-60 overflow-hidden rounded-card border border-line bg-surface shadow-warm-3">
                    <div className="flex items-center gap-2 border-b border-line px-4 py-3">
                      <span className="text-[14px] font-semibold text-ink">{ROLE_LABEL[user.role]}</span>
                      {user.role === 'professional' && (
                        <Chip tone={user.is_verified ? 'ok' : 'warm'}>{user.is_verified ? 'Verified' : 'Pending review'}</Chip>
                      )}
                    </div>
                    <nav aria-label="Main" className="flex flex-col p-1.5 lg:hidden">
                      {items.map(n => (
                        <Link key={n.href} href={n.href} onClick={() => setMenu(false)}
                          className={cx('rounded-ctl px-3 py-2.5 text-[15px] hover:bg-surface-2',
                            router.pathname === n.href ? 'font-semibold text-ink' : 'text-ink-2')}>{n.label}</Link>
                      ))}
                    </nav>
                    <button onClick={() => { logout(); router.push('/'); }} className="w-full border-t border-line px-4 py-3 text-left text-[15px] font-medium text-ink-2 hover:bg-surface-2">
                      Sign out
                    </button>
                  </div>
                </>
              )}
            </div>
          ) : (
            <Link href="/login" className="inline-flex h-10 items-center rounded-full bg-pill px-4 text-[15px] font-semibold text-pill-on hover:bg-pill-2">Sign in</Link>
          )}
        </div>
      </header>

      <main className={cx('flex-1', mainClassName ?? 'mx-auto w-full max-w-[1120px] px-4 pb-16 pt-8 sm:px-6 sm:pt-10')}>{children}</main>
    </div>
  );
}
