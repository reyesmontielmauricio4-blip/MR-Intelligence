"""Juez único de MR v1.9: mide YOLO y D-FINE (y su unión) con las MISMAS fotos y la MISMA cuenta de mAP (la de Ultralytics).
  py juez.py salida.txt busca|resto|chico MODELO [MODELO ...]
MODELO = ruta.pt (YOLO)  |  dfine:x:640:estira:ruta.pth  |  A&B (une las cajas de los dos: WBF)
Conjuntos: general (COCO val a 640), dron (VisDrone val, tamaño grande), noche (COCO oscurecido)."""
import os, sys, time
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path[:0] = ["v19", "."]
from concurrent.futures import ThreadPoolExecutor
import cv2, numpy as np, torch
from ultralytics.utils.metrics import ap_per_class, box_iou
UM = torch.linspace(0.5, 0.95, 10)
VEH = [0, 1, 2, 3, 5, 7]


def fotos(conj, tam):
    if conj == "noche":
        y = open("datos_noche/val_noche.yaml", encoding="utf-8").read(); import yaml
        y = yaml.safe_load(y); v = y["val"]; v = v if os.path.isabs(v) else os.path.join(y.get("path", ""), v)
        import glob
        l = [x.strip() for x in open(v)] if v.endswith(".txt") else sorted(glob.glob(v + "/*.jpg"))
        return l[::4] if tam == "chico" else l
    l = [x.strip() for x in open({"general": "v18/coco_", "dron": "v18/vis_"}[conj] + ("busca" if tam == "chico" else tam) + ".txt")]
    return l[::4] if tam == "chico" else l


def verdad(f, h, w):
    t = f.replace("\\", "/").replace("/images/", "/labels/").rsplit(".", 1)[0] + ".txt"
    a = np.loadtxt(t, ndmin=2) if os.path.exists(t) and os.path.getsize(t) else np.zeros((0, 5))
    c = a[:, 1:5] * [w, h, w, h]
    return a[:, 0], np.c_[c[:, :2] - c[:, 2:] / 2, c[:, :2] + c[:, 2:] / 2]


def aciertos(p, gc, gb):
    ok = np.zeros((len(p), 10), bool)
    if not len(p) or not len(gb): return ok
    u = box_iou(torch.tensor(gb).float(), torch.tensor(p[:, :4]).float()) * (torch.tensor(gc)[:, None] == torch.tensor(p[:, 5])[None])
    u = u.numpy()
    for i, t in enumerate(UM.tolist()):
        m = np.array(np.nonzero(u >= t)).T
        if len(m):
            m = m[u[m[:, 0], m[:, 1]].argsort()[::-1]]
            m = m[np.unique(m[:, 1], return_index=True)[1]]; m = m[np.unique(m[:, 0], return_index=True)[1]]
            ok[m[:, 1], i] = True
    return ok


def unir(listas, pesos, um=0.6):
    """WBF: junta las cajas de varios modelos que coinciden (misma clase, IoU > um) promediando por confianza."""
    a = np.concatenate([np.c_[l, np.full(len(l), i)] for i, l in enumerate(listas)]); sal = []
    for c in np.unique(a[:, 5]):
        q = a[a[:, 5] == c]; q = q[(-q[:, 4]).argsort()]; libres = np.ones(len(q), bool)
        U = box_iou(torch.tensor(q[:, :4]), torch.tensor(q[:, :4])).numpy()
        for i in range(len(q)):
            if not libres[i]: continue
            g = np.flatnonzero(libres & (U[i] > um)); _, pri = np.unique(q[g, 6], return_index=True); g = g[pri]; libres[g] = False
            w = q[g, 4] * np.array(pesos)[q[g, 6].astype(int)]
            sal.append(np.r_[(q[g, :4] * w[:, None]).sum(0) / w.sum(), w.sum() / sum(pesos), c])
    s = np.array(sal).reshape(-1, 6)
    return s[(-s[:, 4]).argsort()][:300]


class Yolo:
    def __init__(self, ruta, tam):
        from ultralytics import YOLO
        self.m, self.t = YOLO(ruta, task="detect"), tam; self.e = ruta.endswith(".engine")
    def lote(self, ims):
        k = {} if self.e or not torch.cuda.is_available() else {"quantize": 16}
        r = sum((self.m.predict([i], imgsz=self.t, conf=0.001, iou=0.7, max_det=300, verbose=False, **k) for i in ims), []) if self.e else \
            self.m.predict(ims, imgsz=self.t, conf=0.001, iou=0.7, max_det=300, verbose=False, **k)
        return [x.boxes.data.cpu().numpy() for x in r]


def abrir(s, conj):
    if "&" in s:
        a = [abrir(x, conj) for x in s.split("&")]
        return lambda ims: [unir(l, [1.0] * len(a)) for l in zip(*[f(ims) for f in a])]
    if s.startswith("dfine:"):
        from dfine_mr import Predictor
        _, letra, t, aj, ruta = s.split(":", 4); t = [int(x) for x in t.split(",")]
        return Predictor(ruta, letra, t[-1] if conj == "dron" else t[0], aj).lote
    return Yolo(s, 1280 if conj == "dron" else 640).lote


def medir(s, conj, tam):
    f, L, t0 = abrir(s, conj), fotos(conj, tam), time.time(); T, C, P, G = [], [], [], []
    n = 4 if conj == "dron" else 8
    with ThreadPoolExecutor(4) as ex:
        cola = [ex.submit(lambda q: [cv2.imread(x) for x in q], L[i:i + n]) for i in range(0, len(L), n)]
        for i, c in enumerate(cola):
            ims = c.result(); cola[i] = None
            for r, x, im in zip(f(ims), L[i * n:i * n + n], ims):
                r = r[r[:, 5] < 80]                                  # "persona completa" no existe en estas fotos: se mide aparte (MOT16)
                gc, gb = verdad(x, *im.shape[:2])
                if conj == "dron": k = np.isin(gc, VEH); gc, gb = gc[k], gb[k]; r = r[np.isin(r[:, 5], VEH)]
                T.append(aciertos(r, gc, gb)); C.append(r[:, 4]); P.append(r[:, 5]); G.append(gc)
    r = ap_per_class(np.concatenate(T), np.concatenate(C), np.concatenate(P), np.concatenate(G))
    ap, cl = r[5], r[6].astype(int).tolist(); per = ap[cl.index(0)]
    return dict(map=ap.mean(), map50=ap[:, 0].mean(), per=per.mean(), per50=per[0], s=time.time() - t0, n=len(L))


if __name__ == "__main__":
    sal, tam = sys.argv[1:3]; cj = os.environ.get("CONJ", "general,dron,noche").split(",")
    for s in sys.argv[3:]:
        r = {c: medir(s, c, tam) for c in cj}
        t = f">> {s} [{tam}] " + " · ".join(f"{c}: mAP {v['map']:.3f} mAP50 {v['map50']:.3f} persona {v['per']:.3f}/{v['per50']:.3f} ({v['n']} fotos, {v['s']:.0f} s)" for c, v in r.items())
        print(t, flush=True); open(sal, "a", encoding="utf-8").write(t + "\n"); torch.cuda.empty_cache()
