// MR Intelligence para celular: cámara, dibujo y controles. La IA corre en ia.js y la marca de cada objeto está en reticula.js.
import { reticula, nivelPara, atras } from "./reticula.js";
const $ = s => document.querySelector(s), V = $("#video"), hud = $("#hud"), g = hud.getContext("2d"), iris = $("#iris canvas"), gi = iris.getContext("2d");
const NOMBRE = { 0: "Persona", 1: "Bicicleta", 2: "Coche", 3: "Moto", 4: "Avión", 5: "Autobús", 6: "Tren", 7: "Camión", 8: "Barco", 14: "Ave", 15: "Gato", 16: "Perro", 17: "Caballo", 18: "Oveja", 19: "Vaca", 20: "Elefante", 21: "Oso", 22: "Cebra", 23: "Jirafa" };
const fam = c => c === 0 ? "per" : c < 14 ? "veh" : "ani", COLOR = { per: "#5cc4ff", ani: "#5cc4ff", veh: "#ffc53d" };
const guarda = (k, v) => { try { localStorage.setItem("mr." + k, JSON.stringify(v)); } catch { } }, lee = (k, d) => { try { return JSON.parse(localStorage.getItem("mr." + k)) ?? d; } catch { return d; } };
const A = Object.assign({ modelo: "rapido", per: true, veh: true, ani: true, aviso: false, num: true, lejos: false }, lee("ajustes", {}));
const url = new URLSearchParams(location.search), VERSION = "1.9.4";      // igual que V en sw.js; crear_apk.py la lee de aquí
const ios = /iPhone|iPad/.test(navigator.userAgent) || navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1, puesta = matchMedia("(display-mode: standalone)").matches || navigator.standalone;
let registro = lee("registro", []), pistas = new Map(), ocupada = false, lista = false, cara = "environment", flujo = null, nCuadro = 0, enviados = new Map(), fijo = null, fps = 0, tPrev = 0, grab = null, sonido = null, dtMed = 60, enArchivo = false;

// ---------- modo sin internet y varios hilos ----------
let pidiendo = false, eligiendo = false;                       // esperando el permiso de la cámara o que elijan un video: ahí no se recarga la página
if ("serviceWorker" in navigator && isSecureContext && !url.has("sinsw") && location.protocol === "https:" || url.has("sw")) navigator.serviceWorker?.register("sw.js").then(async () => {
  await navigator.serviceWorker.ready;
  if (!crossOriginIsolated && !sessionStorage.getItem("mr.sw") && !flujo && !enArchivo && !pidiendo && !eligiendo) { sessionStorage.setItem("mr.sw", "1"); location.reload(); }
}).catch(() => { });

// ---------- IA ----------
const ia = new Worker("ia.js", { type: "module" });
// La gráfica puede quedarse sin memoria y el teléfono cierra la página de golpe. La marca "viva" está puesta solo mientras se usa la gráfica con la página
// a la vista, y se quita al esconderla o salir. Si al abrir sigue puesta, hubo una caída: con una (dos si la gráfica ya había servido) se pasa al procesador.
// En iPhone y iPad se usa el procesador hasta que alguien pruebe la gráfica desde Ajustes.
const G = Object.assign({ e: "", caidas: 0, pedida: false, v: "" }, lee("gpu", {}));      // e: "" sin probar, "bien" o "no"
let via = url.get("ia"), cuadrosBien = 0, grafica = false, viva = false;
// En el APK la marca se guarda también en Android: ahí localStorage tarda unos segundos en llegar al disco, y cerrar la app desde recientes parecería una caída.
const ponViva = v => { guarda("viva", viva = v); window.MRAndroid?.ponViva?.(v); }, quedoViva = window.MRAndroid?.quedoViva ? MRAndroid.quedoViva() : lee("viva", false);
if (G.v !== VERSION) Object.assign(G, { v: VERSION, caidas: 0, e: G.e === "no" ? "" : G.e });      // versión nueva: la gráfica tiene otra oportunidad
if (!via) {
  if (quedoViva && ++G.caidas >= (G.e === "bien" ? 2 : 1)) { G.e = "no"; G.pedida = false; A.modelo = "rapido"; guarda("ajustes", A); }
  guarda("gpu", G); if (G.e === "no" || ios && !G.pedida) via = "cpu";
}
ponViva(false);
const marcaViva = () => { const v = grafica && !document.hidden; if (v !== viva) ponViva(v); };
addEventListener("pagehide", () => ponViva(false)); addEventListener("pageshow", marcaViva);

