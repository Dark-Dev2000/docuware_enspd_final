/* Service worker minimal GED ENSPD (PWA installable).
 * Stratégie : network-first avec repli cache hors ligne, GET same-origin uniquement.
 * Les appels /api ne sont JAMAIS mis en cache (données toujours fraîches).
 */
const CACHE = 'ged-enspd-v1';

self.addEventListener('install', () => {
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      const cles = await caches.keys();
      await Promise.all(cles.filter((k) => k !== CACHE).map((k) => caches.delete(k)));
      await self.clients.claim();
    })()
  );
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith('/api')) return;

  event.respondWith(
    (async () => {
      try {
        const reponse = await fetch(request);
        if (reponse && reponse.ok) {
          const cache = await caches.open(CACHE);
          cache.put(request, reponse.clone());
        }
        return reponse;
      } catch {
        const cache = await caches.open(CACHE);
        const enCache = await cache.match(request);
        if (enCache) return enCache;
        return new Response('Hors ligne', {
          status: 503,
          statusText: 'Hors ligne',
          headers: { 'Content-Type': 'text/plain; charset=utf-8' },
        });
      }
    })()
  );
});
