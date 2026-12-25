// IA de MR Intelligence en el celular. Corre aparte (Web Worker) para que la cámara nunca se trabe.
// Detector: YOLO26 en la gráfica del teléfono (WebGPU) o en su procesador (WebAssembly). Seguidor: nucleo/seguidor.cpp.
// Ninguna imagen sale del teléfono: este archivo no hace ninguna conexión salvo cargar los modelos de esta misma app.
let ort, sesion, C, mem, S, P = {}, permitidas, previo = null, lienzo, cx, gris, gx, equipo = "", tamano = 640, ocupada = false, versionModelo = 0;
let pedido = {}, fallas = 0, buenos = 0, rescates = 0;
const CLASES = [0, 1, 2, 3, 4, 5, 6, 7, 8, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23];
const GW = 192;

async function nucleo() {
  const nada = () => 0, b = await (await fetch("mr_seguidor.wasm")).arrayBuffer();
  const { instance } = await WebAssembly.instantiate(b, { wasi_snapshot_preview1: { fd_close: nada, fd_seek: nada, fd_write: nada } });
  C = instance.exports; C._initialize(); mem = C.memory; S = C.mr_crear();
  P.dets = C.mr_memoria(4 * 6 * 1300); P.sal = C.mr_memoria(4 * 10 * 400); P.cam = C.mr_memoria(24);
  P.a = C.mr_memoria(GW * 260); P.b = C.mr_memoria(GW * 260); P.ok = C.mr_memoria(80); P.crudo = 0; P.nCrudo = 0;
  new Uint8Array(mem.buffer, P.ok, 80).fill(0); for (const c of CLASES) new Uint8Array(mem.buffer, P.ok, 80)[c] = 1;
}

async function abrir(modelo, forzar) {
  pedido = { modelo, forzar }; const mia = ++versionModelo; const gpu = forzar !== "cpu" && !!(self.navigator.gpu && await navigator.gpu.requestAdapter().catch(() => null));
  if (sesion) { const s = sesion; sesion = null; while (ocupada) await new Promise(r => setTimeout(r, 8)); await Promise.race([s.release().catch(() => { }), new Promise(r => setTimeout(r, 2000))]); }      // primero termina el cuadro que va a medias
  for (const via of gpu ? ["webgpu", "wasm"] : ["wasm"]) {
    if (mia !== versionModelo) return; postMessage({ t: "abriendo", via });
    try {
      ort = await import(via === "webgpu" ? "./ort/ort.webgpu.min.mjs" : "./ort/ort.wasm.min.mjs");
      ort.env.wasm.wasmPaths = new URL("./ort/", self.location.href).href; ort.env.wasm.proxy = false;
      ort.env.wasm.numThreads = self.crossOriginIsolated ? Math.max(1, Math.min(4, (navigator.hardwareConcurrency || 4) - 1)) : 1;
      const s = await ort.InferenceSession.create(`modelos/${modelo}.onnx`, { executionProviders: [via], graphOptimizationLevel: "all" });
      const x = new ort.Tensor("float32", new Float32Array(3 * 640 * 384), [1, 3, 640, 384]); const r = await s.run({ images: x }); await leer(r);        // calienta la gráfica
      if (mia !== versionModelo) { await s.release(); return; }
      sesion = s; equipo = via === "webgpu" ? "gráfica" : `procesador, ${ort.env.wasm.numThreads} hilo${ort.env.wasm.numThreads > 1 ? "s" : ""}`; postMessage({ t: "lista", equipo, modelo, archivos: archivos(via, modelo) }); return;
    } catch (e) { postMessage({ t: "aviso", via, m: String(e && e.message || e) }); }
  }
  if (mia === versionModelo) postMessage({ t: "falla" });
}
// lo que hace falta para abrir otra vez sin internet
const archivos = (via, modelo) => { const n = "ort/ort-wasm-simd-threaded" + (via === "webgpu" ? ".asyncify" : ""); return [`ort/ort.${via}.min.mjs`, n + ".mjs", n + ".wasm", `modelos/${modelo}.onnx`].map(u => new URL(u, self.location.href).href); };
// Fallaron 5 cuadros seguidos (por ejemplo, el teléfono reinició la gráfica): se abre otra vez igual, luego con el procesador, y si tampoco, se avisa.
async function rescatar() {
  fallas = buenos = 0; const n = rescates++; if (n < 2) return abrir(pedido.modelo, n ? "cpu" : pedido.forzar);
  const s = sesion; sesion = null; s?.release().catch(() => { }); postMessage({ t: "falla" });
}
async function leer(r) { const s = r.output0 || Object.values(r)[0]; const d = s.data ?? await s.getData(); return [await d, s.dims]; }

