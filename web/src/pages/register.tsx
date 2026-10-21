import { useState, FormEvent } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/router';
import { Brand } from '../components/Brand';
import { ThemeToggle } from '../components/ThemeToggle';
import { Button, Input, Label, Banner, Spinner, cx } from '../components/ui';
import { useAuth, homeForRole } from '../lib/auth';

type Intent = 'user' | 'professional';

export default function RegisterPage() {
  const { register } = useAuth();
  const router = useRouter();
  const [role, setRole] = useState<Intent>('user');
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(''); setBusy(true);
    try {
      const u = await register({ username: username.trim(), password, email: email.trim() || undefined, role });
      router.push(homeForRole(u.role));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create your account');
      setBusy(false);
    }
  };

  const intents: { key: Intent; title: string; desc: string }[] = [
    { key: 'user', title: 'I’m here for support', desc: 'Talk things through privately, any time.' },
    { key: 'professional', title: 'I’m a clinician', desc: 'Review escalated clients — verified by an admin first.' },
  ];

  return (
    <div className="ambient flex min-h-screen flex-col">
      <header className="mx-auto flex h-16 w-full max-w-6xl items-center justify-between px-4 sm:px-6"><Brand /><ThemeToggle /></header>
      <div className="flex flex-1 items-center justify-center px-4 py-8">
        <div className="w-full max-w-md animate-rise">
          <div className="card p-7">
            <h1 className="font-display text-2xl font-semibold tracking-tight">Create your account</h1>
            <p className="mt-1 text-[13px] text-muted">It takes a moment — no email required.</p>

            <div className="mt-5 grid grid-cols-2 gap-2">
              {intents.map(it => (
                <button key={it.key} type="button" onClick={() => setRole(it.key)}
                  className={cx('rounded-xl border p-3 text-left transition-colors',
                    role === it.key ? 'border-primary bg-primary-soft/60' : 'border-line hover:border-primary/40')}>
                  <div className="text-[13px] font-semibold text-ink">{it.title}</div>
                  <div className="mt-0.5 text-[11px] leading-snug text-muted">{it.desc}</div>
                </button>
              ))}
            </div>

            {role === 'professional' && (
              <Banner tone="warm" className="mt-4">
                Clinician accounts start <strong>pending</strong>. An admin verifies you before you can see any client data.
              </Banner>
            )}
            {error && <Banner tone="signal" className="mt-4">{error}</Banner>}

            <form onSubmit={submit} className="mt-5 space-y-4">
              <div>
                <Label htmlFor="username">Username</Label>
                <Input id="username" value={username} onChange={e => setUsername(e.target.value)} minLength={3} autoComplete="username" required />
              </div>
              <div>
                <Label htmlFor="email">Email <span className="font-normal text-muted">(optional)</span></Label>
                <Input id="email" type="email" value={email} onChange={e => setEmail(e.target.value)} autoComplete="email" />
              </div>
              <div>
                <Label htmlFor="password">Password</Label>
                <Input id="password" type="password" value={password} onChange={e => setPassword(e.target.value)} minLength={6} autoComplete="new-password" required />
              </div>
              <Button type="submit" size="lg" className="w-full" disabled={busy}>
                {busy ? <Spinner /> : 'Create account'}
              </Button>
            </form>
          </div>
          <p className="mt-5 text-center text-[13px] text-muted">
            Already have an account? <Link href="/login" className="link font-medium">Sign in</Link>
          </p>
        </div>
      </div>
    </div>
  );
}
