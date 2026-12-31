// Service worker: shows handoff alerts as OS notifications even when the tab is closed.
self.addEventListener('push', (event) => {
  let data = {};
  try { data = event.data ? event.data.json() : {}; } catch (e) { data = { body: event.data && event.data.text() }; }
  event.waitUntil(self.registration.showNotification(data.title || 'Aria', {
    body: data.body || '', data: { url: data.url || '/' }, requireInteraction: true, tag: 'handoff', renotify: true, // a second alert must sound again, not silently replace the first
  }));
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || '/';
  event.waitUntil(clients.matchAll({ type: 'window', includeUncontrolled: true }).then((wins) => {
    for (const w of wins) { if (w.url.includes(new URL(url, self.location.origin).pathname)) return w.focus(); }
    return clients.openWindow(url);
  }));
});
