"""Banco de personas rápidas (corredores) SIN usar la GPU: el motor real con las detecciones guardadas en disco.

Por qué: mientras se entrena un modelo la GPU no se puede usar para pruebas (se cae por memoria). Este banco graba UNA
vez lo que el detector ve en MOT16 (modo 'grabar', con GPU) y luego corre el motor completo en CPU con esas
detecciones (modo 'medir'), así se pueden probar cambios del seguidor y de las cajas sin tocar la GPU.

Personas corriendo = se salta cuadros: con SALTO=3 cada persona se mueve 3 veces más por cuadro (como si corriera 3
veces más rápido). Mide:
  - MOTA, IDF1, cambios de ID (¿se pierde o se cambia de persona?);
  - "ajuste" = IoU medio entre la caja y la persona real (¿la caja va pegada al cuerpo o se queda atrás?), para la caja
    del seguidor y para la caja que se DIBUJA.

Uso:
  py -3 pruebas/banco_corredores.py grabar                 (GPU, una vez: pruebas/cache_mot16.npz)
  set CUDA_VISIBLE_DEVICES= & py -3 pruebas/banco_corredores.py medir "etiqueta" [saltos=1,3]
Variables MR_* del motor funcionan igual (MR_EURO, MR_VISTA, MR_CONT, ...)."""
import os, sys, glob, time, configparser
os.environ.setdefault("MR_VERIF", "0")
os.environ.setdefault("MR_CABEZA", "0")
import numpy as np, cv2, torch
from types import SimpleNamespace
AQUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, AQUI)
np.asfarray = lambda a, dtype=float: np.asarray(a, dtype=dtype)   # motmetrics viejo con NumPy 2
import motmetrics as mm
import rastreador as R
from ultralytics.engine.results import Boxes
from ultralytics.trackers.byte_tracker import BYTETracker
from ultralytics.utils import IterableSimpleNamespace, YAML
from ultralytics.utils.checks import check_yaml

BASE = os.environ.get('MR_DATOS', os.path.expanduser('~/Documents/datasets_mr').replace(chr(92), '/')) + '/MOT16/train'
CACHE = os.path.join(AQUI, 'pruebas', 'cache_mot16.npz')


class ModeloCache:
    """Se hace pasar por el YOLO del motor: .track() = detecciones (reales o guardadas) + ByteTrack igual que ultralytics."""

    def __init__(self, nombres, real=None, cache=None):
        self.names, self.real, self.cache, self.clave = nombres, real, cache if cache is not None else {}, None
        self.tracker = None

    def _ver(self, img, conf=0.25, classes=None, imgsz=640):
        if self.real is not None:
            r = self.real.predict(img, conf=conf, classes=classes, imgsz=imgsz, verbose=False, agnostic_nms=True)[0]
            self.cache[self.clave] = r.boxes.data.cpu().numpy().astype(np.float32)
        return self.cache[self.clave]

    def track(self, img, persist=True, conf=0.25, classes=None, tracker=None, imgsz=640, **k):
        if self.tracker is None:
            cfg = IterableSimpleNamespace(**YAML.load(check_yaml(tracker)))
            self.tracker = BYTETracker(args=cfg)
        data = self._ver(img, conf, classes, imgsz)
        det = Boxes(torch.from_numpy(data), img.shape[:2]).cpu().numpy()
        tr = self.tracker.update(det, img)
        if len(tr):
            caja = Boxes(torch.as_tensor(tr[:, :-1], dtype=torch.float32), img.shape[:2])
        else:
            caja = Boxes(torch.zeros((0, 6)), img.shape[:2])
        return [SimpleNamespace(boxes=caja, masks=None)]


    def predict(self, img, conf=0.25, classes=None, imgsz=640, **k):
        """Para el seguidor en C++: solo las detecciones de este cuadro (guardadas, o del modelo real al grabar)."""
        return [SimpleNamespace(boxes=SimpleNamespace(data=torch.from_numpy(self._ver(img, conf, classes, imgsz))))]


def secuencias():
    return sorted(os.listdir(BASE))


