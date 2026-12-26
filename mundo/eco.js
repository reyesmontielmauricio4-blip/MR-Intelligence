// El ecosistema MR: rutas, barra, inicio y las secciones Mis cámaras, Drones y El modelo. El globo es mundo.js, el video es video.js y la IA es motor.js.
const LIGERA = 'ligera' in document.documentElement.dataset, quieto = matchMedia('(prefers-reduced-motion:reduce)').matches;
const $ = (s, e = document) => e.querySelector(s), num = n => Number(n).toLocaleString('es-MX'), espera = ms => new Promise(r => setTimeout(r, ms));
const limpio = s => (s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
function nodo(t, a = {}, ...h) { const e = document.createElement(t); for (const k in a) if (a[k] != null) k in e ? e[k] = a[k] : e.setAttribute(k, a[k]); e.append(...h.flat().filter(x => x != null && x !== false)); return e; }
const icono = d => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); s.innerHTML = d[0] === '#' ? `<use href="${d}"/>` : `<path d="${d}"/>`; return s; };
const ATRAS = 'M14.5 5.5 8 12l6.5 6.5', MAS = 'M12 5v14M5 12h14', LUPA = 'M4 9.5a11.5 11.5 0 0 1 16 0M7 13a7 7 0 0 1 10 0M10 16.4a2.8 2.8 0 0 1 4 0M12 19.2v.1', LIGA = 'M10 14a4 4 0 0 0 5.7 0l3-3A4 4 0 0 0 13 5.3l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3A4 4 0 0 0 11 18.7l1-1', MARCA = 'M4 5h16v14H4zM4 10h16M8 14.5h5';
const cruz = f => nodo('button', { className: 'x', textContent: '×', ariaLabel: 'Cerrar', onclick: f });
const bot = (texto, f, clase = '') => nodo('button', { type: 'button', className: `bot ${clase}`, onclick: f }, texto);
const nota = (t, falla) => nodo('p', { className: `nota${falla ? ' falla' : ''}`, role: falla ? 'alert' : null, textContent: t });

// ---------- servidor de la PC. Nunca se le enseña al usuario un error crudo
async function api(ruta, metodo = 'GET', cuerpo, signal) {
  let r; const h = metodo === 'GET' ? {} : { 'X-MR': '1' }; if (cuerpo) h['Content-Type'] = 'application/json';
  try { r = await fetch('api/' + ruta, { method: metodo, headers: h, body: cuerpo && JSON.stringify(cuerpo), signal }); } catch (e) { if (e.name === 'AbortError') throw e; throw new Error('No hay conexión con la PC. Revisa que MR siga abierto en ella.'); }
  if (r.status === 401) { location.href = '/entrar'; await new Promise(() => 0); }
  const d = await r.json().catch(() => null); if (r.ok) return d || {};
  throw Object.assign(new Error(d?.error || (r.status === 404 ? 'La PC todavía no tiene esta función. Actualiza MR en ella y vuelve a abrirlo.' : 'La PC no pudo hacerlo. Intenta otra vez.')), { status: r.status });
}
const cache = {}, trae = f => cache[f] ??= fetch(f).then(r => { if (!r.ok) throw 0; return r.json(); }).catch(() => { delete cache[f]; return null; });
const conMR = new Promise(r => { const t = setInterval(() => window.MR && (clearInterval(t), r(window.MR)), 120); });
const lista = async () => { const d = await api('propias'); return Array.isArray(d) ? d : d.camaras || []; };

// ---------- rutas: #sección o #sección/algo. Lo de adentro (una cámara, conectar) también es una ruta, para que "atrás" lo cierre
const TITULO = { inicio: 'MR Technologies', mundo: 'Mundo', video: 'Analizar video', camaras: 'Mis cámaras', drones: 'Drones', modelo: 'El modelo' };
const VISTAS = { camaras: () => propias('camara'), drones: () => propias('dron'), modelo: () => elModelo, video: () => import('./video.js') };
let actual = null, vista = null, turno = 0, profundo = 0;
const ruta = () => { const [v, ...s] = location.hash.slice(1).split('/'); return [v in TITULO ? v : 'inicio', s.map(decodeURIComponent).join('/')]; };
const sube = () => profundo ? history.back() : location.replace('#' + ruta()[0]);      // cerrar algo es regresar, si se llegó desde la app
async function va() {
  const [v, s] = ruta(); if (v === actual) { profundo = s ? 1 : 0; vista?.cambia?.(s); return; }
  const yo = ++turno, antes = actual, el = $('#vista'); actual = v; profundo = 0; try { vista?.sale?.(); } catch (e) { console.warn(e); } vista = null; el.replaceChildren(); el.scrollTop = 0; document.querySelectorAll('dialog[open]').forEach(d => d.close());
  document.body.dataset.vista = v; document.title = v === 'inicio' ? TITULO.inicio : `${TITULO[v]}, MR Technologies`; marca(v);
  conMR.then(m => { if (yo === turno) m.pausa?.(v !== 'mundo' && v !== 'inicio'); });      // en el inicio el globo se ve de fondo, así que sigue girando
  if (v === 'inicio') { calma(antes === 'mundo'); return datosInicio(); } if (v === 'mundo') return;
  let m; try { m = await VISTAS[v](); if (yo !== turno) return; vista = m; await m.monta(el, s); if (yo === turno && antes) $('h1', el)?.focus?.({ preventScroll: true }); }
  catch (e) { console.warn(e); if (yo === turno) el.replaceChildren(nodo('div', { className: 'hoja' }, nodo('h1', { textContent: TITULO[v] }), nodo('div', { className: 'vacia', style: 'margin-top:24px' }, nodo('h3', { textContent: 'Esta sección no abrió' }), nodo('p', { textContent: 'Puede ser la conexión. Lo demás de MR sigue funcionando.' }), nodo('div', { className: 'fila' }, bot('Intentar otra vez', () => location.reload(), 'claro'), nodo('a', { className: 'bot', href: '#inicio', textContent: 'Ir al inicio' }))))); }
}
function marca(v) {
  for (const a of document.querySelectorAll('#barra a')) a.hash === '#' + v ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current');
  const a = $('#barra [aria-current]:not(.logo)'), m = $('.marcaSitio') || $('#barra').appendChild(nodo('i', { className: 'marcaSitio' })); m.hidden = !a; if (!a) return;
  const pie = innerWidth <= 760; m.style.transform = pie ? `translate(${a.offsetLeft + a.offsetWidth / 2 - 13}px,0)` : `translate(0,${a.offsetTop + a.offsetHeight / 2 - 13}px)`;
}
addEventListener('hashchange', va); addEventListener('resize', () => actual && marca(actual));

