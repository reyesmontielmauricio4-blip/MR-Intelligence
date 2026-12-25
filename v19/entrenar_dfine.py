"""Entrena D-FINE-X para MR v1.9 en una gráfica de 8 GB: gente, multitudes, tráfico, dron (fotos reales y mundos 3D) y noche.
  py -3 v19/entrenar_dfine.py NOMBRE horas=8 [k=v ...]
Parte del modelo ya convergido (Objects365 + COCO) y lo mueve poco: tasa baja, normalización congelada, promedio de pesos (EMA).
Guarda cada ~15 min y se reanuda solo desde el último guardado. La tasa baja con el TIEMPO, así siempre termina el ciclo completo."""
import math, os, random, sys, time
AQUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(AQUI); sys.path[:0] = [os.path.join(AQUI, "v19")]
import cv2, numpy as np, torch
from torch.utils.data import DataLoader, IterableDataset
from dfine_mr import cargar, dfine
D = os.environ.get("MR_DATOS", os.path.expanduser("~/Documents/datasets_mr").replace(chr(92), "/"))
# px = millones de píxeles por lote (imágenes chicas van de a varias, las grandes de a una); junta = fotos por cada paso del optimizador
K = dict(horas=8.0, px=1.9, junta=16, tope=0.86, congela=2, lr=7e-5, lr_red=5e-6, tam="640,640,704,768,832,896,960,1088,1216", pesos="v19/pesos/dfine_x_obj2coco.pth", letra="x", obreros=3, mezcla="coco=30,dron=34,multitud=18,trafico=6,mundo=12", ema=0.9995, pasos=0, guarda=900, max_obj=220)


def fuentes():
    """Listas por tema. Nada de esto está en las fotos de medir (se comprueba)."""
    L = [l.strip() for l in open("v18/train_b.txt") if l.strip()]; val = {os.path.basename(l.strip()) for l in open(D + "/coco_val/todas.txt")} | set(os.listdir(D + "/VisDrone/VisDrone2019-DET-val/images"))
    m = f"{D}/v19/mundo/images"; r = {"coco": [l for l in L if "/coco_full/" in l], "dron": [l for l in L if "/v18/visdrone/" in l], "multitud": [l for l in L if "/crowdhuman/" in l], "trafico": [l for l in L if "/detrac/" in l], "mundo": [f"{m}/{f}" for f in sorted(os.listdir(m))] if os.path.isdir(m) else []}
    extra = D + "/v17/crowdhuman/images"
    if os.path.isdir(extra): r["multitud"] = sorted({f"{extra}/{f}" for f in os.listdir(extra)})
    assert not any(os.path.basename(f) in val for l in r.values() for f in l), "fuga con la validación"
    return r