def info_seq(seq):
    d = os.path.join(BASE, seq); ini = configparser.ConfigParser(); ini.read(os.path.join(d, 'seqinfo.ini'))
    gt = np.loadtxt(os.path.join(d, 'gt', 'gt.txt'), delimiter=',')
    gt = gt[(gt[:, 6] == 1) & (gt[:, 7] == 1)]
    return d, float(ini['Sequence']['frameRate']), gt, sorted(glob.glob(os.path.join(d, 'img1', '*.jpg')))


def motor(fps, real=None, cache=None):
    m = R.Motor('yolo11m.pt', fps=fps, registro=False, caras=False, especies=False)
    m.imgsz = 1280
    m.verificar = os.environ.get("MR_VERIF", "0") == "1"
    m.usar_reid = False; R.SR.NSA = False
    m.modelo = ModeloCache(m.nombres, real, cache)
    return m


def grabar():
    from ultralytics import YOLO
    real = YOLO(os.path.join(AQUI, 'modelos', 'yolo11m_1280.engine'), task='detect')
    cache = {}
    for seq in secuencias():
        d, fps, gt, imgs = info_seq(seq)
        m = motor(fps, real, cache)
        for i, f in enumerate(imgs, 1):
            m.modelo.clave = f"{seq}/{i}"
            m.procesar(cv2.imread(f), i / fps, dibujar=False)
        print(seq, len(imgs), 'cuadros grabados', flush=True)
    np.savez_compressed(CACHE, **cache)
    print('cache:', CACHE, len(cache), 'cuadros')


def medir(etiqueta, saltos):
    cache = dict(np.load(CACHE))
    out = []
    for salto in saltos:
        accs_t, accs_d, nombres, t0, n = [], [], [], time.perf_counter(), 0
        for seq in secuencias():
            d, fps, gt, imgs = info_seq(seq)
            m = motor(fps / salto, None, cache)
            acc_t, acc_d = mm.MOTAccumulator(auto_id=True), mm.MOTAccumulator(auto_id=True)
            for i in range(1, len(imgs) + 1, salto):
                m.modelo.clave = f"{seq}/{i}"
                _, info = m.procesar(cv2.imread(imgs[i - 1]), i / fps, dibujar=False); n += 1
                obj = [o for o in info['objetivos'] if o['familia'] in ('PER', 'per')]
                g = gt[gt[:, 0] == i]; gb = g[:, 2:6].copy(); ids = g[:, 1].astype(int).tolist()
                esc = 1.0 / m.escala_entrada
                for acc, cajas in ((acc_t, [o['caja'] for o in obj]),
                                   (acc_d, [R.caja_dibujo(m.pistas[o['id']]) if o['id'] in m.pistas else o['caja'] for o in obj])):
                    hb = np.array([[c[0] * esc, c[1] * esc, (c[2] - c[0]) * esc, (c[3] - c[1]) * esc] for c in cajas]).reshape(-1, 4)
                    acc.update(ids, [o['id'] for o in obj], mm.distances.iou_matrix(gb, hb, max_iou=0.5))
            accs_t.append(acc_t); accs_d.append(acc_d); nombres.append(seq)
        mh = mm.metrics.create()
        met = ['mota', 'idf1', 'num_switches', 'motp', 'recall', 'precision']
        rt = mh.compute_many(accs_t, metrics=met, names=nombres, generate_overall=True).loc['OVERALL']
        rd = mh.compute_many(accs_d, metrics=['motp', 'mota'], names=nombres, generate_overall=True).loc['OVERALL']
        linea = (f">> {etiqueta} · salto {salto}: MOTA {100 * rt.mota:.1f} · IDF1 {100 * rt.idf1:.1f} · cambios de ID "
                 f"{int(rt.num_switches)} · ajuste caja {1 - rt.motp:.3f} · ajuste dibujada {1 - rd.motp:.3f} "
                 f"(MOTA dib. {100 * rd.mota:.1f}) · encuentra {100 * rt.recall:.1f} · {n / (time.perf_counter() - t0):.0f} c/s CPU")
        print(linea, flush=True); out.append(linea)
    return out


if __name__ == '__main__':
    if sys.argv[1] == 'grabar':
        grabar()
    else:
        saltos = [int(s) for s in (sys.argv[3] if len(sys.argv) > 3 else '1,3').split(',')]
        medir(sys.argv[2] if len(sys.argv) > 2 else 'motor', saltos)