// ---------- inicio: cada dato sale de la app; si todavía no llega, el lugar queda vacío
// el globo de fondo gira despacio aunque el usuario lo haya dejado quieto o acercado; si mundo.js ya lo está girando, aquí no se mueve
async function calma(vuelve) {
  const { mapa } = await conMR; if (vuelve) $('#casa').click(); if (quieto) return; let x = null, t = 0;
  const f = h => { if (actual !== 'inicio') return; const c = mapa.getCenter(); if (x === c.lng && !mapa.isMoving() && !document.hidden) mapa.jumpTo({ center: [c.lng + Math.min(60, h - t) * .0022, c.lat] }); x = mapa.getCenter().lng; t = h; requestAnimationFrame(f); }; requestAnimationFrame(f);
}
async function datosInicio() {
  const pon = (k, ...h) => $(`[data-dato=${k}]`).replaceChildren(...h);
  pon('video', 'Nada se sube', nodo('i', { textContent: ' a internet' })); trae('modelo.json').then(m => m && pon('modelo', versionDe(m)));
  conMR.then(async m => { while (!m.G.res) await espera(200); const n = m.G.res.abren || m.G.res.total; if (n) pon('mundo', nodo('strong', { textContent: num(n) }), m.G.res.abren ? 'cámaras comprobadas' : 'cámaras'); });
  if (LIGERA) { pon('camaras', 'Se conectan en tu PC'); pon('drones', 'Se recibe en tu PC'); $('.mayor b').nextSibling.data = 'Cámaras públicas en vivo y barcos sobre un globo.'; return; }
  lista().then(L => { const n = L.filter(x => x.tipo !== 'dron').length; pon('camaras', !n ? 'Ninguna conectada todavía' : n === 1 ? '1 conectada' : `${n} conectadas`); }).catch(() => 0);
  api('drones').then(d => pon('drones', { 'en vivo': 'Recibiendo video ahora', esperando: 'Esperando el video de tu dron' }[d.estado] || 'Recepción apagada')).catch(() => 0);
}

// ---------- una cámara en grande con la IA encima. Los cuadros se toman del mismo <img> del video
const estado = e => nodo('span', { className: 'est', 'data-e': e, textContent: { 'en vivo': 'En vivo', conectando: 'Conectando', 'sin señal': 'Sin señal', esperando: 'Esperando video', apagado: 'Apagado' }[e] || e || '' });
const medida = (c, corta) => [c.ancho && c.alto && `${c.ancho} x ${c.alto}`, !corta && c.fps && `${Math.round(c.fps)} cuadros por segundo`].filter(Boolean).join(', ');
function visor(id, nombre) {
  let vive = true, conIA = true, ms = 0, M = null, viva = false, caidas = 0, trazo = 0, sinLeer = 0, pedido = 0, pidiendo = false, va = '', img = null;
  const lienzo = nodo('canvas'), q = nodo('span', { className: 'cuenta' }), aviso = nodo('p', { textContent: 'Pidiendo el video…' }), v = nodo('div', { className: 'vista cuadroVivo espera' }, aviso, lienzo, q), g = lienzo.getContext('2d');
  // si el navegador no deja leer el video del <img>, se le pide a la PC la foto de ese momento
  const cuadro = async () => { if (sinLeer < 3) try { return await createImageBitmap(img); } catch { sinLeer++; } return createImageBitmap(await (await fetch(`api/propias/${encodeURIComponent(id)}/foto?t=${Date.now()}`)).blob()); };
  const borra = () => g.clearRect(0, 0, lienzo.width, lienzo.height), dice = x => { aviso.hidden = !x; aviso.textContent = x || ''; };
  const suelta = i => { if (!i) return; i.onerror = null; i.src = 'data:,'; i.remove(); };      // sin vaciar el src, el navegador sigue bajando el video
  async function pide() {      // cada intento es una imagen nueva: la anterior se queda, apagada, hasta que llega video de verdad
    const yo = ++pedido, i = nodo('img', { alt: `Video en vivo de ${nombre}` }); pidiendo = true; i.src = `api/propias/${encodeURIComponent(id)}/video?t=${Date.now()}`;
    i.onerror = async () => { suelta(i); if (!vive || yo !== pedido) return; viva = false; v.classList.remove('espera'); v.classList.add('sin'); borra(); q.textContent = ''; if (va !== 'sin señal') dice('El video no llega. Intentando otra vez…'); await espera(3000); if (vive && yo === pedido) pide(); };
    while (vive && yo === pedido && !i.naturalWidth) await espera(120); if (!vive || yo !== pedido) return suelta(i);      // no se espera al evento load: con un video así no es de fiar
    pidiendo = false; suelta(img); img = i; v.insertBefore(i, lienzo); viva = true; dice(''); v.classList.remove('espera', 'sin'); v.style.aspectRatio = `${i.naturalWidth}/${i.naturalHeight}`;
  }
  function pinta(m, copia) {
    const k = devicePixelRatio || 1, w = v.clientWidth, h = v.clientHeight; if (lienzo.width !== Math.round(w * k) || lienzo.height !== Math.round(h * k)) { lienzo.width = Math.round(w * k); lienzo.height = Math.round(h * k); }
    const e = Math.min(w / m.W, h / m.H), x = (w - m.W * e) / 2, y = (h - m.H * e) / 2; const t0 = performance.now(), yo = ++trazo;
    const f = () => { borra(); if (copia) g.drawImage(copia, x * k, y * k, m.W * e * k, m.H * e * k); q.textContent = M.frase(M.cajas(g, m, { x, y, e, k, foto: false })); }; f();
    if (!copia) requestAnimationFrame(function mas() { if (yo !== trazo || !vive || !conIA || !viva) return; f(); if (performance.now() - t0 < 300) requestAnimationFrame(mas); });      // con la IA lenta, una caja nueva termina de aparecer sin esperar al siguiente cuadro
  }
  (async () => {
    pide(); while (vive && !viva) await espera(120); if (!vive) return;
    try { q.textContent = 'Abriendo la IA de MR…'; M = await import('./motor.js'); await M.prendeIA(); if (!vive) return; M.reinicia(); q.textContent = ''; } catch (e) { console.warn(e); M = null; q.textContent = 'La IA no abrió aquí; el video sí se ve'; return; }
    while (vive) {      // si la IA va rápida se enseña el mismo cuadro que midió; si va lenta, el video corre y las cajas van encima (igual que en mundo.js)
      if (!conIA || document.hidden || !viva) { await espera(150); continue; }
      let copia = null; try { const a = await cuadro(); copia = ms && ms < 130 ? await createImageBitmap(a) : null; const m = await M.mira(a, false); if (m) { ms = ms ? .8 * ms + .2 * m.ms : m.ms; if (vive && conIA && viva) pinta(m, copia); } else if (!M.IA.lista) { if (caidas++ > 2) { q.textContent = 'La IA se detuvo; el video sigue'; borra(); return; } await M.prendeIA(); } await espera(m ? Math.max(0, 70 - m.ms) : 60); } catch { await espera(300); } copia?.close();
    }
  })();
  return { v, ia(si) { conIA = si; if (!si) { borra(); q.textContent = ''; } }, estado(e, porque) {      // la última imagen no se enseña como si fuera de ahora
      va = e; if (e === 'en vivo') { if (!viva && !pidiendo) pide(); return; } if (e !== 'sin señal' && !viva) return;
      viva = false; if (!pidiendo) pide();      // la PC solo abre la cámara mientras alguien la pide
      v.classList.add('sin'); borra(); q.textContent = ''; dice((e === 'sin señal' && porque) || { 'sin señal': 'Sin señal. Revisa que esté prendida y en la misma red; el video vuelve solo.', esperando: 'El dron dejó de mandar video. Vuelve solo cuando transmita otra vez.' }[e] || 'El video se cortó. Conectando otra vez…');
    },
    cierra() { vive = false; suelta(img); } };
}

