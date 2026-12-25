"""Benchmark de CARROS con respuestas oficiales: UA-DETRAC (cámaras de tráfico reales, muchos carros lejanos).
MOTA / IDF1 / encuentra / precisión de vehículos del motor real. Zonas 'ignored' del dataset no cuentan.
Uso: py -3 pruebas/detrac.py etiqueta   (MR_MODELO, MR_IMGSZ, MR_SEGUIDOR, MR_SECS=n secuencias, MR_CUADROS=n)"""
import os, sys, glob, time, numpy as np, cv2, csv
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
np.asfarray = lambda a, dtype=float: np.asarray(a, dtype=dtype)
import motmetrics as mm
import rastreador as R
BASE = os.environ.get('MR_DATOS', os.path.expanduser('~/Documents/datasets_mr').replace(chr(92), '/')) + '/UADETRAC/test'
SECS = sorted(os.listdir(BASE))[::max(1, 40 // int(os.environ.get("MR_SECS", "10")))]
CUADROS = int(os.environ.get("MR_CUADROS", "400"))


def leer(seq):
    gt, ign = {}, {}
    with open(os.path.join(BASE, seq, "annotations.csv"), newline="") as f:
        for r in csv.DictReader(f):
            n = int(r["filename"][3:8]); c = [float(r[k]) for k in ("xmin", "ymin", "xmax", "ymax")]
            if r["class"] == "ignored": ign.setdefault(n, []).append(c)
            else: gt.setdefault(n, []).append((int(r["target_id"]), c))
    return gt, ign


def dentro(c, zonas):
    cx, cy = (c[0] + c[2]) / 2, (c[1] + c[3]) / 2
    return any(z[0] <= cx <= z[2] and z[1] <= cy <= z[3] for z in zonas)


def secuencia(seq):
    gt, ign = leer(seq)
    m = R.Motor(os.environ.get("MR_MODELO", "modelos/yolo11m_1280.engine"), fps=25, registro=False, caras=False)
    m.imgsz = int(os.environ.get("MR_IMGSZ", "1280")); m.verificar = os.environ.get("MR_VERIF", "1") == "1"
    acc = mm.MOTAccumulator(auto_id=True); t0 = time.perf_counter()
    imgs = sorted(glob.glob(os.path.join(BASE, seq, "img*.jpg")))[:CUADROS]
    for f in imgs:
        n = int(os.path.basename(f)[3:8])
        _, info = m.procesar(cv2.imread(f), n / 25, dibujar=False)
        z = ign.get(n, [])
        hyp = [(o["id"], o["caja"]) for o in info["objetivos"] if o["familia"] == "VEH" and not dentro(o["caja"], z)]
        g = [(i, c) for i, c in gt.get(n, []) if not dentro(c, z)]
        gb = np.array([[c[0], c[1], c[2] - c[0], c[3] - c[1]] for _, c in g]).reshape(-1, 4)
        hb = np.array([[c[0], c[1], c[2] - c[0], c[3] - c[1]] for _, c in hyp]).reshape(-1, 4)
        acc.update([i for i, _ in g], [h for h, _ in hyp], mm.distances.iou_matrix(gb, hb, max_iou=0.5))
    return acc, len(imgs) / (time.perf_counter() - t0)


if __name__ == "__main__":
    accs, fps = [], []
    for s in SECS:
        a, f = secuencia(s); accs.append(a); fps.append(f)
    mh = mm.metrics.create()
    r = mh.compute_many(accs, metrics=["mota", "idf1", "num_switches", "precision", "recall"], names=SECS, generate_overall=True)
    o = r.loc["OVERALL"]
    print(f">> {sys.argv[1] if len(sys.argv) > 1 else 'motor'}: MOTA {o.mota*100:.1f} · IDF1 {o.idf1*100:.1f} · cambios de ID {int(o.num_switches)} · "
          f"precisión {o.precision*100:.1f} · encuentra {o.recall*100:.1f} · {np.mean(fps):.0f} fps ({len(SECS)} secuencias)", flush=True)
