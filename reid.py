"""Huella de apariencia de cada objetivo (re-identificación).

Ideas tomadas de los repos de referencia (en `referencias/`), reimplementadas para este motor:
- StrongSORT (Du et al. 2023): huella por pista con promedio exponencial (EMA) en vez de una galería.
- AIC2018 iamai (Post_tracking/SCT): solo se toman recortes buenos (no chicos, no pegados al borde, no tapados)
  y una pista que "muere" se une a una nueva si está donde debería estar y se parece.
- CMU Object_Detection_Tracking (single_video_reid, MIT): unir pistas cortadas por apariencia reduce cambios de ID.
Extractor: YOLO11m-cls (ImageNet, ya local) + histograma de color HSV, normalizados.
"""
import os
import cv2
import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))


class Huellas:
    def __init__(self, dispositivo=None):
        self.dispositivo = dispositivo
        self._m = None

    def _modelo(self):
        """Red de YOLO11m-cls en la GPU (media precisión), cortada antes de la capa final: da 1280 rasgos."""
        if self._m is None:
            import torch
            from ultralytics import YOLO
            red = YOLO(os.path.join(AQUI, "yolo11m-cls.pt")).model.eval()
            cab = red.model[-1]
            self._dev = "cuda" if torch.cuda.is_available() else "cpu"
            red = red.to(self._dev).half() if self._dev == "cuda" else red.to(self._dev)
            def rasgos(x):
                for capa in red.model[:-1]:
                    x = capa(x)
                return cab.pool(cab.conv(x)).flatten(1)
            self._m, self._torch = rasgos, torch
        return self._m

    @staticmethod
    def recorte_bueno(caja, w, h, otras):
        x1, y1, x2, y2 = caja
        if x2 - x1 < 16 or y2 - y1 < 24:
            return False
        if x1 < 3 or y1 < 3 or x2 > w - 3 or y2 > h - 3:
            return False
        a = (x2 - x1) * (y2 - y1)
        for o in otras:                      # tapado por otro objetivo: la huella saldría mezclada
            ix = max(0, min(x2, o[2]) - max(x1, o[0])) * max(0, min(y2, o[3]) - max(y1, o[1]))
            if ix > 0.25 * a:
                return False
        return True

    def calcular(self, frame, cajas):
        """Huellas (vectores unitarios) de varias cajas a la vez."""
        if not cajas:
            return []
        recs, hsv = [], []
        for x1, y1, x2, y2 in cajas:
            r = frame[int(max(0, y1)):int(y2), int(max(0, x1)):int(x2)]
            if r.size == 0:
                r = np.zeros((32, 32, 3), np.uint8)
            recs.append(cv2.resize(r, (128, 128)))
            hh = cv2.cvtColor(cv2.resize(r, (32, 64)), cv2.COLOR_BGR2HSV)
            parte = []
            for mitad in (hh[:32], hh[32:]):     # arriba / abajo (ropa, carrocería)
                hi = cv2.calcHist([mitad], [0, 1], None, [12, 4], [0, 180, 0, 256]).ravel()
                parte.append(hi / (hi.sum() + 1e-6))
            hsv.append(np.concatenate(parte))
        f = self._modelo()
        torch = self._torch
        x = torch.from_numpy(np.stack(recs)[..., ::-1].copy()).to(self._dev).permute(0, 3, 1, 2)
        x = (x.half() if self._dev == "cuda" else x.float()) / 255.0
        with torch.inference_mode():
            emb = f(x).float().cpu().numpy()
        out = []
        for e, h in zip(emb, hsv):
            e = e.ravel()
            e = e / (np.linalg.norm(e) + 1e-6)
            h = np.sqrt(h); h = h / (np.linalg.norm(h) + 1e-6)
            v = np.concatenate([0.8 * e, 0.6 * h])
            out.append(v / (np.linalg.norm(v) + 1e-6))
        return out


import threading
_CANDADO = threading.Lock()
_UNICO = []


class _Seguro:
    """La misma red para todas las fuentes, con candado (varios hilos de la app de PC)."""
    def __init__(self, h):
        self.h = h
        self.recorte_bueno = h.recorte_bueno

    def calcular(self, frame, cajas):
        with _CANDADO:
            return self.h.calcular(frame, cajas)


def compartido():
    with _CANDADO:
        if not _UNICO:
            _UNICO.append(_Seguro(Huellas()))
        return _UNICO[0]


def parecido(a, b):
    return float(np.dot(a, b)) if a is not None and b is not None else 0.0
