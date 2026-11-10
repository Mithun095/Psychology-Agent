import { useEffect, useState } from 'react';
import { WAKING_EVENT } from '../lib/api';
import { Spinner } from './ui';

// Sits just under the header so it never hides the chat composer or a form's submit button.
/** A calm note while the (free-tier) server cold-starts, instead of a page that looks frozen. */
export function WakingNotice() {
  const [waking, setWaking] = useState(false);
  useEffect(() => {
    const on = (e: Event) => setWaking(!!(e as CustomEvent<boolean>).detail);
    window.addEventListener(WAKING_EVENT, on);
    return () => window.removeEventListener(WAKING_EVENT, on);
  }, []);
  return (
    <div role="status" aria-live="polite" className="pointer-events-none fixed inset-x-0 top-[84px] z-50 flex justify-center px-4">
      {waking && (
        <div className="flex max-w-md items-center gap-3 rounded-full border border-line bg-surface px-4 py-2.5 text-[14px] text-ink shadow-warm-3 animate-rise">
          <Spinner className="shrink-0" />
          <span>Waking the server up. This can take up to a minute, thanks for waiting.</span>
        </div>
      )}
    </div>
  );
}
