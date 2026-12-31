import { deletePushSubscription, getVapidKey, savePushSubscription } from './api';

function urlBase64ToUint8Array(base64: string): Uint8Array {
  const padded = (base64 + '='.repeat((4 - (base64.length % 4)) % 4)).replace(/-/g, '+').replace(/_/g, '/');
  const raw = atob(padded);
  return Uint8Array.from(raw, c => c.charCodeAt(0));
}

/** Sign-out: this device must stop receiving "a member needs a counsellor" alerts (it may be shared). */
export async function disablePush(token: string | null): Promise<void> {
  try {
    if (!token || typeof window === 'undefined' || !('serviceWorker' in navigator)) return;
    const reg = await navigator.serviceWorker.getRegistration();
    const sub = await reg?.pushManager.getSubscription();
    if (!sub) return;
    await deletePushSubscription(sub.endpoint, token).catch(() => {});
    await sub.unsubscribe();
  } catch { /* best effort */ }
}

/** Register the service worker and subscribe this device to Web Push. False if unsupported or denied. */
export async function enablePush(): Promise<boolean> {
  if (typeof window === 'undefined' || !('serviceWorker' in navigator) || !('PushManager' in window)) return false;
  const { key } = await getVapidKey();
  if (!key) return false;
  if ((await Notification.requestPermission()) !== 'granted') return false;
  const reg = await navigator.serviceWorker.register('/sw.js');
  await navigator.serviceWorker.ready;
  const sub = (await reg.pushManager.getSubscription())
    || (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: urlBase64ToUint8Array(key) as BufferSource }));
  await savePushSubscription(sub.toJSON());
  return true;
}
