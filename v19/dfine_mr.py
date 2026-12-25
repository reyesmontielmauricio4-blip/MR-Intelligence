"""D-FINE (Apache 2.0) dentro de MR: cargar el modelo a cualquier tamaño, predecir y exportar.
La red está en dfine/ (código de https://github.com/Peterande/D-FINE)"""
import os
import sys

import cv2
import numpy as np
import torch

AQUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

sys.path.insert(0, AQUI)
import dfine  # noqa: E402
from exportar import cargar, desde  # noqa: E402,F401


class Predictor:
    """im BGR -> (n, 6) x1 y1 x2 y2 conf clase, como Ultralytics. ajuste='estira' (como se entrenó) o 'franja' (respeta la forma).
    tam = lado del cuadrado, o (alto, ancho) para medir con la forma exacta del modelo que se instala."""

    def __init__(self, pesos, letra="x", tam=640, ajuste="estira", dispositivo=None):
        dispositivo = dispositivo or ("cuda" if torch.cuda.is_available() else "cpu")
        self.alto, self.ancho = (tam, tam) if isinstance(tam, int) else tam
        self.m = desde(pesos, self.alto, self.ancho, letra)
        self.m = self.m.deploy().to(dispositivo).float()
        self.ajuste, self.d = ajuste, dispositivo

    def preparar(self, im):
        h, w = im.shape[:2]; H, W = self.alto, self.ancho
        if self.ajuste == "estira":
            return cv2.resize(im, (W, H), interpolation=cv2.INTER_AREA if max(h, w) > 2 * W else cv2.INTER_LINEAR), (w / W, h / H)
        s = min(W / w, H / h); r = np.full((H, W, 3), 114, np.uint8); q = cv2.resize(im, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA if s < 0.6 else cv2.INTER_LINEAR)
        r[:q.shape[0], :q.shape[1]] = q
        return r, (1 / s, 1 / s)

    @torch.inference_mode()
    def red(self, x):
        """Imágenes BGR ya preparadas (n, alto, ancho, 3) -> (n, 400, 6): centro-tamaño de 0 a 1, confianza y clase, igual que el .engine de la app."""
        x = torch.from_numpy(x[..., ::-1].copy()).to(self.d).permute(0, 3, 1, 2).float() / 255
        with torch.autocast(self.d, dtype=torch.float16, enabled=self.d == "cuda"):
            o = self.m(x)
        nc = o["pred_logits"].shape[-1]; s, i = o["pred_logits"].float().sigmoid().flatten(1).topk(400, 1)
        return torch.cat([o["pred_boxes"].float().gather(1, (i // nc)[..., None].expand(-1, -1, 4)), s[..., None], (i % nc)[..., None].float()], 2).cpu().numpy()

    def lote(self, ims, conf=0.001):
        p = [self.preparar(i) for i in ims]; sal = []
        for im, r, (_, (fx, fy)) in zip(ims, self.red(np.stack([a for a, _ in p])), p):
            h, w = im.shape[:2]; c, t = r[:, :2], r[:, 2:4] / 2
            r = np.c_[np.c_[c - t, c + t] * np.array([self.ancho * fx, self.alto * fy] * 2, np.float32), r[:, 4:]]
            r[:, [0, 2]] = r[:, [0, 2]].clip(0, w); r[:, [1, 3]] = r[:, [1, 3]].clip(0, h)
            sal.append(r[r[:, 4] > conf])
        return sal


def como_app(pesos, alto, ancho, letra="x"):
    """El mismo detector de la app (DetectorMR) pero con la red en PyTorch, para medir unos pesos sin convertirlos:
    la imagen, los cuerpos completos y las cajas repetidas pasan por el código que de verdad se usa."""
    from detector_mr import DetectorMR
    p = Predictor(pesos, letra, (alto, ancho)); d = DetectorMR.__new__(DetectorMR)
    d.ruta, d.h, d.w, d.red = "", alto, ancho, lambda im: p.red(im[None])[0]
    d._parado = como_app(pesos, ancho, alto, letra) if ancho > alto else False       # la app también instala el modelo parado, para fotos verticales
    return d
