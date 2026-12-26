// MR Technologies, centro mundial: globo, cámaras públicas y vuelos militares. Los datos vienen de servidor.py
import * as ml from './lib/maplibre-gl.mjs';
import { reticula } from './reticula.js';
import { crea, esPregunta } from './pregunta.js';
ml.setWorkerUrl('./lib/maplibre-gl-worker.mjs');
// LIGERA: la misma página sin el servidor de la PC (GitHub Pages, iPhone, Android). Las fotos se piden directo a cada fuente y los vuelos no están: su servicio no deja abrirse desde otra página
const LIGERA = 'ligera' in document.documentElement.dataset, iOS = /iP(hone|ad|od)/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
const $ = s => document.querySelector(s), num = n => Number(n).toLocaleString('es-MX'), quieto = matchMedia('(prefers-reduced-motion:reduce)').matches;
const limpio = s => (s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase(), vacio = () => ({ type: 'FeatureCollection', features: [] });
function nodo(t, a = {}, ...h) { const e = document.createElement(t); for (const k in a) k in e ? e[k] = a[k] : e.setAttribute(k, a[k]); e.append(...h.filter(x => x != null)); return e; }
const chico = () => innerWidth <= 760, CASA = { center: [-30, 28], zoom: chico() ? 0.95 : 2.1, bearing: 0, pitch: 0 };
const gris = (min, max) => ({ 'raster-saturation': -1, 'raster-brightness-min': min, 'raster-brightness-max': max, 'raster-fade-duration': 180 });
const letra = { 'text-color': '#d3d7dc', 'text-halo-color': 'rgba(33,36,40,.9)', 'text-halo-width': 1.3 }, fuente = ['Noto Sans Regular'];
const nombre = ['coalesce', ['get', 'name:es'], ['get', 'name:latin'], ['get', 'name']];
const punto = (g, p) => ({ type: 'Feature', geometry: { type: 'Point', coordinates: g }, properties: p });

// ---------- mapa
const lienzoNoche = nodo('canvas', { width: 1024, height: 1024 });
const mapa = new ml.Map({
  container: 'mapa', ...CASA, ...(quieto ? {} : { zoom: CASA.zoom - 1.3, center: [CASA.center[0] - 110, 10] }), minZoom: 0.3, maxZoom: 17, maxPitch: 60, attributionControl: false, canvasContextAttributes: { antialias: true },
  style: {
    version: 8, glyphs: 'https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf', projection: { type: 'globe' },
    sources: {
      nasa: { type: 'raster', tileSize: 256, maxzoom: 8, tiles: ['https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/BlueMarble_ShadedRelief_Bathymetry/default/GoogleMapsCompatible_Level8/{z}/{y}/{x}.jpg'], attribution: 'Imágenes: NASA' },
      cerca: { type: 'raster', tileSize: 256, minzoom: 6, maxzoom: 14, tiles: ['https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/g/{z}/{y}/{x}.jpg'], attribution: '<a href="https://s2maps.eu" target="_blank" rel="noopener">Sentinel-2 cloudless</a> de EOX (datos Copernicus 2016)' },
      calles: { type: 'vector', url: 'https://tiles.openfreemap.org/planet' },
      paises: { type: 'geojson', data: vacio() }, nombres: { type: 'geojson', data: vacio() }, polos: { type: 'geojson', data: vacio() },
      noche: { type: 'canvas', canvas: lienzoNoche, animate: false, coordinates: [[-180, 85.0511], [180, 85.0511], [180, -85.0511], [-180, -85.0511]] },
      cam: { type: 'geojson', data: vacio() }, grupos: { type: 'geojson', data: vacio(), cluster: true, clusterRadius: 46, clusterMaxZoom: 12 },
      rastros: { type: 'geojson', data: vacio() }, bar: { type: 'geojson', data: vacio() }, vue: { type: 'geojson', data: vacio() }, sel: { type: 'geojson', data: vacio() },
    },
    layers: [
      { id: 'fondo', type: 'background', paint: { 'background-color': '#4a4f55' } },
      { id: 'nasa', type: 'raster', source: 'nasa', paint: { ...gris(0.27, 1), 'raster-contrast': 0 } },
      { id: 'cerca', type: 'raster', source: 'cerca', minzoom: 6, paint: { ...gris(0.1, 0.86), 'raster-contrast': 0.06, 'raster-opacity': ['interpolate', ['linear'], ['zoom'], 6, 0, 7.5, 1] } },
      { id: 'noche', type: 'raster', source: 'noche', maxzoom: 8, paint: { 'raster-fade-duration': 0, 'raster-opacity': ['interpolate', ['linear'], ['zoom'], 4, 1, 7.5, 0] } },
      { id: 'polos', type: 'fill', source: 'polos', maxzoom: 7, paint: { 'fill-color': '#15171a', 'fill-opacity': ['get', 'o'], 'fill-antialias': false } },
      { id: 'pais', type: 'fill', source: 'paises', filter: ['==', ['get', 'iso'], ''], paint: { 'fill-color': '#fff', 'fill-opacity': ['interpolate', ['linear'], ['zoom'], 5, 0.09, 8, 0] } },
      { id: 'calles', type: 'line', source: 'calles', 'source-layer': 'transportation', minzoom: 9, filter: ['in', ['get', 'class'], ['literal', ['motorway', 'trunk', 'primary', 'secondary', 'tertiary', 'minor']]], paint: { 'line-color': '#fff', 'line-opacity': ['match', ['get', 'class'], ['motorway', 'trunk'], 0.5, ['primary', 'secondary'], 0.32, 0.18], 'line-width': ['interpolate', ['exponential', 1.5], ['zoom'], 9, 0.7, 17, 9] } },
      { id: 'fronteras', type: 'line', source: 'paises', paint: { 'line-color': '#fff', 'line-opacity': ['interpolate', ['linear'], ['zoom'], 1, 0.2, 5, 0.42, 7, 0.3, 9, 0], 'line-width': ['interpolate', ['linear'], ['zoom'], 1, 0.6, 6, 1.3] } },
      { id: 'paisLinea', type: 'line', source: 'paises', filter: ['==', ['get', 'iso'], ''], paint: { 'line-color': '#fff', 'line-width': 1.5, 'line-opacity': ['interpolate', ['linear'], ['zoom'], 6.5, 1, 8.5, 0] } },
      { id: 'cam', type: 'circle', source: 'cam', maxzoom: 5, paint: { 'circle-color': '#fff', 'circle-opacity': 0.82, 'circle-radius': ['interpolate', ['linear'], ['zoom'], 0, 0.9, 2, 1.5, 5, 3.2] } },
      { id: 'grupos', type: 'circle', source: 'grupos', minzoom: 5, filter: ['has', 'point_count'], paint: { 'circle-color': '#33373c', 'circle-opacity': 0.94, 'circle-stroke-color': '#fff', 'circle-stroke-width': 1.4, 'circle-radius': ['step', ['get', 'point_count'], 13, 20, 17, 100, 22, 500, 27] } },
      { id: 'cuantas', type: 'symbol', source: 'grupos', minzoom: 5, filter: ['has', 'point_count'], layout: { 'text-field': ['get', 'point_count_abbreviated'], 'text-font': fuente, 'text-size': 12.5, 'text-allow-overlap': true }, paint: { 'text-color': '#fff' } },
      { id: 'solas', type: 'circle', source: 'grupos', minzoom: 5, filter: ['!', ['has', 'point_count']], paint: { 'circle-color': '#fff', 'circle-radius': ['interpolate', ['linear'], ['zoom'], 5, 3.4, 12, 6.5], 'circle-stroke-color': '#2b2e33', 'circle-stroke-width': 2 } },
      { id: 'ciudades', type: 'symbol', source: 'calles', 'source-layer': 'place', minzoom: 4.5, filter: ['in', ['get', 'class'], ['literal', ['city', 'town']]], layout: { 'text-field': nombre, 'text-font': fuente, 'text-size': ['interpolate', ['linear'], ['zoom'], 4, 11, 11, 15], 'text-padding': 8, 'symbol-sort-key': ['coalesce', ['get', 'rank'], 20] }, paint: letra },
      { id: 'nombres', type: 'symbol', source: 'nombres', maxzoom: 6.5, layout: { 'text-field': ['get', 'n'], 'text-font': fuente, 'text-size': ['interpolate', ['linear'], ['zoom'], 1, 11, 5, 15], 'symbol-sort-key': ['get', 'r'], 'text-padding': 14, 'text-max-width': 7 }, filter: ['<=', ['get', 'r'], ['+', 1.6, ['*', 1.05, ['zoom']]]], paint: letra },
      { id: 'bar', type: 'circle', source: 'bar', filter: ['==', ['get', 'm'], 0], paint: { 'circle-color': '#9aa3ae', 'circle-opacity': 0.8, 'circle-radius': ['interpolate', ['linear'], ['zoom'], 0, 0.5, 4, 1.3, 9, 4] } },
      { id: 'barM', type: 'symbol', source: 'bar', filter: ['==', ['get', 'm'], 1], layout: { 'icon-image': 'barco', 'icon-size': ['interpolate', ['linear'], ['zoom'], 0, 0.26, 4, 0.42, 9, 0.7], 'icon-rotate': ['get', 'r'], 'icon-rotation-alignment': 'map', 'icon-allow-overlap': true, 'text-field': ['step', ['zoom'], '', 6, ['get', 'n']], 'text-font': fuente, 'text-size': 12, 'text-offset': [0, 1.4], 'text-optional': true }, paint: letra },
      { id: 'rastros', type: 'line', source: 'rastros', layout: { 'line-cap': 'round' }, paint: { 'line-color': '#fff', 'line-opacity': ['case', ['get', 's'], 0.95, 0.38], 'line-width': ['case', ['get', 's'], 2.2, 1.3] } },
      { id: 'vue', type: 'symbol', source: 'vue', layout: { 'icon-image': 'avion', 'icon-size': ['interpolate', ['linear'], ['zoom'], 0, 0.3, 3, 0.42, 8, 0.7], 'icon-rotate': ['get', 'rumbo'], 'icon-rotation-alignment': 'map', 'icon-allow-overlap': true, 'icon-ignore-placement': true, 'text-field': ['step', ['zoom'], '', 5, ['get', 'vuelo']], 'text-font': fuente, 'text-size': 12, 'text-offset': [0, 1.5], 'text-optional': true }, paint: letra },
      { id: 'pulso', type: 'circle', source: 'sel', paint: { 'circle-color': 'rgba(0,0,0,0)', 'circle-radius': 12, 'circle-stroke-color': '#fff', 'circle-stroke-width': 1.6, 'circle-stroke-opacity': 0 } },
      { id: 'sel', type: 'circle', source: 'sel', paint: { 'circle-color': 'rgba(255,255,255,.14)', 'circle-radius': 13, 'circle-stroke-color': '#fff', 'circle-stroke-width': 2.6 } },
    ],
  },
});
mapa.addControl(new ml.AttributionControl({ compact: true }), 'bottom-right');
if (!chico()) mapa.addControl(new ml.NavigationControl({ showCompass: false }), 'bottom-left'), document.querySelector('.maplibregl-ctrl-bottom-left').hidden = true;
const margen = () => chico() ? { top: 0, left: 0, right: 0, bottom: $('#ficha').hidden ? 118 : innerHeight * .46 } : { left: 312, right: $('#ficha').hidden ? 0 : 436, top: 0, bottom: 0 };
mapa.setPadding(margen());

// ---------- volumen: borde de atmósfera y sombra hacia la orilla, del tamaño exacto del globo
function volumen() {
  const c = mapa.getCenter(), z = mapa.getZoom(), alto = mapa.getContainer().clientHeight, R = 512 * 2 ** z / (2 * Math.PI) / Math.cos(c.lat * Math.PI / 180), D = 1.5 * alto;
  const r = D * R / Math.sqrt((D + R) ** 2 - R * R), p = mapa.project(c), ver = z < 5.5 && mapa.getPitch() < 25, o = Math.max(0, Math.min(1, (5.5 - z) / 1.5));
  for (const [id, k] of [['#halo', 1.2], ['#sombra', 1]]) { const e = $(id), d = 2 * r * k; e.style.cssText = ver ? `width:${d}px;height:${d}px;opacity:${o};transform:translate(${p.x - d / 2}px,${p.y - d / 2}px)` : 'display:none'; }
}
new ResizeObserver(() => { mapa.resize(); G.pinta?.(); }).observe(document.body); mapa.on('move', volumen); mapa.on('render', volumen); mapa.on('resize', () => { mapa.setPadding(margen()); volumen(); }); volumen();

// ---------- noche: se calcula con la posición real del sol y se le suman las luces de las ciudades
let luces = null;
function sol() { const h = Date.now(), dia = (h - Date.UTC(new Date().getUTCFullYear(), 0, 0)) / 864e5, g = 2 * Math.PI * (dia - 81) / 365.24, ec = 9.87 * Math.sin(2 * g) - 7.53 * Math.cos(g) - 1.5 * Math.sin(g), ut = (h % 864e5) / 36e5;
  return { dec: 23.44 * Math.PI / 180 * Math.sin(2 * Math.PI * (dia - 81) / 365.24), lon: -(ut - 12 + ec / 60) * 15 * Math.PI / 180 }; }
function noche() {
  if (!luces) return;
  const { dec, lon } = sol(), N = 1024, g = lienzoNoche.getContext('2d'), im = g.createImageData(N, N), d = im.data, sd = Math.sin(dec), cd = Math.cos(dec), cH = new Float32Array(N);
  for (let x = 0; x < N; x++) cH[x] = Math.cos(((x + .5) / N * 2 - 1) * Math.PI - lon);
  for (let y = 0, k = 0; y < N; y++) {
    const la = Math.atan(Math.sinh(Math.PI * (1 - 2 * (y + .5) / N))), a = Math.sin(la) * sd, b = Math.cos(la) * cd, fy = Math.min(luces.height - 1, ((.5 - la / Math.PI) * luces.height) | 0) * luces.width;
    for (let x = 0; x < N; x++, k += 4) {
      let q = Math.max(0, Math.min(1, (.05 - a - b * cH[x]) / .3)); q = q * q * (3 - 2 * q);
      const v = luces.data[4 * (fy + ((x + .5) / N * luces.width | 0))], l = Math.max(0, v - 58) / 197, o = Math.max(q * .4, Math.min(1, l * 1.3) * q);
      d[k] = d[k + 1] = Math.min(255, 21 + 234 * Math.min(1, l * 1.7)); d[k + 2] = Math.min(255, 24 + 231 * Math.min(1, l * 1.7)); d[k + 3] = 255 * o;
    }
  }
  g.putImageData(im, 0, 0); const s = mapa.getSource('noche'); s.play(); s.pause(); mapa.triggerRepaint();
  const tapa = (n) => { const c = []; for (let i = 0; i <= 36; i++) c.push([-180 + i * 10, n * 85.05]); for (let i = 36; i >= 0; i--) c.push([-180 + i * 10, n * 89.9]); c.push(c[0]); const q = Math.max(0, Math.min(1, (.05 - n * sd) / .3)); return { type: 'Feature', properties: { o: .4 * q * q * (3 - 2 * q) }, geometry: { type: 'Polygon', coordinates: [c] } }; };
  mapa.getSource('polos').setData({ type: 'FeatureCollection', features: [tapa(1), tapa(-1)] });
}

// ---------- movimiento
const suave = t => 1 - (1 - t) ** 3;
function sube(e, n) {      // las cifras cuentan hasta su valor en vez de aparecer de golpe
  const a = e._n || 0; e._n = n; cancelAnimationFrame(e._r); if (quieto || a === n) return e.textContent = num(n); const t0 = performance.now();
  const f = t => { const k = Math.min(1, (t - t0) / 800); e.textContent = num(Math.round(a + (n - a) * suave(k))); if (k < 1) e._r = requestAnimationFrame(f); }; e._r = requestAnimationFrame(f);
}
if (!quieto) setInterval(() => { if (!G.sel || document.hidden || !mapa.getLayer('pulso')) return; const k = performance.now() % 1800 / 1800; mapa.setPaintProperty('pulso', 'circle-radius', 13 + 24 * suave(k)); mapa.setPaintProperty('pulso', 'circle-stroke-opacity', .75 * (1 - k) ** 1.6); }, 40);
const OPACA = { circle: ['circle-opacity', 'circle-stroke-opacity'], symbol: ['icon-opacity', 'text-opacity'], line: ['line-opacity'], fill: ['fill-opacity'], raster: ['raster-opacity'] }, eran = {};
function prende(l, si) {   // las capas se desvanecen
  const t = OPACA[mapa.getLayer(l).type]; eran[l] ??= t.map(p => mapa.getPaintProperty(l, p)); clearTimeout(eran[l].t);
  if (si) { mapa.setLayoutProperty(l, 'visibility', 'visible'); requestAnimationFrame(() => t.forEach((p, i) => mapa.setPaintProperty(l, p, eran[l][i] ?? null))); } else { t.forEach(p => mapa.setPaintProperty(l, p, 0)); eran[l].t = setTimeout(() => mapa.setLayoutProperty(l, 'visibility', 'none'), 330); }
}
const cambio = f => document.startViewTransition && !quieto ? document.startViewTransition(f) : f();

// ---------- datos
const G = { cam: [], fuentes: [], res: null, etq: '', vue: new Map(), pais: '', nom: {}, sel: null, forma: {} };
async function pide(u) { const r = await fetch(u); if (r.status === 401) { location.href = '/entrar'; throw 0; } if (!r.ok) throw new Error(r.status); return r.json(); }
let previa = LIGERA ? pide('datos/camaras.json') : null; previa?.catch(() => 0);
const foto = c => LIGERA ? c[8] : '/api/foto/' + c[0].split('/').map(encodeURIComponent).join('/');
const deCam = c => c[2] === G.pais || !G.pais;
function pintaCam() { const f = G.cam.filter(c => c[6] !== 2 && deCam(c)).map(c => punto([c[4], c[3]], { id: c[0] })), d = { type: 'FeatureCollection', features: f }; mapa.getSource('cam').setData(d); mapa.getSource('grupos').setData(d); }
async function camaras() {
  if (LIGERA && G.cam.length) return; const r = LIGERA ? { etiqueta: 1 } : await pide('/api/resumen'); if (r.etiqueta === G.etq) return;
  const d = LIGERA ? await (previa ??= pide('datos/camaras.json')).catch(e => { previa = null; throw e; }) : await pide('/api/camaras'); G.cam = d.camaras.map(c => [...c.slice(0, 3), +c[3], +c[4], ...c.slice(5)]); G.fuentes = d.fuentes; G.res = d.resumen; G.etq = r.etiqueta; pintaCam(); textos();
}
function textos() {
  const v = [...G.vue.values()], n = {}, a = {};
  for (const c of G.cam) if (c[6] !== 2) n[c[2]] = (n[c[2]] || 0) + 1; for (const x of v) if (x.pais) a[x.pais] = (a[x.pais] || 0) + 1;
  sube($('#nCam'), G.cam.filter(c => c[6] !== 2 && deCam(c)).length); sube($('#nVue'), v.filter(x => !G.pais || x.pais === G.pais).length);
  $('#estado').textContent = G.res ? G.res.abren ? `${num(G.res.abren)} cámaras comprobadas` : 'Cámaras sin comprobar todavía' : 'Cargando…';
  const L = [...new Set([...Object.keys(n), ...Object.keys(a)])].filter(p => G.nom[p]).sort((p, q) => (n[q] || 0) - (n[p] || 0) || (a[q] || 0) - (a[p] || 0));
  const P = $('#paises'), nuevos = !P.childElementCount && L.length > 5; P.replaceChildren(...L.map((p, i) => nodo('li', nuevos ? { className: 'nuevo', style: `animation-delay:${Math.min(i, 24) * 28}ms` } : {}, nodo('button', { onclick: () => pais(G.pais === p ? '' : p), ariaPressed: String(G.pais === p) }, nodo('span', { textContent: G.nom[p] }), nodo('small', { textContent: n[p] ? `${num(n[p])} cám.` : `${a[p]} ${a[p] === 1 ? 'vuelo' : 'vuelos'}` })))));
}
function pais(p) {
  if (G.sigue) { G.sigue = false; $('#ficha .sigue')?.replaceWith(seguir()); }
  G.pais = p; for (const l of ['pais', 'paisLinea']) mapa.setFilter(l, ['==', ['get', 'iso'], p]);
  pintaCam(); pintaVue(); pintaBar(); textos(); $('#panel').classList.remove('abierto'); $('#abrir').ariaExpanded = 'false'; gira = false;
  if (!p) return mapa.flyTo({ ...CASA, duration: 1600 });
  const c = G.cam.filter(x => x[2] === p && x[6] !== 2), P = c.length ? c.map(x => [x[4], x[3]]) : G.forma[p]; if (!P) return;
  const b = new ml.LngLatBounds(); P.forEach(q => b.extend(q)); mapa.fitBounds(b, { padding: 60, maxZoom: 8, duration: 1800 });
}

// ---------- vuelos: el avión se desliza entre dos posiciones ya recibidas, no se adivina a dónde irá
async function vuelos() {
  if (LIGERA || document.hidden) return;
  try {
    const d = await pide('/api/vuelos'), t = performance.now(), viejos = G.vue; G.vue = new Map();
    for (const v of d.vuelos) { if (v.lat == null) continue; const a = viejos.get(v.hex), p = a ? donde(a, t) : [v.lon, v.lat]; G.vue.set(v.hex, { ...v, de: Math.abs(p[0] - v.lon) > 90 ? [v.lon, v.lat] : p, t }); }
    G.vFuente = d.fuente; G.vHora = d.hora; pintaVue(); textos(); if (G.sel?.hex && G.vue.has(G.sel.hex)) fichaVuelo(G.vue.get(G.sel.hex), true);
  } catch (e) { if (e) $('#nVue').textContent = 'sin conexión'; }
}
const donde = (v, t) => { const k = Math.min(1, (t - v.t) / 10000); return [v.de[0] + (v.lon - v.de[0]) * k, v.de[1] + (v.lat - v.de[1]) * k]; };
function pintaVue() {
  if (!mapa.getSource('vue')) return; const t = performance.now(), A = [], B = [];
  for (const v of G.vue.values()) { if (G.pais && v.pais !== G.pais) continue; const p = donde(v, t), s = G.sel?.hex === v.hex; if (s) mapa.getSource('sel').setData(punto(p, {})); A.push(punto(p, { hex: v.hex, rumbo: v.rumbo || 0, vuelo: v.vuelo || v.mat || '', s }));
    const r = (v.rastro || []).filter((q, i, l) => !i || Math.abs(q[0] - l[i - 1][0]) < 90); if (r.length > 1) B.push({ type: 'Feature', properties: { s }, geometry: { type: 'LineString', coordinates: [...r.slice(0, -1), p] } }); }
  mapa.getSource('vue').setData({ type: 'FeatureCollection', features: A }); mapa.getSource('rastros').setData({ type: 'FeatureCollection', features: B });
}
// ---------- barcos
const OFICIAL = ['militar', 'policía o guardacostas', 'rescate'];
let tabla = null, naves = null;
async function barcosDirecto() {      // lo mismo que hace barcos.py, en el teléfono
  tabla ??= await pide('datos/barcos.json'); const B = 'https://meri.digitraffic.fi/api/ais/v1/'; if (!naves || Date.now() - naves.t > 36e5) { const v = await pide(B + 'vessels'); naves = { t: Date.now(), m: new Map(v.map(x => [x.mmsi, x])) }; }
  const F = (await pide(B + 'locations')).features, ya = Date.now(), L = [];
  for (const f of F) { const m = f.mmsi, p = f.properties, [lo, la] = f.geometry.coordinates, d = naves.m.get(m) || {}, t = d.shipType || 0; if (ya - p.timestampExternal > 18e5 || m < 2e8 || m >= 78e7 || Math.abs(la) >= 90) continue;
    L.push([m, (d.name || '').trim(), tabla.mid[Math.floor(m / 1e6)] || '', la, lo, p.sog > 102 ? null : p.sog, p.heading < 360 ? p.heading : p.cog < 360 ? p.cog : null, tabla.clase[t] || tabla.grupo[Math.floor(t / 10)] || '', p.timestampExternal / 1000 | 0, (d.destination || '').trim(), 0]); }
  return { fuentes: tabla.fuentes, barcos: L };
}
async function barcos() {
  if (document.hidden) return; try { const d = LIGERA ? await barcosDirecto() : await pide('/api/barcos'); G.bar = d.barcos; G.bFuentes = d.fuentes; pintaBar(); const b = G.sel?.bar && G.bar.find(x => x[0] === G.sel.bar); if (b) fichaBarco(b, true); } catch { $('#nBar').textContent = 'sin conexión'; }
}
function pintaBar() { const L = (G.bar || []).filter(b => !G.pais || b[2] === G.pais); sube($('#nBar'), L.length); mapa.getSource('bar').setData({ type: 'FeatureCollection', features: L.map(b => punto([b[4], b[3]], { id: b[0], n: b[1], r: b[6] || 0, m: +OFICIAL.includes(b[7]) })) }); }
function fichaBarco(b, sigue) {
  if (!b) return; if (!sigue) { G.sigue = false; clearInterval(refresco); vivo?.destroy(); vivo = null; gira = false; } G.sel = { bar: b[0] }; const f = G.bFuentes[b[10]];
  $('#ficha').replaceChildren(cabeza(b[1] || `MMSI ${b[0]}`, [b[7] ? `Barco ${b[7].startsWith('polic') || b[7] === 'militar' || b[7] === 'rápido' ? b[7] : 'de ' + b[7]}` : 'Barco', G.nom[b[2]]].filter(Boolean).join(' · ')), datos([['Velocidad', b[5] != null && `${(b[5] * KM).toFixed(1)} km/h`], ['Rumbo', b[6] != null && `${Math.round(b[6])}°`], ['Destino', b[9]], ['MMSI', String(b[0])], ['Última señal', new Date(b[8] * 1000).toLocaleTimeString('es-MX')], ['Fuente', liga(f)], ['Licencia', `${f.licencia}. ${VENTA[f.comercial] || ''}`]]), seguir(), deCerca(b[3], b[4], 40));
  mapa.getSource('sel').setData(punto([b[4], b[3]], {})); if (sigue) { if (G.sigue) mapa.easeTo({ center: [b[4], b[3]], duration: 2500 }); return; } $('#ficha').hidden = false; mapa.flyTo({ center: [b[4], b[3]], zoom: Math.max(mapa.getZoom(), 7), padding: margen(), duration: 1500 });
}
function barco() { const c = nodo('canvas', { width: 64, height: 64 }), g = c.getContext('2d'); g.beginPath(); for (const [x, y] of [[32, 4], [43, 22], [43, 56], [21, 56], [21, 22]]) g.lineTo(x, y); g.closePath(); g.lineWidth = 5; g.strokeStyle = 'rgba(38,41,45,.9)'; g.stroke(); g.fillStyle = '#fff'; g.fill(); return g.getImageData(0, 0, 64, 64); }
function avion(color) { const N = 64, c = nodo('canvas', { width: N, height: N }), g = c.getContext('2d'); g.translate(32, 32); g.beginPath();
  for (const [x, y] of [[0, -28], [4, -20], [4, -7], [27, 9], [27, 14], [4, 7], [3, 20], [10, 26], [10, 29], [0, 26]]) g.lineTo(x, y); for (const [x, y] of [[-10, 29], [-10, 26], [-3, 20], [-4, 7], [-27, 14], [-27, 9], [-4, -7], [-4, -20]]) g.lineTo(x, y);
  g.closePath(); g.lineWidth = 5; g.lineJoin = 'round'; g.strokeStyle = 'rgba(38,41,45,.9)'; g.stroke(); g.fillStyle = color; g.fill(); return g.getImageData(0, 0, N, N); }

// ---------- software de MR: detector, seguidor y cajas, corriendo en este mismo aparato
const CLASE = { 0: ['persona', 'personas'], 1: ['bici', 'bicis'], 2: ['coche', 'coches'], 3: ['moto', 'motos'], 4: ['avión', 'aviones'], 5: ['autobús', 'autobuses'], 6: ['tren', 'trenes'], 7: ['camión', 'camiones'], 8: ['barco', 'barcos'], 14: ['ave', 'aves'], 15: ['gato', 'gatos'], 16: ['perro', 'perros'], 17: ['caballo', 'caballos'], 18: ['oveja', 'ovejas'], 19: ['vaca', 'vacas'], 21: ['oso', 'osos'] };
const IA = { w: null, lista: null, turno: 0, alLlegar: null, nace: new Map() };
function prendeIA() {
  return IA.lista ??= new Promise((si, no) => {
    const w = IA.w = new Worker('../app/ia.js', { type: 'module' }); w.onerror = () => no(new Error('La IA no abrió en este navegador'));
    w.onmessage = ({ data: m }) => { if (m.t === 'lista') { IA.equipo = m.equipo; si(); } else if (m.t === 'falla') no(new Error('La IA no abrió en este navegador')); else if (m.t === 'cajas' || m.t === 'libre') { if (m.id !== IA.turno) return; const f = IA.alLlegar; IA.alLlegar = null; f?.(m.t === 'cajas' ? m : null); } };
    w.postMessage({ t: 'inicio', modelo: 'rapido', forzar: iOS || new URLSearchParams(location.search).has('cpu') ? 'cpu' : null });
  }).catch(e => { IA.lista = null; IA.w?.terminate(); throw e; });
}
const mira = (bmp, foto) => new Promise(r => { IA.alLlegar?.(null); IA.alLlegar = r; if (foto) IA.w.postMessage({ t: 'reiniciar' }); IA.w.postMessage({ t: 'cuadro', bmp, id: ++IA.turno, lejos: foto && !iOS }, [bmp]); });
function dibuja(v, m, foto, cuadro) {
  G.pinta = cuadro ? null : () => v.isConnected && dibuja(v, m, foto);
  const l = v.querySelector('canvas') || v.insertBefore(nodo('canvas'), v.querySelector('.cuenta')), k = devicePixelRatio || 1, w = v.clientWidth, h = v.clientHeight, g = l.getContext('2d'); if (l.width !== w * k || l.height !== h * k) l.width = w * k, l.height = h * k;
  g.clearRect(0, 0, l.width, l.height); const e = Math.min(w / m.W, h / m.H), ox = (w - m.W * e) / 2, oy = (h - m.H * e) / 2, n = {}; if (cuadro) g.drawImage(cuadro, ox * k, oy * k, m.W * e * k, m.H * e * k); const t = performance.now(), o = m.o;
  for (let i = 0; i < o.length; i += 10) { const c = o[i + 6], id = o[i + 4]; if (!CLASE[c]) continue; n[c] = (n[c] || 0) + 1; if (!IA.nace.has(id)) IA.nace.set(id, t);
    reticula(g, (ox + o[i] * e) * k, (oy + o[i + 1] * e) * k, (o[i + 2] - o[i]) * e * k, (o[i + 3] - o[i + 1]) * e * k, k, { color: c === 0 || c >= 14 ? AZUL : AMARILLO, num: null, edad: foto ? 999 : t - IA.nace.get(id) }); }
  if (IA.nace.size > 900) IA.nace.clear();
  v.querySelector('.cuenta').textContent = Object.entries(n).sort((a, b) => b[1] - a[1]).map(([c, x]) => `${x} ${CLASE[c][x === 1 ? 0 : 1]}`).join(', ') || 'Nadie a la vista';
}
async function analiza(v, id, blob) {
  const q = v.querySelector('.cuenta'); try { if (!IA.equipo) q.textContent = 'Abriendo la IA de MR…'; await prendeIA(); if (G.sel?.cam !== id || vivo) return; const yo = v._n = (v._n || 0) + 1, sigue = () => yo === v._n && v.isConnected && G.sel?.cam === id && !vivo; let m = null; for (let n = 0; !m && n < 40 && sigue(); n++) { m = await mira(await createImageBitmap(blob), true); if (!m) await new Promise(r => setTimeout(r, 250)); } if (m && sigue()) dibuja(v, m, true); } catch (e) { q.textContent = e.message; }
}
async function analizaVivo(v, id, w) {
  await prendeIA().catch(e => v.querySelector('.cuenta').textContent = e.message); IA.w?.postMessage({ t: 'reiniciar' });
  while (G.sel?.cam === id && w.isConnected) { if (w.readyState < 2 || w.paused || document.hidden) { await new Promise(r => setTimeout(r, 120)); continue; } // si la IA va rápida se enseña el mismo cuadro que midió, con sus cajas exactas; si va lenta, se deja correr el video y las cajas van encima
    const a = await createImageBitmap(w), copia = IA.ms < 130 ? await createImageBitmap(a) : null, m = await mira(a, false); if (m) IA.ms = .8 * (IA.ms || m.ms) + .2 * m.ms;
    if (m && w.isConnected) dibuja(v, m, false, copia); else await new Promise(r => setTimeout(r, 60)); copia?.close(); }
}

// ---------- ficha
let refresco = 0, vivo = null;
function cierra() { document.body.classList.remove('grande'); clearInterval(refresco); vivo?.destroy(); vivo = null; G.sel = null; $('#ficha').hidden = true; mapa.getSource('sel')?.setData(vacio()); mapa.easeTo({ padding: margen(), duration: 400 }); pintaVue(); }
const datos = f => nodo('dl', {}, ...f.filter(x => x[1]).flatMap(([a, b]) => [nodo('dt', { textContent: a }), nodo('dd', {}, b)]));
const icono = (d, t, f) => { const b = nodo('button', { className: 'ico', ariaLabel: t, title: t, onclick: f }); b.innerHTML = `<svg viewBox="0 0 24 24"><path d="${d}"/></svg>`; return b; };
const lejos = (a, b, c, d) => { const r = Math.PI / 180, h = Math.sin((c - a) * r / 2) ** 2 + Math.cos(a * r) * Math.cos(c * r) * Math.sin((d - b) * r / 2) ** 2; return 12742 * Math.asin(Math.sqrt(h)); };
const cercanas = (la, lo, n, tope, sin) => G.cam.filter(c => c[6] !== 2 && c[0] !== sin && Math.abs(c[3] - la) < 6).map(c => [lejos(la, lo, c[3], c[4]), c]).filter(x => x[0] < tope).sort((a, b) => a[0] - b[0]).slice(0, n);
const grande = si => cambio(() => { document.body.classList.toggle('grande', si); G.pinta?.(); setTimeout(() => G.pinta?.(), 450); });
function otra() { const u = G.cam.find(c => c[0] === G.sel?.cam); if (!u) return; G.vistas ??= new Set(); G.vistas.add(u[0]); const s = cercanas(u[3], u[4], 60, 900).find(x => !G.vistas.has(x[1][0])); if (s) fichaCam(s[1][0]); }
const cabeza = (t, s, cam) => nodo('header', {}, nodo('div', {}, nodo('h2', { textContent: t }), nodo('p', { textContent: s })), cam && nodo('div', { className: 'herr' }, icono('M5 12h13M13 6l6 6-6 6', 'Ir a la cámara más cercana (flecha derecha)', otra), icono('M9 4H4v5M15 4h5v5M9 20H4v-5M15 20h5v-5', 'Ver en grande (G)', () => grande(!document.body.classList.contains('grande')))), nodo('button', { className: 'x', textContent: '×', ariaLabel: 'Cerrar', onclick: cierra }));
const liga = f => f.liga ? nodo('a', { href: f.liga, target: '_blank', rel: 'noopener', textContent: f.credito || f.nombre }) : f.credito || f.nombre;
const VENTA = { si: 'Permite uso comercial', no: 'No permite uso comercial', 'sin confirmar': 'Uso comercial sin confirmar' };
function fichaCam(id) {
  const c = G.cam.find(x => x[0] === id); if (!c) return; clearInterval(refresco); vivo?.destroy(); vivo = null; G.sel = { cam: id }; gira = false;
  const f = G.fuentes[c[5]], v = nodo('div', { className: 'vista espera' }, nodo('p', { textContent: 'Pidiendo la imagen…' }), nodo('span', { className: 'cuenta' })), hora = nodo('span', { textContent: '…' });
  $('#ficha').replaceChildren(cabeza(c[1], G.nom[c[2]] || c[2], true), v, datos([['Imagen de', hora], ['Fuente', liga(f)], ['Licencia', `${f.licencia}. ${VENTA[f.comercial] || ''}`], ['Lugar', `${c[3].toFixed(4)}, ${c[4].toFixed(4)}`]])); $('#ficha').hidden = false; $('#ficha').scrollTop = 0;
  G.pinta = null; mapa.getSource('sel').setData(punto([c[4], c[3]], {})); mapa.flyTo({ center: [c[4], c[3]], zoom: Math.max(mapa.getZoom(), 9.5), padding: margen(), duration: 1600 });
  const directa = async () => {      // la fuente no deja leer la imagen desde otra página: se ve, pero la IA no puede analizarla
    const i = nodo('img', { referrerPolicy: 'no-referrer', src: foto(c) + (foto(c).includes('?') ? '&' : '?') + '_=' + (Date.now() / 6e4 | 0), alt: 'Imagen actual de la cámara' }); await i.decode(); if (G.sel?.cam !== id || vivo) return;
    v.querySelector('img')?.remove(); v.querySelector('p')?.remove(); v.classList.remove('espera'); v.style.aspectRatio = i.naturalWidth / i.naturalHeight; v.prepend(i); hora.textContent = 'recién pedida'; v.querySelector('.cuenta').textContent = 'Esta fuente solo deja ver la foto; la IA la analiza desde la PC';
  };
  const pon = async () => {
    try {
      let r; try { r = await fetch(foto(c), LIGERA ? { cache: 'no-store', referrerPolicy: 'no-referrer' } : {}); } catch (e) { if (LIGERA) return await directa(); throw new Error('No hay conexión con el servidor'); } if (G.sel?.cam !== id || vivo) return; if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || 'No se pudo abrir');
      const B = await r.blob(), u = URL.createObjectURL(B), i = nodo('img', { src: u, alt: 'Imagen actual de la cámara' }); await i.decode(); v.querySelector('img')?.remove(); v.querySelector('p')?.remove(); v.classList.remove('espera'); v.style.aspectRatio = i.naturalWidth / i.naturalHeight; v.prepend(i); quieto || i.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 380, easing: 'ease-out' }); setTimeout(() => URL.revokeObjectURL(u), 1000); analiza(v, id, B);
      const t = +r.headers.get('X-Tomada') || Date.parse(r.headers.get('Last-Modified')) / 1000, b = +r.headers.get('X-Bajada') || Date.now() / 1000, h = s => new Date(s * 1000).toLocaleString('es-MX', { dateStyle: 'medium', timeStyle: 'short' }); hora.textContent = t ? h(t) : `${h(b)} (hora en que se pidió)`;
    } catch (e) { v.classList.remove('espera'); if (G.sel?.cam === id && !v.querySelector('img')) v.replaceChildren(nodo('p', { textContent: `${e.message || 'No se pudo abrir'}. La cámara puede estar fuera de servicio.` })), hora.textContent = 'sin imagen'; }
  };
  pon(); refresco = setInterval(() => document.hidden || pon(), 30000);
  const mp4 = /\.mp4(\?|$)/i.test(c[7]);      // Londres publica clips cortos, no video en vivo
  if (c[7]) v.after(nodo('button', { className: 'pasa', textContent: mp4 ? 'Ver video reciente' : 'Ver en vivo', onclick: async e => {
    e.target.remove(); try { if (!mp4 && !window.Hls) await new Promise((s, n) => document.head.append(nodo('script', { src: './lib/hls.light.min.js', onload: s, onerror: n }))); } catch { hora.textContent += ' · el video no abrió'; return; } if (G.sel?.cam !== id || !v.isConnected) return;
    const w = nodo('video', { crossOrigin: 'anonymous', muted: true, autoplay: true, playsInline: true, controls: true }), falla = () => { vivo?.destroy(); vivo = null; w.remove(); if (!v.querySelector('img')) v.prepend(nodo('p', { textContent: 'El video en vivo no abrió.' })); hora.textContent += ' · el video no abrió'; };
    v.querySelector('canvas')?.getContext('2d').clearRect(0, 0, 9999, 9999); v.insertBefore(w, v.querySelector('canvas') || v.querySelector('.cuenta')); w.onplaying = () => { v.querySelector('img')?.remove(); v.style.aspectRatio = w.videoWidth / w.videoHeight; }; analizaVivo(v, id, w); if (!mp4 && window.Hls?.isSupported()) { vivo = new Hls({ maxBufferLength: 12 }); vivo.on(Hls.Events.ERROR, (_, d) => d.fatal && falla()); vivo.loadSource(c[7]); vivo.attachMedia(w); hora.textContent = 'en vivo'; } else { w.loop = mp4; w.onerror = falla; vivo = { destroy() { w.onerror = null; w.pause(); w.removeAttribute('src'); w.load(); } }; w.src = c[7]; hora.textContent = mp4 ? 'video corto reciente' : 'en vivo'; } } }));
}
function varias(L) {
  clearInterval(refresco); vivo?.destroy(); vivo = null; const C = L.map(i => G.cam.find(k => k[0] === i)); G.sel = {};
  $('#ficha').replaceChildren(cabeza(`${C.length} cámaras en este punto`, G.nom[C[0][2]] || C[0][2]), nodo('ul', { className: 'lista' }, ...C.map(k => nodo('li', {}, nodo('button', { textContent: k[1], onclick: () => fichaCam(k[0]) }))))); $('#ficha').hidden = false; $('#ficha').scrollTop = 0; mapa.getSource('sel').setData(punto([C[0][4], C[0][3]], {})); mapa.easeTo({ padding: margen(), duration: 400 });
}
const AZUL = '#5cc4ff', AMARILLO = '#ffc53d';      // los de movil/app/mr.js
const PIES = .3048, KM = 1.852;
// Un avión militar o un barco publican su posición: se les puede seguir, y las cámaras de al lado cambian solas conforme avanzan
function deCerca(la, lo, tope) {
  const C = cercanas(la, lo, 3, tope), k = C.map(x => x[1][0]).join(), z = $('#ficha .cerca'); if (z?.dataset.k === k) { z.querySelectorAll('small').forEach((e, i) => e.textContent = `${C[i][0].toFixed(1)} km`); return z; }
  return nodo('section', { className: 'cerca', 'data-k': k }, nodo('h3', { textContent: C.length ? 'Cámaras más cercanas' : `Sin cámaras públicas a menos de ${tope} km` }), ...C.map(([d, c]) => nodo('button', { onclick: () => fichaCam(c[0]) }, nodo('img', { src: foto(c), alt: '', loading: 'lazy', referrerPolicy: 'no-referrer' }), nodo('span', {}, nodo('b', { textContent: c[1] }), nodo('small', { textContent: `${d.toFixed(1)} km` })))));
}
const seguir = () => nodo('button', { className: 'sigue', ariaPressed: String(!!G.sigue), textContent: G.sigue ? 'Siguiendo. Tocar para soltar' : 'Seguir', onclick: e => { G.sigue = !G.sigue; e.target.replaceWith(seguir()); } });
function fichaVuelo(v, sigue) {
  if (!sigue) { G.sigue = false; clearInterval(refresco); vivo?.destroy(); vivo = null; gira = false; } G.sel = { hex: v.hex }; const f = G.vFuente || {};
  $('#ficha').replaceChildren(cabeza(v.vuelo || v.mat || v.hex.toUpperCase(), ['Aeronave militar', G.nom[v.pais]].filter(Boolean).join(' de ')), datos([['Tipo', v.tipo], ['Matrícula', v.mat], ['Altura', v.suelo ? 'En tierra' : v.pies != null && `${num(Math.round(v.pies * PIES / 10) * 10)} m`], ['Velocidad', v.nudos != null && `${num(Math.round(v.nudos * KM))} km/h`], ['Rumbo', v.rumbo != null && `${Math.round(v.rumbo)}°`], ['Última señal', new Date(v.visto * 1000).toLocaleTimeString('es-MX')], ['Fuente', liga(f)], ['Licencia', `${f.licencia}. ${VENTA[f.comercial] || ''}`]]), seguir(), deCerca(v.lat, v.lon, 60));
  if (sigue && G.sigue) mapa.easeTo({ center: [v.lon, v.lat], duration: 2500 });
  if (!sigue) { $('#ficha').hidden = false; mapa.flyTo({ center: donde(v, performance.now()), zoom: Math.max(mapa.getZoom(), 5.2), padding: margen(), duration: 1500 }); pintaVue(); }
}