const TITULO = { rapido: "Rápido", preciso: "Preciso" }, marcaModelo = () => document.querySelector(`[name=modelo][value=${A.modelo}]`).checked = true;
let bueno = "", rota = false, contesto = false, tPide = 0, callada = "", avisada = false, avisoModelo = "";      // bueno: último modelo que sí abrió · tPide: desde cuándo se espera una respuesta
function pedirModelo() {
  lista = contesto = false; tPide = 0; if (via !== "cpu") { G.e = ""; guarda("gpu", G); cuadrosBien = 0; }
  ia.postMessage({ t: "modelo", modelo: A.modelo, forzar: via }); $("#equipo").textContent = "Cambiando de modelo…";
}
function pintaEquipo(equipo) {
  const b = $("#b-grafica"), puede = !!navigator.gpu && !url.get("ia"), cayo = G.e === "no", cpu = via === "cpu";
  $("#equipo").textContent = [`La IA usa: ${equipo}.`, avisoModelo, !puede ? "" : cayo ? "La página se cerró sola mientras usaba la gráfica." : ios && cpu ? "En iPhone y iPad la gráfica está a prueba: puede ir más rápido o cerrar la página. Si se cierra, vuelve sola al procesador." : ios && !grafica ? "La gráfica no se pudo abrir." : ""].filter(Boolean).join(" ");
  b.hidden = !puede || !cayo && !ios; b.textContent = !cpu ? "Volver al procesador" : cayo ? "Probar la gráfica otra vez" : "Probar la gráfica";
}
ia.postMessage({ t: "inicio", modelo: A.modelo, forzar: via });
ia.onmessage = ({ data: m }) => {
  if (m.t === "abriendo") { grafica = m.via === "webgpu"; marcaViva(); lista = contesto = rota = false; tPide = 0; }
  else if (m.t === "lista") {
    grafica = m.equipo === "gráfica"; marcaViva(); lista = true; contesto = rota = false; tPide = 0; bueno = m.modelo; window.MR.ms = 0; window.MR.equipo = m.equipo; $("#estado").hidden = true; pintaEquipo(m.equipo);
    navigator.serviceWorker?.ready.then(r => r.active.postMessage({ guardar: m.archivos })).catch(() => { });      // que la IA quede guardada aunque se haya cargado antes que el modo sin internet
  }
  else if (m.t === "aviso") { window.MR.avisos.push(m); console.warn(m.via, m.m); }
  else if (m.t === "falla") {
    lista = grafica = false; marcaViva(); const sirve = bueno || "rapido";
    if (!m.m && A.modelo !== sirve) {                          // el modelo elegido no abrió: se regresa al que servía. Si ese tampoco abre, ya es el mismo y se avisa abajo
      avisoModelo = `El modelo ${TITULO[A.modelo]} no se pudo abrir${navigator.onLine || window.MRAndroid ? "" : " sin internet"}. Se usa el ${TITULO[sirve]}.`; A.modelo = sirve; guarda("ajustes", A); marcaModelo(); nota(avisoModelo, 9000); return pedirModelo();
    }
    const tx = rota = bueno ? "La IA dejó de contestar. Cierra la app y vuelve a abrirla." : "La IA no pudo abrir en este navegador. Actualiza el sistema o prueba con Safari 16.4 o Chrome 110 en adelante.";
    $("#estado").hidden = false; $("#estado").textContent = $("#equipo").textContent = tx; if ($("#inicio").hidden) { avisada = true; nota(tx, 0, "ia"); }
  }
  else if (m.t === "libre") { ocupada = false; enviados.delete(m.id); }
  else if (m.t === "cajas") { ocupada = false; recibir(m); if (++cuadrosBien === 40 && grafica && !url.get("ia")) { G.e = "bien"; guarda("gpu", G); } }
};
// ¿La IA contesta? "" = sí. Mientras no se sabe cuánto tarda (primer cuadro, otro modelo, Lejos) se le da más tiempo.
const faltaIA = ahora => rota || lista && tPide && ahora - tPide > (window.MR.ms ? Math.max(1500, 4 * window.MR.ms) : 15000) ? "IA detenida" : lista && contesto ? "" : "Preparando la IA…";
let forma = 0, msDesde = 0; const sinMedir = () => { window.MR.ms = 0; msDesde = nCuadro; };      // lo que tardaban los cuadros de antes ya no sirve
const ponCuenta = tx => { if ($("#cuenta").textContent !== tx) $("#cuenta").textContent = tx; };
window.MR = { avisos: [], pistas, get estado() { return { ocupada, lista, nCuadro, enviados: enviados.size, turno, callada, conCamara, grafica, graba: !!grab }; }, get fps() { return fps; }, ms: 0, A };

