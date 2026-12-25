"""Banco de MR v1.8: DRON, PERSONAS y CÁMARAS DE VIGILANCIA con el mismo juez, repetible y rápido.

El detector se corre UNA vez por modelo (con GPU) y sus detecciones se guardan; después el motor completo corre en CPU con
esas detecciones, así cada cambio del seguidor o de la caja se mide en ~1 minuto y siempre contra lo mismo.

Conjuntos (respuestas hechas por personas):
  personas   MOT16, 7 videos de calle (4 con la cámara en movimiento)
  camaras    UA-DETRAC, 8 cámaras de tráfico. No etiqueta motos ni bicicletas: las que ve el motor no cuentan, ni bien ni mal
  dron       12 vuelos simulados sobre fotos reales de dron (VisDrone val): la "cámara" avanza, gira, hace zoom y vibra.
             Nada se mueve de verdad en la foto, así que todo objeto marcado ACTIVO o con velocidad es un error medible.

Mide:
  MOTA / IDF1 / cambios de ID     (juez oficial de MOT16: los maniquíes, reflejos y gente en vehículos no cuentan)
  hitbox  = IoU medio entre la caja que ve el usuario y el objeto real; "floja" = % de cajas con IoU < 0.6
  falsos activos / km/h falsos    (solo dron)

Uso:
  py -3 pruebas/banco_v18.py grabar modelos/mr_v17_1280.engine v17        (GPU)
  py -3 pruebas/banco_v18.py grabar modelos/mr_v19_1280x736.engine v19    (GPU; también sus pesos: dfine:x:1280x736:franja:ruta.pth)
  py -3 pruebas/banco_v18.py medir v17 "etiqueta" [personas,camaras,dron]  (CPU; acepta las variables MR_*)
Cada línea termina con la huella del motor (código, reglas del banco y variables MR_*): dos modelos solo se comparan si la tienen igual.
"""
import glob
import os
import sys
import time

if len(sys.argv) > 1 and sys.argv[1] == "medir" and os.environ.get("MR_VERIF", "0") != "1":      # el verificador sí necesita la tarjeta
    os.environ["CUDA_VISIBLE_DEVICES"] = ""          # no tocar la tarjeta de video
os.environ.setdefault("OMP_NUM_THREADS", "1")
AQUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# MR_CODIGO = carpeta con otra versión del motor (por ejemplo respaldo_24dic) para comparar antes / después
sys.path[:0] = [os.environ.get("MR_CODIGO", AQUI), os.path.join(AQUI, "pruebas"), AQUI]

import cv2
import numpy as np

DATOS = os.environ.get("MR_DATOS", os.path.join(os.path.dirname(AQUI), "datasets_mr"))
CACHE = os.path.join(AQUI, "v18", "cache")
MAX_MOT, MAX_DETRAC, MAX_DRON = 450, 250, 75
DISTRACTORES = (2, 7, 8, 12)                         # MOT16: gente en vehículos, estática, distractor, reflejo
VIS_FAM = {1: "PER", 2: "PER", 3: "VEH", 4: "VEH", 5: "VEH", 6: "VEH", 9: "VEH", 10: "VEH"}


def huella(*mas):
    """Con qué se midió: el motor, el núcleo en C++, este banco, los archivos de mas y las variables MR_* que cambian el resultado."""
    import hashlib
    h = hashlib.sha1()
    for f in ("rastreador.py", "seguidor_rapido.py", "hud.py", "modelos_mr.py", "clases.py", "nucleo/__init__.py", "nucleo/mr_seguidor.dll", "nucleo/mr_seguidor.so", "nucleo/mr_seguidor.dylib",
              "pruebas/banco_v18.py", "pruebas/banco_corredores.py", "pruebas/detrac.py", *mas):          # hud.py: ahí están los filtros que suavizan las cajas
        ruta = next((r for d in (os.environ.get("MR_CODIGO", AQUI), AQUI) if os.path.exists(r := os.path.join(d, f))), None)
        if ruta:
            with open(ruta, "rb") as a:
                h.update(a.read())
    h.update(repr(sorted((k, v) for k, v in os.environ.items() if k.startswith("MR_") and k not in ("MR_PROC", "MR_DATOS", "MR_CODIGO", "MR_CACHE_DIBUJO"))).encode())
    return h.hexdigest()[:6]


