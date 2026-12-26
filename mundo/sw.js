// Guarda la app para que abra rápido y también sin internet. Las fotos, mapas y barcos siempre se piden a su fuente
const V = "mundo-202612252149", BASE = ["./", "index.html", "mundo.css", "mundo.js", "motor.js", "eco.js", "eco.css", "video.js", "video.css", "equipos.json", "modelo.json", "pregunta.js", "logo.svg", "saira.woff2", "manifest.webmanifest", "img/logo-192.png", "lib/maplibre-gl.css", "lib/maplibre-gl.mjs", "lib/maplibre-gl-worker.mjs", "lib/hls.light.min.js", "geo/paises.json", "geo/lugares.json", "geo/noche.jpg", "datos/barcos.json", "datos/camaras.json", "reticula.js"];
addEventListener("install", e => e.waitUntil(caches.open(V).then(c => c.addAll(BASE.map(u => new Request(u, { cache: "reload" })))).then(() => skipWaiting())));
addEventListener("activate", e => e.waitUntil(caches.keys().then(k => Promise.all(k.filter(x => x.startsWith("mundo-") && x !== V).map(x => caches.delete(x)))).then(() => clients.claim())));
addEventListener("fetch", e => {
  const u = new URL(e.request.url); if (e.request.method !== "GET" || u.origin !== location.origin || !u.pathname.startsWith(new URL("./", location.href).pathname)) return;
  if (e.request.mode === "navigate" || u.pathname.endsWith("camaras.json")) return e.respondWith(fetch(e.request).then(r => { if (r.ok) { const c = r.clone(); caches.open(V).then(k => k.put(e.request.mode === "navigate" ? "index.html" : e.request, c)); } return r; }).catch(() => caches.match(e.request.mode === "navigate" ? "index.html" : e.request)));
  e.respondWith(caches.match(e.request, { ignoreSearch: true }).then(r => r || fetch(e.request)));
});