// ---------- tocar, buscar, prender y apagar
mapa.on('click', e => {
  const c = [[e.point.x - 9, e.point.y - 9], [e.point.x + 9, e.point.y + 9]], h = mapa.queryRenderedFeatures(c, { layers: ['vue', 'barM', 'solas', 'grupos', 'cam', 'bar'] }), cerca = h.map(f => { const p = mapa.project(f.geometry.coordinates); return [Math.hypot(p.x - e.point.x, p.y - e.point.y), f]; }).sort((a, b) => a[0] - b[0])[0]?.[1];
  if (!cerca) return; const p = cerca.properties;
  if (cerca.layer.id === 'vue') return fichaVuelo(G.vue.get(p.hex)); gira = false; if (cerca.layer.id.startsWith('bar')) return fichaBarco(G.bar.find(b => b[0] === p.id));
  if (p.cluster) { const s = mapa.getSource('grupos'); return s.getClusterLeaves(p.cluster_id, 60, 0).then(async L => { const x = L.map(f => f.geometry.coordinates), junto = x.every(q => Math.hypot(q[0] - x[0][0], q[1] - x[0][1]) < 4e-4); if (junto && L.length === p.point_count) return varias(L.map(f => f.properties.id)); mapa.easeTo({ center: cerca.geometry.coordinates, zoom: Math.min(await s.getClusterExpansionZoom(p.cluster_id) + .3, 15) }); }); }
  const u = G.cam.find(k => k[0] === p.id), L = G.cam.filter(k => k[6] !== 2 && Math.hypot(k[3] - u[3], k[4] - u[4]) < 4e-4).map(k => k[0]); L.length > 1 && mapa.getZoom() >= 5 ? varias(L) : fichaCam(p.id);
});
for (const l of ['vue', 'barM', 'solas', 'grupos', 'cam', 'bar']) { mapa.on('mouseenter', l, () => mapa.getCanvas().style.cursor = 'pointer'); mapa.on('mouseleave', l, () => mapa.getCanvas().style.cursor = ''); }
const CAPAS = { cam: ['cam', 'grupos', 'cuantas', 'solas'], vue: ['vue', 'rastros'], bar: ['bar', 'barM'], noc: ['noche', 'polos'] };
document.querySelectorAll('[data-capa]').forEach(i => i.onchange = () => CAPAS[i.dataset.capa].forEach(l => prende(l, i.checked)));
$('#abrir').onclick = () => $('#abrir').ariaExpanded = String($('#panel').classList.toggle('abierto'));
$('#casa').onclick = () => { if (!$('#ficha').hidden) cierra(); pais(''); };
const cierraLista = () => $('#hallados').hidden = true;
$('#busca').oninput = () => {
  const q = limpio($('#busca').value.trim()), u = $('#hallados'); if (q.length < 2) return cierraLista(); const L = [];
  for (const [p, n] of Object.entries(G.nom)) if (limpio(n).includes(q)) L.push([n, 'país', () => pais(p)]); L.splice(4);
  for (const v of G.vue.values()) if (limpio(`${v.vuelo} ${v.mat} ${v.tipo}`).includes(q) && L.length < 8) L.push([v.vuelo || v.mat || v.hex, `vuelo · ${v.tipo || 'sin tipo'}`, () => fichaVuelo(v)]);
  for (const b of G.bar || []) if (b[1] && limpio(b[1]).includes(q) && L.length < 11) L.push([b[1], `barco${b[7] ? ' · ' + b[7] : ''}`, () => fichaBarco(b)]);
  for (const c of G.cam) { if (L.length >= 14) break; if (c[6] !== 2 && limpio(c[1]).includes(q)) L.push([c[1], G.nom[c[2]] || c[2], () => fichaCam(c[0])]); }
  u.replaceChildren(...(L.length ? L.map(([a, b, f]) => nodo('li', {}, nodo('button', { onclick: () => { cierraLista(); $('#busca').value = ''; f(); } }, nodo('span', { textContent: a }), nodo('small', { textContent: b })))) : [])); const p = $('#busca').value.trim(); if (esPregunta(p) || !L.length) u.prepend(nodo('li', {}, nodo('button', { className: 'pide', onclick: () => pregunta(p) }, nodo('span', { textContent: `Preguntar: ${p}` })))); u.hidden = false;
};
const responde = crea(G, { camara: i => fichaCam(i), pais: p => pais(p), vuelo: v => fichaVuelo(v), barco: b => fichaBarco(b), lugar: (la, lo) => { gira = false; if (!$('#ficha').hidden) cierra(); mapa.flyTo({ center: [lo, la], zoom: 9, padding: margen(), duration: 2200 }); } });
let vaResp = 0;
async function pregunta(q) {
  const u = $('#respuesta'), yo = ++vaResp; cierraLista(); $('#busca').value = ''; $('#busca').blur(); let r; try { r = await responde(q); } catch (e) { r = e.message; }
  if (yo !== vaResp) return; u.replaceChildren(nodo('small', { textContent: q }), nodo('p', { textContent: r || 'No entendí eso. Prueba con: cuántas cámaras hay en Finlandia, llévame a Tokio, o barcos militares.' }), nodo('button', { className: 'x', textContent: '×', ariaLabel: 'Cerrar respuesta', onclick: () => u.hidden = true })); u.hidden = true; void u.offsetWidth; u.hidden = false;
}
$('#busca').onkeydown = e => { const q = $('#busca').value.trim(); if (e.key === 'Enter' && q) { const b = $('#hallados button'); esPregunta(q) || !b ? pregunta(q) : b.click(); } if (e.key === 'Escape') cierraLista(); };
addEventListener('pointerdown', e => e.target.closest('.busca') || cierraLista()); addEventListener('keydown', e => { if ($('#ficha').hidden || e.target.matches('input') || $('#fuentes').open) return; if (e.key === 'Escape') document.body.classList.contains('grande') ? grande(false) : cierra(); else if (e.key === 'g' && G.sel?.cam) grande(!document.body.classList.contains('grande')); else if (e.key === 'ArrowRight' && G.sel?.cam) otra(); });
$('#verFuentes').onclick = () => {
  const F = [...G.fuentes, ...(G.vFuente ? [{ ...G.vFuente, que: 'vuelos' }] : []), ...(G.bFuentes || []).map(f => ({ ...f, que: 'barcos' }))];
  $('#tabla').replaceChildren(nodo('table', {}, nodo('tr', {}, ...['Fuente', 'Tiene', 'Licencia', 'Venta'].map(t => nodo('th', { textContent: t }))), ...F.map(f => nodo('tr', {}, nodo('td', {}, liga(f)), nodo('td', { textContent: f.que || `${num(f.total)} cámaras` }), nodo('td', { textContent: f.licencia }), nodo('td', { textContent: { si: 'Sí', no: 'No' }[f.comercial] || 'Sin confirmar' }))))); $('#fuentes').showModal();
};
$('.cierra').onclick = () => $('#fuentes').close();

