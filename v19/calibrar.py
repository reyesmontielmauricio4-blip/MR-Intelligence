"""Rehace las detecciones guardadas con otra limpieza de personas y otra escala de confianza, para medirlas con el motor completo.
  calibrar.py grabar CONJ        (gráfica: guarda todo crudo)
  calibrar.py hacer NOMBRE GAMMA_PER GAMMA_VEH CONJ,CONJ   (procesador)"""
import os, sys; sys.path[:0] = [".", "pruebas", "v19"]
if sys.argv[1] == "hacer": os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
import numpy as np
if sys.argv[1] == "grabar":
    import banco_v18 as B, detector_mr as D; from clases import COCO_A_NUESTRA
    D.DetectorMR.cuerpo = False; D.juntar = lambda r, iou=.7: r; d = D.abrir("modelos/mr_v19_1280x736.engine")
    for conj in sys.argv[2].split(","):
        s = {}
        for f, q in B.secuencias(conj):
            _, n, im, *_ = f(q)
            for i in range(n): s[f"{q}/{i}"] = d.predict(im(i), conf=.1, classes=sorted(COCO_A_NUESTRA) + [80])[0].boxes.data.cpu().numpy().astype(np.float32)
        np.savez_compressed(f"v18/cache/v19crudo_{conj}.npz", **s); print(conj, len(s), flush=True)
    sys.exit()
from nucleo import juntar
def limpia(r, gp, gv):
    c, v, o = r[r[:, 5] == 80].copy(), r[r[:, 5] == 0], r[(r[:, 5] != 80) & (r[:, 5] != 0)].copy(); c[:, 5] = 0
    if len(c) and len(v):                                              # la visible solo se queda si ningún cuerpo completo la cubre
        i = np.clip(np.minimum(v[:, None, 2:4], c[None, :, 2:4]) - np.maximum(v[:, None, :2], c[None, :, :2]), 0, None).prod(2); v = v[(i / np.maximum((v[:, 2:4] - v[:, :2]).prod(1), 1e-6)[:, None]).max(1) < .6]
    p = np.r_[c, v]; p = p[(-p[:, 4]).argsort()]; p, o = juntar(p, .7), juntar(o, .7); p[:, 4] **= gp; o[:, 4] **= gv; r = np.r_[p, o]
    return r[r[:, 4] >= .1].astype(np.float32)
_, _, nom, gp, gv, cj = sys.argv
for conj in cj.split(","):
    z = np.load(f"v18/cache/v19crudo_{conj}.npz"); np.savez_compressed(f"v18/cache/{nom}_{conj}.npz", **{k: limpia(z[k], float(gp), float(gv)) for k in z.files})
