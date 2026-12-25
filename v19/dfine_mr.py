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
    """im BGR -> (n, 6) x1 y1 x2 y2 conf clase, como Ultralytics. ajuste='estira' (como se entrenó) o 'franja' (respeta la forma)."""

    def __init__(self, pesos, letra="x", tam=640, ajuste="estira", dispositivo=None):
        dispositivo = dispositivo or ("cuda" if torch.cuda.is_available() else "cpu")
        self.m = desde(pesos, tam, tam, letra)
        self.m = self.m.deploy().to(dispositivo).float()
        self.tam, self.ajuste, self.d = tam, ajuste, dispositivo

    def preparar(self, im):
        h, w = im.shape[:2]; t = self.tam
        if self.ajuste == "estira":
            return cv2.resize(im, (t, t), interpolation=cv2.INTER_AREA if max(h, w) > 2 * t else cv2.INTER_LINEAR), (w / t, h / t)
        s = t / max(h, w); r = np.full((t, t, 3), 114, np.uint8); q = cv2.resize(im, (round(w * s), round(h * s)), interpolation=cv2.INTER_LINEAR)
        r[:q.shape[0], :q.shape[1]] = q
        return r, (1 / s, 1 / s)

    @torch.inference_mode()
    def lote(self, ims, conf=0.001):
        p = [self.preparar(i) for i in ims]
        x = torch.from_numpy(np.stack([a for a, _ in p])[..., ::-1].copy()).to(self.d).permute(0, 3, 1, 2).float() / 255
        with torch.autocast(self.d, dtype=torch.float16, enabled=self.d == "cuda"):
            o = self.m(x)
        s, i = o["pred_logits"].float().sigmoid().flatten(1).topk(300, 1)
        b = o["pred_boxes"].float() * self.tam
        sal = []
        for j, (im, (_, (fx, fy))) in enumerate(zip(ims, p)):
            nc = o["pred_logits"].shape[-1]; k, c = i[j] // nc, i[j] % nc
            q = b[j][k]; q = torch.stack([q[:, 0] - q[:, 2] / 2, q[:, 1] - q[:, 3] / 2, q[:, 0] + q[:, 2] / 2, q[:, 1] + q[:, 3] / 2], 1)
            q = q * q.new_tensor([fx, fy, fx, fy]); h, w = im.shape[:2]
            q[:, 0::2] = q[:, 0::2].clamp(0, w); q[:, 1::2] = q[:, 1::2].clamp(0, h)
            r = torch.cat([q, s[j][:, None], c[:, None].float()], 1)
            sal.append(r[r[:, 4] > conf].cpu().numpy())
        return sal
