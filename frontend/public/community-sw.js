/* Keeps the Community page openable without a connection. It never stores reports or API answers. */
const CACHE = "sosora-community-v1";
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(
  caches.keys().then((keys) => Promise.all(keys.filter((k) => k.startsWith("sosora-community-") && k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener("fetch", (event) => {
  const { request } = event, url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  const page = request.mode === "navigate" && url.pathname.startsWith("/community");
  if (!page && !url.pathname.startsWith("/_next/static/")) return;
  const key = page ? "/community" : request;
  const keep = (response) => {
    if (response.ok) { const copy = response.clone(); event.waitUntil(caches.open(CACHE).then((cache) => cache.put(key, copy))); }
    return response;
  };
  event.respondWith(page
    ? fetch(request).then(keep).catch(() => caches.match(key).then((hit) => hit || Response.error()))
    : caches.match(request).then((hit) => hit || fetch(request).then(keep)));
});
