// Mya Android Lite service worker: shell cache only, jobs queue offline
// in localStorage and sync signed when the laptop is reachable.
const CACHE = "mya-lite-v1";
const SHELL = ["/android/", "/android/manifest.webmanifest", "/android/icon.svg"];
self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)));
  self.skipWaiting();
});
self.addEventListener("activate", (e) => e.waitUntil(clients.claim()));
self.addEventListener("fetch", (e) => {
  if (e.request.method !== "GET") return;
  e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));
});
