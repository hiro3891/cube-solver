// 最小限のService Worker(PWAインストール用)。APIや動画はキャッシュしない。
self.addEventListener('install', e => { self.skipWaiting(); });
self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.pathname.startsWith('/api') || url.pathname.startsWith('/video')) return;
  e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));
});
