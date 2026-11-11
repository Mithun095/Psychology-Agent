import { useState, FormEvent } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/router';
import { Brand } from '../components/Brand';
import { ThemeToggle } from '../components/ThemeToggle';
import { Button, Input, Label, Banner, Spinner, cx } from '../components/ui';
import { useAuth, homeForRole } from '../lib/auth';
import { uploadCredential } from '../lib/api';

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
  // Psychologists: proof an admin reviews before the account is approved.
  const [qualification, setQualification] = useState('');
  const [license, setLicense] = useState('');
  const [file, setFile] = useState<File | null>(null);

  const pickFile = (f: File | null) => {
    setError('');
    if (f && !/\.(pdf|png|jpe?g)$/i.test(f.name)) { setError('Please choose a PDF, PNG or JPG of your certificate.'); setFile(null); return; }
    if (f && f.size > 5 * 1024 * 1024) { setError('That file is over 5 MB. Please upload a smaller scan or photo.'); setFile(null); return; }
    setFile(f);
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    if (role === 'professional' && !file) { setError('Please attach your certificate so an admin can verify you.'); return; }
    setError(''); setBusy(true);
    try {
      const u = await register({ username: username.trim(), password, email: email.trim() || undefined, role });
      if (role === 'professional' && file) {
        try { await uploadCredential(file, qualification.trim(), license.trim()); }
        catch { router.push('/pro?upload=failed'); return; } // account exists: they can upload again there
      }
      router.push(homeForRole(u.role));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create your account');
      setBusy(false);
    }
  };

  const intents: { key: Intent; title: string; desc: string }[] = [
    { key: 'user', title: 'I’m here for support', desc: 'Talk things through privately, any time.' },
    { key: 'professional', title: 'I’m a psychologist', desc: 'Support people who need a professional, once an admin has approved you.' },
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
                Psychologist accounts need an admin&apos;s approval. Add your qualification and certificate below; you&apos;ll get access once it&apos;s reviewed.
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
              {role === 'professional' && (
                <div className="space-y-4 rounded-ctl border border-line bg-surface-2 p-4">
                  <div>
                    <Label htmlFor="qualification">Qualification</Label>
                    <Input id="qualification" value={qualification} onChange={e => setQualification(e.target.value)}
                      placeholder="e.g. M.Phil Clinical Psychology" minLength={2} maxLength={200} required />
                  </div>
                  <div>
                    <Label htmlFor="license">Registration or licence number</Label>
                    <Input id="license" value={license} onChange={e => setLicense(e.target.value)}
                      placeholder="e.g. RCI registration number" minLength={2} maxLength={100} required />
                  </div>
                  <div>
                    <Label htmlFor="certificate">Certificate</Label>
                    <input id="certificate" type="file" accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
                      onChange={e => pickFile(e.target.files?.[0] || null)} required
                      className="block w-full text-[14px] text-ink-2 file:mr-3 file:rounded-ctl file:border file:border-line-2 file:bg-surface file:px-3.5 file:py-2 file:text-[14px] file:font-semibold file:text-ink hover:file:bg-canvas-2" />
                    <p className="mt-1.5 text-[13px] text-muted">
                      {file ? `${file.name} (${(file.size / 1024 / 1024).toFixed(1)} MB)` : 'A PDF, PNG or JPG of your degree or registration certificate, up to 5 MB. Only admins can see it.'}
                    </p>
                  </div>
                </div>
              )}
              <Button type="submit" size="lg" className="mt-2 w-full" disabled={busy}>
                {busy ? <><Spinner /><span className="sr-only">Creating your account</span></> : role === 'professional' ? 'Apply as a psychologist' : 'Create account'}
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