def cuentan(conj, objetivos):
    """Los objetivos que se pueden juzgar: UA-DETRAC no etiquetó motos ni bicicletas, así que cobrarlas castigaba al modelo que mejor las ve."""
    return [o for o in objetivos if conj != "camaras" or o["clase"] not in ("moto", "bicicleta")]


def iou(a, b):
    a, b = np.asarray(a, float).reshape(-1, 4), np.asarray(b, float).reshape(-1, 4)
    i = np.clip(np.minimum(a[:, None, 2:], b[None, :, 2:]) - np.maximum(a[:, None, :2], b[None, :, :2]), 0, None).prod(2)
    return i / np.maximum((a[:, 2:] - a[:, :2]).prod(1)[:, None] + (b[:, 2:] - b[:, :2]).prod(1)[None] - i, 1e-6)


# ---------- conjuntos: cada uno entrega (nombre, fps, cuadros, gt) ; gt(i) -> (ids, cajas, familias, cajas_que_no_cuentan) ----------
def mot(seq):
    d = f"{DATOS}/MOT16/train/{seq}"
    fps = float(next(l for l in open(d + "/seqinfo.ini") if l.startswith("frameRate")).split("=")[1])
    g = np.loadtxt(d + "/gt/gt.txt", delimiter=",")
    imgs = sorted(glob.glob(d + "/img1/*.jpg"))[:MAX_MOT]

    def gt(i):
        f = g[g[:, 0] == i + 1]
        c = np.c_[f[:, 2], f[:, 3], f[:, 2] + f[:, 4], f[:, 3] + f[:, 5]]
        si, no = (f[:, 6] == 1) & (f[:, 7] == 1), np.isin(f[:, 7], DISTRACTORES)
        return f[si, 1].astype(int).tolist(), c[si], ["PER"] * int(si.sum()), c[no]
    return fps, len(imgs), lambda i: cv2.imread(imgs[i]), gt, ("PER",)


def detrac(seq):
    from detrac import leer, dentro
    g, ign = leer(seq)
    imgs = sorted(glob.glob(f"{DATOS}/UADETRAC/test/{seq}/img*.jpg"))[:MAX_DETRAC]

    def gt(i):
        n = int(os.path.basename(imgs[i])[3:8]); z = ign.get(n, [])
        f = [(k, c) for k, c in g.get(n, []) if not dentro(c, z)]
        return [k for k, _ in f], np.array([c for _, c in f]).reshape(-1, 4), ["VEH"] * len(f), np.array(z).reshape(-1, 4)
    return 25.0, len(imgs), lambda i: cv2.imread(imgs[i]), gt, ("VEH",)


