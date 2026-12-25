"""Benchmark de CRUCES (pedido de Mau): cuando dos vehículos se juntan, se cruzan o uno tapa al otro, la caja NO debe
brincar ni cambiarse de objeto. Usa UA-DETRAC (respuestas humanas). En los cuadros donde un carro de verdad se traslapa
con otro (cruce), mide: cambios de número, qué tan pegada queda la caja (IoU con la respuesta), % de cuadros con la caja
despegada (IoU<0.5) y el brinco de la caja. Uso: py -3 pruebas/cruces.py etiqueta  (MR_SECS, MR_CUADROS, MR_*)"""
import os, sys, glob, time, numpy as np, cv2
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scipy.optimize import linear_sum_assignment
import rastreador as R
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from detrac import BASE, leer, dentro
SECS = sorted(os.listdir(BASE))[::max(1, 40 // int(os.environ.get("MR_SECS", "12")))]
CUADROS = int(os.environ.get("MR_CUADROS", "400"))


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0, min(a[3], b[3]) - max(a[1], b[1])); i = ix * iy
    return i / max(1e-6, (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i)


tot = {"cruce": 0, "iou": [], "despegada": 0, "cambios": 0, "brinco": [], "perdida": 0}
t0 = time.time()
for seq in SECS:
    gt, ign = leer(seq)
    m = R.Motor(os.environ.get("MR_MODELO", "modelos/yolo11m_1280.engine"), fps=25, registro=False, caras=False)
    m.imgsz = int(os.environ.get("MR_IMGSZ", "1280"))
    asig, prev_caja, ult_cruce = {}, {}, {}
    for f in sorted(glob.glob(os.path.join(BASE, seq, "img*.jpg")))[:CUADROS]:
        n = int(os.path.basename(f)[3:8])
        _, info = m.procesar(cv2.imread(f), n / 25, dibujar=False)
        z = ign.get(n, [])
        g = [(i, c) for i, c in gt.get(n, []) if not dentro(c, z)]
        h = [(o["id"], o["caja"]) for o in info["objetivos"] if o["familia"] == "VEH" and not dentro(o["caja"], z)]
        if not g:
            continue
        cruce = {i for i, c in g for j, d in g if i != j and iou(c, d) > 0.1}
        for i in cruce:
            ult_cruce[i] = n
        M = np.zeros((len(g), len(h)))
        for a, (_, c) in enumerate(g):
            for b, (_, d) in enumerate(h):
                M[a, b] = iou(c, d)
        par = {}
        if len(h):
            fa, co = linear_sum_assignment(-M)
            par = {g[a][0]: (h[b][0], h[b][1], M[a, b]) for a, b in zip(fa, co) if M[a, b] > 0.2}
        for i, c in g:
            en = i in cruce or (i in ult_cruce and n - ult_cruce[i] <= 25)        # en cruce o hasta 1 s después
            if not en:
                if i in par: asig[i] = par[i][0]
                continue
            tot["cruce"] += 1
            if i not in par:
                tot["perdida"] += 1
                continue
            hid, hc, v = par[i]
            tot["iou"].append(v)
            tot["despegada"] += v < 0.5
            if i in asig and asig[i] != hid:
                tot["cambios"] += 1
            asig[i] = hid
            if (i, hid) in prev_caja and prev_caja[(i, hid)][0] == n - 1:
                pc = prev_caja[(i, hid)][1]
                lado = max(c[2] - c[0], c[3] - c[1], 1)
                # brinco de la caja relativo al movimiento real del carro
                mov_real = np.array(c) - np.array(prev_caja[(i, hid)][2])
                tot["brinco"].append(np.abs((np.array(hc) - np.array(pc)) - mov_real).max() / lado * 100)
            prev_caja[(i, hid)] = (n, hc, c)
b = np.array(tot["brinco"]) if tot["brinco"] else np.zeros(1)
print(f">> {sys.argv[1] if len(sys.argv) > 1 else 'motor'}: cuadros en cruce {tot['cruce']} · cambios de objeto {tot['cambios']} · "
      f"caja pegada IoU {np.mean(tot['iou']):.3f} · despegada {tot['despegada'] / max(1, tot['cruce']) * 100:.1f} % · "
      f"perdida {tot['perdida'] / max(1, tot['cruce']) * 100:.1f} % · brinco p90 {np.percentile(b, 90):.1f} % p99 {np.percentile(b, 99):.1f} % "
      f"({len(SECS)} sec., {time.time() - t0:.0f} s)", flush=True)
