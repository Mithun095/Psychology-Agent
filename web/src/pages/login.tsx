import { useState, FormEvent } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/router';
import { Brand } from '../components/Brand';
import { ThemeToggle } from '../components/ThemeToggle';
import { Button, Input, Label, Banner, Spinner } from '../components/ui';
import { useAuth, homeForRole } from '../lib/auth';

export default function LoginPage() {
  const { login, startAnonymous } = useAuth();
  const router = useRouter();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState<'' | 'login' | 'guest'>('');

  const submit = async (e: FormEvent) => {
    e.preventDefault();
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

  const guest = async () => {
    setBusy('guest');
    try { await startAnonymous('Guest'); router.push('/chat'); }
    catch (err) { setError(err instanceof Error ? err.message : 'Could not start'); setBusy(''); }
  };

  return (
    <div className="ambient flex min-h-screen flex-col">
      <header className="mx-auto flex h-16 w-full max-w-6xl items-center justify-between px-4 sm:px-6"><Brand /><ThemeToggle /></header>
      <div className="flex flex-1 items-center justify-center px-4 py-8">
        <div className="w-full max-w-sm animate-rise">
          <div className="card p-7">
            <h1 className="font-display text-2xl font-semibold tracking-tight">Welcome back</h1>
            <p className="mt-1 text-[13px] text-muted">Sign in to pick up where you left off.</p>

            {error && <Banner tone="signal" className="mt-4">{error}</Banner>}

            <form onSubmit={submit} className="mt-5 space-y-4">
              <div>
                <Label htmlFor="username">Username</Label>
                <Input id="username" value={username} onChange={e => setUsername(e.target.value)} autoComplete="username" required />
              </div>
              <div>
                <Label htmlFor="password">Password</Label>
                <Input id="password" type="password" value={password} onChange={e => setPassword(e.target.value)} autoComplete="current-password" required />
              </div>
              <Button type="submit" size="lg" className="w-full" disabled={busy !== ''}>
                {busy === 'login' ? <Spinner /> : 'Sign in'}
              </Button>
            </form>

            <div className="my-5 flex items-center gap-3 text-[12px] text-muted">
              <span className="h-px flex-1 bg-line" />or<span className="h-px flex-1 bg-line" />
            </div>
            <Button variant="soft" size="lg" className="w-full" onClick={guest} disabled={busy !== ''}>
              {busy === 'guest' ? <Spinner /> : 'Continue as guest'}
            </Button>
          </div>
          <p className="mt-5 text-center text-[13px] text-muted">
            New here? <Link href="/register" className="link font-medium">Create an account</Link>
          </p>
        </div>
      </div>
    </div>
  );
}
