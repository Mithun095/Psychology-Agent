import { useState, FormEvent } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/router';
import { Brand } from '../components/Brand';
import { ThemeToggle } from '../components/ThemeToggle';
import { Button, Input, Label, Banner, Spinner } from '../components/ui';
import { useAuth, homeForRole } from '../lib/auth';

export default function LoginPage() {
  const { login } = useAuth();
  const router = useRouter();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState<'' | 'login'>('');

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setError(''); setBusy('login');
    try {
      const u = await login(username.trim(), password);
      const next = router.query.next as string | undefined;
      // Same-origin paths only — never bounce a fresh login to another site.
      const safe = next && next.startsWith('/') && !next.startsWith('//') ? next : undefined;
      router.push(safe || homeForRole(u.role));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not sign in');
      setBusy('');
    }
  };


  return (
    <div className="flex min-h-screen flex-col bg-canvas">
      <header className="mx-auto flex h-20 w-[min(1120px,100%-32px)] items-center justify-between sm:w-[min(1120px,100%-64px)]"><Brand /><ThemeToggle /></header>
      <main className="flex flex-1 items-start justify-center px-4 pb-16 pt-6 sm:items-center sm:pt-0">
        <div className="w-full max-w-[420px]">
          <div className="card p-6 sm:p-8">
            <h1 className="display text-[2.2rem]">Welcome back</h1>
            <p className="mt-2 text-[15px] leading-relaxed text-muted">Sign in to pick up where you left off.</p>

            {error && <Banner tone="warm" className="mt-5">{error}</Banner>}

            <form onSubmit={submit} className="mt-6 space-y-4">
              <div>
                <Label htmlFor="username">Username</Label>
                <Input id="username" value={username} onChange={e => setUsername(e.target.value)} autoComplete="username" required />
              </div>
              <div>
                <Label htmlFor="password">Password</Label>
                <Input id="password" type="password" value={password} onChange={e => setPassword(e.target.value)} autoComplete="current-password" required />
              </div>
              <Button type="submit" size="lg" className="mt-2 w-full" disabled={busy !== ''}>
                {busy === 'login' ? <><Spinner /><span className="sr-only">Signing in</span></> : 'Sign in'}
              </Button>
            </form>

            <p className="mt-5 rounded-ctl bg-surface-2 px-4 py-3 text-[14px] leading-relaxed text-muted">
              In danger right now? Call <a href="tel:14416" className="font-bold text-ink underline underline-offset-2">Tele-MANAS 14416</a> or <a href="tel:112" className="font-bold text-ink underline underline-offset-2">112</a> in India, or your local emergency number. You don&apos;t need an account for that.
            </p>
          </div>
          <p className="mt-6 text-center text-[15px] text-muted">
            New here? <Link href="/register" className="link">Create an account</Link>
          </p>
        </div>
      </main>
    </div>
  );
}
