import { FormEvent, useState } from 'react';
import { Button, Card, Input, Label, Spinner } from './ui';
import { changePassword } from '../lib/api';

/** Change your password (needs the current one). */
export function ChangePassword() {
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [confirm, setConfirm] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    if (next.length < 8) { setMsg({ ok: false, text: 'Use at least 8 characters for the new password.' }); return; }
    if (next !== confirm) { setMsg({ ok: false, text: "The new passwords don't match." }); return; }
    setBusy(true); setMsg(null);
    try {
      await changePassword(current, next);
      setCurrent(''); setNext(''); setConfirm('');
      setMsg({ ok: true, text: 'Password changed. Any other device you were signed in on is now signed out.' });
    } catch (err) { setMsg({ ok: false, text: err instanceof Error ? err.message : "Couldn't change your password." }); }
    finally { setBusy(false); }
  };

  return (
    <Card className="p-6">
      <h2 className="font-display text-[1.3rem] font-medium tracking-[-0.015em]">Change password</h2>
      <form onSubmit={submit} className="mt-4 grid gap-3 sm:grid-cols-3">
        <div>
          <Label htmlFor="pw-current">Current password</Label>
          <Input id="pw-current" type="password" autoComplete="current-password" value={current} onChange={e => setCurrent(e.target.value)} required />
        </div>
        <div>
          <Label htmlFor="pw-new">New password</Label>
          <Input id="pw-new" type="password" autoComplete="new-password" minLength={8} value={next} onChange={e => setNext(e.target.value)} required />
        </div>
        <div>
          <Label htmlFor="pw-confirm">Repeat new password</Label>
          <Input id="pw-confirm" type="password" autoComplete="new-password" minLength={8} value={confirm} onChange={e => setConfirm(e.target.value)} required />
        </div>
        <div className="flex flex-wrap items-center gap-3 sm:col-span-3">
          <Button type="submit" disabled={busy}>{busy ? <><Spinner /><span className="sr-only">Saving</span></> : 'Change password'}</Button>
          {msg && <p role={msg.ok ? 'status' : 'alert'} className={msg.ok ? 'text-[14.5px] text-ok' : 'text-[14.5px] text-warm-deep'}>{msg.text}</p>}
        </div>
      </form>
    </Card>
  );
}