function recibir(m) {
  const t = enviados.get(m.id) ?? performance.now(), ahora = performance.now(); enviados.delete(m.id); window.MR.ms = m.id > msDesde ? m.ms : 0; contesto = true; tPide = 0; avisada = false; sinNota("ia");
  if (tPrev) { dtMed = Math.min(600, Math.max(16, t - tPrev)); fps = fps ? 0.9 * fps + 0.1 * 1000 / dtMed : 1000 / dtMed; } tPrev = t;
  if (m.A) { const [a, b, c, d, e, f] = m.A, z = Math.sqrt(Math.abs(a * e - b * d)); for (const p of pistas.values()) { const { x, y } = p; p.x = a * x + b * y + c; p.y = d * x + e * y + f; p.w *= z; p.h *= z; } }
  const vistas = new Set();
  for (let i = 0; i < m.o.length; i += 10) {
    const [x1, y1, x2, y2, id, s, c, , vx, vy] = m.o.subarray(i, i + 10), F = fam(c); if (!A[F]) continue; vistas.add(id);
    let p = pistas.get(id); const x = (x1 + x2) / 2, y = (y1 + y2) / 2, w = x2 - x1, h = y2 - y1;
    if (!p) pistas.set(id, p = { id, c, F, x, y, w, h, n: 0, s: 0, ini: Date.now(), dibuja: null, visto: false });
    const e = Math.hypot(x - p.x, y - p.y) / Math.max(8, h), k = Math.min(1, 0.55 + 2 * e), kt = Math.min(0.8, 0.3 + e);                    // centro pegado, tamaño tranquilo
    p.x += k * (x - p.x); p.y += k * (y - p.y); p.w += kt * (w - p.w); p.h += kt * (h - p.h); p.vx = vx; p.vy = vy; const z = 1000 / dtMed; p.rx = .85 * (p.rx || 0) + .15 * vx * z; p.ry = .85 * (p.ry || 0) + .15 * vy * z; p.t = t;      // rx, ry: rumbo en píxeles por segundo
    p.s = Math.max(p.s * 0.97, s); p.n++; p.fin = Date.now(); p.c = c; p.oculta = false;
    if (!p.visto && p.n >= (p.s > 0.6 ? 2 : 4) && p.s > (F === "per" ? 0.45 : 0.4)) { p.visto = true; llega(p); }
  }
  for (const [id, p] of pistas) if (!vistas.has(id)) { p.oculta = ahora - p.t > 350; if (ahora - p.t > (p.visto ? 6000 : 1500)) { if (p.visto) sale(p); pistas.delete(id); if (fijo === id) fijo = null; } }      // tapado un momento: conserva su número
  const n = { per: 0, veh: 0, ani: 0 }; for (const p of pistas.values()) if (p.visto && !p.oculta) n[p.F]++;
  const di = (k, u, v) => k ? [`${k} ${k === 1 ? u : v}`] : [], tx = [...di(n.per, "persona", "personas"), ...di(n.veh, "vehículo", "vehículos"), ...di(n.ani, "animal", "animales")].join(", ") || "Nada a la vista"; ponCuenta(tx);
}
function llega(p) { p.reg = { c: p.c, id: p.id, t: p.ini, d: 0 }; registro.unshift(p.reg); registro.length = Math.min(registro.length, 500); if (A.aviso && p.F === "per") avisar(); }
function sale(p) { if (p.reg) { p.reg.d = Math.round((p.fin - p.ini) / 1000); guarda("registro", registro); } }
function avisar() {
  navigator.vibrate?.([90, 60, 90]); if (!sonido) return; const t = sonido.currentTime;
  for (const [f, d] of [[880, 0], [1320, .13]]) { const o = sonido.createOscillator(), v = sonido.createGain(); o.frequency.value = f; v.gain.setValueAtTime(.0001, t + d); v.gain.exponentialRampToValueAtTime(.35, t + d + .01); v.gain.exponentialRampToValueAtTime(.0001, t + d + .12); o.connect(v).connect(sonido.destination); o.start(t + d); o.stop(t + d + .13); }
}

