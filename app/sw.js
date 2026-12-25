// Guarda la app en el teléfono para abrirla sin internet y permite usar varios núcleos del procesador (COOP/COEP).
const V = "mr-1.9.2", BASE = ["./", "index.html", "mr.css", "mr.js", "reticula.js", "ia.js", "mr_seguidor.wasm", "manifest.webmanifest", "img/icono-192.png", "img/ojo.webp", "saira.woff2"];
self.addEventListener("install", e => e.waitUntil(caches.open(V).then(c => c.addAll(BASE)).then(() => self.skipWaiting())));
self.addEventListener("activate", e => e.waitUntil(caches.keys().then(k => Promise.all(k.filter(x => x !== V).map(x => caches.delete(x)))).then(() => self.clients.claim())));
const aislar = r => { if (!r || r.status === 0) return r; const h = new Headers(r.headers); h.set("Cross-Origin-Opener-Policy", "same-origin"); h.set("Cross-Origin-Embedder-Policy", "require-corp"); h.set("Cross-Origin-Resource-Policy", "same-origin"); return new Response(r.body, { status: r.status, statusText: r.statusText, headers: h }); };
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url); if (e.request.method !== "GET" || u.origin !== location.origin) return;
  e.respondWith((async () => {
    const c = await caches.open(V), g = await c.match(e.request, { ignoreSearch: true }); if (g) return aislar(g);
    const r = await fetch(e.request); if (r.ok && r.status === 200) c.put(e.request, r.clone()).catch(() => { }); return aislar(r);
  })());
});
