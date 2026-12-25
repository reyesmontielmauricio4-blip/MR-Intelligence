"""¿El seguidor en C++ hace lo mismo que el de Python? Corre los dos con las mismas detecciones guardadas y compara."""
import os, sys, time
os.environ["CUDA_VISIBLE_DEVICES"] = ""; sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
import numpy as np, torch
import seguidor_rapido as SR
from ultralytics.engine.results import Boxes
from ultralytics.trackers.byte_tracker import BYTETracker
from ultralytics.utils import IterableSimpleNamespace, YAML
from nucleo import SeguidorMR
tp = tc = 0; igual = total = 0
for conj in ("personas", "camaras"):
    z = np.load(f"v18/cache/v18_{conj}.npz"); seqs = sorted({k.split("/")[0] for k in z.files})
    for s in seqs[:4]:
        a, b = BYTETracker(IterableSimpleNamespace(**YAML.load("trackers/bytetrack_lock.yaml"))), SeguidorMR()
        SR.poner_camara(); mapa = {}
        for i in range(sum(k.startswith(s + "/") for k in z.files)):
            d = z[f"{s}/{i}"]; det = Boxes(torch.from_numpy(d), (1080, 1920)).numpy()
            t = time.perf_counter(); x = a.update(det); tp += time.perf_counter() - t
            t = time.perf_counter(); y = b.paso(d); tc += time.perf_counter() - t
            X = {int(r[7]): int(r[4]) for r in x}; Y = {int(r[7]): int(r[4]) for r in y}
            for k, v in X.items():
                total += 1; w = Y.get(k); igual += w is not None and mapa.setdefault(v, w) == w
print(f"misma identidad en {100 * igual / total:.2f} % de {total} cajas · Python {1000 * tp:.0f} ms · C++ {1000 * tc:.0f} ms · {tp / tc:.0f} veces más rápido")