// ---------- cámara y video ----------
const nota = (t, s = 6000, de = "") => { const n = $("#nota"); n.textContent = t; n.hidden = !t; nota.s = s; nota.de = de; cuentaNota(); };      // de: quién avisó, para quitar la nota cuando se arregle
const cuentaNota = () => { clearTimeout(nota.r); if (nota.s && !document.hidden) nota.r = setTimeout(() => $("#nota").hidden = true, nota.s); }, sinNota = de => { if (nota.de === de) nota(""); };
// conCamara: la persona dejó la cámara encendida, aunque en este momento no haya imagen · turnoCam: si llega una respuesta vieja, se apaga y no se usa
let turnoCam = 0, conCamara = false, tCam = 0, tPedida = 0, tVigila = 0, vCam = 0, reintentos = 0;
const esperando = v => { pidiendo = v; $("#b-encender").disabled = $("#b-voltear").disabled = v; $("#b-encender").textContent = v ? "Abriendo la cámara…" : "Encender la cámara"; if (v) ponCuenta("Abriendo la cámara…"); };
async function encender() {
  try { sonido ??= new (window.AudioContext || window.webkitAudioContext)(); sonido.resume(); } catch { }
  if (!navigator.mediaDevices?.getUserMedia) return nota("Este navegador no deja usar la cámara. Ábrela con Safari en iPhone o con Chrome en Android.");
  const yo = ++turnoCam; tPedida = performance.now(); esperando(true);
  try {
    parar(); const f = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: { ideal: cara }, width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 30 } } });
    if (yo !== turnoCam || window.MRAndroid && document.hidden) { if (yo === turnoCam) conCamara = true; return f.getTracks().forEach(t => t.stop()); }
    flujo = f; conCamara = true; enArchivo = false; tCam = performance.now(); V.srcObject = flujo; V.loop = false; await V.play(); if (yo !== turnoCam) return; V.classList.toggle("espejo", cara === "user"); entrar();
  } catch (e) {
    if (yo !== turnoCam) return; parar(); ponCuenta("Cámara detenida"); if (e.name === "NotAllowedError") conCamara = false;
    nota(e.name === "NotAllowedError" ? "Falta el permiso de la cámara. Actívalo en los ajustes del navegador para esta página y vuelve a intentarlo." : e.name === "NotFoundError" ? "No se encontró ninguna cámara. Puedes analizar un video." : "La cámara no respondió. Cierra otras apps que la estén usando y vuelve a intentarlo.", 9000, "camara");
  } finally { if (yo === turnoCam) { esperando(false); tCam = performance.now(); } }
}
// La cámara puede quedarse congelada sin avisar (la tomó otra app o se bloqueó el teléfono): si en 3 s no llega un cuadro, se pide otra vez.
setInterval(() => {
  const ahora = performance.now(), tarde = ahora - tVigila > 2500; tVigila = ahora; if (!V.requestVideoFrameCallback && V.currentTime !== vCam) { vCam = V.currentTime; tCam = ahora; }
  if (pidiendo && ahora - tPedida > 15000) esperando(false);      // nadie contestó: que se pueda volver a tocar
  if (!conCamara || pidiendo && !flujo || document.hidden || tarde) { tCam = ahora; return; }
  if (ahora - tCam < 3000) { if (flujo && ahora - tPedida > 10000) reintentos = 0; return; }
  if (++reintentos <= 3) encender(); else if (reintentos === 4) { turnoCam++; if (grab) terminar(); parar(); esperando(false); ponCuenta("Cámara detenida"); nota(`La cámara se detuvo. Cierra otras apps que la usen y toca ${$("#inicio").hidden ? $("#b-voltear span").textContent : "Encender la cámara"}.`, 0, "camara"); }
}, 1000);
function parar() { flujo?.getTracks().forEach(t => t.stop()); flujo = null; V.pause(); if (V.src) { URL.revokeObjectURL(V.src); V.removeAttribute("src"); V.load(); } V.srcObject = null; g.clearRect(0, 0, hud.width, hud.height); }
async function abrirVideo(src) { const yo = ++turnoCam; conCamara = false; esperando(false); ponCuenta("Buscando…"); if (grab) terminar(); parar(); enArchivo = true; V.src = src; V.loop = true; V.classList.remove("espejo"); try { await V.play(); if (yo === turnoCam) entrar(); } catch { if (yo === turnoCam) nota("Ese video no se pudo abrir. Prueba con uno en MP4."); } }
// hasta iOS 18.3, la app agregada a inicio no puede mantener la pantalla encendida
const vIos = (navigator.userAgent.match(/OS (\d+)_(\d+)/) || navigator.userAgent.match(/Version\/(\d+)\.(\d+)/) || []).slice(1).map(Number), seApaga = ios && puesta && (vIos.length ? vIos[0] < 18 || vIos[0] === 18 && vIos[1] < 4 : !("cookieStore" in window));
function entrar() {
  limpiar(); seguirVideo(); sinNota("camara"); $("#inicio").hidden = true; $("#arriba").hidden = $("#abajo").hidden = false; $("#b-voltear span").textContent = enArchivo ? "Cámara" : "Voltear"; despierto();
  if (seApaga && !lee("pantalla", 0)) { guarda("pantalla", 1); nota("En esta versión de iOS la pantalla se apaga sola: pon Bloqueo automático en Nunca o usa la app desde Safari.", 12000); }
}
function limpiar() { ia.postMessage({ t: "reiniciar" }); for (const p of pistas.values()) if (p.visto) sale(p); pistas.clear(); fijo = null; tPrev = 0; }
let candado; const despierto = async () => { try { candado = await navigator.wakeLock?.request("screen"); } catch { } };
document.addEventListener("visibilitychange", () => {
  marcaViva();
  if (document.hidden) {
    guarda("registro", registro); if (grab) terminar(); if (window.MRAndroid && flujo) parar();      // en el APK, Android quita la cámara sin avisar: se suelta y se vuelve a pedir al regresar
    if (grafica && G.caidas && cuadrosBien >= 40) { G.caidas = 0; guarda("gpu", G); }                    // se usó y se salió sin problema: las caídas de antes ya no cuentan
  } else {
    tCam = performance.now(); if (tPide) tPide = tCam; cuentaNota();
    if (conCamara && !flujo) { reintentos = 0; if (!pidiendo) encender(); } else if (flujo || enArchivo) { V.play().catch(() => { }); despierto(); }
  }
});