// ---------- Mis cámaras y Drones comparten lista, visor y ventana para conectar
function propias(tipo) {
  const dron = tipo === 'dron', sec = dron ? 'drones' : 'camaras'; let el, C = null, falla = '', reloj = 0, ver = null, ventana = null, nueva = null, D = null, vive = false, sub = '';
  const casillas = new Map(), mio = c => (c.tipo === 'dron') === dron && c.id !== D?.id;
  async function refresca() {
    if (LIGERA) return; let antes = JSON.stringify([C, D, falla]); try { [C, D] = await Promise.all([lista(), dron ? api('drones') : null]); falla = ''; } catch (e) { falla = e.message; }
    if (vive && antes !== JSON.stringify([C, D, falla])) pinta();
  }
  function pinta() {
    if (ver) { const c = busca(ver.id); if (c) { ver.cabeza(c); ver.visor?.estado(c.estado, c.error); } return; } const z = $('.zona', el); if (z) z.replaceChildren(...contenido());
  }
  const busca = id => { const c = C?.find(c => String(c.id) === id), rtmp = D?.id != null && String(D.id) === id; return rtmp ? { id: D.id, nombre: 'Mi dron', tipo: 'dron', ...c, estado: D.estado, rtmp } : c; };

  // La foto se vuelve a pedir en cuanto llega la anterior: con video en cada una, cinco cámaras tapan todas las conexiones del navegador.
  // La PC solo abre una cámara mientras alguien la pide, así que a la que está sin señal también se le sigue preguntando, más despacio.
  function casilla(c) {
    let k = casillas.get(c.id); if (!k) {
      const t = nodo('span', { className: 'tele' }), pie = nodo('span'), a = nodo('a', { href: `#${sec}/${encodeURIComponent(c.id)}` }, t, pie); k = { li: nodo('li', {}, a), t, pie, a }; casillas.set(c.id, k);
      (async () => { await espera(0); while (vive && casillas.get(c.id) === k) { const r = k.li.getBoundingClientRect(); if (!k.li.isConnected || document.hidden || r.bottom < -200 || r.top > innerHeight + 200) { await espera(500); continue; }
        const i = nodo('img', { src: `api/propias/${encodeURIComponent(c.id)}/foto?t=${Date.now()}`, alt: '' }); try { await i.decode(); $('img', t)?.remove(); $('em', t)?.remove(); t.prepend(i); k.ya = true; await espera(900); } catch { await espera(k.estado === 'sin señal' ? 5000 : 2000); } } })();
    }
    k.estado = c.estado; k.t.classList.toggle('sin', c.estado === 'sin señal'); $('em', k.t)?.remove(); if (c.estado === 'sin señal' || !k.ya) k.t.append(nodo('em', { textContent: c.estado === 'sin señal' ? 'Sin señal' : 'Conectando con la cámara…' }));
    k.pie.replaceChildren(nodo('b', { textContent: c.nombre }), estado(c.estado), nodo('small', { textContent: [c.lugar, medida(c, true)].filter(Boolean).join(', ') })); if (nueva === c.id) { nueva = null; k.a.classList.add('nueva'); setTimeout(() => k.li.scrollIntoView({ block: 'center', behavior: quieto ? 'auto' : 'smooth' }), 60); } return k.li;
  }
  function contenido() {
    if (falla && !C) return [nodo('div', { className: 'vacia' }, nodo('h3', { textContent: dron ? 'No se pudo revisar tus drones' : 'No se pudieron cargar tus cámaras' }), nodo('p', { textContent: falla }), bot('Intentar otra vez', refresca))];
    if (!C) return [nodo('p', { className: 'sub', textContent: 'Cargando…' })]; const L = C.filter(mio), t = falla ? [nota(falla, true)] : [];
    if (L.length) return [...t, nodo('ul', { className: 'camaras' }, L.map(casilla))];
    return dron ? [...t, nodo('p', { className: 'sub', textContent: 'Todavía no agregas ninguno.' })] : [...t, nodo('div', { className: 'vacia' }, nodo('h3', { textContent: 'Todavía no conectas ninguna cámara' }), nodo('p', { textContent: 'Si ya está en tu Wi-Fi, MR la busca por ti. Solo necesitas el usuario y la clave de la cámara.' }), nodo('a', { className: 'bot claro', href: '#camaras/conectar', textContent: 'Conectar cámara' }))];
  }

  // ---------- drones: recibir el video que manda el control o la app
  let cambiando = false;
  function recibe() {
    const z = nodo('section', { className: 'recibe' }), dibuja = () => {
      if (!D) return z.replaceChildren(nodo('p', { style: 'margin:0', textContent: falla || 'Cargando…' }));
      if (!D.puede) return z.replaceChildren(nodo('h3', { textContent: 'Esta PC todavía no puede recibir video en vivo de un dron' }), nodo('p', { style: 'margin:0', textContent: `${D.error || 'Le falta el programa que recibe el video.'} Mientras tanto puedes agregar un dron que publique una dirección RTSP, o analizar un video que ya grabaste.` }), nodo('div', { className: 'fila' }, nodo('a', { className: 'bot', href: '#drones/conectar', textContent: 'Agregar por dirección' }), nodo('a', { className: 'bot', href: '#video', textContent: 'Analizar un video' })));
      const i = nodo('input', { type: 'checkbox', checked: D.activo, disabled: cambiando, onchange: async () => { cambiando = true; i.disabled = true; let m = ''; try { await api('drones', 'POST', { activo: i.checked }); D = await api('drones'); } catch (e) { m = e.message; } cambiando = false; dibuja(); if (m) z.append(nota(m, true)); } });
      const partes = [nodo('label', { className: 'interruptor' }, 'Recibir video de mi dron', i), nodo('p', { textContent: D.activo ? 'La PC está lista. Falta que tu dron mande el video a esta dirección.' : 'Al prenderlo, la PC te da una dirección para escribir en la app de tu dron.' })];
      if (D.activo && D.direccion) {
        const b = bot('Copiar', async () => { let si = true; try { await navigator.clipboard.writeText(D.direccion); } catch { getSelection().selectAllChildren($('code', z)); si = document.execCommand('copy'); } b.textContent = si ? 'Copiada' : 'Selecciónala y cópiala'; setTimeout(() => b.textContent = 'Copiar', 2200); });
        partes.push(nodo('div', { className: 'direccion' }, nodo('code', { textContent: D.direccion }), b), nodo('ol', { className: 'pasos', style: 'margin:0' }, ['Conecta el control o el celular del dron al mismo Wi-Fi que esta PC.', 'En la app del dron busca transmisión en vivo y elige RTMP.', 'Pega la dirección completa y empieza a transmitir.'].map(x => nodo('li', { textContent: x }))), nodo('p', { className: 'sub', style: 'margin:0', textContent: 'La dirección lleva una clave tuya: no la publiques.' }));
        partes.push(D.estado === 'en vivo' && D.id != null ? nodo('div', { className: 'fila' }, estado('en vivo'), nodo('a', { className: 'bot claro empuja', href: `#drones/${encodeURIComponent(D.id)}`, textContent: 'Ver el video' })) : nodo('div', { className: 'fila' }, estado(D.estado || 'esperando')));
      } z.replaceChildren(...partes);
    }; let vio = ''; z.revisa = () => { const k = JSON.stringify([D, falla]); if (k !== vio && !cambiando) { vio = k; dibuja(); } }; z.revisa(); return z;
  }

  // ---------- pantallas
  function portada() {
    ver?.visor?.cierra(); ver = null; const z = nodo('div', { className: 'zona' }), h = nodo('div', { className: 'hoja' }); el.replaceChildren(h);
    h.append(nodo('div', { className: 'cabeza' }, nodo('div', {}, nodo('h1', { tabIndex: -1, textContent: TITULO[sec] }), nodo('p', { className: 'sub', textContent: dron ? 'MR recibe el video de tu dron, lo enseña en vivo y le pone la IA encima. Solo recibe el video: no lo pilotea ni le manda órdenes.' : 'Las cámaras de tu casa o negocio, con la IA contando encima. Solo las ves tú: no salen en el mapa ni a internet.' })), !LIGERA && !dron && nodo('a', { className: 'bot claro', href: '#camaras/conectar' }, icono(MAS), 'Conectar cámara')));
    if (LIGERA) h.append(enPC(dron)); else if (dron) { const r = recibe(); h.append(r, nodo('div', { className: 'cabeza', style: 'margin:44px 0 16px' }, nodo('div', {}, nodo('h2', { style: 'margin:0', textContent: 'Drones con dirección propia' }), nodo('p', { className: 'sub', textContent: 'Algunos drones y controles publican su video en una dirección RTSP.' })), nodo('a', { className: 'bot', href: '#drones/conectar' }, icono(MAS), 'Agregar dron')), z); recibo = r; } else h.append(z);
    if (!LIGERA) z.append(...contenido()); const guia = nodo('div'); h.append(guia); laGuia(tipo).then(g => guia.replaceChildren(...g));
  }
  let recibo = null; { const p = pinta; pinta = () => { recibo?.isConnected && recibo.revisa(); p(); }; }
  function grande(id) {
    const c = busca(id); if (!c) { if (!C) return refresca().then(() => vive && sub === id && (busca(id) ? grande(id) : location.replace('#' + sec))); return location.replace('#' + sec); }
    ver?.visor?.cierra(); const h1 = nodo('h1', { tabIndex: -1 }), e = nodo('span'), s = nodo('p', { className: 'sub', style: 'margin-top:2px' }), vis = visor(c.id, c.nombre), i = nodo('input', { type: 'checkbox', checked: true, onchange: () => vis.ia(i.checked) });
    ver = { id, visor: vis, cabeza(c) { h1.textContent = c.nombre; e.replaceChildren(estado(c.estado)); s.textContent = [c.lugar, medida(c)].filter(Boolean).join(', '); s.hidden = !s.textContent; } }; ver.cabeza(c); vis.estado(c.estado, c.error);
    el.replaceChildren(nodo('div', { className: 'hoja' }, nodo('a', { className: 'volver', href: '#' + sec, onclick: ev => { ev.preventDefault(); sube(); } }, icono(ATRAS), TITULO[sec]), nodo('div', { className: 'visor' }, nodo('div', { className: 'cabeza' }, nodo('div', {}, h1, s), e), vis.v,
      nodo('div', { className: 'fila' }, nodo('label', { className: 'interruptor' }, i, 'Cajas y conteo de la IA'), nodo('span', { className: 'empuja' }), vis.v.requestFullscreen && bot('Pantalla completa', () => vis.v.requestFullscreen().catch(() => 0)), C?.some(x => x.id === c.id) && bot('Cambiar nombre', () => renombra(busca(id))), !c.rtmp && bot('Quitar', () => quita(busca(id)), 'quita'))))); el.scrollTop = 0;
  }

  // ---------- ventanas
  function abre(titulo, alCerrar) {
    const h = nodo('h2', { textContent: titulo, tabIndex: -1 }), c = nodo('div', { className: 'cuerpo' }), hd = nodo('header', {}, h, cruz(() => alCerrar())), d = nodo('dialog', { className: 'ventana', ariaLabel: titulo }, hd, c); let mia = false; d.oncancel = e => { e.preventDefault(); alCerrar(); }; d.onclose = () => { d.remove(); if (!mia) alCerrar(); }; document.body.append(d); d.showModal();      // con dos Esc seguidos Chrome la cierra sin preguntar
    return { d, paso(t, atras, ...hijos) { h.textContent = t; d.ariaLabel = t; $('.atras', hd)?.remove(); if (atras) hd.prepend(nodo('button', { className: 'atras', ariaLabel: 'Atrás', onclick: atras }, icono(ATRAS))); c.replaceChildren(...hijos.filter(Boolean)); c.scrollTop = 0; (c.querySelector('[autofocus]') || h).focus(); }, c, cierra() { mia = true; d.close(); } };
  }
  function renombra(c) {
    const w = abre('Cambiar nombre', () => w.cierra()), n = nodo('input', { value: c.nombre, maxLength: 40, required: true, autofocus: true }), b = nodo('button', { className: 'bot claro', textContent: 'Guardar' });
    w.paso('Cambiar nombre', null, nodo('form', { style: 'display:grid;gap:16px', onsubmit: async e => { e.preventDefault(); $('.falla', w.c)?.remove(); b.disabled = true; try { await api(`propias/${encodeURIComponent(c.id)}`, 'PATCH', { nombre: n.value.trim() }); w.cierra(); refresca(); } catch (x) { b.disabled = false; e.target.prepend(nota(x.message, true)); } } }, nodo('label', { className: 'campo' }, nodo('span', { textContent: 'Nombre' }), n), nodo('div', { className: 'fila' }, b, bot('Cancelar', () => w.cierra())))); n.select();
  }
  function quita(c) {
    const w = abre('Quitar', () => w.cierra()), b = bot(`Quitar ${dron ? 'dron' : 'cámara'}`, async () => { b.disabled = true; $('.falla', w.c)?.remove(); try { await api(`propias/${encodeURIComponent(c.id)}`, 'DELETE'); w.cierra(); C = C.filter(x => x.id !== c.id); casillas.delete(c.id); sube(); refresca(); } catch (x) { b.disabled = false; w.c.prepend(nota(x.message, true)); } }, 'quita');
    w.paso(`¿Quitar "${c.nombre}"?`, null, nodo('p', { textContent: `MR deja de verla y borra su usuario y su clave de esta PC. ${dron ? 'Al dron' : 'A la cámara'} no le pasa nada, y la puedes volver a conectar cuando quieras.` }), nodo('div', { className: 'fila' }, b, bot('Cancelar', () => w.cierra())));
  }

  // ---------- conectar: elegir cómo, usuario y clave, prueba, guardar
  function conecta() {
    let corta = null, sigue = true, marcas = null; const w = abre('Conectar cámara', () => sube()); ventana = { cierra() { sigue = false; corta?.abort(); w.cierra(); ventana = null; } };
    const lasMarcas = async () => marcas ??= await api('marcas').then(d => Array.isArray(d) ? d : d.marcas || []).catch(() => []);
    const vias = () => w.paso('Conectar cámara', null,
      via('Buscar en mi Wi-Fi', 'MR revisa tu red y te enseña las cámaras que encuentre.', LUPA, buscar, 'claro'), via('Elegir la marca', 'Si sabes la marca y la dirección IP de la cámara.', MARCA, porMarca), via('Escribir la dirección', 'Una dirección rtsp:// o http:// que ya tengas.', LIGA, () => porDireccion(vias)));
    const via = (t, s, d, f, c = '') => nodo('button', { className: `via ${c}`, onclick: f }, icono(d), nodo('b', { textContent: t }), nodo('span', { textContent: s }));

    async function buscar() {
      const barra = nodo('i', { style: 'transform:scaleX(0)' }), txt = nodo('p', { textContent: 'Empezando…', role: 'status' }), ul = nodo('ul', { className: 'halladas' }), fin = nodo('div', { style: 'display:grid;gap:12px' }), yo = buscar.n = (buscar.n || 0) + 1; let vistas = '';
      w.paso('Buscar en mi Wi-Fi', () => { buscar.n++; vias(); }, nodo('div', { className: 'avance' }, barra), txt, ul, fin);
      try {
        await api('propias/buscar', 'POST', {});
        for (; ;) {
          const b = await api('propias/buscar'); if (!sigue || yo !== buscar.n) return; const H = b.halladas || [], listo = b.estado === 'listo'; barra.style.transform = `scaleX(${listo ? 1 : Math.max(.02, b.avance || 0)})`;
          const k = JSON.stringify(H); if (k !== vistas) { vistas = k; ul.replaceChildren(...H.map(hallada)); }
          txt.textContent = !listo ? `Buscando cámaras en tu red, ${Math.round((b.avance || 0) * 100)} %` : H.length ? `${H.length === 1 ? 'Encontré 1 cámara' : `Encontré ${H.length} cámaras`}. Elige cuál conectar.` : b.error || 'No encontré cámaras en esta red.';
          if (listo) { barra.parentNode.remove(); fin.replaceChildren(...(H.length ? [] : [nodo('ul', { className: 'pasos', style: 'margin:0;color:var(--bajo)' }, ['Revisa que la cámara esté prendida y en el mismo Wi-Fi que esta PC.', 'Las redes de invitados suelen separar los aparatos.', 'Muchas cámaras de batería o de nube no dejan que otro programa las vea.'].map(t => nodo('li', { textContent: t })))]), nodo('div', { className: 'fila' }, bot('Buscar otra vez', buscar), bot('Escribir la dirección', () => porDireccion(vias)))); return; }
          await espera(700); if (!sigue || yo !== buscar.n) return;
        }
      } catch (e) { if (sigue && yo === buscar.n) { txt.remove(); fin.replaceChildren(nota(e.message, true), nodo('div', { className: 'fila' }, bot('Buscar otra vez', buscar), bot('Escribir la dirección', () => porDireccion(vias)))); } }
    }
    const nombreDe = h => h.nombre || [h.marca, h.modelo].filter(Boolean).join(' ') || 'Cámara sin nombre';
    const hallada = h => { const m = [h.marca, h.modelo].filter(Boolean).join(' '); return nodo('li', {}, nodo('button', { disabled: !!h.ya, onclick: () => { buscar.n++; credenciales({ ip: h.ip, marca: h.marca || undefined }, nombreDe(h), !h.onvif && !h.marca, buscar); } }, nodo('span', {}, nodo('b', { textContent: nombreDe(h) }), nodo('small', { textContent: [m !== nombreDe(h) && m, h.ip].filter(Boolean).join(', ') })), nodo('i', { textContent: h.ya ? 'Ya conectada' : 'Elegir' }))); };

    const campo = (t, i, ayuda) => nodo('label', { className: 'campo' }, nodo('span', { textContent: t }), i, ayuda && nodo('small', { textContent: ayuda }));
    const selMarca = async v => { const L = await lasMarcas(); return nodo('select', { name: 'marca' }, nodo('option', { value: '', textContent: 'No sé o no está en la lista' }), L.map(m => nodo('option', { value: m.id, textContent: m.nombre, selected: m.id === v }))); };
    const usuario = v => nodo('input', { name: 'usuario', value: v || '', autocomplete: 'off', autocapitalize: 'none', spellcheck: false }), clave = v => { const i = nodo('input', { name: 'clave', type: 'password', value: v || '', autocomplete: 'off' }), b = nodo('button', { type: 'button', textContent: 'Ver', onclick: () => { i.type = i.type === 'password' ? 'text' : 'password'; b.textContent = i.type === 'password' ? 'Ver' : 'Ocultar'; } }); return nodo('span', { className: 'conojo' }, i, b); };
    async function porMarca() {
      const s = await selMarca(), nube = async () => (await lasMarcas()).find(m => m.id === s.value)?.nube; if (!sigue) return; s.required = true; s.options[0].textContent = 'Elige la marca'; const pasos = nodo('div'); s.onchange = async () => { const p = await pasosDe(tipo, s.selectedOptions[0].textContent); pasos.replaceChildren(...(p.length ? p : await nube() ? [nota('Estas cámaras solo mandan su video a la nube de su marca: no se pueden conectar aquí. Hace falta una con RTSP u ONVIF.')] : [])); };
      formulario('Elegir la marca', vias, [campo('Marca', s), pasos, campo('Dirección IP de la cámara', nodo('input', { name: 'ip', required: true, inputMode: 'decimal', placeholder: '192.168.1.50', pattern: '\\s*\\d{1,3}(\\.\\d{1,3}){3}\\s*', title: 'Cuatro números separados por puntos' }), 'La ves en la app de la cámara, en información del dispositivo, o en tu módem.')], f => ({ marca: f.get('marca'), ip: f.get('ip').trim() }), () => s.selectedOptions[0].textContent);
    }
    function porDireccion(atras) {
      const u = nodo('input', { name: 'url', required: true, autofocus: true, inputMode: 'url', autocapitalize: 'none', spellcheck: false, placeholder: 'rtsp://192.168.1.50:554/stream1', pattern: '\\s*(rtsps?|https?)://.+', title: 'Empieza con rtsp:// o http://' });
      const F = formulario(dron ? 'Agregar dron por dirección' : 'Escribir la dirección', atras, [campo('Dirección del video', u, dron ? 'La da la app o el control del dron, en la opción de RTSP.' : 'También sirven las que terminan en .m3u8.')], f => ({ url: f.get('url').trim() }), () => '');
      u.onchange = () => { const m = u.value.trim().match(/^(\w+:\/\/)([^/]*)@(.+)$/); if (!m) return; const [a, ...b] = m[2].split(':'), d = s => { try { return decodeURIComponent(s); } catch { return s; } }; u.value = m[1] + m[3]; F.usuario.value = d(a); F.clave.value = d(b.join(':')); };      // la clave no se queda escrita a la vista dentro de la dirección
    }
    async function credenciales(q, nombre, dudosa, atras) {
      const s = dudosa ? await selMarca() : null; if (!sigue) return; const p = await pasosDe(tipo, q.marca);
      formulario(nombre, atras, [...p, s && campo('Marca', s, 'MR no la reconoció. Si la sabes, ayuda a encontrar el video.')], f => ({ ...q, ...(s?.value && { marca: s.value }) }), () => nombre);
    }
    // la parte que todas comparten: usuario, clave y la prueba
    function formulario(titulo, atras, extra, arma, sugiere) {
      const us = usuario(), cl = clave(), b = nodo('button', { className: 'bot claro', textContent: 'Probar' }), f = nodo('form', { style: 'display:grid;gap:15px', onsubmit: async e => {
        e.preventDefault(); if (b.disabled) return; $('.falla', f)?.remove(); const d = new FormData(f), q = { tipo, ...arma(d) }; if (us.value) q.usuario = us.value.trim(); if (d.get('clave')) q.clave = d.get('clave');
        b.disabled = true; b.textContent = 'Conectando'; b.classList.add('gira'); corta = new AbortController(); const c = corta;
        try { const r = await api('propias/probar', 'POST', q, c.signal); if (sigue && f.isConnected) elige(q, r, sugiere(d), () => w.paso(titulo, atras, f)); } catch (x) { if (x.name !== 'AbortError' && f.isConnected) { $('.fila', f).before(nota(x.message, true)); } } finally { b.disabled = false; b.textContent = 'Probar'; b.classList.remove('gira'); }
      } }, ...extra.filter(Boolean), nodo('div', { className: 'dos' }, campo('Usuario', us), campo('Clave', cl)), nodo('p', { className: 'sub', style: 'margin:0;font-size:14px', textContent: dron ? 'Déjalos vacíos si tu dron no pide.' : 'Son los de la cámara, no los de tu correo. Se guardan cifrados solo en esta PC.' }), nodo('div', { className: 'fila' }, b));
      w.paso(titulo, () => { corta?.abort(); atras(); }, f); return { usuario: us, clave: $('input', cl) };
    }
    function elige(q, r, nombre, atras) {
      const O = r.opciones || [], buena = [...O].sort((a, b) => a.ancho - b.ancho).find(o => o.ancho >= 1280) || [...O].sort((a, b) => b.ancho - a.ancho)[0], n = nodo('input', { name: 'nombre', required: true, maxLength: 40, value: nombre || '', placeholder: dron ? 'Mi dron' : 'Entrada, patio, caja…' }), b = nodo('button', { className: 'bot claro', textContent: `Guardar ${dron ? 'dron' : 'cámara'}` });
      const f = nodo('form', { style: 'display:grid;gap:16px', onsubmit: async e => {
        e.preventDefault(); if (b.disabled) return; $('.falla', f)?.remove(); b.disabled = true; try { const x = await api('propias', 'POST', { ...q, nombre: n.value.trim(), opcion: new FormData(f).get('opcion') ?? O[0]?.id }); nueva = x.id; w.cierra(); sube(); refresca(); } catch (x) { b.disabled = false; $('.fila', f).before(nota(x.message, true)); }
      } }, r.muestra ? nodo('img', { className: 'muestra', src: r.muestra, alt: 'Lo que ve la cámara ahora' }) : nota('Conectó, pero no mandó una imagen de muestra.'),
        O.length > 1 && nodo('fieldset', { className: 'calidades' }, nodo('legend', { textContent: 'Calidad del video' }), O.map(o => nodo('label', {}, nodo('input', { type: 'radio', name: 'opcion', value: o.id, checked: o === buena }), nodo('span', { textContent: o.nombre || `Video ${o.id}` }), nodo('small', { textContent: medida(o) }))), nodo('p', { className: 'sub', style: 'font-size:14px', textContent: 'Con más calidad la IA alcanza a ver más lejos. Con menos, usa menos red.' })),
        O.length === 1 && medida(O[0]) && nodo('p', { textContent: `Video de ${medida(O[0])}.` }), campo('Nombre', n), nodo('div', { className: 'fila' }, b));
      w.paso('Sí conecta', atras, f);
    }
    dron ? porDireccion(null) : vias();
  }

  // ---------- lo que pide la ruta
  function cambia(s) {
    sub = s; if (s !== 'conectar') ventana?.cierra(); if (LIGERA) { if (s) location.replace('#' + sec); return; }
    if (!s || s === 'conectar') { if (ver || !$('.zona', el)) portada(); if (s) ventana || conecta(); } else if (ver?.id !== s) grande(s);
  }
  return { monta(e, s) { el = e; vive = true; portada(); cambia(s); refresca(); if (!LIGERA) reloj = setInterval(() => document.hidden || refresca(), 3000); }, cambia, sale() { vive = false; clearInterval(reloj); ventana?.cierra(); ver?.visor?.cierra(); ver = null; casillas.clear(); } };
}

