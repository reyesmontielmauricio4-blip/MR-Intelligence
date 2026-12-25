// Guarda la app en el teléfono para abrirla sin internet y permite usar varios núcleos del procesador (COOP/COEP).
// La IA (ort/ y modelos/, lo pesado) va aparte para que una actualización de la app no la borre. Su nombre lleva la huella de esos archivos:
// si cambian, cámbiala también (v19/movil/prueba.mjs la revisa y dice cuál toca). V sube con cada versión, igual que VERSION en mr.js.
const V = "mr-1.9.4", IA = "mr-ia-2bc542f4", BASE = ["./", "index.html", "mr.css", "mr.js", "reticula.js", "ia.js", "mr_seguidor.wasm", "manifest.webmanifest", "img/icono-192.png", "img/ojo.webp", "saira.woff2"];
const esIA = u => /\/(ort|modelos)\//.test(new URL(u, location.href).pathname);
self.addEventListener("install", e => e.waitUntil(caches.open(V).then(c => c.addAll(BASE.map(u => new Request(u, { cache: "reload" })))).then(() => self.skipWaiting())));
self.addEventListener("activate", e => e.waitUntil((async () => {
  const viejos = (await caches.keys()).filter(k => k.startsWith("mr-") && k !== V && k !== IA);
  if (IA === "mr-ia-2bc542f4") for (const k of viejos.filter(k => !k.startsWith("mr-ia-"))) try {      // hasta la 1.9.3 la IA se guardaba junto con la app, y son estos mismos archivos: se pasan sin bajarlos otra vez
    const de = await caches.open(k), a = await caches.open(IA); for (const q of await de.keys()) if (esIA(q.url) && !await a.match(q, { ignoreSearch: true })) await a.put(q, await de.match(q));
  } catch { }
  await Promise.all(viejos.map(k => caches.delete(k))); await self.clients.claim();
})()));
// la página avisa qué archivos de la IA está usando: si se cargaron antes de que esto existiera, se guardan ahora
self.addEventListener("message", e => { if (Array.isArray(e.data?.guardar)) e.waitUntil(caches.open(IA).then(async c => { for (const u of e.data.guardar) if (esIA(u) && !await c.match(u)) await c.add(u); }).catch(() => { })); });
const aislar = r => { if (!r || r.status === 0) return r; const h = new Headers(r.headers); h.set("Cross-Origin-Opener-Policy", "same-origin"); h.set("Cross-Origin-Embedder-Policy", "require-corp"); h.set("Cross-Origin-Resource-Policy", "same-origin"); return new Response(r.body, { status: r.status, statusText: r.statusText, headers: h }); };
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url); if (e.request.method !== "GET" || u.origin !== location.origin) return;
  e.respondWith((async () => {
    const c = await caches.open(esIA(u) ? IA : V), g = await c.match(e.request, { ignoreSearch: true }); if (g) return aislar(g);
    const r = await fetch(e.request); if (r.ok && r.status === 200) c.put(e.request, r.clone()).catch(() => { }); return aislar(r);
  })());
});
