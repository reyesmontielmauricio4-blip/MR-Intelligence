// Prueba la app en Chrome real: cámara simulada, gráfica y procesador, modo lejos, grabar, registro y sin internet.
// Luego, lo que falla en la calle: la página se cierra de golpe, la IA o la cámara dejan de contestar, se gira el teléfono, se cancela Compartir, sale otra versión.
// MR_CASOS=reales o MR_CASOS=nuevos corre solo una mitad.
import p from "puppeteer-core"; import fs from "fs"; import http from "http"; import path from "path"; import { createHash } from "crypto";
const U = process.env.MR_URL || "http://127.0.0.1:8097/app/", aq = process.cwd(), dl = path.join(aq, "descargas"); fs.rmSync(dl, { recursive: true, force: true }); fs.mkdirSync(dl);
const b = await p.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: true, userDataDir: path.join(aq, "perfil" + Date.now()), args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", `--use-file-for-fake-video-capture=${path.join(aq, "cam.y4m")}`, "--enable-unsafe-webgpu", "--autoplay-policy=no-user-gesture-required"] });
const esp = ms => new Promise(r => setTimeout(r, ms)); let mal = 0; const ok = (n, v, x = "") => { console.log(v ? "BIEN" : "MAL ", n, x); if (!v) mal++; };
async function abre(q = "") { const g = await b.newPage(); g.er = []; g.on("pageerror", e => g.er.push(String(e))); await g.setViewport({ width: 390, height: 844, deviceScaleFactor: 2, isMobile: true, hasTouch: true }); await g.goto(U + q); await esp(2500); await g.waitForFunction(() => window.MR && MR.equipo, { timeout: 40000 }); return g; }
const est = g => g.evaluate(() => ({ iso: crossOriginIsolated, equipo: MR.equipo, fps: +MR.fps.toFixed(1), ms: Math.round(MR.ms), n: MR.pistas.size, av: MR.avisos.map(a => a.via + ": " + a.m).slice(0, 3), txt: document.querySelector("#cuenta").textContent }));
const CASOS = process.env.MR_CASOS || "reales nuevos";
if (CASOS.includes("reales")) {
for (const via of ["", "cpu"]) {
  const g = await abre("?sw=1" + (via && "&ia=" + via)); await g.click("#b-encender"); await esp(6000); let e = await est(g);
  ok(`cámara (${via || "gráfica"})`, e.n >= 3 && !g.er.length && !e.av.length, JSON.stringify(e)); ok("  varios hilos (aislada)", e.iso);
  if (!via) {
    await g.screenshot({ path: "ver_app.png" });
    const c = await g._client(); await c.send("Page.setDownloadBehavior", { behavior: "allow", downloadPath: dl });
    await g.evaluate(() => { Object.defineProperty(navigator, "canShare", { value: () => false }); }); await g.click("#iris"); await esp(3500); await g.click("#iris"); await esp(2500); const f = fs.readdirSync(dl); ok("grabar", f.length === 1 && fs.statSync(path.join(dl, f[0])).size > 2e5, f + " " + (f[0] ? fs.statSync(path.join(dl, f[0])).size >> 10 : 0) + " KB");
    await g.click("#b-lejos"); await esp(5000); e = await est(g); ok("modo lejos", e.n >= 3 && !e.av.length, JSON.stringify(e)); await g.click("#b-lejos"); await esp(500);
    await g.click("#b-ajustes"); await esp(400); await g.screenshot({ path: "ver_ajustes.png" }); await g.click("input[value=preciso]"); await g.click("#ajustes [data-cerrar]"); await g.waitForFunction(() => /usa/.test(document.querySelector("#equipo").textContent), { timeout: 40000 }); await esp(4000); e = await est(g); ok("modelo preciso", e.n >= 3 && !e.av.length, JSON.stringify(e));
    await g.click("#b-registro"); await esp(400); const n = await g.$$eval("#lista li", l => l.length); ok("registro", n >= 3, n + " filas"); await g.screenshot({ path: "ver_registro.png" }); await g.click("#registro [data-cerrar]"); await g.click("#b-voltear"); await esp(2500); e = await est(g); ok("voltear cámara", e.n >= 1, JSON.stringify(e)); ok("sin errores de página", !g.er.length, g.er.join("|"));
  }
  await g.close();
}
const g = await abre("?sw=1"); await g.setOfflineMode(true); const c = await g._client(); await c.send("Network.enable"); await g.goto(U + "?sw=1&ia=cpu").catch(e => ok("abre sin internet", false, String(e))); await g.waitForFunction(() => window.MR && MR.equipo, { timeout: 30000 }).catch(() => { }); const e = await est(g).catch(x => ({ mal: String(x) })); ok("abre sin internet con la IA", !!e.equipo, JSON.stringify(e));
// el teléfono cerró la página a media prueba de la gráfica: la siguiente vez debe abrir con el procesador
await g.setOfflineMode(false); await g.evaluateOnNewDocument(() => { if (!sessionStorage.getItem("ya")) { sessionStorage.setItem("ya", 1); localStorage.setItem("mr.gpu", "{}"); localStorage.setItem("mr.viva", "true"); } }); await g.goto(U + "?sw=1&v=2"); await g.waitForFunction(() => window.MR && MR.equipo, { timeout: 40000 }); const z = await est(g); ok("se recupera si la gráfica no tuvo memoria", /procesador/.test(z.equipo), z.equipo); await g.close();
}