// ---------- en la versión ligera no hay PC que reciba el video: se dice cómo hacerlo, sin botones que no funcionen
const enPC = dron => nodo('section', { className: 'recibe' }, nodo('h3', { style: 'font-size:18px', textContent: dron ? 'El video de un dron se recibe en tu PC' : 'Las cámaras se conectan en tu PC' }),
  nodo('p', { style: 'margin:-8px 0 0', textContent: `Una página de internet no puede entrar a tu Wi-Fi, y así debe ser. MR en la PC ${dron ? 'recibe el video y le pone la IA; en tu casa también lo ves' : 'busca tus cámaras y les pone la IA; en tu casa también las ves'} desde el celular.` }),
  nodo('ol', { className: 'pasos', style: 'margin:0' }, ['Abre MR Technologies en tu PC con Windows.', dron ? 'Entra a Drones y prende "Recibir video de mi dron".' : 'Entra a Mis cámaras y toca "Conectar cámara".', `Para ${dron ? 'verlo' : 'verlas'} en el celular, conéctalo al mismo Wi-Fi, abre en su navegador http://IP-DE-TU-PC:8450 y escribe tu PIN.`].map(t => nodo('li', { textContent: t }))));

// ---------- requisitos y marcas: salen de equipos.json
const pliegue = (titulo, lado, ...h) => nodo('details', { className: 'pliegue' }, nodo('summary', {}, typeof titulo === 'string' ? nodo('h3', { textContent: titulo }) : titulo, lado), nodo('div', {}, ...h));
const orden = (L, tipo = 'ol') => L?.length ? nodo(tipo, { className: 'pasos' }, L.map(x => nodo('li', { textContent: x }))) : null;
const fuente = f => [f].flat().filter(x => /^https?:/.test(x)).map(u => nodo('a', { href: u, target: '_blank', rel: 'noopener', textContent: new URL(u).hostname.replace(/^www\./, '') }));
const pieFuente = f => { const L = fuente(f); return L.length ? nodo('p', { className: 'sub ligas', style: 'font-size:14px' }, 'Fuente: ', L.flatMap((a, i) => i ? [', ', a] : [a])) : null; };
function tabla(filas, cols) { const F = (filas || []).filter(Boolean); if (!F.length) return nodo('p', { className: 'sub', textContent: 'Esta parte todavía no tiene datos.' });
  return nodo('div', { className: 'tabla' }, nodo('table', {}, nodo('thead', {}, nodo('tr', {}, cols.map(([, t]) => nodo('th', { scope: 'col', textContent: t })))), nodo('tbody', {}, F.map(f => nodo('tr', {}, cols.map(([k, t], i) => nodo(i ? 'td' : 'th', { 'data-t': i ? t : null, scope: i ? null : 'row', textContent: f[k] || '' }))))))); }
