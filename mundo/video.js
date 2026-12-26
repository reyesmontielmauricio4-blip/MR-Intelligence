// Analizar un video que elige el usuario. El archivo se abre aquí mismo y no se manda a ningún lado; la cámara del teléfono no se usa.
// Cada cuadro se copia, lo mide la IA y hasta entonces se enseña, con sus cajas: lo que se ve es exactamente lo que se midió.
import { IA, prendeIA, mira, reinicia, cajas, frase, CLASE, AZUL, AMARILLO } from './motor.js';

const ABRE = '.mp4,.m4v,.mov,.webm,.mkv,.ogv';      // extensiones y no video/*, para no invitar a grabar
const LADO = 1920, POR_SEG = 30;      // los videos de 60 cuadros por segundo se miden a 30: el seguidor está hecho a ese paso y tarda la mitad
// Un objeto cuenta si su pista se vio medio segundo de video y en 5 cuadros. Más corto suele ser un reflejo o un pedazo de otro objeto, y contarlo infla el total;
// más largo dejaría fuera a un coche que cruza rápido. En _calle.mp4 el total es el mismo (20) con cualquier mínimo entre .4 y 1 segundo. En un clip de menos de segundo y medio basta un tercio de lo que dura.
const MIN_SEG = .5, MIN_CUADROS = 5;
const TIPO = globalThis.MediaRecorder && HTMLCanvasElement.prototype.captureStream && ['video/mp4;codecs=avc1.42E01E', 'video/mp4', 'video/webm;codecs=vp9', 'video/webm'].find(t => MediaRecorder.isTypeSupported(t));
const nodo = (t, a = {}, ...h) => { const e = document.createElement(t); for (const k in a) k in e ? e[k] = a[k] : e.setAttribute(k, a[k]); e.append(...h.filter(x => x != null)); return e; };
const espera = ms => new Promise(r => setTimeout(r, ms)), entre = (x, a, b) => Math.max(a, Math.min(b, x));
const reloj = s => { s = Math.max(0, Math.floor(s + 1e-3)); const h = s / 3600 | 0, m = (s / 60 | 0) % 60, p = n => String(n).padStart(2, '0'); return h ? `${h}:${p(m)}:${p(s % 60)}` : `${m}:${p(s % 60)}`; };
const cuantos = (n, a, b) => `${n.toLocaleString('es-MX')} ${n === 1 ? a : b}`, icono = d => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>`;
const D = {
  pausa: 'M9 6v12M15 6v12', sigue: 'M8.5 5.5v13l10-6.5z', salta: 'M5 6l7 6-7 6zM13 6l7 6-7 6z', grande: 'M9 4H4v5M15 4h5v5M9 20H4v-5M15 20h5v-5', chico: 'M4 9h5V4M20 9h-5V4M4 15h5v5M20 15h-5v5',
};

let fin = null;
export function sale() { fin?.(); fin = null; }
export function monta(el) {
  sale();
  if (!document.querySelector('link[href*="video.css"]')) document.head.append(nodo('link', { rel: 'stylesheet', href: new URL('./video.css', import.meta.url).href }));
  const ac = new AbortController(), S = { signal: ac.signal }, chica = matchMedia('(pointer:coarse)').matches;
  let v = null, url = '', archivo = null, dur = 0, W = 0, H = 0, turno = 0, gen = 0, reloj1 = 0, luz = null;
  let lista = false, quiere = false, frenado = false, ocupada = false, completa = false, tope = null, roto = '';      // quiere: el usuario lo quiere andando; frenado: lo detuvo la app para que la IA alcance
  let cola = [], libres = [], hechos = 0, visto = null, tIA = -9, base = 0, idMax = 0, ms = 0, dt = 0, tPrev = -1, tCola = -9, sucio = false, repaso = false;      // dt: lo que dura un cuadro; tCola: el último que se mandó a medir
  let grab = null, grabado = null, R = null, cursor = null, abajo = false;
  const C = [], P = new Map(), igual = new Map();      // C: cuadros medidos { t, o, base } en orden. P: pistas { v: confianza por clase, a, z: primera y última vez, n: cuadros, s: confianza sumada }. igual: pista -> la misma en otra parte del video

  // ---------- piezas
  const boton = (t, f, c = 'bot') => nodo('button', { type: 'button', className: c, textContent: t, onclick: f });
  const entrada = nodo('input', { type: 'file', accept: ABRE, hidden: true, tabIndex: -1, onchange: () => { const f = entrada.files[0]; entrada.value = ''; if (f) abre(f); } }), elige = () => entrada.click();
  const sub = nodo('p', { className: 'sub' }), otro = boton('Otro video', elige);
  const mal = nodo('p', { className: 'nota falla', role: 'alert', hidden: true });
  const zona = nodo('div', { className: 'vid-zona' }, boton('Elegir un video', elige, 'bot claro'), nodo('p', { className: 'vid-arrastra', textContent: 'o arrástralo hasta aquí' }), nodo('p', { textContent: 'El video se queda en este equipo; la IA lo analiza aquí mismo.' }));
  const lienzo = nodo('canvas'), ahora = nodo('span', { className: 'vid-ahora' }), marco = nodo('div', { className: 'vid-marco' }, lienzo, ahora);
  const bPausa = nodo('button', { type: 'button', className: 'vid-b', onclick: alterna }), bSalta = nodo('button', { type: 'button', className: 'vid-b vid-salta', onclick: () => irA((visto?.q.t ?? 0) + brinco()) }), bGrande = nodo('button', { type: 'button', className: 'vid-b', onclick: () => grande(!mesa.classList.contains('grande')) });
  const tiempo = nodo('span', { className: 'vid-tiempo' }), va = nodo('span', { className: 'vid-va' });
  const mandos = nodo('div', { className: 'vid-mandos' }, bPausa, bSalta, tiempo, va, bGrande);
  const dato = [nodo('b'), nodo('b')], cuando = nodo('span', { className: 'vid-cuando' }), serie = (c, t, d) => nodo('span', {}, nodo('i', { style: `background:${c}` }), t, d);
  const leyenda = nodo('p', { className: 'vid-leyenda' }, serie(AZUL, 'Personas', dato[0]), serie(AMARILLO, 'Vehículos', dato[1]), cuando);
  const linea = nodo('div', { className: 'vid-linea', role: 'slider', tabIndex: 0, ariaLabel: 'Momento del video', ariaValueMin: '0' }); linea.innerHTML = '<svg aria-hidden="true"><g></g><line class="aqui"/><g class="lee" visibility="hidden"><line/><circle r="4"/><circle r="4"/></g></svg>';
  const svg = linea.firstChild, [fondo, aqui, lee] = svg.children, puntos = lee.querySelectorAll('circle'); puntos[0].setAttribute('fill', AZUL); puntos[1].setAttribute('fill', AMARILLO);
  const mesa = nodo('div', { className: 'vid-mesa' }, marco, mandos, nodo('div', { className: 'vid-grafica' }, leyenda, linea));
  const dice = nodo('p', { className: 'vid-dice', role: 'status' }), tabla = nodo('table', { className: 'vid-tabla' }), falta = boton('Analizar lo que falta', () => { completa = true; irA(hueco(), true, true); });
  const bCsv = boton('Bajar la lista (CSV)', () => entrega(csv())), bVideo = boton('', () => grabado ? entrega(grabado) : grab ? grab.cancela() : graba()), bajar = nodo('div', { className: 'fila' }, falta, bCsv, TIPO ? bVideo : null);
  const cuenta = nodo('section', { className: 'vid-cuenta', ariaLabel: 'Resultado' }, dice, tabla, nodo('p', { className: 'sub', textContent: 'Cuenta lo que se siguió por medio segundo o más. Quien sale y vuelve a entrar cuenta otra vez, y también quien sigue ahí cuando te adelantas en el video.' }), bajar);
  const raiz = nodo('section', { className: el.closest('.hoja') ? 'vid' : 'hoja vid' }, nodo('header', { className: 'cabeza' }, nodo('div', {}, nodo('h1', { textContent: 'Analizar un video', tabIndex: -1 }), sub), otro), mal, zona, mesa, cuenta, entrada);

  // ---------- en qué va: vacio, cargando, analizando, pausa, listo
  let modo = '';
  function estado(m) {
    modo = m; raiz.dataset.estado = m; const hay = m !== 'vacio'; zona.hidden = hay; mesa.hidden = otro.hidden = !hay; sub.textContent = hay ? archivo.name : 'La IA marca a cada persona y vehículo, los cuenta y te dice en qué momento pasaron.';
    mandos.inert = m === 'cargando'; if (!hay) grande(false); luzPrendida(); textos();
  }
  function falla(t) { cierra(); estado('vacio'); mal.textContent = t; mal.hidden = false; }
  function textos() {      // lo que cambia seguido; se llama dos veces por segundo
    if (modo === 'vacio' || !v) { cuenta.hidden = true; return; } if (sucio) { sucio = false; R = resumen(); grafica(); renglones(); }
    const andando = quiere, s = brinco(), pon = (b, d, t) => { if (b.ariaLabel !== t) { b.innerHTML = icono(d); b.ariaLabel = b.title = t; } };
    pon(bPausa, andando ? D.pausa : D.sigue, andando ? 'Pausar' : modo === 'listo' ? 'Ver con las cajas' : 'Seguir'); pon(bSalta, D.salta, `Adelantar ${s} s`); bSalta.dataset.s = `${s} s`; bPausa.disabled = bSalta.disabled = !!grab;
    const c = cobertura(), f = Math.floor(c * 100), r = Math.min(v.playbackRate, ms ? 1000 * cada() / ms : 1), faltan = (1 - c) * dur / r;
    va.textContent = roto || (modo === 'cargando' ? '' : grab ? `Guardando el video sin sonido, ${Math.floor((visto?.q.t ?? 0) / dur * 100)} %` : modo === 'analizando' ? [`Analizando, ${Math.min(99, f)} %`, r < .95 && `a ${r.toFixed(r < .2 ? 2 : 1)}x para no saltarse cuadros`, ms && faltan > 8 && `faltan ${faltan < 90 ? `unos ${Math.ceil(faltan / 10) * 10} s` : cuantos(Math.round(faltan / 60), 'minuto', 'minutos')}`].filter(Boolean).join(' · ') : modo === 'pausa' ? `En pausa, ${f} % analizado` : '');
    cuenta.hidden = !C.length; if (!R) return;
    const T = [R.p && cuantos(R.p, 'persona', 'personas'), R.v && cuantos(R.v, 'vehículo', 'vehículos'), R.a && cuantos(R.a, 'animal', 'animales')].filter(Boolean), txt = T.length ? `${modo === 'listo' ? 'Pasaron' : 'Van'} ${T.length > 1 ? T.slice(0, -1).join(', ') + ' y ' + T.at(-1) : T[0]}. Lo más que hubo a la vez: ${R.max}.` : modo === 'listo' ? 'No se vieron personas ni vehículos en este video.' : 'Todavía no aparece nadie.';
    dice.ariaLive = modo === 'analizando' ? 'off' : 'polite'; if (dice.textContent !== txt) dice.textContent = txt;      // mientras cuenta no se lee en voz alta cada cambio
    tabla.hidden = !R.p && !R.v && !R.a; const quieto = modo === 'listo' || modo === 'pausa', todo = hueco() == null; bajar.hidden = !quieto; falta.hidden = todo || !!grab; bCsv.hidden = !!grab || tabla.hidden;
    bVideo.hidden = !todo && !grab; bVideo.textContent = grabado ? `Bajar el video (${(grabado.size / 1048576).toFixed(1)} MB)` : grab ? 'Cancelar' : 'Guardar el video con las cajas';
    bVideo.title = grabado || grab ? '' : `Se graba mientras se reproduce: tarda ${reloj(dur)}. Queda sin sonido.`;
  }
  const renglones = () => tabla.replaceChildren(nodo('thead', {}, nodo('tr', {}, ...['Qué', 'Distintos', 'Máximo a la vez'].map(t => nodo('th', { scope: 'col', textContent: t })))), nodo('tbody', {}, ...Object.entries(R.tipos).sort((a, b) => b[1].n - a[1].n).map(([k, x]) => nodo('tr', {}, nodo('td', {}, nodo('i', { style: `background:${k == 0 || k >= 14 ? AZUL : AMARILLO}` }), CLASE[k][1][0].toUpperCase() + CLASE[k][1].slice(1)), nodo('td', { textContent: x.n }), nodo('td', { textContent: x.max })))));

  // ---------- abrir
  async function abre(f) {
    cierra(); mal.hidden = true; archivo = f; const yo = turno, vale = () => yo === turno; let b;
    if (!f.size) return falla('Ese archivo está vacío. Vuelve a copiarlo o elige otro.');
    try { b = new Uint8Array(await f.slice(0, 200).arrayBuffer()); } catch { return vale() && falla('No se pudo leer el archivo. Si está en la nube, bájalo primero a este equipo.'); } if (!vale()) return;
    v = nodo('video', { muted: true, playsInline: true, preload: 'auto' }); marco.prepend(v); estado('cargando'); ahora.textContent = 'Abriendo el video…'; const w = v; url = URL.createObjectURL(f);
    try { await new Promise((si, no) => { w.onloadedmetadata = si; w.onerror = no; setTimeout(no, 20000); w.src = url; }); } catch { return vale() && falla(porque(w, b)); } if (!vale()) return;
    if (!w.videoWidth) return falla('Este navegador no puede ver la imagen de ese archivo. Si lo grabó un iPhone, viene en HEVC: guárdalo como MP4 (H.264) y vuelve a elegirlo.');
    if (!isFinite(w.duration)) { await new Promise(r => { w.ondurationchange = () => isFinite(w.duration) && r(); w.currentTime = 1e9; setTimeout(r, 4000); }); w.ondurationchange = null; w.currentTime = 0; if (!vale()) return; }      // los que graba un navegador no traen su duración hasta llegar al final
    dur = isFinite(w.duration) ? w.duration : 0; if (!dur) return falla('No se pudo saber cuánto dura ese video: el archivo está incompleto. Prueba con otra copia.');
    const e = Math.min(1, LADO / Math.max(w.videoWidth, w.videoHeight)); W = Math.round(w.videoWidth * e / 2) * 2; H = Math.round(w.videoHeight * e / 2) * 2; marco.style.aspectRatio = `${W}/${H}`; linea.ariaValueMax = dur.toFixed(1);
    w.onerror = () => vale() && seDaño(); w.onended = () => { if (vale() && !ocupada && !cola.length) acaba(); }; w.onseeked = () => { const g = gen; setTimeout(() => vale() && g === gen && visto?.g !== gen && !ocupada && !cola.length && llega(w.currentTime, yo, true), 250); };      // hay navegadores que no avisan del cuadro nuevo si el video está en pausa
    pide(yo); grafica(); reloj1 = setInterval(late, 500); if (!IA.equipo) ahora.textContent = 'Abriendo la IA de MR. La primera vez tarda más…';
    try { await prendeIA(); } catch (x) { return vale() && falla(`${x.message}. Actualiza el navegador y vuelve a elegir el video.`); } if (!vale()) return;
    reinicia(); lista = true; quiere = true; ahora.textContent = ''; estado('analizando'); if (visto) { tCola = visto.q.t; cola.push({ l: visto.l, t: tCola, g: gen }); visto = null; procesa(yo); } anda();
  }
  function porque(w, b) {      // por qué no abrió: ¿es un video?, ¿está incompleto?, ¿o es un formato que este navegador no conoce?
    const t = String.fromCharCode(...b.slice(0, 16)), abre = /^.{4}(ftyp|moov|mdat|wide|free|skip)|^\x1aE\xdf\xa3|^OggS/s.test(t), otro = /^RIFF.{4}AVI |^0&\xb2u|^FLV|^\0\0\x01[\xb3\xba]/s.test(t) || (b[0] === 0x47 && b[188] === 0x47);      // MP4, MOV, WebM, Ogg; y AVI, WMV, FLV, MPEG
    if (!abre && !otro) return 'Ese archivo no es un video o está dañado. Elige un MP4, MOV o WebM.';
    if (abre && /COULD_NOT_OPEN|COULD_NOT_PARSE/.test(w.error?.message || '')) return 'Ese video está dañado o incompleto. Vuelve a copiarlo desde donde lo grabaste y elígelo otra vez.';
    return 'Este navegador no abre ese formato de video. Guárdalo como MP4 (H.264) y vuelve a elegirlo.';
  }
  function seDaño() { if (!C.length) return falla('Ese video está dañado y no se puede leer su imagen. Prueba con otra copia.'); if (grab) grab.cancela(); roto = `El archivo está dañado desde ${reloj(C.at(-1).t)}; se conserva lo analizado hasta ahí`; tope = C.at(-1).t; quiere = false; estado('listo'); }
  function cierra() {
    turno++; gen++; clearInterval(reloj1); if (grab) grab.cancela(); grabado = null; lista = quiere = frenado = completa = sucio = false; tope = null; roto = '';
    if (v) { v.onerror = v.onended = v.onseeked = v.onloadedmetadata = null; v.pause(); v.removeAttribute('src'); v.load(); v.remove(); v = null; } if (url) URL.revokeObjectURL(url); url = '';
    for (const l of [...libres, ...cola.map(q => q.l), visto?.l]) if (l) l.width = l.height = 0;      // el iPhone no suelta la memoria de un lienzo hasta que se achica
    cola = []; libres = []; visto = null; hechos = 0; C.length = 0; P.clear(); igual.clear(); R = null; tIA = tCola = -9; tPrev = -1; base = idMax = ms = dt = dur = 0; repaso = false; cursor = null; lienzo.width = lienzo.height = 0; ahora.textContent = tiempo.textContent = dice.textContent = ''; ocupada = false;
  }

  // ---------- cuadro por cuadro
  const pide = yo => { const f = t => llega(t, yo); v?.requestVideoFrameCallback ? v.requestVideoFrameCallback((_, m) => f(m.mediaTime)) : requestAnimationFrame(() => v && f(v.currentTime)); };
  const cada = () => Math.max(dt || 0, 1 / POR_SEG), brincado = () => Math.max(.3, 2.5 * dt), vacio = () => Math.max(.5, 3.5 * dt);      // segundos entre cuadros medidos; cuánto es un brinco; cuánto es un hueco (las cámaras lentas graban 2 o 3 cuadros por segundo)
  const lugar = t => { let a = 0, b = C.length; while (a < b) { const m = (a + b) >> 1; C[m].t < t - .002 ? a = m + 1 : b = m; } return a; };      // primer cuadro medido que no es anterior a t
  function llega(t, yo, suelto) {      // el navegador acaba de poner en pantalla el cuadro del segundo t
    if (yo !== turno) return; if (!suelto) pide(yo); const d = t - tPrev; if (tPrev >= 0 && d > .004 && !(d >= dt && dt)) dt = d; tPrev = t; const i = lugar(t), b = C[i];
    if (b && b.t - t < .002) {      // ya se midió: se enseña con sus cajas guardadas, a velocidad normal
      repaso = true; if (completa && !v.paused && lista) { const h = hueco(); if (h == null) return acaba(); if (h > t + 1 || h < t) return irA(h, true, true); }
      if (v.playbackRate !== 1) v.playbackRate = 1; if (cola.length || ocupada) return; const l = copia(); if (l) enseña(l, b); return;
    }
    repaso = false; const seguido = t > tIA && t - tIA < brincado(); if (!seguido && i && b && b.t - C[i - 1].t < vacio()) { if (suelto) { const l = copia(); l && enseña(l, b.t - t < t - C[i - 1].t ? b : C[i - 1]); } return; }      // entre dos medidos: el navegador se había brincado este
    if (t >= tCola && t - tCola < .75 / POR_SEG || grab) return; const l = copia(); if (!l) return;
    if (!lista) return enseña(l, { t, o: [] }, true); if (modo === 'listo') estado(quiere ? 'analizando' : 'pausa');
    tCola = t; cola.push({ l, t, g: gen }); if (cola.length > 1 && !v.paused) { frenado = true; v.pause(); } procesa(yo);
  }
  function copia() { const l = libres.pop() ?? (hechos < 5 ? (hechos++, nodo('canvas', { width: W, height: H })) : null); l?.getContext('2d', { alpha: false }).drawImage(v, 0, 0, W, H); return l; }
  async function procesa(yo) {
    if (ocupada) return; ocupada = true; let nulos = 0;
    while (yo === turno && cola.length) {
      const q = cola[0], t0 = performance.now(); if (!(q.t > tIA && q.t - tIA < brincado())) { reinicia(); base = idMax; }      // se brincó a otra parte: pistas nuevas, y sus números siguen de los anteriores
      const m = await mira(await createImageBitmap(q.l), false); if (yo !== turno) return;
      if (!m) { try { if (!IA.lista) { tIA = -9; await prendeIA(); } } catch { nulos = 99; } if (yo !== turno) return; if (++nulos < 90) { await espera(200); if (yo !== turno) return; continue; } return falla('La IA se detuvo en este equipo. Cierra otras apps y vuelve a elegir el video.'); }
      nulos = 0; cola.shift(); const c = anota(q.t, m); if (q.g === gen) enseña(q.l, c); else libres.push(q.l);
      const x = performance.now() - t0; ms = ms ? .8 * ms + .2 * x : x; const r = entre(920 * cada() / ms, .07, 1); if (Math.abs(r / v.playbackRate - 1) > .08) v.playbackRate = r;      // el video va tan despacio como la IA; menos de .07 no lo aceptan los navegadores, y entonces se detiene entre cuadros
      if (!cola.length && frenado) { frenado = false; anda(); }
    }
    ocupada = false; if (yo === turno && v.ended) acaba();
  }
  function anota(t, m) {
    const o = m.o; for (let i = 0; i < o.length; i += 10) { if (!CLASE[o[i + 6]]) continue; const id = o[i + 4] += base, k = o[i + 6]; idMax = Math.max(idMax, id); let p = P.get(id); if (!p) P.set(id, p = { v: {}, a: t, z: t, n: 0, s: 0 }); p.v[k] = (p.v[k] || 0) + o[i + 5]; p.z = t; p.n++; p.s += o[i + 5]; }
    const c = { t, o, base }, i = lugar(t); C.splice(i, 0, c); empata(C[i - 1], c); empata(c, C[i + 1]); tIA = t; sucio = true; return c;
  }
  const quien = id => { while (igual.has(id)) id = igual.get(id); return id; };
  function empata(A, B) {      // si el video se analizó por partes, donde se juntan dos se empatan sus pistas: de un cuadro al siguiente, la caja que casi no se movió es el mismo objeto
    if (!A || !B || A.base === B.base || B.t - A.t > brincado()) return; const L = [], ya = new Set(), a = A.o, b = B.o, area = (o, i) => (o[i + 2] - o[i]) * (o[i + 3] - o[i + 1]);
    for (let i = 0; i < a.length; i += 10) for (let j = 0; j < b.length; j += 10) { const w = Math.min(a[i + 2], b[j + 2]) - Math.max(a[i], b[j]), h = Math.min(a[i + 3], b[j + 3]) - Math.max(a[i + 1], b[j + 1]), s = w > 0 && h > 0 ? w * h : 0, x = s / (area(a, i) + area(b, j) - s); if (x > .4 && !a[i + 6] === !b[j + 6]) L.push([x, quien(a[i + 4]), quien(b[j + 4])]); }
    for (const [, x, y] of L.sort((p, q) => q[0] - p[0])) if (!ya.has(x) && !ya.has(y)) { ya.add(x).add(y); if (x !== y) igual.set(y, x); }
  }
  function anda() { if (!v || !quiere || document.hidden || frenado) return; const yo = turno; v.play().catch(e => { if (yo !== turno || e.name !== 'NotAllowedError') return; quiere = false; estado('pausa'); }); }
  function late() { if (quiere && v.paused && !v.ended && !v.seeking && !ocupada && !cola.length) { frenado = false; anda(); } if (repaso && modo === 'analizando' && hueco() == null) estado('listo'); else textos(); }
  function acaba() {
    if (!v || !lista) return; if (v.ended && C.length) tope = C.at(-1).t; quiere = false; frenado = false; v.pause(); v.playbackRate = 1; if (grab) return grab.termina(); completa = false; estado('listo');
  }
  function alterna() { if (!lista || grab) return; quiere = !quiere; frenado = false; if (!quiere) v.pause(); else if (v.ended || modo === 'listo' && tope != null && (visto?.q.t ?? 0) >= tope - .02) irA(0, true); else anda(); if (modo !== 'listo') estado(quiere ? 'analizando' : 'pausa'); else textos(); }
  function irA(t, sigue = quiere, deja) { if (!lista || grab && !deja) return; gen++; for (const q of cola.splice(ocupada ? 1 : 0)) libres.push(q.l); if (!deja) completa = false; quiere = sigue; frenado = false; tCola = -9; tPrev = -1; if (sigue && modo === 'pausa') estado('analizando'); v.currentTime = entre(t, 0, Math.max(0, (tope ?? dur - .04))); anda(); }
  const brinco = () => dur > 120 ? 10 : dur > 30 ? 5 : 2;
  function hueco() {      // dónde empieza lo primero que falta por medir, o null
    if (!C.length || C[0].t > .3) return 0; for (let i = 1; i < C.length; i++) if (C[i].t - C[i - 1].t > vacio()) return C[i - 1].t + .02; const z = C.at(-1).t; return (tope ?? dur) - z > vacio() ? z + .02 : null;
  }
  function cobertura() { let s = 0; for (let i = 1; i < C.length; i++) { const d = C[i].t - C[i - 1].t; if (d < vacio()) s += d; } return hueco() == null ? 1 : Math.min(.99, s / dur || 0); }

  // ---------- dibujar
  function enseña(l, q, sinIA) { if (visto && visto.l !== l) libres.push(visto.l); visto = { l, q, g: gen, sinIA }; dibuja(); if (grab?.pinta) grab.pinta(l, q); }
  function dibuja() {
    if (!visto || !marco.clientWidth) return; const { l, q, sinIA } = visto, k = Math.min(3, devicePixelRatio || 1), w = marco.clientWidth, h = marco.clientHeight, g = lienzo.getContext('2d'), X = Math.round(w * k), Y = Math.round(h * k); if (lienzo.width !== X || lienzo.height !== Y) { lienzo.width = X; lienzo.height = Y; } else g.clearRect(0, 0, X, Y);
    const e = Math.min(w / W, h / H), x = (w - W * e) / 2, y = (h - H * e) / 2; g.drawImage(l, x * k, y * k, W * e * k, H * e * k); if (!sinIA) ahora.textContent = frase(cajas(g, q, { x, y, e, k, foto: !quiere }));      // en pausa las cajas salen completas, sin la animación de entrada
    tiempo.textContent = `${reloj(q.t + 2 * dt >= dur ? dur : q.t)} / ${reloj(dur)}`; marca();
  }

  // ---------- resultado
  function resumen() {
    const min = Math.min(MIN_SEG, dur / 3), tipo = new Map(), J = new Map(), tipos = {}, paso = Math.max(.2, 2.5 * dt, dur / 160), N = Math.max(1, Math.ceil(dur / paso)), B = Array(N).fill(null), r = { tipos, tipo, J, B, N, max: 0, p: 0, v: 0, a: 0 };
    for (const [id, p] of P) { const k = quien(id), g = J.get(k); if (!g) J.set(k, { ...p, v: { ...p.v } }); else { g.a = Math.min(g.a, p.a); g.z = Math.max(g.z, p.z); g.n += p.n; g.s += p.s; for (const c in p.v) g.v[c] = (g.v[c] || 0) + p.v[c]; } }
    for (const [id, p] of J) if (p.n >= Math.min(MIN_CUADROS, min / cada()) && p.z - p.a >= min - .01) { const k = +Object.keys(p.v).reduce((a, b) => p.v[b] > p.v[a] ? b : a); tipo.set(id, k); (tipos[k] ??= { n: 0, max: 0 }).n++; r[k === 0 ? 'p' : k < 14 ? 'v' : 'a']++; }      // si dudó entre coche y camión, gana el que juntó más confianza
    const T = new Map(); for (const { t, base } of C) { const x = T.get(base); x ? x[1] = t : T.set(base, [t, t]); }
    for (const { t, o, base } of C) {
      const n = {}; let todos = 0, ve = 0; for (let i = 0; i < o.length; i += 10) { const k = tipo.get(quien(o[i + 4])); if (k == null) continue; n[k] = (n[k] || 0) + 1; todos++; if (k > 0 && k < 14) ve++; }
      if (o.length && !todos && T.get(base)[1] - T.get(base)[0] < min) continue;      // de esta parte se ha visto muy poco: todavía no se puede decir cuántos hay
      for (const k in n) tipos[k].max = Math.max(tipos[k].max, n[k]); r.max = Math.max(r.max, todos); const b = entre(t / dur * N | 0, 0, N - 1), a = B[b]; B[b] = [Math.max(a?.[0] ?? 0, n[0] || 0), Math.max(a?.[1] ?? 0, ve)];      // cada punto de la gráfica es lo más que hubo en ese ratito
    }
    return r;
  }
  const M = { i: 30, d: 12, a: 10, b: 22 }; let gw = 0, gh = 0, alto = 1;
  const enX = t => M.i + entre(t / (dur || 1), 0, 1) * (gw - M.i - M.d), enY = n => gh - M.b - n / alto * (gh - M.a - M.b), pon = (e, a) => { for (const k in a) e.setAttribute(k, a[k]); };
  function grafica() {      // personas y vehículos en el tiempo, en un solo eje; también es la barra para moverse por el video
    gw = linea.clientWidth; gh = linea.clientHeight; if (!gw || !dur) return; pon(svg, { viewBox: `0 0 ${gw} ${gh}` }); const B = R?.B || [], N = R?.N || 1, mayor = Math.max(1, ...B.map(b => b ? Math.max(...b) : 0)), p = [1, 2, 5, 10, 20, 50, 100, 200].find(s => mayor / s <= 3) || 500; alto = Math.ceil(mayor / p) * p;
    let s = ''; for (let n = 0; n <= alto; n += p) s += `<line class="${n ? 'raya' : 'suelo'}" x1="${M.i}" x2="${gw - M.d}" y1="${enY(n)}" y2="${enY(n)}"/><text x="${M.i - 8}" y="${enY(n) + 4}" text-anchor="end">${n}</text>`;
    const q = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200].find(x => dur / x * 62 <= gw - M.i - M.d) || 14400; for (let t = 0; t <= dur; t += q) s += `<text x="${enX(t)}" y="${gh - 5}" text-anchor="${enX(t) > gw - 34 ? 'end' : t ? 'middle' : 'start'}">${reloj(t)}</text>`;
    const tramos = []; B.forEach((b, i) => { if (b) i && B[i - 1] ? tramos.at(-1).push(i) : tramos.push([i]); }); const x = i => enX((i + .5) / N * dur);
    for (const T of tramos) s += `<line class="hecho" x1="${enX(T[0] / N * dur)}" x2="${enX((T.at(-1) + 1) / N * dur)}" y1="${enY(0)}" y2="${enY(0)}"/>`;
    for (const j of [1, 0]) for (const T of tramos) s += `<path stroke="${j ? AMARILLO : AZUL}" d="M${T.map(i => `${x(i).toFixed(1)} ${enY(B[i][j]).toFixed(1)}`).join('L')}${T.length < 2 ? 'h.1' : ''}"/>`;
    fondo.innerHTML = s; marca(); lector();
  }
  function marca() { const t = visto?.q.t ?? 0, x = enX(t); pon(aqui, { x1: x, x2: x, y1: M.a - 4, y2: gh - M.b }); linea.ariaValueNow = t.toFixed(1); linea.ariaValueText = `${reloj(t)}${visto && !visto.sinIA ? ', ' + ahora.textContent : ''}`; }
  function lector() {      // lo que se lee al pasar el dedo o el ratón
    const i = cursor == null || !R ? -1 : entre(cursor / dur * R.N | 0, 0, R.N - 1), b = R?.B[i]; dato[0].textContent = b ? b[0] : ''; dato[1].textContent = b ? b[1] : ''; cuando.textContent = cursor == null ? '' : `${reloj(cursor)}${dur < 60 ? '.' + (cursor * 10 % 10 | 0) : ''}${b ? '' : ', sin analizar'}`; pon(lee, { visibility: cursor == null ? 'hidden' : 'visible' }); if (cursor == null) return;
    const x = enX(b ? (i + .5) / R.N * dur : cursor); pon(lee.firstChild, { x1: x, x2: x, y1: M.a - 4, y2: gh - M.b }); puntos.forEach((p, j) => pon(p, { cx: x, cy: b ? enY(b[j]) : -20 }));
  }
  const enT = e => { const r = linea.getBoundingClientRect(); return entre((e.clientX - r.left - M.i) / (r.width - M.i - M.d), 0, 1) * dur; }, suelta = () => { abajo = false; cursor = null; lector(); };
  linea.onpointerdown = e => { if (e.button) return; abajo = true; cursor = enT(e); lector(); }; linea.onpointermove = e => { cursor = enT(e); lector(); }; linea.onpointercancel = suelta; linea.onpointerleave = suelta;
  linea.onpointerup = e => { if (abajo) irA(enT(e)); if (e.pointerType !== 'mouse') suelta(); abajo = false; };
  linea.onkeydown = e => { const d = { ArrowRight: 1, ArrowLeft: -1, PageUp: brinco(), PageDown: -brinco() }[e.key], t = e.key === 'Home' ? 0 : e.key === 'End' ? dur : d && (visto?.q.t ?? 0) + d; if (t == null || t === undefined) return; e.preventDefault(); e.stopPropagation(); irA(t); };

  // ---------- guardar
  const nombre = () => archivo.name.replace(/\.[^.]+$/, '').slice(0, 80);
  function csv() {      // una fila por objeto contado, en el orden en que aparecieron
    const F = [...R.tipo].map(([id, k]) => [R.J.get(id), k]).sort((a, b) => a[0].a - b[0].a), f = x => x.toFixed(2);
    return new File(['\ufeffNúmero,Tipo,Entra (s),Sale (s),Segundos a la vista,Confianza (%)\r\n' + F.map(([p, k], i) => [i + 1, CLASE[k][0], f(p.a), f(p.z), f(p.z - p.a), Math.round(p.s / p.n * 100)].join()).join('\r\n') + '\r\n'], `${nombre()} - lista.csv`, { type: 'text/csv' });
  }
  async function entrega(f) {      // en el teléfono se ofrece Compartir, que deja guardarlo en Fotos o Archivos; en la PC va a Descargas
    if (chica && navigator.canShare?.({ files: [f] })) try { return await navigator.share({ files: [f] }); } catch (e) { if (e.name === 'AbortError') return; }
    const a = nodo('a', { href: URL.createObjectURL(f), download: f.name }); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000);
  }
  function graba() {      // se vuelve a reproducir desde el principio y se graba con las cajas ya medidas: sale a velocidad normal aunque la IA haya ido lenta
    const e = document.createElement('canvas'), g = e.getContext('2d', { alpha: false }), k = Math.max(1, W / 900), partes = []; e.width = W; e.height = H; let r = null, tira = false;
    const acabado = () => { grab = null; quiere = false; v?.pause(); e.width = e.height = 0; if (v) estado('listo'); };
    grab = {
      pinta(l, q) { g.drawImage(l, 0, 0); cajas(g, q, { e: 1 / k, k }); if (!r) { r = new MediaRecorder(e.captureStream(30), { mimeType: TIPO, videoBitsPerSecond: 8e6 }); r.ondataavailable = x => x.data.size && partes.push(x.data); r.onerror = () => grab?.cancela(); r.onstop = () => { if (tira) return; const t = TIPO.split(';')[0]; grabado = new File(partes, `${nombre()} - con cajas.${t.includes('mp4') ? 'mp4' : 'webm'}`, { type: t }); acabado(); if (!chica) entrega(grabado); }; r.start(1000); quiere = true; anda(); } },
      detente(si) { if (r?.state === (si ? 'recording' : 'paused')) si ? r.pause() : r.resume(); },
      termina() { setTimeout(() => r?.state !== 'inactive' && r?.stop(), 120); },      // un instante más para que entre el último cuadro
      cancela() { tira = true; if (r && r.state !== 'inactive') r.stop(); acabado(); },
    };
    estado('listo'); irA(0, false, true);
  }

  // ---------- alrededor
  function grande(si) { if (si === mesa.classList.contains('grande')) return; mesa.classList.toggle('grande', si); botonGrande(); requestAnimationFrame(() => { dibuja(); grafica(); }); }
  function botonGrande() { const si = mesa.classList.contains('grande'); bGrande.innerHTML = icono(si ? D.chico : D.grande); bGrande.ariaLabel = bGrande.title = si ? 'Regresar al tamaño normal' : 'Ver en grande'; }
  async function luzPrendida() {      // que la pantalla del teléfono no se apague a la mitad del análisis
    const si = (modo === 'analizando' || !!grab) && !document.hidden; if (!si) { luz?.release().catch(() => 0); luz = null; } else if (!luz) { const l = luz = await navigator.wakeLock?.request('screen').catch(() => null); l?.addEventListener('release', () => { if (luz === l) luz = null; }); }
  }
  document.addEventListener('visibilitychange', () => { if (!v) return; if (document.hidden) { v.pause(); grab?.detente(true); } else { grab?.detente(false); anda(); luzPrendida(); } }, S);
  addEventListener('keydown', e => { if (!v || e.target.matches('input,textarea,select') || e.ctrlKey || e.metaKey || e.altKey) return; const en = mesa.classList.contains('grande'); if (e.key === 'Escape' && en) grande(false); else if (e.key === 'g') grande(!en); else if (e.key === ' ' && !e.target.closest('button,a,summary')) { e.preventDefault(); alterna(); } }, S);
  const trae = e => [...e.dataTransfer?.types || []].includes('Files'); let sobre = 0;      // se suelta en cualquier parte de la vista
  addEventListener('dragover', e => { if (!trae(e)) return; e.preventDefault(); raiz.classList.add('encima'); clearTimeout(sobre); sobre = setTimeout(() => raiz.classList.remove('encima'), 200); }, S);
  addEventListener('drop', e => { if (!trae(e)) return; e.preventDefault(); const f = e.dataTransfer.files[0]; if (f) abre(f); }, S);
  const ro = new ResizeObserver(() => { dibuja(); grafica(); }); ro.observe(marco); ro.observe(linea);
  botonGrande(); el.append(raiz); estado('vacio');
  fin = () => { cierra(); luzPrendida(); luz?.release().catch(() => 0); clearTimeout(sobre); ac.abort(); ro.disconnect(); raiz.remove(); reinicia(); };
}
