const PREFIX = "cinevora-offline-";
const VERSION = `${PREFIX}v1`;
const SHELL = new Set([
  "/offline.html", "/cinevora-mark.svg", "/favicon.svg",
  "/pwa/apple-touch-icon.png", "/pwa/icon-192.png", "/pwa/icon-512.png", "/pwa/maskable-512.png",
]);

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(VERSION).then((cache) => cache.addAll([...SHELL])).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(keys
    .filter((key) => key.startsWith(PREFIX) && key !== VERSION)
    .map((key) => caches.delete(key)))).then(() => self.clients.claim()));
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin || request.headers.has("range")) return;
  if (request.mode === "navigate" && !url.pathname.startsWith("/api/") && !url.pathname.startsWith("/_next/")) {
    event.respondWith(fetch(request).catch(async () =>
      (await caches.match("/offline.html", { cacheName: VERSION })) ?? Response.error(),
    ));
  } else if (SHELL.has(url.pathname) && !url.search) {
    event.respondWith(caches.match(request, { cacheName: VERSION }).then((cached) => cached ?? fetch(request)));
  }
});
