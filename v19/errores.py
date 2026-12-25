"""De qué están hechos los errores en personas (MOT16): ¿no la vio, la caja quedó mal, o marcó algo que no es? Uso: errores.py NOMBRE"""
import os, sys; os.environ["CUDA_VISIBLE_DEVICES"] = ""; sys.path[:0] = [".", "pruebas"]
import numpy as np, collections
from scipy.optimize import linear_sum_assignment
import banco_v18 as B
n = sys.argv[1]; z = np.load(f"v18/cache/{n}_personas.npz"); fp = collections.Counter(); fn = collections.Counter(); tot = collections.Counter(); por = {}
for f, s in B.secuencias("personas"):
    g = np.loadtxt(f"{B.DATOS}/MOT16/train/{s}/gt/gt.txt", delimiter=","); K = [0, 0, 0]
    for i in range(0, 450, 3):
        if f"{s}/{i}" not in z.files: break
        d = z[f"{s}/{i}"]; d = d[(d[:, 5] == 0) & (d[:, 4] >= .4)][:, :4]; q = g[g[:, 0] == i + 1]; c = np.c_[q[:, 2:4], q[:, 2:4] + q[:, 4:6]]; si = (q[:, 6] == 1) & (q[:, 7] == 1); no = np.isin(q[:, 7], B.DISTRACTORES); G, V = c[si], q[si, 8]; u = B.iou(G, d); a, b = linear_sum_assignment(-u); ok = [(x, y) for x, y in zip(a, b) if u[x, y] >= .5]; gx = {x for x, _ in ok}; dy = {y for _, y in ok}; un = B.iou(c[no], d) if no.any() else np.zeros((1, len(d)))
        K[0] += len(G); K[1] += len(ok)
        for y in range(len(d)):
            if y in dy or un[:, y].max(initial=0) >= .5: continue
            K[2] += 1; m = u[:, y].max(initial=0); fp["caja mal puesta (0.3-0.5)" if m >= .3 else "parte de alguien o grupo (0.1-0.3)" if m >= .1 else "nada etiquetado ahí"] += 1
        for x in range(len(G)):
            k = "tapada >70 %" if V[x] < .3 else "tapada 30-70 %" if V[x] < .7 else "visible"; h = G[x, 3] - G[x, 1]; k += ", <60 px" if h < 60 else ""; tot[k] += 1
            if x not in gx: fn[k + (" · había caja cerca" if u[x].max(initial=0) >= .3 else "")] += 1
    por[s] = f"encuentra {100 * K[1] / K[0]:.0f} %, precisión {100 * K[1] / max(1, K[1] + K[2]):.0f} %"
T = sum(tot.values()); print("SOBRAN", {k: f"{100 * v / T:.1f} %" for k, v in fp.most_common()}); print("FALTAN", {k: f"{100 * v / T:.1f} %" for k, v in fn.most_common()}); print("HAY", {k: f"{100 * v / T:.1f} %" for k, v in tot.most_common()}); print(por)