if (CASOS.includes("nuevos")) {
const APP = path.join(aq, "../../movil/app"), sw = fs.readFileSync(path.join(APP, "sw.js"), "utf8"), VER = sw.match(/V = "mr-([\d.]+)"/)[1], IA = sw.match(/IA = "(mr-ia-\w+)"/)[1];
const h = createHash("sha256"); for (const d of ["modelos", "ort"]) for (const f of fs.readdirSync(path.join(APP, d)).sort()) h.update(f).update(fs.readFileSync(path.join(APP, d, f))); const huella = "mr-ia-" + h.digest("hex").slice(0, 8);
ok("misma versión en mr.js y sw.js", fs.readFileSync(path.join(APP, "mr.js"), "utf8").includes(`VERSION = "${VER}"`), VER); ok("sw.js lleva la huella de ort/ y modelos/", IA === huella, IA === huella ? IA : `cambia IA a "${huella}" en sw.js`);

// ---- una IA y una cámara de mentiras: rápidas, sin gráfica y con fallas a pedido
const FALSO = () => {
  const P = window.P = { modo: "bien", pedidos: [], cam: [], flujos: [], w: 360, h: 640, tarda: 60, congela: false, sinModelo: "" }, cs = HTMLCanvasElement.prototype.captureStream, c = document.createElement("canvas"), g = c.getContext("2d"); let n = 0;
  window.Worker = class {
    constructor() { P.ia = this; } terminate() { }
    dice(m) { setTimeout(() => this.onmessage({ data: m }), 5); }
    cajas(id) { setTimeout(() => this.manda(id), P.demora ?? 0); }
    manda(id) { this.dice({ t: "cajas", id, A: null, ms: P.ms ?? 8, o: new Float32Array([.3 * P.w, .2 * P.h, .7 * P.w, .8 * P.h, 1, .9, 0, 0, 0, 0]) }); }
    postMessage(m) {
      if (m.t === "inicio" || m.t === "modelo") { const via = m.forzar === "cpu" || P.sinGrafica ? "wasm" : "webgpu"; P.pedidos.push({ modelo: m.modelo, forzar: m.forzar }); this.dice({ t: "abriendo", via }); this.dice(P.sinModelo === m.modelo ? { t: "falla" } : { t: "lista", equipo: via === "wasm" ? "procesador, 1 hilo" : "gráfica", modelo: m.modelo }); }
      if (m.t === "tamano") (P.tams ??= []).push(m.v);
      if (m.t === "cuadro") { m.bmp.close(); if (P.modo === "bien") this.cajas(m.id); else P.debe = m.id; }
    }
  };
  setInterval(() => { if (P.congela) return; if (c.width !== P.w || c.height !== P.h) { c.width = P.w; c.height = P.h; } g.fillStyle = n++ % 2 ? "#00a000" : "#00a800"; g.fillRect(0, 0, P.w, P.h); if (P.ruido) for (let i = 0; i < 2500; i++) { g.fillStyle = `hsl(${360 * Math.random()},90%,50%)`; g.fillRect(P.w * Math.random(), P.h * Math.random(), 12, 12); } }, 33);
  HTMLCanvasElement.prototype.captureStream = function (...a) { P.lienzo = this; return cs.apply(this, a); };
  navigator.mediaDevices.getUserMedia = async r => { P.cam.push(r.video.facingMode.ideal); await new Promise(s => setTimeout(s, P.tarda)); if (P.ocupada) throw new DOMException("", "NotReadableError"); const f = P.negra ? new MediaStream([new MediaStreamTrackGenerator({ kind: "video" })]) : cs.call(c, 30); P.flujos.push(f); return f; };
  P.vivas = () => P.flujos.filter(f => f.getTracks().some(x => x.readyState === "live")).length;
  P.pinta = () => { const h = document.querySelector("#hud"); return h.getContext("2d").getImageData(0, 0, h.width, h.height).data.some(v => v); };      // ¿hay cajas dibujadas?
  P.esconde = v => { Object.defineProperty(document, "hidden", { configurable: true, get: () => v }); document.dispatchEvent(new Event("visibilitychange")); };
  P.ve = s => { const e = document.querySelector(s); return !e.hidden && e.textContent; }; P.lee = k => JSON.parse(localStorage.getItem("mr." + k));
};
const errores = [];
async function nueva({ cx, ini, q = "", ua, base = U, real } = {}) {
  const x = cx || await b.createBrowserContext(), g = await x.newPage(); g.cx = x; g.on("pageerror", e => errores.push(String(e))); await g.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true }); if (ua) await g.setUserAgent({ userAgent: ua });
  if (!real) await g.evaluateOnNewDocument(FALSO); if (ini) await g.evaluateOnNewDocument(ini); await g.goto(base + q); await g.waitForFunction(() => window.MR && MR.equipo, { timeout: 30000 }); return g;
}
const hasta = (g, f, ms = 5000, ...a) => g.waitForFunction(f, { timeout: ms, polling: 50 }, ...a).then(() => true, () => false), toca = (g, s) => g.evaluate(s => document.querySelector(s).click(), s), dato = (g, f) => g.evaluate(f).catch(e => ({ error: String(e) }));
const camara = async g => { await toca(g, "#b-encender"); return hasta(g, () => P.ve("#cuenta") === "1 persona"); }, revienta = async g => { (await g.createCDPSession()).send("Page.crash").catch(() => { }); await esp(500); await g.close().catch(() => { }); };      // como cuando el teléfono mata la página: sin avisarle
const G1 = () => ({ ...P.pedidos[0], viva: P.lee("viva"), gpu: P.lee("gpu"), boton: P.ve("#b-grafica"), equipo: P.ve("#equipo") });