def _fotos_dron():
    """12 fotos de VisDrone val, repartidas, grandes y con al menos 15 objetos."""
    d = f"{DATOS}/VisDrone/VisDrone2019-DET-val"
    buenas = [a for a in sorted(glob.glob(d + "/annotations/*.txt")) if sum(1 for _ in open(a)) >= 15]
    return [os.path.splitext(os.path.basename(a))[0] for a in buenas[:: len(buenas) // 12][:12]]


def dron(nom):
    d = f"{DATOS}/VisDrone/VisDrone2019-DET-val"
    im = cv2.imread(f"{d}/images/{nom}.jpg"); H, W = im.shape[:2]
    a = np.array([[int(v) for v in l.strip().strip(",").split(",")[:8]] for l in open(f"{d}/annotations/{nom}.txt")])
    k = sum(map(ord, nom)); r = np.random.default_rng(k)
    base = max(1280 / W, 720 / H) * 1.35                 # la vista cubre ~3/4 de la foto
    f1, f2, f3, f4 = r.uniform(0, 6.28, 4); vib = 5.0 if k % 2 else 0.8
    ruido = r.normal(0, vib, (MAX_DRON, 2))

    def M(i):
        t = i / 25
        s = base * (1 + 0.16 * np.sin(1.3 * t + f1)); ang = 7 * np.sin(0.9 * t + f2)
        px, py = (W - 1280 / base) / 2, (H - 720 / base) / 2
        cx, cy = W / 2 + 0.8 * px * np.sin(0.8 * t + f3), H / 2 + 0.8 * py * np.sin(1.1 * t + f4)
        m = cv2.getRotationMatrix2D((cx, cy), ang, s)
        m[:, 2] += np.array([640 - cx, 360 - cy]) + ruido[i]
        return m, s

    def cuadro(i):
        return cv2.warpAffine(im, M(i)[0], (1280, 720), flags=cv2.INTER_AREA if base < 1 else cv2.INTER_LINEAR,
                              borderValue=(114, 114, 114))

    def gt(i):
        m, s = M(i)
        c = np.c_[a[:, 0] + a[:, 2] / 2, a[:, 1] + a[:, 3] / 2] @ m[:, :2].T + m[:, 2]
        t = a[:, 2:4] * s / 2
        c = np.c_[c - t, c + t]
        v = np.c_[np.clip(c[:, 0::2], 0, 1280), np.clip(c[:, 1::2], 0, 720)][:, [0, 2, 1, 3]]
        area = lambda b: np.maximum((b[:, 2:] - b[:, :2]).prod(1), 1e-6)
        vis = area(v) / area(c)
        cuenta = np.isin(a[:, 5], list(VIS_FAM)) & (a[:, 7] < 2) & (vis > 0.6) & ((c[:, 3] - c[:, 1]) >= 14)
        fuera = ~cuenta & (vis > 0.05)
        return np.flatnonzero(cuenta).tolist(), v[cuenta], [VIS_FAM[x] for x in a[cuenta, 5]], v[fuera]
    return 25.0, MAX_DRON, cuadro, gt, ("PER", "VEH")


def mundo(nom):
    """v1.9: vuelos por ciudades 3D (v19/mundo/mundo.py). Hay profundidad, cosas que se tapan y objetos que sí se mueven, con respuesta exacta.
    Sirve para el seguidor, NO para decidir entre detectores: la v1.9 entrenó con fotos de este mismo generador y la v1.8 no."""
    d = f"{DATOS}/v19/videos/{nom}"
    g = np.loadtxt(d + "/gt.csv", delimiter=",", ndmin=2); imgs = sorted(glob.glob(d + "/img1/*.jpg"))

    def gt(i):
        f = g[g[:, 0] == i].copy(); per = f[:, 6] == 0
        f[per, 2:6] = f[per, 9:13]                          # personas: cuerpo completo, como en MOT16
        h = f[:, 5] - f[:, 3]
        si = (f[:, 7] >= 0.35) & (h >= 14) & (f[:, 4] - f[:, 2] >= 6)
        return f[si, 1].astype(int).tolist(), f[si, 2:6], ["PER" if k == 0 else "VEH" for k in f[si, 6]], f[~si, 2:6]
    gt.mueve = {int(k): bool(v) for k, v in g[:, [1, 8]]}
    return 25.0, len(imgs), lambda i: cv2.imread(imgs[i]), gt, ("PER", "VEH")


def secuencias(conj):
    if conj == "mundo":
        return [(mundo, s) for s in sorted(os.listdir(f"{DATOS}/v19/videos"))]
    if conj == "personas":
        return [(mot, s) for s in sorted(os.listdir(f"{DATOS}/MOT16/train"))]
    if conj == "camaras":
        return [(detrac, s) for s in sorted(os.listdir(f"{DATOS}/UADETRAC/test"))[::5]]
    return [(dron, s) for s in _fotos_dron()]


def grabar(modelo, nombre, conjuntos):
    from ultralytics import YOLO
    from clases import COCO_A_NUESTRA
    from detector_mr import es_mio
    os.makedirs(CACHE, exist_ok=True)
    if es_mio(modelo) or modelo.startswith("dfine:") or "&" in modelo:       # D-FINE: por el mismo código de la app (confianza, cuerpos y repetidas) y a su tamaño
        sys.path.insert(0, os.path.join(AQUI, "v19"))
        from juez import como_app
        ver = como_app(modelo)
        for conj in conjuntos:
            c, t0 = {}, time.time()
            for f, s in secuencias(conj):
                _, n, cuadro, _, _ = f(s)
                for i in range(n):
                    c[f"{s}/{i}"] = ver(cuadro(i)).astype(np.float32)
            np.savez_compressed(f"{CACHE}/{nombre}_{conj}.npz", **c)
            print(f"{nombre} {conj}: {len(c)} cuadros, {time.time() - t0:.0f} s", flush=True)
        return
    m = YOLO(modelo, task="detect"); medio = {} if modelo.endswith(".engine") else {"quantize": 16}
    for conj in conjuntos:
        c, t0 = {}, time.time()
        for f, s in secuencias(conj):
            _, n, cuadro, _, _ = f(s)
            for i in range(n):
                r = m.predict(cuadro(i), conf=0.10, classes=sorted(COCO_A_NUESTRA), imgsz=1280, verbose=False, agnostic_nms=True, **medio)[0]
                c[f"{s}/{i}"] = r.boxes.data.cpu().numpy().astype(np.float32)
        np.savez_compressed(f"{CACHE}/{nombre}_{conj}.npz", **c)
        print(f"{nombre} {conj}: {len(c)} cuadros, {time.time() - t0:.0f} s", flush=True)


def correr(arg):
    conj, f, s, nombre = arg
    cv2.setNumThreads(1)
    import torch
    torch.set_num_threads(1)
    import rastreador                                 # noqa: F401  (primero: respeta MR_CODIGO)
    import banco_corredores as B
    import motmetrics as mm

    np.asfarray = lambda a, dtype=float: np.asarray(a, dtype=dtype)
    fps, n, cuadro, gt, fams = getattr(sys.modules[__name__], f)(s)
    z = np.load(f"{CACHE}/{nombre}_{conj}.npz")
    m = B.motor(fps, None, {i: z[f"{s}/{i}"] for i in range(n)})
    juez = f"{CACHE}/juez_{conj}.npz"                      # UA-DETRAC no etiquetó muchos coches reales (lejos, otro sentido)
    juez = np.load(juez) if conj == "camaras" and os.path.exists(juez) else None
    acc = {k: mm.MOTAccumulator(auto_id=True) for k in fams}
    pegado, activos, kmh, tiempo, temblor, previo = [], [], [], 0.0, [], {}
    for i in range(n):
        m.modelo.clave = i; im = cuadro(i)
        t0 = time.perf_counter(); _, info = m.procesar(im, i / fps, dibujar=False); tiempo += time.perf_counter() - t0
        ids, cajas, fam, fuera = gt(i)
        if juez is not None:                              # si YOLO11x (conf >= 0.5) también lo ve, no es error: no cuenta
            jz = juez[f"{s}/{i}"]; jz = jz[(jz[:, 4] >= 0.5) & np.isin(jz[:, 5], (1, 2, 3, 5, 7))][:, :4]
        for k in fams:
            obj = [o for o in cuentan(conj, info["objetivos"]) if o["familia"] == k]
            q = [j for j, x in enumerate(fam) if x == k]
            g = np.asarray(cajas)[q].reshape(-1, 4); h = np.array([o["caja"] for o in obj], float).reshape(-1, 4)
            u = iou(g, h)
            if len(h) and len(fuera):                     # lo que cae en zonas sin respuesta no cuenta (ni bien ni mal)
                from scipy.optimize import linear_sum_assignment
                a, b = linear_sum_assignment(-u); bien = {y for x, y in zip(a, b) if u[x, y] >= 0.5}
                fz = np.asarray(fuera, float); cx, cy = (h[:, 0] + h[:, 2]) / 2, (h[:, 1] + h[:, 3]) / 2
                en = ((fz[:, None, 0] <= cx) & (cx <= fz[:, None, 2]) & (fz[:, None, 1] <= cy) & (cy <= fz[:, None, 3])).any(0) \
                    if conj != "personas" else (iou(fz, h) >= 0.5).any(0)
                if juez is not None and len(jz):
                    en = en | (iou(jz, h) >= 0.5).any(0)
                sigue = [j for j in range(len(h)) if j in bien or not en[j]]
                obj, h, u = [obj[j] for j in sigue], h[sigue], u[:, sigue]
            d = 1 - u; d[u < 0.5] = np.nan
            for x in range(len(g)):                       # temblor: cuánto cambia de golpe el error de la caja (sin contar al objeto)
                y = int(u[x].argmax()) if len(h) else -1
                if y >= 0 and u[x, y] >= 0.5:
                    e = h[y] - g[x]; ant = previo.get((k, ids[q[x]]), [])
                    ant = [v for v in ant if v[0] >= i - 2 and v[1] == obj[y]["id"]] + [(i, obj[y]["id"], e)]
                    if len(ant) == 3:
                        temblor.append(np.abs(ant[2][2] - 2 * ant[1][2] + ant[0][2]).max() / max(g[x][2:] - g[x][:2]) * 100)
                    previo[(k, ids[q[x]])] = ant
            acc[k].update([ids[j] for j in q], [o["id"] for o in obj], d)
            if conj == "dron":
                activos += [bool(o["activo"]) for o in obj]; kmh += [o["kmh"] or 0.0 for o in obj]
            elif conj == "mundo" and len(h):                # ¿acierta en decir quién se mueve y quién no?
                for x in range(len(g)):
                    y = int(u[x].argmax())
                    if u[x, y] >= 0.5:
                        activos.append(bool(obj[y]["activo"]) == gt.mueve[ids[q[x]]])
    for k in fams:
        pegado += (1 - acc[k].mot_events["D"].dropna()).tolist()      # solo cajas emparejadas con su objeto
    mh = mm.metrics.create()
    cu = ["num_objects", "num_misses", "num_false_positives", "num_switches", "idtp", "idfp", "idfn"]
    r = sum(np.array([mh.compute(acc[k], metrics=[x])[x].iloc[0] for x in cu], float) for k in fams)
    return conj, s, r, pegado, activos, kmh, tiempo, n, temblor or [0.0]


def medir(nombre, etiqueta, conjuntos):
    from concurrent.futures import ProcessPoolExecutor
    tareas = [(c, f.__name__, s, nombre) for c in conjuntos for f, s in secuencias(c)]; con = huella()
    with ProcessPoolExecutor(int(os.environ.get("MR_PROC", "3"))) as e:
        res = list(e.map(correr, tareas))
    for c in conjuntos:
        x = [r for r in res if r[0] == c]; o, fn, fp, sw, tp, ifp, ifn = sum(r[2] for r in x)
        p = np.array(sum((r[3] for r in x), []))
        t = (f">> {nombre} · {etiqueta} · {c}{' (sin motos ni bicis)' if c == 'camaras' else ''}: MOTA {100 * (1 - (fn + fp + sw) / o):.1f} · IDF1 {200 * tp / (2 * tp + ifp + ifn):.1f} · cambios {int(sw)} · "
             f"encuentra {100 * (1 - fn / o):.1f} · precisión {100 * (o - fn) / max(1, o - fn + fp):.1f} · hitbox {p.mean():.3f} · floja {100 * (p < .6).mean():.1f} % · "
             f"temblor p90 {np.percentile(sum((r[8] for r in x), []), 90):.1f} %")
        if c == "dron":
            a, k = np.array(sum((r[4] for r in x), [])), np.array(sum((r[5] for r in x), []))
            t += f" · falsos activos {100 * a.mean():.1f} % · km/h falsos {np.median(k):.1f} (p90 {np.percentile(k, 90):.0f})"
        elif c == "mundo":
            t += f" · acierta quién se mueve {100 * np.mean(sum((r[4] for r in x), [])):.1f} %"
        t += f" · {1000 * sum(r[6] for r in x) / sum(r[7] for r in x):.1f} ms CPU · motor {con}"
        print(t, flush=True)
        with open(os.path.join(AQUI, "v18", "banco.txt"), "a", encoding="utf-8") as fo:
            fo.write(t + "\n")


if __name__ == "__main__":
    conj = (sys.argv[4] if len(sys.argv) > 4 else "personas,camaras,dron").split(",")
    grabar(*sys.argv[2:4], conj) if sys.argv[1] == "grabar" else medir(*sys.argv[2:4], conj)