const REQ = [['que', 'Qué'], ['minimo', 'Mínimo'], ['recomendado', 'Recomendado'], ['por_que', 'Por qué']];
const parecida = (a, b) => { const x = limpio(a), y = limpio(b); return !!x && !!y && (x.includes(y) || y.includes(x)); };
async function pasosDe(tipo, marca) {      // dentro de la ventana de conectar: lo que hay que prender antes en la app de esa marca
  const d = (await trae('equipos.json'))?.[tipo === 'dron' ? 'drones' : 'camaras']; if (!d || !marca) return []; const si = d.si?.find(m => parecida(m.marca, marca)), no = !si && d.no?.find(m => parecida(m.marca, marca));
  return si?.pasos?.length ? [pliegue(`Antes: cómo prepararla en ${si.marca}`, null, orden(si.pasos))] : no ? [nota([no.por_que, no.alternativa].filter(Boolean).join(' '))] : [];
}
async function laGuia(tipo) {
  const dron = tipo === 'dron', E = await trae('equipos.json'), d = E?.[dron ? 'drones' : 'camaras']; if (!d) return [nodo('h2', { textContent: 'Requisitos y marcas' }), nodo('p', { className: 'sub', textContent: 'La guía no cargó. Vuelve a abrir esta sección para intentarlo.' })];
  const marcas = [...(d.si || []).map(m => ({ ...m, si: true })), ...(d.no || [])], ul = nodo('div', { className: 'marcas' }), nada = nodo('p', { className: 'sub', hidden: true }), q = nodo('input', { className: 'filtro', type: 'search', placeholder: 'Busca tu marca', ariaLabel: 'Busca tu marca' });
  const filas = marcas.map(m => { const p = pliegue(nodo('h3', { textContent: m.marca }), nodo('span', { className: `sepuede${m.si ? '' : ' no'}`, textContent: m.si ? (dron && m.como?.length < 14 ? `Sí, por ${m.como}` : 'Sí se conecta') : 'No se puede' }), m.modelos && nodo('p', { className: 'sub', style: 'margin:0', textContent: [m.modelos].flat().join(', ') }), m.si ? m.como && !(dron && m.como.length < 14) && nodo('p', { style: 'margin-top:8px', textContent: m.como }) : nodo('p', { textContent: m.por_que || '' }), !m.si && m.alternativa && nodo('p', { style: 'margin-top:8px', textContent: `Qué hacer: ${m.alternativa}` }), orden(m.pasos), m.ruta_rtsp && nodo('p', { className: 'sub', style: 'overflow-wrap:anywhere;font-size:14px', textContent: `Dirección: ${m.ruta_rtsp}` }), pieFuente(m.fuente)); p.busca = limpio([m.marca, m.modelos].flat().join(' ')); return p; });
  q.oninput = () => { const t = limpio(q.value.trim()); let n = 0; for (const f of filas) { f.hidden = !!t && !f.busca.includes(t); n += !f.hidden; } nada.hidden = !!n; nada.textContent = `"${q.value.trim()}" no está en la lista. ${dron ? 'Si su app transmite por RTMP o RTSP, sí se puede.' : 'Si tiene RTSP u ONVIF, sí se puede: búscala en tu Wi-Fi o escribe su dirección.'}`; }; ul.append(...filas);
  return [nodo('h2', { textContent: dron ? 'Qué dron sirve' : 'Qué cámara sirve' }), d.resumen && nodo('p', { className: 'sub', textContent: d.resumen }),
    nodo('div', { className: 'guia' }, pliegue(dron ? 'Requisitos del dron' : 'Requisitos de la cámara', null, tabla(d.requisitos, REQ)), E.computadora?.length ? pliegue('Requisitos de la computadora', null, tabla(E.computadora, REQ)) : null, !dron && E.telefono?.length ? pliegue('Verlas desde el celular', null, tabla(E.telefono, [['sistema', 'Sistema'], ['minimo', 'Mínimo'], ['nota', 'Nota']])) : null, d.legal?.length ? pliegue('Lo legal antes de volar', null, d.legal.map(l => nodo('div', { style: 'margin-bottom:12px' }, nodo('p', { textContent: l.texto || l }), pieFuente(l.fuente)))) : null),
    marcas.length ? nodo('h2', { textContent: 'Tu marca' }) : null, marcas.length ? nodo('p', { className: 'sub', style: 'margin-bottom:14px', textContent: `${marcas.filter(m => m.si).length} que sí se conectan, con sus pasos, y ${marcas.filter(m => !m.si).length} que no se pueden.` }) : null, marcas.length ? q : null, nada, ul,
    E.actualizado && nodo('p', { className: 'sub', style: 'font-size:14px;margin-top:18px', textContent: `Revisado el ${fecha(E.actualizado)}.` })].filter(Boolean);
}
const fecha = f => { const d = /^\d{4}-\d\d-\d\d$/.test(f) ? new Date(f + 'T12:00') : null; return d ? d.toLocaleDateString('es-MX', { day: 'numeric', month: 'long', year: 'numeric' }) : f; };