async function mandar() {
  if (ocupada || !lista || V.readyState < 2 || V.paused || !V.videoWidth) return; ocupada = true; tPide ||= performance.now(); if (forma !== (forma = V.videoWidth / V.videoHeight)) sinMedir();
  try { const bmp = await createImageBitmap(V), id = ++nCuadro; enviados.set(id, performance.now()); ia.postMessage({ t: "cuadro", bmp, id, lejos: A.lejos }, [bmp]); } catch (e) { ocupada = false; window.MR.avisos.push({ via: "camara", m: String(e) }); }
}
let turno = 0; function seguirVideo() { if (!V.requestVideoFrameCallback) return; const yo = ++turno, f = () => { if (yo !== turno) return; tCam = performance.now(); mandar(); V.requestVideoFrameCallback(f); }; V.requestVideoFrameCallback(f); }      // al cambiar de fuente el navegador olvida el aviso

// ---------- dibujo ----------
function vista(W, H, w, h) { const e = Math.max(W / w, H / h); return [e, (W - w * e) / 2, (H - h * e) / 2]; }
let nivel = null;
function cajas(c, e, dx, dy, W, k, espejo) {
  const ahora = performance.now(), L = [];
  for (const p of pistas.values()) if (p.visto && !p.oculta) {
    const a = Math.min(2.5, Math.max(0, (ahora - p.t) / dtMed)), x = p.x + (p.vx || 0) * a, y = p.y + (p.vy || 0) * a, m = p.dibuja && ahora - p.dibuja.t < 200 ? p.dibuja : { x, y, w: p.w, h: p.h }, q = 0.5;
    m.x += q * (x - m.x); m.y += q * (y - m.y); m.w += q * (p.w - m.w); m.h += q * (p.h - m.h); m.t = ahora; p.dibuja = m; p.nace ??= ahora;
    let X = (m.x - m.w / 2) * e + dx; const Y = (m.y - m.h / 2) * e + dy, w = m.w * e, h = m.h * e; if (espejo) X = W - X - w;
    L.push({ p, x1: X, y1: Y, x2: X + w, y2: Y + h });
  }
  L.sort((a, b) => a.y2 - b.y2); nivel = nivelPara(L.length, nivel); const T = atras(L);
  L.forEach(({ p, x1, y1, x2, y2 }, i) => reticula(c, x1, y1, x2 - x1, y2 - y1, k, { color: COLOR[p.F], num: A.num || fijo === p.id ? p.id : null, conf: p.s, dx: espejo ? -p.rx : p.rx, dy: p.ry, mueve: Math.hypot(p.rx || 0, p.ry || 0) > .22 * Math.min(p.w, p.h), fijo: fijo === p.id, edad: ahora - p.nace, nivel, atras: T[i] }));
}
function dibujarIris() {
  const n = 264, c = n / 2; gi.clearRect(0, 0, n, n); gi.lineWidth = 5; gi.strokeStyle = "#a9b4be"; gi.beginPath(); gi.arc(c, c, 92, 0, 7); gi.stroke();
  const v = callada ? [] : [...pistas.values()].filter(p => p.visto && !p.oculta).slice(0, 28), N = 28;                       // un punto por cada objeto que ve ahora mismo
  for (let i = 0; i < N; i++) { const a = -Math.PI / 2 + i * 2 * Math.PI / N, p = v[i]; gi.fillStyle = p ? COLOR[p.F] : "#a9b4be40"; gi.beginPath(); gi.arc(c + 116 * Math.cos(a), c + 116 * Math.sin(a), p ? 8 : 4, 0, 7); gi.fill(); }
  gi.fillStyle = "#e8343c"; if (grab) { const l = 50; gi.beginPath(); gi.roundRect ? gi.roundRect(c - l / 2, c - l / 2, l, l, 8) : gi.rect(c - l / 2, c - l / 2, l, l); gi.fill(); } else { gi.beginPath(); gi.arc(c, c, 74, 0, 7); gi.fill(); }
}
function bucle() {
  requestAnimationFrame(bucle); if (!V.requestVideoFrameCallback) mandar(); if (!flujo && !enArchivo || !V.videoWidth) return;
  const k = Math.min(3, devicePixelRatio || 1), W = Math.round(innerWidth * k), H = Math.round(innerHeight * k); if (hud.width !== W || hud.height !== H) { hud.width = W; hud.height = H; } g.clearRect(0, 0, W, H);
  callada = faltaIA(performance.now()); if (callada) ponCuenta(callada); if (callada === "IA detenida" && !avisada) { avisada = true; nota(rota || "La IA dejó de contestar. Cierra la app y vuelve a abrirla.", 0, "ia"); }      // sin respuesta no se dibuja nada: una caja vieja engaña
  const [e, dx, dy] = vista(W, H, V.videoWidth, V.videoHeight), es = V.classList.contains("espejo"); if (!callada) cajas(g, e, dx, dy, W, k, es); dibujarIris();
  if (grab) {                                                  // si se gira el teléfono a media grabación, el video cabe completo con franjas negras
    const L = grab.c, q = grab.g, z = Math.min(L.width / V.videoWidth, L.height / V.videoHeight), w = V.videoWidth * z, h = V.videoHeight * z, x = (L.width - w) / 2, y = (L.height - h) / 2;
    q.fillStyle = "#000"; q.fillRect(0, 0, L.width, L.height); q.save(); if (es) { q.translate(L.width, 0); q.scale(-1, 1); } q.drawImage(V, x, y, w, h); q.restore(); if (!callada) cajas(q, z, x, y, L.width, Math.max(1, L.width / 900), es);
  }
}
requestAnimationFrame(bucle);