// ---------- arranque
let antes = 0, paso = () => 0, gira = false; if (!quieto) mapa.once('style.load', () => setTimeout(() => { if (G.sel || G.pais) return; mapa.easeTo({ ...CASA, duration: 3200, easing: suave }); setTimeout(() => gira = !G.sel && !G.pais && !tocado && (requestAnimationFrame(paso), true), 3400); }, 350)); let tocado = false; for (const e of ['mousedown', 'touchstart', 'wheel']) mapa.on(e, () => { gira = false; tocado = true; });
mapa.once('style.load', () => {      // sin esperar a que bajen las imágenes: en un internet lento los datos salen primero
  mapa.addImage('avion', avion('#fff')); mapa.addImage('barco', barco());
  fetch('./geo/paises.json').then(r => r.json()).then(d => {
    mapa.getSource('paises').setData(d); mapa.getSource('nombres').setData({ type: 'FeatureCollection', features: d.features.map(f => punto([f.properties.x, f.properties.y], f.properties)) });
    for (const f of d.features) { const p = f.properties; const A = (f.geometry.type === 'Polygon' ? [f.geometry.coordinates] : f.geometry.coordinates).map(x => x[0]).sort((a, b) => b.length - a.length)[0]; if ((G.forma[p.iso]?.length || 0) < A.length) { G.nom[p.iso] = p.n; G.forma[p.iso] = A; } } textos();
  });
  const i = nodo('img', { src: './geo/noche.jpg' }); i.decode().then(() => { const c = nodo('canvas', { width: 2048, height: 1024 }), g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(i, 0, 0, 2048, 1024); luces = g.getImageData(0, 0, 2048, 1024); noche(); });
  camaras().catch(() => $('#estado').textContent = 'No se pudieron cargar las cámaras'); vuelos(); barcos(); setTimeout(barcos, 15000); setInterval(barcos, 60000);
  setInterval(() => camaras().catch(() => 0), 60000); setInterval(vuelos, 10000); setInterval(noche, 300000); setInterval(() => document.hidden || pintaVue(), 250);
  antes = 0; paso = t => { if (!gira) return; if (antes && !document.hidden && !mapa.isMoving()) { const c = mapa.getCenter(); mapa.jumpTo({ center: [c.lng + Math.min(60, t - antes) * .0022, c.lat] }); } antes = t; requestAnimationFrame(paso); };
});
if (LIGERA) {
  document.querySelector('[data-capa=vue]').closest('label').hidden = true; navigator.serviceWorker?.register('sw.js'); const b = $('#instala'), ya = matchMedia('(display-mode:standalone)').matches || navigator.standalone; let pide1 = null;
  addEventListener('beforeinstallprompt', e => { e.preventDefault(); pide1 = e; b.hidden = false; }); if (iOS && !ya) b.hidden = false;
  b.onclick = async () => { if (pide1) { pide1.prompt(); await pide1.userChoice; b.hidden = true; } else b.textContent = 'En Safari toca Compartir y luego "Agregar a inicio"'; };
}
mapa.on('error', e => console.warn(e.error?.message || e));
window.MR = { mapa, G };