{ // la página se cierra de golpe
  let g = await nueva(); const cx = g.cx; await esp(100); const antes = await dato(g, () => P.lee("viva")); await g.evaluate(() => P.esconde(true)); const oculta = await dato(g, () => P.lee("viva")); await revienta(g);
  g = await nueva({ cx }); let e = await dato(g, G1); ok("cerrar sin usar la cámara no apaga la gráfica", antes === true && oculta === false && e.forzar == null && e.gpu.e === "" && !e.gpu.caidas, JSON.stringify(e)); await esp(100); await revienta(g);
  g = await nueva({ cx }); e = await dato(g, G1); ok("si se cae usando la gráfica, abre con el procesador", e.forzar === "cpu" && e.gpu.e === "no" && e.boton === "Probar la gráfica otra vez" && /se cerró sola/.test(e.equipo), JSON.stringify(e));
  await camara(g); await toca(g, "#b-ajustes"); await Promise.all([g.waitForNavigation(), g.click("#b-grafica")]); await g.waitForFunction(() => window.MR && MR.equipo); e = await dato(g, G1); ok("  y se puede probar otra vez", e.forzar == null && e.gpu.e === "", JSON.stringify(e));
  await camara(g); const bien = await hasta(g, () => P.lee("gpu").e === "bien", 6000); await revienta(g); g = await nueva({ cx }); const una = await dato(g, G1); await esp(100); await revienta(g); g = await nueva({ cx }); const dos = await dato(g, G1); ok("gráfica que ya servía: aguanta una caída, no dos", bien && una.forzar == null && dos.forzar === "cpu", `${una.gpu.caidas} -> ${dos.gpu.e}`); await cx.close();
}
{ // resolución: sube si el teléfono va sobrado, baja si se alenta, y no regresa a la que cerró la página
  const HD = () => { P.w = 720; P.h = 1280; }; let g = await nueva({ ini: HD }); const cx = g.cx; await camara(g); const sube = await hasta(g, () => MR.estado.tamano === 1280, 9000), en = await dato(g, () => P.tams.join()); await g.evaluate(() => P.ms = 150); const baja = await hasta(g, () => MR.estado.tamano === 960, 5000);
  ok("resolución: sube con teléfono rápido y baja si se alenta", sube && en === "960,1280" && baja, en); await revienta(g); g = await nueva({ cx, ini: HD }); let e = await dato(g, G1); ok("  si se cierra con más resolución, sigue en la gráfica con menos", e.forzar == null && e.gpu.tope === 0 && e.gpu.tam === 0, JSON.stringify(e.gpu));
  await camara(g); await esp(3500); e = await dato(g, () => MR.estado.tamano); ok("  y ya no sube", e === 640, e);
  await g.evaluate(() => { const q = P.lee("gpu"); Object.assign(q, { tam: 1, tope: 1 }); localStorage.setItem("mr.gpu", JSON.stringify(q)); }); await revienta(g); g = await nueva({ cx, ini: HD }); e = await dato(g, G1); ok("  dos cierres por resolución no apagan la gráfica", e.forzar == null && e.gpu.tope === 0 && !e.gpu.caidas, JSON.stringify(e.gpu)); await cx.close();
  g = await nueva({ ini: "addEventListener('DOMContentLoaded', () => { P.ms = 45; P.w = 720; P.h = 1280; })" }); await camara(g); await esp(3500); ok("  un teléfono lento se queda en 640", await dato(g, () => MR.estado.tamano) === 640); await g.cx.close();
}
for (const demora of [500, 900]) { // con una IA lenta la caja no parpadea
  const g = await nueva({ ini: `P.demora = ${demora}` }); await camara(g); await esp(3000); const v = await dato(g, async () => { let si = 0, n = 0; const t = performance.now(); while (performance.now() - t < 3000) { await new Promise(r => requestAnimationFrame(r)); n++; si += [...MR.pistas.values()].some(p => p.dibuja) && P.pinta() ? 1 : 0; } return Math.round(100 * si / n); });
  ok(`IA que tarda ${demora} ms: la caja se queda puesta`, v === 100, v + " %"); await g.cx.close();
}
{ // la IA se abre otra vez: no se ve una imagen vieja
  const g = await nueva(); await camara(g); await esp(800); const v = await dato(g, async () => { P.modo = "no"; await new Promise(r => setTimeout(r, 300)); const antes = MR.estado.tCuadro; P.ia.dice({ t: "abriendo", via: "webgpu" }); await new Promise(r => setTimeout(r, 1500)); P.modo = "bien"; P.ia.dice({ t: "lista", equipo: "gráfica", modelo: "rapido" }); P.ia.dice({ t: "libre", id: P.debe }); let peor = 0; const t = performance.now(); while (performance.now() - t < 1500) { await new Promise(r => requestAnimationFrame(r)); if (MR.estado.tCuadro) peor = Math.max(peor, performance.now() - MR.estado.tCuadro); } return { peor: Math.round(peor), sigue: MR.estado.tCuadro > antes }; });
  ok("al abrirse otra vez la IA no regresa a una imagen vieja", v.sigue && v.peor < 500, JSON.stringify(v)); await g.cx.close();
}
{ // APK: la marca vive en Android. localStorage puede quedarse atrasado si cierran la app desde recientes
  const pon = v => `window.MRAndroid = { quedoViva: () => ${v}, ponViva(v) { P.marcas = (P.marcas || []).concat(v); } }; localStorage.setItem("mr.viva", "${!v}"); localStorage.setItem("mr.gpu", "{}");`, L = [];
  for (const v of [false, true]) { const g = await nueva({ ini: pon(v) }); await esp(100); await g.evaluate(() => P.esconde(true)); L.push(await dato(g, () => ({ forzar: P.pedidos[0].forzar, marcas: (P.marcas || []).join() }))); await g.cx.close(); }
  ok("APK: cuenta la marca de Android, no la de localStorage", L[0].forzar == null && L[0].marcas === "false,true,false" && L[1].forzar === "cpu", JSON.stringify(L));
}
{ // iPhone
  const g = await nueva({ ua: "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148", ini: () => Object.defineProperty(navigator, "standalone", { get: () => true }) }); let e = await dato(g, G1); ok("iPhone empieza con el procesador", e.forzar === "cpu" && e.boton === "Probar la gráfica" && /a prueba/.test(e.equipo), JSON.stringify(e));
  await camara(g); ok("  avisa que la pantalla se apaga (iOS 17 instalada)", /Bloqueo automático/.test(await dato(g, () => P.ve("#nota")))); await toca(g, "#b-ajustes"); await esp(300); await g.screenshot({ path: "ver_iphone.png" });
  await Promise.all([g.waitForNavigation(), g.click("#b-grafica")]); await g.waitForFunction(() => window.MR && MR.equipo); e = await dato(g, G1); ok("  la gráfica se prueba desde Ajustes", e.forzar == null && e.boton === "Volver al procesador", JSON.stringify(e));
  await g.evaluateOnNewDocument(() => P.sinGrafica = true); await g.reload(); await g.waitForFunction(() => window.MR && MR.equipo); e = await dato(g, G1); ok("  si la gráfica no abre, lo dice", /procesador/.test(e.equipo) && /no se pudo abrir/.test(e.equipo) && !/a prueba/.test(e.equipo), e.equipo); await g.cx.close();
}
{ // la IA deja de contestar, o el modelo elegido no abre
  const g = await nueva(); await camara(g); await esp(300); const con = await dato(g, () => P.pinta()); await g.evaluate(() => P.modo = "muda"); const s = await hasta(g, () => P.ve("#cuenta") === "IA detenida", 4000); await esp(100); const e = await dato(g, () => ({ cajas: P.pinta(), nota: P.ve("#nota") })); ok("IA que deja de contestar: quita las cajas y avisa", con && s && !e.cajas && /dejó de contestar/.test(e.nota), JSON.stringify(e)); await g.screenshot({ path: "ver_detenida.png" });
  await g.evaluate(() => { P.modo = "bien"; P.ia.cajas(P.debe); }); ok("  si vuelve, sigue sola", await hasta(g, () => P.ve("#cuenta") === "1 persona" && !P.ve("#nota") && P.pinta()));
  await g.evaluate(() => P.sinModelo = "preciso"); await toca(g, "#b-ajustes"); await toca(g, "input[value=preciso]"); await hasta(g, () => P.pedidos.length === 3); await esp(200); const f = await dato(g, () => ({ pedidos: P.pedidos.map(x => x.modelo).join(), guardado: P.lee("ajustes").modelo, nota: P.ve("#nota"), cuenta: P.ve("#cuenta") })); ok("modelo que no abre: regresa al que servía y lo dice", f.pedidos === "rapido,preciso,rapido" && f.guardado === "rapido" && /Preciso no se pudo abrir/.test(f.nota) && f.cuenta === "1 persona", JSON.stringify(f)); await g.cx.close();
}
{ // ningún modelo abre: el aviso dice la verdad también con la cámara encendida
  const g = await b.createBrowserContext().then(x => x.newPage()); g.on("pageerror", e => errores.push(String(e))); await g.evaluateOnNewDocument(FALSO); await g.evaluateOnNewDocument(() => P.sinModelo = "rapido"); await g.goto(U); await hasta(g, () => /no pudo abrir/.test(P.ve("#estado"))); await toca(g, "#b-encender"); const s = await hasta(g, () => P.ve("#cuenta") === "IA detenida" && P.ve("#nota")); const n = await dato(g, () => P.ve("#nota")); ok("IA que nunca abrió: no dice que dejó de contestar", s && /no pudo abrir/.test(n), n); await g.browserContext().close();
}
{ // girar mientras graba: de 360x640 a 640x360. El video debe quedar completo, centrado y con la caja en su lugar (de y = 260 a 381; la placa va encima)
  const g = await nueva({ ini: () => { navigator.canShare = () => true; navigator.share = async () => { P.comp = (P.comp || 0) + 1; if (P.cancela) throw new DOMException("", "AbortError"); }; } }); await camara(g); await toca(g, "#iris"); await esp(500); await g.evaluate(() => { P.w = 640; P.h = 360; }); await hasta(g, () => document.querySelector("#video").videoWidth === 640); await esp(700);
  const e = await dato(g, () => { const L = P.lienzo, W = L.width, H = L.height, d = L.getContext("2d").getImageData(0, 0, W, H).data, px = (x, y) => [...d.subarray(4 * (y * W + x), 4 * (y * W + x) + 3)]; let a = H, z = 0; for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const [r, v, q] = px(x, y); if (q > 180 && v > 120 && r < 140) { a = Math.min(a, y); z = Math.max(z, y); } } return { W, H, arriba: px(180, 60), centro: px(180, 320), caja: [a, z] }; });
  ok("girar mientras graba no deforma ni mueve las cajas", e.W === 360 && e.arriba?.every(v => v < 20) && e.centro[1] > 120 && e.caja[0] > 235 && Math.abs(e.caja[1] - 381) < 12, JSON.stringify(e));
  await g.evaluate(() => P.cancela = true); await toca(g, "#iris"); const s = await hasta(g, () => P.ve("#pendiente")); await g.screenshot({ path: "ver_pendiente.png" }); await g.evaluate(() => P.cancela = false); await g.click("#b-guardar"); ok("cancelar Compartir no pierde la grabación", s && await hasta(g, () => !P.ve("#pendiente")), JSON.stringify(await dato(g, () => P.comp)));
  await toca(g, "#iris"); await esp(400); await g.evaluate(() => P.esconde(true)); const o = await hasta(g, () => P.ve("#pendiente")); ok("grabación que termina con la página escondida queda pendiente", o && await dato(g, () => P.comp) === 2 && !await dato(g, () => P.ve("#nota"))); await g.cx.close();
}
{ // doble toque, y elegir un video mientras abre la cámara
  const g = await nueva({ ini: () => P.tarda = 300 }); await toca(g, "#b-encender"); await toca(g, "#b-encender"); const t = await dato(g, () => P.ve("#b-encender")); await esp(900); const uno = await dato(g, () => P.vivas()); await toca(g, "#b-voltear"); await toca(g, "#b-voltear"); await esp(900); const e = await dato(g, () => ({ vivas: P.vivas(), cam: P.cam.join() })); ok("doble toque: una sola cámara encendida", t === "Abriendo la cámara…" && uno === 1 && e.vivas === 1 && e.cam === "environment,user", JSON.stringify(e));
  await toca(g, "#b-voltear"); await g.evaluate(() => { const d = new DataTransfer(), i = document.querySelector("#archivo"); d.items.add(new File(["x"], "x.mp4", { type: "video/mp4" })); i.files = d.files; i.dispatchEvent(new Event("change")); }); await esp(900); ok("  un video elegido mientras abre la cámara la apaga", await dato(g, () => P.vivas()) === 0); await g.cx.close();
}
{ // la cámara se congela; en el APK, además, se suelta al salir
  let g = await nueva(); await camara(g); await g.evaluate(() => P.congela = true); const s = await hasta(g, () => P.cam.length === 2, 7000); await g.evaluate(() => P.congela = false); ok("cámara congelada: la pide otra vez", s && await hasta(g, () => P.ve("#cuenta") === "1 persona" && P.vivas() === 1), await dato(g, () => P.cam.join())); await g.cx.close();
  g = await nueva(); await g.evaluate(() => P.negra = true); await toca(g, "#b-encender"); const q = await hasta(g, () => !document.querySelector("#b-encender").disabled && P.ve("#nota"), 20000), u = await dato(g, () => ({ pedidas: P.cam.length, nota: P.ve("#nota") })); await g.evaluate(() => P.negra = false); await g.click("#b-encender"); ok("cámara que abre sin imagen: insiste, avisa y no deja el botón trabado", q && u.pedidas === 4 && /toca Encender la cámara/.test(u.nota) && await hasta(g, () => P.ve("#cuenta") === "1 persona" && P.vivas() === 1), JSON.stringify(u));
  await g.evaluate(() => { P.ocupada = P.congela = true; }); const r = await hasta(g, () => /no respondió/.test(P.ve("#nota")), 7000), t = await dato(g, () => P.ve("#cuenta")); await toca(g, "#iris"); await esp(200); ok("cámara que ya no abre: no sigue contando gente ni graba", r && t === "Cámara detenida" && await dato(g, () => !MR.estado.graba), t);
  await g.evaluate(() => { P.ocupada = P.congela = false; }); ok("  y cuando la sueltan, sigue sola", await hasta(g, () => P.ve("#cuenta") === "1 persona" && !P.ve("#nota"), 7000)); await g.cx.close();
  g = await nueva({ ini: () => { window.MRAndroid = { empezar() { P.bytes = P.trozos = 0; return true; }, parte(n, x) { P.bytes += atob(x).length; P.trozos++; return !P.lleno; }, terminar: () => true, tirar() { P.tirados = (P.tirados || 0) + 1; } }; Blob.prototype.arrayBuffer = (de => function () { P.mayor = Math.max(P.mayor || 0, this.size); return de.call(this); })(Blob.prototype.arrayBuffer); } });
  await camara(g); await g.evaluate(() => P.esconde(true)); const f = await dato(g, () => ({ vivas: P.vivas(), cajas: P.pinta() })); await g.evaluate(() => P.esconde(false)); ok("APK: al volver se enciende la cámara", f.vivas === 0 && !f.cajas && await hasta(g, () => P.ve("#cuenta") === "1 persona" && P.vivas() === 1), JSON.stringify(f));
  await g.evaluate(() => P.ruido = true); await toca(g, "#iris"); await esp(2000); await toca(g, "#iris"); await hasta(g, () => /Películas/.test(P.ve("#nota"))); const e = await dato(g, () => ({ grabado: MR.grabado, bytes: P.bytes, trozos: P.trozos, mayor: P.mayor, nota: P.ve("#nota") })); ok("APK: guarda por partes y completo", e.trozos > 1 && e.bytes === e.grabado && e.mayor <= 294912, JSON.stringify(e));
  await g.evaluate(() => P.lleno = true); await toca(g, "#iris"); await esp(600); await toca(g, "#iris"); const n = await hasta(g, () => P.ve("#pendiente") && /No se pudo guardar/.test(P.ve("#nota")) && P.tirados === 1); await g.evaluate(() => P.lleno = false); await toca(g, "#b-guardar"); ok("  sin espacio: avisa y deja intentarlo otra vez", n && await hasta(g, () => !P.ve("#pendiente"))); await g.cx.close();
}
{ // la primera visita no se recarga mientras se pide el permiso de la cámara
  const g = await nueva({ q: "?sw=1", ini: () => { P.tarda = 1e8; addEventListener("load", () => document.querySelector("#b-encender").click()); } }); const s = await hasta(g, () => navigator.serviceWorker.controller, 8000); await esp(600); const e = await dato(g, () => ({ tipo: performance.getEntriesByType("navigation")[0].type, marca: sessionStorage.getItem("mr.sw"), pedidas: P.cam.length })); ok("no se recarga mientras pide el permiso", s && e.tipo === "navigate" && e.marca === null && e.pedidas === 1, JSON.stringify(e)); await g.cx.close();
}
{ // ia.js de verdad (procesador): fallan los cuadros y se abre otra vez sola
  const g = await nueva({ q: "?ia=cpu", real: true, ini: () => { const W = Worker; window.Worker = function () { const x = new XMLHttpRequest(), B = new URL(".", location.href).href; x.open("GET", "ia.js", false); x.send(); return window.TR = new W(URL.createObjectURL(new Blob([x.responseText.replaceAll('"./ort/', `"${B}ort/`).replaceAll("self.location.href", JSON.stringify(B)).replace('"mr_seguidor.wasm"', JSON.stringify(B + "mr_seguidor.wasm")).replace("`modelos/", "`" + B + "modelos/"), `\nconst recibe = onmessage; onmessage = e => { if (e.data.t !== "rompe") return recibe(e); sesion.run = () => { throw Error("gráfica perdida"); }; };`], { type: "text/javascript" })), { type: "module" }); }; } });
  await g.click("#b-encender"); await hasta(g, () => MR.estado.nCuadro > 2 && !MR.estado.callada, 15000); await g.evaluate(() => TR.postMessage({ t: "rompe" })); const f = await hasta(g, () => MR.avisos.length >= 5, 8000), s = await hasta(g, () => MR.estado.lista && !MR.estado.callada && MR.ms > 0, 20000), e = await dato(g, () => ({ avisos: MR.avisos.length, cuenta: document.querySelector("#cuenta").textContent, equipo: MR.equipo })); ok("5 cuadros fallidos: la IA se abre otra vez sola", f && s && e.avisos === 5, JSON.stringify(e)); await g.cx.close();
}
{ // actualización: de la 1.9.2 (todo en un caché) a esta, y de esta a una siguiente. La IA no se baja otra vez y abre sin internet
  const tipo = { html: "text/html", js: "text/javascript", mjs: "text/javascript", css: "text/css", wasm: "application/wasm" }; let modo = "vieja", caido = false, bajadas = 0;
  const viejo = `const V = "mr-1.9.2", ${sw.match(/BASE = \[.*?\]/s)[0]}; self.addEventListener("install", e => e.waitUntil(caches.open(V).then(c => c.addAll(BASE)).then(() => self.skipWaiting()))); self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));` + sw.slice(sw.indexOf("const aislar")).replace("esIA(u) ? IA : V", "V");
  const srv = http.createServer((q, r) => { const f = new URL(q.url, "http://x").pathname.replace(/^\/app\//, "") || "index.html"; if (caido) return q.socket.destroy(); if (/^(ort|modelos)\//.test(f)) bajadas++; const a = path.join(APP, f); if (!fs.existsSync(a)) { r.writeHead(404); return r.end(); } r.writeHead(200, { "Content-Type": tipo[f.split(".").pop()] || "application/octet-stream", "Cache-Control": "no-store" }); r.end(f === "sw.js" ? modo === "vieja" ? viejo : modo === "esta" ? sw : sw.replace(`"mr-${VER}"`, '"mr-99.0.0"') : fs.readFileSync(a)); });
  await new Promise(s => srv.listen(0, "127.0.0.1", s)); const base = `http://localhost:${srv.address().port}/app/`, tiene = (g, k, ms = 15000) => hasta(g, async k => { if (!await caches.has(k)) return false; const u = (await (await caches.open(k)).keys()).map(x => x.url); return u.filter(x => /\/(ort|modelos)\//.test(x)).length === 4; }, ms, k), cambia = async (g, m, k) => { modo = m; await g.evaluate(async () => { await (await navigator.serviceWorker.getRegistration()).update(); }); return hasta(g, async (k, ia) => (await caches.keys()).sort().join() === [k, ia].sort().join(), 20000, k, IA); };
  const g = await nueva({ base, q: "?sw=1&ia=cpu", real: true }); await hasta(g, () => crossOriginIsolated && window.MR && MR.equipo, 20000); const a = await tiene(g, "mr-1.9.2"); bajadas = 0;
  const s1 = await cambia(g, "esta", "mr-" + VER), t1 = await tiene(g, IA), s2 = await cambia(g, "siguiente", "mr-99.0.0"), t2 = await tiene(g, IA); ok("la actualización conserva la IA guardada", a && s1 && t1 && s2 && t2 && !bajadas, JSON.stringify({ a, s1, t1, s2, t2, bajadas }));
  caido = true; await g.goto(base + "?sw=1&ia=cpu").catch(() => { }); ok("  y después abre sin internet", await hasta(g, () => window.MR && MR.equipo, 20000), await dato(g, () => MR.equipo)); await g.cx.close();
  caido = false; modo = "esta"; const n = await nueva({ base, q: "?sw=1&ia=cpu", real: true, ini: () => sessionStorage.setItem("mr.sw", "1") }); ok("IA cargada antes que el modo sin internet: también se guarda", await tiene(n, IA), await dato(n, () => `aislada: ${crossOriginIsolated}`)); await n.cx.close(); srv.closeAllConnections(); srv.close();
}
ok("sin errores de página en los casos nuevos", !errores.length, errores.slice(0, 3).join(" | "));
}
await b.close(); console.log(mal ? `${mal} FALLAS` : "TODO BIEN", `(${Math.round(performance.now() / 1000)} s)`);