// ---------- El modelo: sale de modelo.json
const versionDe = m => { const v = m.versiones?.find(v => v.estado === 'en uso')?.nombre || ''; return v && (/^MR/.test(v) ? v : `MR ${v}`); };
const cifra = x => typeof x === 'number' ? x : parseFloat(String(x ?? '').replace(',', '.')), dice = (x, y = x) => typeof x === 'number' ? x.toLocaleString('es-MX', { minimumFractionDigits: Number.isInteger(x) && Number.isInteger(y) ? 0 : 1, maximumFractionDigits: 3 }) : String(x ?? '');
const elModelo = {
  async monta(el) {
    const h = nodo('div', { className: 'hoja modelo' }, nodo('h1', { tabIndex: -1, textContent: TITULO.modelo })); el.replaceChildren(h); const m = await trae('modelo.json'); if (!h.isConnected) return;
    if (!m) return h.append(nodo('div', { className: 'vacia', style: 'margin-top:20px' }, nodo('h3', { textContent: 'La información del modelo no cargó' }), nodo('p', { textContent: 'Revisa tu conexión y vuelve a intentarlo.' }), bot('Intentar otra vez', () => this.monta(el))));
    const v = versionDe(m), parte = (t, s, ...x) => x.some(Boolean) && h.append(nodo('section', {}, nodo('h2', { textContent: t }), s && nodo('p', { className: 'sub', textContent: s }), ...x));
    h.append(nodo('p', { className: 'sub', style: 'font-size:17px', textContent: `${v || 'MR'} mira cada cuadro de un video, encuentra personas, animales y vehículos, y los sigue mientras se mueven. Todo pasa en tus aparatos.` }));
    if (m.que_ve?.length) { const q = nodo('div', { className: 'queve' }, nodo('canvas', { ariaHidden: 'true' }), m.que_ve.map(g => nodo('div', {}, !(g.clases?.length === 1 && parecida(g.clases[0], g.grupo)) && nodo('h3', { textContent: g.grupo }), nodo('ul', {}, (g.clases || []).map(c => nodo('li', { textContent: c, 'data-g': g.grupo })))))); parte('Qué ve', 'Así las marca en el video: azul para personas y animales, amarillo para vehículos.', q); this.marcas(q); }
    parte('Cómo funciona', '', m.como_funciona?.length && nodo('ol', { className: 'como' }, m.como_funciona.map(c => nodo('li', {}, nodo('h3', { textContent: c.titulo }), nodo('p', { textContent: c.texto })))));
    parte('Qué tan bien lo hace', 'Antes y ahora, medido con el programa de PC. El detector que usa esta app en el teléfono y el navegador es más chico y ve menos.', m.medidas?.length && this.grafica(m));
    parte('En qué se equivoca', '', orden(m.limites, 'ul')); parte('Tu privacidad', '', orden(m.privacidad, 'ul'));
    parte('Versiones', '', m.versiones?.length && nodo('div', { className: 'guia' }, m.versiones.map(x => { const p = pliegue(nodo('h3', { textContent: x.nombre }), nodo('small', { textContent: [{ 'en uso': 'En uso', anterior: 'Anterior', entrenando: 'Entrenando', planeada: 'Planeada' }[x.estado] || x.estado, x.fecha && fecha(x.fecha)].filter(Boolean).join(', ') }), orden([x.que].flat().filter(Boolean), 'ul')); p.open = x.estado === 'en uso'; return p; })));
    parte('Qué sigue', '', orden(m.sigue, 'ul'));
  },
  // las palabras llevan la misma marca que pone la IA en el video, dibujada por el mismo código
  async marcas(q) {
    const M = await import('./motor.js').catch(() => null); if (!M) return; const c = $('canvas', q), id = (t, g) => { const n = limpio(t), k = Object.entries(M.CLASE).find(([, x]) => x.some(y => { const z = limpio(y); return n === z || n.startsWith(z + ' ') || n.startsWith(z + 's'); })); return k ? +k[0] : /veh|transp|coche|carro/.test(limpio(g)) ? 2 : 0; };
    const pinta = () => { if (!q.isConnected) return ob.disconnect(); const k = devicePixelRatio || 1, B = q.getBoundingClientRect(), o = []; c.width = B.width * k; c.height = B.height * k; q.querySelectorAll('li').forEach((l, i) => { const r = l.getBoundingClientRect(); o.push(r.left - B.left + 1, r.top - B.top + 1, r.right - B.left - 1, r.bottom - B.top - 1, i + 1, 1, id(l.textContent, l.dataset.g), i, 0, 0); }); M.cajas(c.getContext('2d'), { W: B.width, H: B.height, o }, { x: 0, y: 0, e: 1, k, foto: true }); }, ob = new ResizeObserver(pinta); ob.observe(q); document.fonts?.ready.then(pinta);
  },
  grafica(m) {      // antes y ahora sobre la misma regla de 0 a 100; lo que no es porcentaje se dice con números, sin fingir una escala
    const V = m.versiones || [], ya = V.find(v => v.estado === 'en uso')?.nombre || 'Ahora', antes = V.find(v => v.estado === 'anterior')?.nombre || 'Antes', vale = x => { const a = cifra(x.antes), b = cifra(x.ahora); if (!isFinite(a) || !isFinite(b)) return null; const p = Math.max(a, b) <= 1 ? 100 : 1; return Math.max(a, b) * p <= 100 && Math.min(a, b) >= 0 && !/cambi|inventad|cantidad|ms|segundo/i.test(x.medida) ? [a * p, b * p] : null; };
    const R = m.medidas.map(x => [x, vale(x)]);
    return nodo('figure', { className: 'grafica' }, nodo('figcaption', { className: 'eje' }, nodo('p', {}, nodo('span', { className: 'antes', textContent: antes }), nodo('span', { className: 'ahora', textContent: ya })), nodo('div', { ariaHidden: 'true' }, [0, 50, 100].map(n => nodo('span', { style: `left:${n}%`, textContent: n })))), ...R.flatMap(([x, p], i) => { const sube = p && p[1] >= p[0], otro = x.escenario !== R[i - 1]?.[0].escenario;
      return [otro && nodo('h3', { textContent: x.escenario }), nodo('div', { className: 'medida' }, nodo('div', {}, nodo('p', { textContent: x.medida }), x.explica && nodo('p', { className: 'sub', textContent: x.explica })),
        p ? nodo('div', { className: 'regla', role: 'img', ariaLabel: `${antes}: ${dice(x.antes, x.ahora)}. ${ya}: ${dice(x.ahora, x.antes)}.` }, nodo('i', { className: 'tramo', style: `left:${Math.min(...p)}%;width:${Math.abs(p[1] - p[0])}%` }), nodo('i', { className: 'p antes', style: `left:${p[0]}%` }), nodo('i', { className: 'p ahora', style: `left:${p[1]}%` }), nodo('b', { className: sube ? 'izq' : 'der', style: `left:${p[0]}%`, textContent: dice(x.antes, x.ahora) }), nodo('b', { className: `ya ${sube ? 'der' : 'izq'}`, style: `left:${p[1]}%`, textContent: dice(x.ahora, x.antes) }))
          : nodo('p', { className: 'deA' }, 'De ', nodo('span', { textContent: dice(x.antes, x.ahora) }), ' a ', nodo('b', { textContent: dice(x.ahora, x.antes) })))]; }));
  },
};
va();
