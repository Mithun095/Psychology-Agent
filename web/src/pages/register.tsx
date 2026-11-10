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
    if (busy) return;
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
    { key: 'professional', title: 'I’m a clinician', desc: 'Review escalated clients, once an admin has verified you.' },
  ];

  return (
    <div className="flex min-h-screen flex-col bg-canvas">
      <header className="mx-auto flex h-20 w-[min(1120px,100%-32px)] items-center justify-between sm:w-[min(1120px,100%-64px)]"><Brand /><ThemeToggle /></header>
      <main className="flex flex-1 items-start justify-center px-4 pb-16 pt-6 sm:items-center sm:pt-0">
        <div className="w-full max-w-[480px]">
          <div className="card p-6 sm:p-8">
            <h1 className="display text-[2.2rem]">Create your account</h1>
            <p className="mt-2 text-[15px] leading-relaxed text-muted">It takes a moment. No email required.</p>

            <fieldset className="mt-6">
              <legend className="mb-2 text-[14px] font-semibold text-ink">Why are you here?</legend>
              <div className="grid gap-2 sm:grid-cols-2">
                {intents.map(it => (
                  <button key={it.key} type="button" onClick={() => setRole(it.key)} aria-pressed={role === it.key}
                    className={cx('rounded-ctl border p-4 text-left transition-colors',
                      role === it.key
                        ? (it.key === 'professional' ? 'border-warm/50 bg-warm-soft' : 'border-primary/50 bg-primary-soft')
                        : 'border-line-2 bg-surface hover:bg-surface-2')}>
                    <div className="text-[15px] font-semibold text-ink">{it.title}</div>
                    <div className="mt-1 text-[14px] leading-snug text-muted">{it.desc}</div>
                  </button>
                ))}
              </div>
            </fieldset>

            {role === 'professional' && (
              <Banner tone="warm" className="mt-4">
                Clinician accounts start <strong>pending</strong>. An admin verifies you before you can see any client data.
              </Banner>
            )}
            {error && <Banner tone="warm" className="mt-4">{error}</Banner>}

            <form onSubmit={submit} className="mt-6 space-y-4">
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
                <p className="mt-1.5 text-[13px] text-muted">At least 6 characters.</p>
              </div>
              <Button type="submit" size="lg" className="mt-2 w-full" disabled={busy}>
                {busy ? <><Spinner /><span className="sr-only">Creating your account</span></> : 'Create account'}
              </Button>
            </form>
          </div>
          <p className="mt-6 text-center text-[15px] text-muted">
            Already have an account? <Link href="/login" className="link">Sign in</Link>
          </p>
        </div>
      </main>
    </div>
  );
}
