"""Juez único de MR v1.9: mide YOLO y D-FINE (y su unión) con las MISMAS fotos y la MISMA cuenta de mAP (la de Ultralytics).
  py juez.py salida.txt busca|resto|chico MODELO [MODELO ...]
MODELO = ruta.pt (YOLO)  |  dfine:x:640:estira:ruta.pth  |  A&B (une las cajas de los dos: WBF)
  D-FINE acepta dos tamaños y dos ajustes, general y dron. Como se instala (ancho x alto): dfine:x:640,1280x736:estira,franja:modelos/mr_v19.pth
Conjuntos (variable CONJ, separados por comas): general (COCO val a 640), dron (VisDrone val, tamaño grande), noche (COCO oscurecido),
  inventadas (personas que salen en fotos de COCO val sin ninguna etiquetada, contadas como las muestra la app) e inventadas_hd (lo mismo a 1280).
  Junto a salida.txt dejan una hoja con los recortes de cada modelo: hay que mirarla, porque a COCO le falta etiquetar gente."""
import os, re, sys, time
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path[:0] = ["v19", "."]
from concurrent.futures import ThreadPoolExecutor
import cv2, numpy as np, torch
from ultralytics.utils.metrics import ap_per_class, box_iou
UM = torch.linspace(0.5, 0.95, 10)
VEH = [0, 1, 2, 3, 5, 7]
PRECISO = (736, 1280)                                                 # alto y ancho del modelo grande que se instala (instalar_modelos.MEDIDAS)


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
    """WBF: junta las cajas de varios modelos que coinciden (misma clase, IoU > um) promediando por confianza.
    "Persona completa" (80) solo la tiene D-FINE: se promedia entre los que la dan, o la unión le bajaría la confianza a la mitad."""
    a = np.concatenate([np.c_[l, np.full(len(l), i)] for i, l in enumerate(listas)]); sal = []
    for c in np.unique(a[:, 5]):
        q = a[a[:, 5] == c]; q = q[(-q[:, 4]).argsort()]; libres = np.ones(len(q), bool)
        U = box_iou(torch.tensor(q[:, :4]), torch.tensor(q[:, :4])).numpy(); de = sum(pesos) if c != 80 else sum(pesos[int(i)] for i in np.unique(q[:, 6]))
        for i in range(len(q)):
            if not libres[i]: continue
            g = np.flatnonzero(libres & (U[i] > um)); _, pri = np.unique(q[g, 6], return_index=True); g = g[pri]; libres[g] = False
            w = q[g, 4] * np.array(pesos)[q[g, 6].astype(int)]
            sal.append(np.r_[(q[g, :4] * w[:, None]).sum(0) / w.sum(), w.sum() / de, c])
    s = np.array(sal).reshape(-1, 6)
    return s[(-s[:, 4]).argsort()][:400]                              # como la app; medir() deja 300 después de quitar la clase 80


class Yolo:
    def __init__(self, ruta, tam):
        from ultralytics import YOLO
        self.m, self.t = YOLO(ruta, task="detect"), tam; self.e = ruta.endswith(".engine")
    def lote(self, ims):
        k = {} if self.e or not torch.cuda.is_available() else {"quantize": 16}
        r = sum((self.m.predict([i], imgsz=self.t, conf=0.001, iou=0.7, max_det=300, verbose=False, **k) for i in ims), []) if self.e else \
            self.m.predict(ims, imgsz=self.t, conf=0.001, iou=0.7, max_det=300, verbose=False, **k)
        return [x.boxes.data.cpu().numpy() for x in r]


def lado(t):
    """'640' -> 640 (cuadrado); '1280x736' (ancho x alto, como en los archivos) -> (736, 1280)."""
    a = t.split("x"); return int(t) if len(a) == 1 else (int(a[1]), int(a[0]))


def abrir(s, conj):
    if "&" in s:
        a = [abrir(x, conj) for x in s.split("&")]
        return lambda ims: [unir(l, [1.0] * len(a)) for l in zip(*[f(ims) for f in a])]
    if s.startswith("dfine:"):
        from dfine_mr import Predictor
        _, letra, t, aj, ruta = s.split(":", 4); t = [lado(x) for x in t.split(",")]; aj = aj.split(","); g = -1 if conj == "dron" else 0
        return Predictor(ruta, letra, t[g], aj[g]).lote
    return Yolo(s, 1280 if conj == "dron" else 640).lote


