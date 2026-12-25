// Prueba la app en Chrome real: cámara simulada, gráfica y procesador, modo lejos, grabar, registro y sin internet.
import p from "puppeteer-core"; import fs from "fs"; import path from "path";
const U = process.env.MR_URL || "http://localhost:8097/app/", aq = process.cwd(), dl = path.join(aq, "descargas"); fs.rmSync(dl, { recursive: true, force: true }); fs.mkdirSync(dl);
const b = await p.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: true, userDataDir: path.join(aq, "perfil" + Date.now()), args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", `--use-file-for-fake-video-capture=${path.join(aq, "cam.y4m")}`, "--enable-unsafe-webgpu", "--autoplay-policy=no-user-gesture-required"] });
const esp = ms => new Promise(r => setTimeout(r, ms)); let mal = 0; const ok = (n, v, x = "") => { console.log(v ? "BIEN" : "MAL ", n, x); if (!v) mal++; };
async function abre(q = "") { const g = await b.newPage(); g.er = []; g.on("pageerror", e => g.er.push(String(e))); await g.setViewport({ width: 390, height: 844, deviceScaleFactor: 2, isMobile: true, hasTouch: true }); await g.goto(U + q); await esp(2500); await g.waitForFunction(() => window.MR && MR.equipo, { timeout: 40000 }); return g; }
const est = g => g.evaluate(() => ({ iso: crossOriginIsolated, equipo: MR.equipo, fps: +MR.fps.toFixed(1), ms: Math.round(MR.ms), n: MR.pistas.size, av: MR.avisos.map(a => a.via + ": " + a.m).slice(0, 3), txt: document.querySelector("#cuenta").textContent }));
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
await b.close(); console.log(mal ? `${mal} FALLAS` : "TODO BIEN");