class Lotes(IterableDataset):
    def __init__(s, F, k): s.cuerpo = dict(np.load(D + "/v19/cuerpo.npz")); s.F, s.k, s.t = {a: b for a, b in F.items() if b}, k, [int(x) for x in k["tam"].split(",")]; s.p = {a.split("=")[0]: float(a.split("=")[1]) for a in k["mezcla"].split(",")}

    def una(s, r, T):
        q = r.choices(list(s.F), [s.p.get(a, 0) for a in s.F])[0]; f = r.choice(s.F[q]); im = cv2.imread(f)
        if im is None: return None
        h, w = im.shape[:2]; t = f.replace("\\", "/").replace("/images/", "/labels/").rsplit(".", 1)[0] + ".txt"; a = np.loadtxt(t, ndmin=2, dtype=np.float32) if os.path.exists(t) and os.path.getsize(t) else np.zeros((0, 5), np.float32)
        # clase 80 = cuerpo completo. En dron las personas son tan chicas que su caja visible sirve de completa; en COCO y tráfico no se sabe
        if q == "multitud": a = np.r_[a, s.cuerpo[os.path.splitext(os.path.basename(f))[0]]]
        elif q == "dron": p = a[a[:, 0] == 0].copy(); p[:, 0] = 80; a = np.r_[a, p]
        c = a[:, 0].astype(int); b = a[:, 1:5] * [w, h, w, h]; b = np.c_[b[:, :2] - b[:, 2:] / 2, b[:, :2] + b[:, 2:] / 2]
        # recorte y zoom: en dron y mundos se conserva el tamaño real de los objetos (así se ven al analizar a 1280 px)
        if q in ("dron", "mundo"): z = T * r.uniform(.75, 1.35); cw, ch = min(w, z), min(h, z)
        elif r.random() < .45: z = r.uniform(.45, 1); cw, ch = w * min(1, z * r.uniform(.85, 1.18)), h * min(1, z * r.uniform(.85, 1.18))
        else: cw, ch = w, h
        cw, ch = max(32, int(cw)), max(32, int(ch)); x, y = r.randint(0, w - cw), r.randint(0, h - ch); im = im[y:y + ch, x:x + cw]; area = np.maximum((b[:, 2:] - b[:, :2]).prod(1), 1e-3); b = b - [x, y, x, y]; b[:, 0::2] = b[:, 0::2].clip(0, cw); b[:, 1::2] = b[:, 1::2].clip(0, ch); ok = ((b[:, 2:] - b[:, :2]).prod(1) / area > .3) & ((b[:, 2:] - b[:, :2]).min(1) > 2); b, c = b[ok], c[ok]
        sal = np.full((T, T, 3), 114, np.uint8)
        if q in ("dron", "mundo") or r.random() < .3:                    # franja (respeta la forma) y a veces alejada
            e = T / max(cw, ch) * (r.uniform(.55, 1) if r.random() < .2 else 1); e = min(e, 1.35) if q in ("dron", "mundo") else e; nw, nh = max(8, int(cw * e)), max(8, int(ch * e)); ox, oy = (r.randint(0, T - nw), r.randint(0, T - nh)) if r.random() < .5 else (0, 0)
        else: nw = nh = T; ox = oy = 0
        sal[oy:oy + nh, ox:ox + nw] = cv2.resize(im, (nw, nh), interpolation=cv2.INTER_AREA if nw < cw else cv2.INTER_LINEAR); b = b * [nw / cw, nh / ch, nw / cw, nh / ch] + [ox, oy, ox, oy]
        if r.random() < .5: sal = sal[:, ::-1]; b = np.c_[T - b[:, 2], b[:, 1], T - b[:, 0], b[:, 3]]
        sal = s.color(sal.copy(), r, q)
        if len(b) > s.k["max_obj"]: g = np.random.default_rng(r.randint(0, 1 << 30)).permutation(len(b))[: s.k["max_obj"]]; b, c = b[g], c[g]
        b = np.c_[(b[:, :2] + b[:, 2:]) / 2, b[:, 2:] - b[:, :2]] / T
        return torch.from_numpy(sal[..., ::-1].transpose(2, 0, 1).copy()), {"labels": torch.from_numpy(c.astype(np.int64)), "boxes": torch.from_numpy(b.astype(np.float32)).reshape(-1, 4), "sabe": torch.tensor(q in ("dron", "multitud", "mundo"))}

    @staticmethod
    def color(im, r, q):
        x = im.astype(np.float32)
        if r.random() < .6: h = cv2.cvtColor(im, cv2.COLOR_BGR2HSV).astype(np.float32); h[..., 0] = (h[..., 0] + r.uniform(-3, 3)) % 180; h[..., 1] = (h[..., 1] * r.uniform(.5, 1.5)).clip(0, 255); h[..., 2] = (h[..., 2] * r.uniform(.6, 1.4)).clip(0, 255); x = cv2.cvtColor(h.astype(np.uint8), cv2.COLOR_HSV2BGR).astype(np.float32)
        if r.random() < .16:                                             # de noche: oscura, con grano y a veces con tinte
            x = 255 * (x / 255) ** r.uniform(1.4, 3.2) * r.uniform(.25, .75) * np.array([r.uniform(.8, 1.2) for _ in "abc"], np.float32); x = x + np.random.default_rng(r.randint(0, 1 << 30)).normal(0, r.uniform(2, 14), x.shape)
        elif q == "mundo" or r.random() < .1: x = x + np.random.default_rng(r.randint(0, 1 << 30)).normal(0, r.uniform(1, 7), x.shape)
        im = x.clip(0, 255).astype(np.uint8); z = r.random()
        if z < (.45 if q == "mundo" else .10): im = cv2.GaussianBlur(im, (0, 0), r.uniform(.4, 1.3))
        elif z < (.6 if q == "mundo" else .16): n = r.choice([3, 5, 7]); m = np.zeros((n, n), np.float32); m[n // 2] = 1 / n; m = cv2.warpAffine(m, cv2.getRotationMatrix2D((n / 2 - .5, n / 2 - .5), r.uniform(0, 180), 1), (n, n)); im = cv2.filter2D(im, -1, m / max(m.sum(), 1e-3))
        if r.random() < (.5 if q == "mundo" else .12): im = cv2.imdecode(cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, r.randint(35, 90)])[1], 1)
        return im

    def __iter__(s):
        w = torch.utils.data.get_worker_info(); cv2.setNumThreads(1); r = random.Random(time.time_ns() ^ (w.id if w else 0) << 20)
        while True:
            T = r.choice(s.t); L = []
            while len(L) < max(1, int(s.k["px"] * 1e6 // T ** 2)):
                x = s.una(r, T)
                if x is not None: L.append(x)
            yield torch.stack([a for a, _ in L]), [b for _, b in L]


def guardar(ruta, **e):
    torch.save(e, ruta + ".tmp"); os.replace(ruta + ".tmp", ruta)


def main():
    nombre = sys.argv[1]
    for a in sys.argv[2:]: k, v = a.split("="  , 1); K[k] = type(K[k])(v)
    sal = f"v19/entreno/{nombre}"; os.makedirs(sal, exist_ok=True); ult = sal + "/ultimo.pt"; F = fuentes(); print({a: len(b) for a, b in F.items()}, K, flush=True)
    m = cargar(dfine.crear(K["letra"], clases=81), K["pesos"]).cuda(); crit = dfine.perdida(81).cuda(); print(sum(p.numel() for p in m.parameters()) // 10**6, "M de parámetros", flush=True); crit.train()
    [p.requires_grad_(False) for q in (m.backbone.stem, *m.backbone.stages[:K["congela"]]) for p in q.parameters()]      # bordes y texturas: ya están aprendidos; 19 % más rápido
    m = m.to(memory_format=torch.channels_last); red, resto, sin = [], [], []
    for n, p in m.named_parameters():
        if p.requires_grad: (red if "backbone" in n else sin if ("norm" in n or ".bn" in n or n.endswith("bias")) else resto).append(p)
    op = torch.optim.AdamW([dict(params=red, lr=K["lr_red"], base=K["lr_red"]), dict(params=resto, lr=K["lr"], base=K["lr"]), dict(params=sin, lr=K["lr"], base=K["lr"], weight_decay=0.0)], weight_decay=1.25e-4, fused=True)
    from copy import deepcopy
    ema = deepcopy(m).eval(); [p.requires_grad_(False) for p in ema.parameters()]; paso, hecho = 0, 0.0
    if os.path.exists(ult):
        from exportar import leer
        e = torch.load(ult, map_location="cpu", weights_only=False); m.load_state_dict(e["model"]); ema.load_state_dict(e["ema"]["module"]); paso, hecho = e["paso"], e["hecho"]; del e
        # los promedios de la normalización no caben en 16 bits (se vuelven infinito); están congelados, así que son los del modelo de partida
        b = {k: v for k, v in leer(K["pesos"]).items() if "running_" in k}; m.load_state_dict(b, strict=False); ema.load_state_dict(b, strict=False)
        print(f"REANUDA en el paso {paso}, {hecho / 3600:.2f} h", flush=True)
    # si un lote no cabe se salta; sin este tope Windows lo manda a la RAM y todo va 6 veces más lento sin avisar
    torch.cuda.set_per_process_memory_fraction(K["tope"]); no_cupo = 0
    dl = iter(DataLoader(Lotes(F, K), batch_size=None, num_workers=K["obreros"], pin_memory=True, prefetch_factor=4)); paso0 = paso; total = K["horas"] * 3600; t0 = tg = tl = time.time(); suma, n, fotos = {}, 0, 0; malas = 0
    while True:
        h = hecho + time.time() - t0; f = min(1.0, h / total); lento = min(1.0, (paso - paso0 + 1) / 300) * (.04 + .96 * .5 * (1 + math.cos(math.pi * f)))
        for g in op.param_groups: g["lr"] = g["base"] * lento
        m.train(); [x.eval() for x in m.backbone.modules() if isinstance(x, torch.nn.BatchNorm2d)]; [x.eval() for x in m.encoder.modules() if isinstance(x, torch.nn.BatchNorm2d)]
        van = 0
        while van < K["junta"]:
            x, y = next(dl); b = len(y); van += b; x = (x.cuda(non_blocking=True).float() / 255).contiguous(memory_format=torch.channels_last); y = [{a: b.cuda(non_blocking=True) for a, b in q.items()} for q in y]
            try:
                with torch.autocast("cuda", dtype=torch.bfloat16): o = m(x, targets=y)
                o = callar(aflojar(o), ~torch.stack([q.pop("sabe") for q in y]))
                with torch.autocast("cuda", enabled=False): l = crit(o, y, epoch=0, step=paso, global_step=paso, epoch_step=1000)
                s = sum(l.values())
                if not torch.isfinite(s): malas += 1; assert malas < 50, "demasiados pasos sin número"; continue
                (s * b / K["junta"]).backward()
            except torch.OutOfMemoryError:
                o = l = s = None; no_cupo += 1; torch.cuda.empty_cache(); continue
            for a in ("loss_vfl", "loss_bbox", "loss_giou"): suma[a] = suma.get(a, 0) + float(l[a].detach())
            suma["total"] = suma.get("total", 0) + float(s.detach()); n += 1; fotos += b
        torch.nn.utils.clip_grad_norm_([p for g in op.param_groups for p in g["params"]], .1); op.step(); op.zero_grad(set_to_none=True); paso += 1
        with torch.no_grad():
            d = min(K["ema"], (1 + paso) / (10 + paso)); A = [(a, b) for a, b in zip(ema.state_dict().values(), m.state_dict().values()) if a.is_floating_point()]; torch._foreach_lerp_([a for a, _ in A], [b.to(a.dtype) for a, b in A], 1 - d)
        fin = f >= 1 or (K["pasos"] and paso >= K["pasos"]); alto = os.path.exists(sal + "/PARAR")      # crear ese archivo lo detiene bien: guarda y sale
        if paso % (25 if paso > 50 else 5) == 0 or fin: print(f"paso {paso} · {h / 3600:.2f}/{K['horas']} h · " + " ".join(f"{a} {b / max(1, n):.3f}" for a, b in suma.items()) + f" · {fotos / (time.time() - tl):.1f} fotos/s · no cupieron {no_cupo} · {torch.cuda.max_memory_reserved() / 2**30:.1f} GB · lr {op.param_groups[1]['lr']:.1e}", flush=True); suma, n, fotos, tl = {}, 0, 0, time.time()
        if time.time() - tg > K["guarda"] or fin or alto: guardar(ult, model=medio(m), ema=dict(module=medio(ema)), paso=paso, hecho=hecho + time.time() - t0); tg = time.time(); print("GUARDADO", paso, flush=True)
        if alto and not fin: print("PAUSADO", flush=True); return
        if fin: guardar(sal + "/final.pt", ema=dict(module=medio(ema))); print("TERMINADO", flush=True); return



def medio(m):
    """Pesos en 16 bits: 125 MB en lugar de 250. El estado del optimizador no se guarda (1 GB); al reanudar se recalienta en 300 pasos."""
    return {a: b.half() if b.is_floating_point() and "anchors" not in a and "running_" not in a else b for a, b in m.state_dict().items()}


def callar(o, no):
    """En las fotos donde no se etiquetó el cuerpo completo (no=True), la clase 80 no recibe ni premio ni castigo."""
    if torch.is_tensor(o):
        if o.dim() == 3 and o.shape[-1] == 81 and o.shape[0] == len(no) and no.any():
            k = torch.zeros(81, dtype=torch.bool, device=o.device); k[80] = True
            return torch.where(no[:, None, None] & k, torch.full_like(o, -12.0), o)
        return o
    return {a: callar(b, no) for a, b in o.items()} if isinstance(o, dict) else [callar(b, no) for b in o] if isinstance(o, (list, tuple)) else o


def aflojar(o):
    """bfloat16 -> float32 en todo lo que entra a la función de pérdida."""
    return o.float() if torch.is_tensor(o) and o.is_floating_point() else {a: aflojar(b) for a, b in o.items()} if isinstance(o, dict) else [aflojar(b) for b in o] if isinstance(o, (list, tuple)) else o


if __name__ == "__main__": main()