def como_app(s, nivel="preciso"):
    """Lo que la app MUESTRA con el modelo s: imagen -> (n, 6) x1 y1 x2 y2 confianza clase, desde 0.10 y solo las clases de MR.
    D-FINE (un .engine, un .onnx o sus pesos como dfine:...) pasa por el mismo DetectorMR de la app y a su tamaño real, así que los cuerpos
    completos y las cajas repetidas se resuelven igual que ahí. nivel = "rapido" (640) o "preciso" (1280)."""
    from clases import COCO_A_NUESTRA
    from detector_mr import DetectorMR, cuerpos, es_mio, juntar
    q, k = sorted(COCO_A_NUESTRA), {}
    if "&" in s:                                                          # la unión no existe en la app: los mismos pasos, aquí
        f = abrir(s, "dron" if nivel == "preciso" else "general")

        def une(im):
            r = f([im])[0]; r = r[r[:, 4] >= 0.10]; r = cuerpos(np.c_[(r[:, :2] + r[:, 2:4]) / 2, r[:, 2:4] - r[:, :2], r[:, 4:]])
            r = np.c_[r[:, :2] - r[:, 2:4] / 2, r[:, :2] + r[:, 2:4] / 2, r[:, 4:]]
            return juntar(r[np.isin(r[:, 5], q)].astype(np.float32))
        return une
    if s.startswith("dfine:"):                                            # va primero: el nombre de los pesos (mr_v19.pth) también es "mío"
        import dfine_mr
        _, letra, t, _, ruta = s.split(":", 4); t = [lado(x) for x in t.split(",")]; t = t[-1] if nivel == "preciso" else t[0]
        m = dfine_mr.como_app(ruta, *(t if isinstance(t, tuple) else PRECISO if t == 1280 else (t, t)), letra)
    elif es_mio(s): m = DetectorMR(s)
    else:
        import modelos_mr
        from ultralytics import YOLO
        m = YOLO(s, task="detect"); k = dict(imgsz=modelos_mr.tam(s, nivel), agnostic_nms=True, verbose=False)
        if not s.endswith(".engine") and torch.cuda.is_available(): k["quantize"] = 16
    return lambda im: m.predict(im, conf=0.10, classes=q, **k)[0].boxes.data.cpu().numpy()


def revisar(s, conj):
    """Antes de medir nada: un modelo a 640 contra otro a 1280 no es parejo, y del D-FINE ya convertido no se puede sacar el mAP."""
    import modelos_mr
    from detector_mr import es_mio
    app = conj.startswith("inventadas"); hd = conj.endswith("_hd"); pide = 1280 if hd else 640
    for x in s.split("&"):
        if x.startswith("dfine:"): t = lado(x.split(":", 4)[2].split(",")[-1 if hd else 0]); t = t if isinstance(t, int) else max(t)
        else: assert app or not es_mio(x), f"{conj}: van los pesos, dfine:x:640,1280x736:estira,franja:ruta.pth, no {x}"; t = modelos_mr.tam(x, "preciso" if hd else "rapido")
        assert not app or t == pide, f"{conj} se mide a {pide} y {x} trabaja a {t}"


def inventadas(s, conj, tam, hoja=None):
    """Personas que el modelo marca donde COCO no etiquetó a ninguna. medir() no las ve cuando salen de la clase 80, que en COCO no recibe castigo al entrenar.
    La cifra sola castiga al que mejor ve: a COCO le falta etiquetar pies, manos, choferes y gente del fondo, y también cuentan carteles y retratos.
    En hoja (.jpg) quedan los recortes desde 0.50, para separar a la gente de verdad de las falsas alarmas antes de decidir."""
    f = como_app(s, "preciso" if conj.endswith("_hd") else "rapido"); t0 = time.time()
    L = [x for x in fotos("general", tam) if not (verdad(x, 1, 1)[0] == 0).any()]; C, R = [], []
    for x in L:
        im = cv2.imread(x); r = f(im); r = r[r[:, 5] == 0]; C.append(r[:, 4])
        if hoja: R += [(q[4], recorte(im, q, os.path.basename(x))) for q in r if q[4] >= 0.5]
    if hoja:
        R = [a for _, a in sorted(R, key=lambda a: -a[0])[:210]] or [np.zeros((220, 204, 3), np.uint8)]; R += [np.zeros_like(R[0])] * (-len(R) % 7)        # 210: lo que se alcanza a mirar
        cv2.imencode(".jpg", np.vstack([np.hstack(R[i:i + 7]) for i in range(0, len(R), 7)]))[1].tofile(hoja)
    return dict(n=len(L), s=time.time() - t0, **{str(c): (sum(int((v >= c).sum()) for v in C), sum(bool((v >= c).any()) for v in C)) for c in (0.4, 0.5, 0.7)})


