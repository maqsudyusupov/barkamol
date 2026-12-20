/* Barkamol Avto Maktab — oflayn rejim (v__VERSION__). Faqat statik fayllar keshlanadi; /api/ hech qachon. */
"use strict";
const CACHE = "barkamol-__VERSION__";
const SHELL = ["/app", "/manifest.webmanifest"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const req = e.request, url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api/") || url.pathname === "/sw.js") return;
  const isStatic = /^\/(js|css|img|fonts)\//.test(url.pathname) || /\.(png|svg|ico|webmanifest|woff2?)$/.test(url.pathname);
  if (isStatic) {   // keshdan darhol, fonda yangilanadi
    e.respondWith(caches.open(CACHE).then(async (c) => {
      const hit = await c.match(req);
      const net = fetch(req).then((r) => { if (r.ok) c.put(req, r.clone()); return r; }).catch(() => hit);
      return hit || net;
    }));
  } else if (req.mode === "navigate") {   // sahifa: avval tarmoq, oflaynda keshdagi /app
    e.respondWith(fetch(req).then((r) => { if (r.ok && url.pathname === "/app") caches.open(CACHE).then((c) => c.put("/app", r.clone())); return r; })
      .catch(() => caches.match("/app").then((r) => r || new Response("Oflayn. Internetga ulanib, qayta urinib ko'ring.", { status: 503, headers: { "Content-Type": "text/plain; charset=utf-8" } }))));
  }
});
