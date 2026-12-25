"""Benchmark estándar de tracking (MOT16, personas): MOTA, IDF1 y cambios de ID del motor real.
Uso: py -3 pruebas/mot16.py [etiqueta] [secuencias...]"""
import os, sys, glob, time, configparser, numpy as np, cv2
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
np.asfarray = lambda a, dtype=float: np.asarray(a, dtype=dtype)   # motmetrics viejo con NumPy 2
import motmetrics as mm
import rastreador as R
BASE = os.environ.get('MR_DATOS', os.path.expanduser('~/Documents/datasets_mr').replace(chr(92), '/')) + '/MOT16/train'
def secuencia(seq, motor_kw=None):
    d = os.path.join(BASE, seq); ini = configparser.ConfigParser(); ini.read(os.path.join(d, 'seqinfo.ini'))
    fps = float(ini['Sequence']['frameRate'])
    gt = np.loadtxt(os.path.join(d, 'gt', 'gt.txt'), delimiter=',')
    gt = gt[(gt[:, 6] == 1) & (gt[:, 7] == 1)]
    m = R.Motor(os.path.join(os.path.dirname(BASE), '..', '..', 'Rastreador IA', 'modelos', 'yolo11m_640.engine') if False else
                os.environ.get('MR_MODELO') or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'modelos', 'yolo11m_960.engine'),
                fps=fps, registro=False, caras=False)
    m.imgsz = int(os.environ.get("MR_IMGSZ", "960"))
    m.verificar = os.environ.get("MR_VERIF", "1") == "1"
    if os.environ.get("MR_CONFP"): R.CONF_NUEVA_PERSONA = float(os.environ["MR_CONFP"])
    if os.environ.get("MR_CONT"): R.CONTINUAR_SEG = float(os.environ["MR_CONT"])
    if os.environ.get("MR_REIDU"): R.REID_UMBRAL = float(os.environ["MR_REIDU"])
    if os.environ.get("MR_SEQS"): pass
    m.usar_reid = os.environ.get("MR_REID", "1") == "1"; R.SR.NSA = os.environ.get("MR_NSA", "1") == "1"
    for k, v in (motor_kw or {}).items(): setattr(m, k, v)
    acc = mm.MOTAccumulator(auto_id=True); t0 = time.perf_counter()
    imgs = sorted(glob.glob(os.path.join(d, 'img1', '*.jpg')))
    for i, f in enumerate(imgs, 1):
        _, info = m.procesar(cv2.imread(f), i / fps, dibujar=False)
        hyp = [(o['id'], o['caja']) for o in info['objetivos'] if o['familia'] == 'PER' or o.get('familia') == 'per']
        g = gt[gt[:, 0] == i]
        gb = g[:, 2:6].copy()
        hb = np.array([[c[0], c[1], c[2] - c[0], c[3] - c[1]] for _, c in hyp]).reshape(-1, 4)
        acc.update(g[:, 1].astype(int).tolist(), [h for h, _ in hyp], mm.distances.iou_matrix(gb, hb, max_iou=0.5))
    global ALIAS
    ALIAS = globals().get('ALIAS', 0) + len(getattr(m, '_alias', {}))
    return acc, len(imgs) / (time.perf_counter() - t0)
if __name__ == '__main__':
    etiqueta = sys.argv[1] if len(sys.argv) > 1 else 'motor'
    seqs = sys.argv[2:] or sorted(os.listdir(BASE))
    accs, fpss = [], []
    for s in seqs:
        a, f = secuencia(s); accs.append(a); fpss.append(f)
    mh = mm.metrics.create()
    r = mh.compute_many(accs, metrics=['mota', 'idf1', 'num_switches', 'num_fragmentations', 'precision', 'recall'], names=seqs, generate_overall=True)
    o = r.loc['OVERALL']
    print(f">> {etiqueta}: MOTA {o.mota*100:.1f} · IDF1 {o.idf1*100:.1f} · cambios de ID {int(o.num_switches)} · cortes {int(o.num_fragmentations)} · precisión {o.precision*100:.1f} · encuentra {o.recall*100:.1f} · {np.mean(fpss):.0f} fps · re-enganches {globals().get('ALIAS', 0)}", flush=True)