def recorte(im, q, nombre, t=200):
    """La caja q con algo de alrededor, en un cuadro de t x t, con su confianza y el nombre de la foto."""
    h, w = im.shape[:2]; m = max(q[2] - q[0], q[3] - q[1]) * .9 + 12; cx, cy = (q[0] + q[2]) / 2, (q[1] + q[3]) / 2
    a, b, c, d = int(max(0, cx - m)), int(max(0, cy - m)), int(min(w, cx + m)), int(min(h, cy + m)); e = t / max(c - a, d - b)
    v = cv2.resize(im[b:d, a:c], (max(1, round((c - a) * e)), max(1, round((d - b) * e)))); x1, y1, x2, y2 = [int(z) for z in ((q[:4] - [a, b, a, b]) * e)]
    z = np.zeros((t + 20, t + 4, 3), np.uint8); cv2.rectangle(v, (x1, y1), (x2, y2), (0, 0, 255), 1); z[:v.shape[0], :v.shape[1]] = v
    cv2.putText(z, f"{q[4]:.2f} {nombre[-10:-4]}", (2, t + 15), 0, .45, (255, 255, 255), 1); return z


def medir(s, conj, tam, hoja=None):
    if conj.startswith("inventadas"): return inventadas(s, conj, tam, hoja)
    f, L, t0 = abrir(s, conj), fotos(conj, tam), time.time(); T, C, P, G = [], [], [], []
    n = 4 if conj == "dron" else 8
    with ThreadPoolExecutor(4) as ex:
        cola = [ex.submit(lambda q: [cv2.imread(x) for x in q], L[i:i + n]) for i in range(0, len(L), n)]
        for i, c in enumerate(cola):
            ims = c.result(); cola[i] = None
            for r, x, im in zip(f(ims), L[i * n:i * n + n], ims):
                r = r[r[:, 5] < 80][:300]                            # "persona completa" no existe en estas fotos: se mide aparte (MOT16 e inventadas)
                gc, gb = verdad(x, *im.shape[:2])
                if conj == "dron": k = np.isin(gc, VEH); gc, gb = gc[k], gb[k]; r = r[np.isin(r[:, 5], VEH)]
                T.append(aciertos(r, gc, gb)); C.append(r[:, 4]); P.append(r[:, 5]); G.append(gc)
    r = ap_per_class(np.concatenate(T), np.concatenate(C), np.concatenate(P), np.concatenate(G))
    ap, cl = r[5], r[6].astype(int).tolist(); per = ap[cl.index(0)]
    return dict(map=ap.mean(), map50=ap[:, 0].mean(), per=per.mean(), per50=per[0], s=time.time() - t0, n=len(L))


def texto(c, v):
    if c.startswith("inventadas"):                                       # 0.50 es lo que el motor pide para mostrar a una persona nueva; de noche, 0.40
        return f"{c}: " + " · ".join(f"conf {k}: {v[k][0]} personas en {v[k][1]} fotos" for k in ("0.5", "0.4", "0.7")) + f" (de {v['n']} sin gente, {v['s']:.0f} s)"
    return f"{c}: mAP {v['map']:.3f} mAP50 {v['map50']:.3f} persona {v['per']:.3f}/{v['per50']:.3f} ({v['n']} fotos, {v['s']:.0f} s)"


if __name__ == "__main__":
    sal, tam = sys.argv[1:3]; cj = os.environ.get("CONJ", "general,dron,noche").split(",")
    for s in sys.argv[3:]: [revisar(s, c) for c in cj]
    for s in sys.argv[3:]:
        n = re.sub(r"\W+", "_", s)[-50:]; r = {c: medir(s, c, tam, f"{os.path.splitext(sal)[0]}_{c}_{tam}_{n}.jpg") for c in cj}
        t = f">> {s} [{tam}] " + " · ".join(texto(c, v) for c, v in r.items())
        print(t, flush=True); open(sal, "a", encoding="utf-8").write(t + "\n"); torch.cuda.empty_cache()