// ---------- grabar ----------
function grabar() {
  if (!V.videoWidth) return;                                    // sin imagen no hay qué grabar
  const c = document.createElement("canvas"); c.width = V.videoWidth & ~1; c.height = V.videoHeight & ~1; if (!c.captureStream || !window.MediaRecorder) return nota("Este navegador no puede grabar video. Usa la grabación de pantalla del teléfono.");
  const tipo = ["video/mp4;codecs=avc1.42E01E", "video/mp4", "video/webm;codecs=vp9", "video/webm"].find(t => MediaRecorder.isTypeSupported(t)), q = [], G = c.getContext("2d", { alpha: false }); G.drawImage(V, 0, 0, c.width, c.height);
  const r = new MediaRecorder(c.captureStream(30), { mimeType: tipo, videoBitsPerSecond: 8e6 }); r.ondataavailable = e => e.data.size && q.push(e.data);
  r.onstop = () => { const b = new Blob(q, { type: tipo.split(";")[0] }); guardar(new File([b], `MR ${new Date().toLocaleString("es-MX").replace(/[/:,]/g, "-")}.${b.type.includes("mp4") ? "mp4" : "webm"}`, { type: b.type })); };
  grab = { c, g: G, r }; r.start(1000); $("#iris").setAttribute("aria-label", "Terminar grabación");
}
function terminar() { grab?.r.stop(); grab = null; $("#iris").setAttribute("aria-label", "Grabar"); }
const porGuardar = [];                                         // grabaciones que todavía no están a salvo: se quedan en un aviso fijo hasta guardarlas o descartarlas
const pintaPendiente = () => { const n = porGuardar.length; $("#pendiente").hidden = !n; $("#pendiente p").textContent = n > 1 ? `Hay ${n} grabaciones sin guardar.` : "Hay una grabación sin guardar."; };
const pendiente = f => { if (f.type.startsWith("video") && !porGuardar.includes(f)) porGuardar.push(f); pintaPendiente(); }, aSalvo = f => { const i = porGuardar.indexOf(f); if (i >= 0) porGuardar.splice(i, 1); pintaPendiente(); };
async function guardar(f, toque) {                             // toque: viene de un botón (Compartir solo abre con un toque reciente)
  window.MR.grabado = f.size;
  if (window.MRAndroid) {                                      // app de Android: se lee y se guarda por pedazos en Películas o Descargas
    const n = f.name.replace(/[^\w .-]/g, ""); let ok = false, i = 0;
    try { ok = MRAndroid.empezar(n, f.type); for (; ok && i < f.size; i += 294912) { let t = ""; const q = new Uint8Array(await f.slice(i, i + 294912).arrayBuffer()); for (let j = 0; j < q.length; j += 8192) t += String.fromCharCode(...q.subarray(j, j + 8192)); ok = MRAndroid.parte(n, btoa(t)); } } catch { ok = false; }
    try { ok = ok && MRAndroid.terminar(n); if (!ok) MRAndroid.tirar(n); } catch { ok = false; }      // si no quedó completa, se quita el pedazo para no ocupar espacio
    ok ? aSalvo(f) : pendiente(f); return nota(ok ? `Guardado en ${f.type.startsWith("video") ? "Películas" : "Descargas"}, carpeta MR Intelligence.` : "No se pudo guardar. Revisa si el teléfono tiene espacio libre.");
  }
  if (document.hidden) return pendiente(f);
  if (navigator.canShare?.({ files: [f] }) && matchMedia("(pointer: coarse)").matches) { try { await navigator.share({ files: [f] }); return aSalvo(f); } catch (e) { if (e.name === "AbortError" || e.name === "NotAllowedError" && !toque) return pendiente(f); } }
  const a = document.createElement("a"); a.href = URL.createObjectURL(f); a.download = f.name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); aSalvo(f); nota("Se mandó a Descargas.");
}
$("#b-guardar").onclick = async e => { const b = e.currentTarget; b.disabled = true; try { await guardar(porGuardar[0], true); } finally { b.disabled = false; } };
$("#b-descartar").onclick = () => { if (confirm("¿Descartar esta grabación?")) aSalvo(porGuardar[0]); };

