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
      <header className="sticky top-0 z-30 border-b border-line bg-canvas/80 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
          <Brand href={user ? homeForRole(user.role) : '/'} />

          <nav className="hidden items-center gap-1 sm:flex">
            {items.map(n => {
              const active = router.pathname === n.href || router.pathname.startsWith(n.href + '/');
              return (
                <Link key={n.href} href={n.href}
                  className={cx('rounded-lg px-3 py-2 text-sm font-medium transition-colors',
                    active ? 'bg-primary-soft text-primary-deep' : 'text-muted hover:text-ink hover:bg-ink/5')}>
                  {n.label}
                </Link>
              );
            })}
          </nav>

          <div className="flex items-center gap-1">
          <ThemeToggle />
          {user ? (
            <div className="relative">
              <button onClick={() => setMenu(v => !v)} className="flex items-center gap-2 rounded-full p-1 pr-2 hover:bg-ink/5">
                <Avatar name={user.display_name || user.username} tone={user.role === 'professional' ? 'warm' : user.role === 'admin' ? 'mind' : 'primary'} />
                <span className="hidden text-left sm:block">
                  <span className="block max-w-[10rem] truncate text-[13px] font-medium leading-tight">{user.display_name || user.username}</span>
                  <span className="block text-[11px] leading-tight text-muted">{ROLE_LABEL[user.role]}{user.is_anonymous ? ' · guest' : ''}</span>
                </span>
              </button>
              {menu && (
                <>
                  <div className="fixed inset-0 z-10" onClick={() => setMenu(false)} />
                  <div className="absolute right-0 z-20 mt-2 w-52 overflow-hidden rounded-xl border border-line bg-surface shadow-lift">
                    <div className="border-b border-line px-4 py-3">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-medium">{ROLE_LABEL[user.role]}</span>
                        {user.role === 'professional' && (
                          <Chip tone={user.is_verified ? 'primary' : 'warm'}>{user.is_verified ? 'verified' : 'pending'}</Chip>
                        )}
                      </div>
                    </div>
                    <nav className="flex flex-col p-1 sm:hidden">
                      {items.map(n => (
                        <Link key={n.href} href={n.href} onClick={() => setMenu(false)} className="rounded-lg px-3 py-2 text-sm text-ink hover:bg-ink/5">{n.label}</Link>
                      ))}
                    </nav>
                    <button onClick={() => { logout(); router.push('/'); }} className="w-full px-4 py-3 text-left text-sm text-signal hover:bg-signal-soft/50">
                      Sign out
                    </button>
                  </div>
                </>
              )}
            </div>
          ) : (
            <Link href="/login" className="rounded-xl border border-line bg-surface px-4 py-2 text-sm font-medium hover:border-primary hover:text-primary">Sign in</Link>
          )}
          </div>
        </div>
      </header>

      <main className={cx('flex-1', mainClassName ?? 'mx-auto w-full max-w-6xl px-4 py-8 sm:px-6')}>{children}</main>
    </div>
  );
}