async function detectar(bmp, sx, sy, sw, sh, conf, sal0) {
  const e = tamano / Math.max(sw, sh), w = Math.max(32, Math.round(sw * e / 32) * 32), h = Math.max(32, Math.round(sh * e / 32) * 32);
  if (!lienzo || lienzo.width !== w || lienzo.height !== h) { lienzo = new OffscreenCanvas(w, h); cx = lienzo.getContext("2d", { willReadFrequently: true, alpha: false }); }
  cx.drawImage(bmp, sx, sy, sw, sh, 0, 0, w, h);
  const q = cx.getImageData(0, 0, w, h).data, n = w * h, f = new Float32Array(3 * n), k = 1 / 255;
  for (let i = 0, j = 0; i < n; i++, j += 4) { f[i] = q[j] * k; f[n + i] = q[j + 1] * k; f[2 * n + i] = q[j + 2] * k; }
  const [d, dims] = await leer(await sesion.run({ images: new ort.Tensor("float32", f, [1, 3, h, w]) }));
  if (P.nCrudo < d.length) { P.crudo = C.mr_memoria(4 * d.length); P.nCrudo = d.length; }
  new Float32Array(mem.buffer, P.crudo, d.length).set(d);
  return C.mr_leer(P.crudo, dims[1] - 4, dims[2], conf, 0.6, P.ok, sw / w, sh / h, sx, sy, P.dets + 24 * sal0, 300);
}

function camara(bmp, W, H) {                                  // ¿cuánto se movió la mano desde el cuadro anterior?
  const gh = Math.min(256, Math.round(GW * H / W));
  if (!gris || gris.height !== gh) { gris = new OffscreenCanvas(GW, gh); gx = gris.getContext("2d", { willReadFrequently: true, alpha: false }); previo = null; }
  gx.drawImage(bmp, 0, 0, GW, gh); const q = gx.getImageData(0, 0, GW, gh).data, b = new Uint8Array(GW * gh);
  for (let i = 0, j = 0; i < b.length; i++, j += 4) b[i] = (q[j] * 77 + q[j + 1] * 150 + q[j + 2] * 29) >> 8;
  let A = null;
  if (previo && previo.length === b.length) {
    new Uint8Array(mem.buffer, P.a, b.length).set(previo); new Uint8Array(mem.buffer, P.b, b.length).set(b);
    if (C.mr_camara(P.a, P.b, GW, gh, P.cam)) { A = new Float32Array(mem.buffer, P.cam, 6); A[2] *= W / GW; A[5] *= W / GW; }
  }
  previo = b; return A ? Array.from(A) : null;
}

async function cuadro(m) {
  const { bmp, id, lejos, conf } = m, W = bmp.width, H = bmp.height, t0 = performance.now();
  const A = camara(bmp, W, H); let n = await detectar(bmp, 0, 0, W, H, 0.1, 0);
  if (lejos) {                                                // dron y objetos lejanos: además se mira la imagen por pedazos
    const cols = W >= H ? 3 : 2, filas = W >= H ? 2 : 3, tw = W / (cols - 0.2 * (cols - 1)), th = H / (filas - 0.2 * (filas - 1));
    for (let j = 0; j < filas; j++) for (let i = 0; i < cols; i++) n += await detectar(bmp, i * tw * 0.8, j * th * 0.8, tw, th, 0.15, Math.min(n, 900));
    n = C.mr_juntar(P.dets, Math.min(n, 1200), 0.5, 0.7);
  }
  bmp.close();
  if (A) new Float32Array(mem.buffer, P.cam, 6).set(A);
  const k = C.mr_paso(S, P.dets, n, A ? P.cam : 0, P.sal, 400), o = new Float32Array(mem.buffer, P.sal, 10 * k).slice();
  postMessage({ t: "cajas", id, W, H, A, o, ms: performance.now() - t0 }, [o.buffer]);
}

onmessage = async ({ data: m }) => {
  if (m.t === "inicio") { try { await nucleo(); } catch (e) { return postMessage({ t: "falla", m: String(e) }); } await abrir(m.modelo, m.forzar); }
  else if (m.t === "modelo") { fallas = buenos = rescates = 0; await abrir(m.modelo, m.forzar); }
  else if (m.t === "tamano") tamano = m.v;
  else if (m.t === "reiniciar") { C && C.mr_reiniciar(S); previo = null; }
  else if (m.t === "cuadro") {
    if (!sesion || ocupada) { m.bmp.close(); return postMessage({ t: "libre", id: m.id }); }
    ocupada = true; try { await cuadro(m); fallas = 0; if (++buenos > 300) rescates = 0; } catch (e) { fallas++; m.bmp.close(); postMessage({ t: "aviso", via: "cuadro", m: String(e && e.message || e) }); postMessage({ t: "libre", id: m.id }); } ocupada = false;
    if (fallas >= 5) await rescatar();
  }
};