// ---------- controles ----------
$("#b-encender").onclick = () => { reintentos = 0; encender(); }; $("#b-abrir").onclick = $("#b-video").onclick = () => { eligiendo = true; $("#archivo").click(); };
$("#archivo").addEventListener("cancel", () => eligiendo = false);
$("#archivo").onchange = e => { eligiendo = false; const f = e.target.files[0]; if (f) abrirVideo(URL.createObjectURL(f)); e.target.value = ""; };
$("#iris").onclick = () => grab ? terminar() : grabar();
$("#b-voltear").onclick = () => { if (flujo) cara = cara === "user" ? "environment" : "user"; if (grab) terminar(); reintentos = 0; encender(); };      // si la cámara se había detenido, abre la misma
const pintaLejos = () => $("#b-lejos").setAttribute("aria-pressed", A.lejos); pintaLejos();
$("#b-lejos").onclick = () => { A.lejos = !A.lejos; pintaLejos(); guarda("ajustes", A); sinMedir(); nota(A.lejos ? "Modo lejos: ve objetos más pequeños, pero va más lento." : "Modo lejos apagado.", 2600); };
hud.onclick = e => { const k = Math.min(3, devicePixelRatio || 1), [z, dx, dy] = vista(hud.width, hud.height, V.videoWidth || 1, V.videoHeight || 1); let x = e.clientX * k; if (V.classList.contains("espejo")) x = hud.width - x; x = (x - dx) / z; const y = (e.clientY * k - dy) / z; const c = [...pistas.values()].filter(p => p.visto && !p.oculta && Math.abs(x - p.x) < p.w / 2 + 12 && Math.abs(y - p.y) < p.h / 2 + 12).sort((a, b) => a.w * a.h - b.w * b.h)[0]; fijo = c && fijo !== c.id ? c.id : null; };
$("#b-ajustes").onclick = () => { for (const i of document.querySelectorAll("[data-a]")) i.checked = A[i.dataset.a]; marcaModelo(); $("#ajustes").showModal(); };
$("#ajustes").onchange = e => { const i = e.target; if (i.name === "modelo") { A.modelo = i.value; avisoModelo = ""; pedirModelo(); } else A[i.dataset.a] = i.checked; guarda("ajustes", A); };
$("#b-grafica").onclick = () => {                              // abre otra vez la app con la gráfica, o de regreso con el procesador
  if (grab || porGuardar.length) { $("#ajustes").close(); return nota("Primero guarda la grabación."); }
  Object.assign(G, { e: "", caidas: 0, pedida: via === "cpu" }); guarda("gpu", G); location.reload();
};
const dura = s => s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`;
$("#b-registro").onclick = () => {
  const n = {}; for (const r of registro) n[fam(r.c)] = (n[fam(r.c)] || 0) + 1; $("#resumen").textContent = registro.length ? `Se han visto ${n.per || 0} personas, ${n.veh || 0} vehículos y ${n.ani || 0} animales. Si alguien sale y vuelve, cuenta otra vez.` : "Todavía no hay nada. Aquí aparece cada persona, vehículo o animal que la cámara vea.";
  $("#lista").replaceChildren(...registro.slice(0, 120).map(r => { const l = document.createElement("li"), s = document.createElement("span"), t = document.createElement("time"); l.style.setProperty("--c", COLOR[fam(r.c)]); s.textContent = `${NOMBRE[r.c]} ${r.id}${r.d ? `, ${dura(r.d)}` : ""}`; t.textContent = new Date(r.t).toLocaleString("es-MX", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit", second: "2-digit" }); l.append(s, t); return l; }));
  $("#b-borrar").hidden = $("#b-compartir").hidden = !registro.length; $("#registro").showModal();
};
$("#b-borrar").onclick = () => { if (confirm("¿Borrar todo el registro de este teléfono?")) { registro = []; guarda("registro", registro); $("#registro").close(); nota("Registro borrado.", 2500); } };
$("#b-compartir").onclick = () => guardar(new File(["\ufefffecha,tipo,numero,segundos\n" + registro.map(r => `${new Date(r.t).toISOString()},${NOMBRE[r.c]},${r.id},${r.d}`).join("\n")], "registro MR.csv", { type: "text/csv" }), true);
for (const b of document.querySelectorAll("[data-cerrar]")) b.onclick = () => b.closest("dialog").close();
for (const d of document.querySelectorAll("dialog")) d.addEventListener("click", e => { if (e.target === d) d.close(); });

// ---------- instalar ----------
const en = $("#instalar");
if (ios && !puesta) { en.hidden = false; en.textContent = "Para instalarla en tu iPhone: toca Compartir y luego Agregar a inicio."; }
window.addEventListener("beforeinstallprompt", e => { e.preventDefault(); en.hidden = false; const b = document.createElement("button"); b.className = "texto"; b.textContent = "Instalar en este teléfono"; b.onclick = () => e.prompt(); en.replaceChildren(b); });
if (url.has("video")) abrirVideo(url.get("video"));
