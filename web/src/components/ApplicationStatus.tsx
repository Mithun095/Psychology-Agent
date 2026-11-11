import { FormEvent, useEffect, useState } from 'react';
import { useRouter } from 'next/router';
import { Banner, Button, Chip, Input, Label, Spinner } from './ui';
import { getMyApplication, uploadCredential, type MyApplication } from '../lib/api';

/** A psychologist's application while an admin reviews it: status, what they sent, and re-upload. */
export function ApplicationStatus() {
  const router = useRouter();
  const [app, setApp] = useState<MyApplication | null>(null);
  const [loadError, setLoadError] = useState('');
  const [qualification, setQualification] = useState('');
  const [license, setLicense] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState(router.query.upload === 'failed'
    ? "Your account was created, but the certificate didn't upload. Please try again below." : '');

  const load = () => getMyApplication().then(a => {
    setApp(a); setLoadError('');
    if (a.credential) { setQualification(a.credential.qualification); setLicense(a.credential.license_number); }
  }).catch(() => setLoadError("Your application couldn't be loaded. Try again in a moment."));
  useEffect(() => { load(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!file || busy) return;
    if (file.size > 5 * 1024 * 1024) { setNote('That file is over 5 MB. Please upload a smaller scan or photo.'); return; }
    setBusy(true); setNote('');
    try { setApp(await uploadCredential(file, qualification.trim(), license.trim())); setFile(null); setNote('Thanks. Your certificate was sent for review.'); }
    catch (err) { setNote(err instanceof Error ? err.message : "Your certificate couldn't be uploaded."); }
    finally { setBusy(false); }
  };

  const rejected = app?.status === 'rejected';
  const sent = app?.credential;

  return (
    <div className="max-w-[60ch] py-10">
      <h1 className="display text-[clamp(2rem,4vw,3rem)]">
        {rejected ? 'Your application needs another look' : 'Your application is being reviewed'}
      </h1>
      <p className="mt-4 text-[16px] leading-relaxed text-muted">
        {rejected
          ? 'An admin reviewed your application and asked for changes. Update your details or upload a clearer certificate, and it goes back into the queue.'
          : sent
            ? "An admin is checking your qualification and certificate. You'll get access to the clinician dashboard here as soon as you're approved."
            : 'To finish applying, add your qualification, registration number and a certificate an admin can check.'}
      </p>

      {loadError && <Banner tone="warm" className="mt-5">{loadError}</Banner>}
      {rejected && app?.rejection_reason && (
        <Banner tone="warm" className="mt-5"><b className="font-semibold">Admin&apos;s note:</b> {app.rejection_reason}</Banner>
      )}

      {sent && (
        <div className="card mt-6 p-5">
          <div className="flex items-center justify-between gap-3">
            <h2 className="font-display text-[1.3rem] font-medium">What you sent</h2>
            <Chip tone={rejected ? 'warm' : 'neutral'}>{rejected ? 'Changes requested' : 'Waiting for review'}</Chip>
          </div>
          <dl className="mt-3 grid gap-x-6 gap-y-2 text-[15px] sm:grid-cols-[auto_1fr]">
            <dt className="text-muted">Qualification</dt><dd className="text-ink">{sent.qualification}</dd>
            <dt className="text-muted">Registration no.</dt><dd className="text-ink">{sent.license_number}</dd>
            <dt className="text-muted">Certificate</dt><dd className="min-w-0 truncate text-ink">{sent.filename}</dd>
            <dt className="text-muted">Sent</dt><dd className="text-ink">{new Date(sent.uploaded_at.endsWith('Z') ? sent.uploaded_at : sent.uploaded_at + 'Z').toLocaleString()}</dd>
          </dl>
        </div>
      )}

      {app && (!sent || rejected || note.startsWith('Your account')) && (
        <form onSubmit={submit} className="card mt-6 space-y-4 p-5">
          <h2 className="font-display text-[1.3rem] font-medium">{sent ? 'Update your application' : 'Add your certificate'}</h2>
          <div>
            <Label htmlFor="q">Qualification</Label>
            <Input id="q" value={qualification} onChange={e => setQualification(e.target.value)} placeholder="e.g. M.Phil Clinical Psychology" minLength={2} maxLength={200} required />
          </div>
          <div>
            <Label htmlFor="l">Registration or licence number</Label>
            <Input id="l" value={license} onChange={e => setLicense(e.target.value)} placeholder="e.g. RCI registration number" minLength={2} maxLength={100} required />
          </div>
          <div>
            <Label htmlFor="f">Certificate</Label>
            <input id="f" type="file" accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg" required
              onChange={e => setFile(e.target.files?.[0] || null)}
              className="block w-full text-[14px] text-ink-2 file:mr-3 file:rounded-ctl file:border file:border-line-2 file:bg-surface file:px-3.5 file:py-2 file:text-[14px] file:font-semibold file:text-ink hover:file:bg-canvas-2" />
            <p className="mt-1.5 text-[13px] text-muted">A PDF, PNG or JPG, up to 5 MB. Only admins can see it.</p>
          </div>
          <Button type="submit" disabled={busy || !file}>{busy ? <><Spinner /><span className="sr-only">Uploading</span></> : 'Send for review'}</Button>
        </form>
      )}
      {note && <p role="status" className="mt-4 text-[15px] text-ink-2">{note}</p>}
    </div>
  );
}
