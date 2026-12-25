"""Base de caras de MR Technology (seguridad de la casa): recuerda las caras que ve la cámara.

- Detecta caras SOLO dentro de las personas que ya sigue el rastreador (YuNet, rápido).
- Saca una "huella" de 128 números de cada cara (SFace) y la compara con las guardadas.
  Si se parece lo suficiente -> es alguien ya visto (CARA-0003 o el nombre que Mau le puso).
  Si no -> la guarda como cara nueva con su foto, la fecha y la hora.
- Todo se queda en esta PC (app_datos/caras/). Desde la app se puede poner nombre, borrar una o borrar todas.
- No busca a nadie en internet ni identifica a desconocidos: solo dice "esta cara ya pasó por aquí".

Modelos (OpenCV Zoo, licencia Apache 2.0): modelos/face_detection_yunet_2023mar.onnx,
modelos/face_recognition_sface_2021dec.onnx
"""
import json
import os
import threading
import time
from datetime import datetime

import cv2
import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(AQUI, "app_datos", "caras")
DETECTOR = os.path.join(AQUI, "modelos", "face_detection_yunet_2023mar.onnx")
RECONOCEDOR = os.path.join(AQUI, "modelos", "face_recognition_sface_2021dec.onnx")
UMBRAL_MISMA = 0.42      # similitud coseno de SFace (el autor recomienda 0.363; un poco más estricto)
CARA_MIN_PX = 36         # caras más chicas no dan una huella confiable
HUELLAS_MAX = 12         # huellas guardadas por persona (distintos ángulos y luz)


class BaseCaras:
    def __init__(self, carpeta=CARPETA):
        self.carpeta = carpeta
        os.makedirs(carpeta, exist_ok=True)
        self.det = cv2.FaceDetectorYN.create(DETECTOR, "", (320, 320), 0.8, 0.3, 50)
        self.rec = cv2.FaceRecognizerSF.create(RECONOCEDOR, "")
        self.lock = threading.Lock()
        self.indice = os.path.join(carpeta, "caras.json")
        self.caras = {}           # id -> {"nombre", "primera", "ultima", "veces"}
        self.huellas = {}         # id -> np.array (n, 128) normalizadas
        self._cargar()

    # ---------- guardar / cargar ----------
    def _cargar(self):
        if os.path.exists(self.indice):
            try:
                self.caras = json.load(open(self.indice, encoding="utf-8"))
            except Exception:
                self.caras = {}
        for cid in list(self.caras):
            ruta = os.path.join(self.carpeta, cid + ".npy")
            if os.path.exists(ruta):
                self.huellas[cid] = np.load(ruta)
            else:
                self.caras.pop(cid)

    def _guardar(self):
        tmp = self.indice + ".tmp"
        json.dump(self.caras, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        os.replace(tmp, self.indice)

    # ---------- reconocer ----------
    def _huella(self, img, cara):
        alineada = self.rec.alignCrop(img, cara)
        f = self.rec.feature(alineada).astype(np.float32).ravel()
        return f / (np.linalg.norm(f) + 1e-9), alineada

    def buscar_en_persona(self, frame, caja):
        """Busca una cara en la parte de arriba de la caja de una persona.
        Devuelve (id, nombre, nueva, similitud, caja_cara) o None."""
        h, w = frame.shape[:2]
        x1, y1, x2, y2 = caja
        alto = y2 - y1
        rx1, ry1 = int(max(0, x1 - 0.1 * (x2 - x1))), int(max(0, y1 - 0.05 * alto))
        rx2, ry2 = int(min(w, x2 + 0.1 * (x2 - x1))), int(min(h, y1 + 0.55 * alto))
        if rx2 - rx1 < CARA_MIN_PX or ry2 - ry1 < CARA_MIN_PX:
            return None
        rec = frame[ry1:ry2, rx1:rx2]
        self.det.setInputSize((rec.shape[1], rec.shape[0]))
        _, caras = self.det.detect(rec)
        if caras is None or len(caras) == 0:
            return None
        cara = max(caras, key=lambda c: c[14])           # la de mayor confianza
        if min(cara[2], cara[3]) < CARA_MIN_PX:
            return None
        huella, alineada = self._huella(rec, cara)
        caja_cara = (rx1 + cara[0], ry1 + cara[1], rx1 + cara[0] + cara[2], ry1 + cara[1] + cara[3])
        with self.lock:
            mejor, sim = None, -1.0
            for cid, H in self.huellas.items():
                s = float(np.max(H @ huella))
                if s > sim:
                    mejor, sim = cid, s
            ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            if mejor is not None and sim >= UMBRAL_MISMA:
                c = self.caras[mejor]
                c["ultima"], c["veces"] = ahora, c.get("veces", 0) + 1
                H = self.huellas[mejor]
                if len(H) < HUELLAS_MAX and float(np.max(H @ huella)) < 0.8:   # ángulo nuevo: aprenderlo
                    self.huellas[mejor] = np.vstack([H, huella])
                    np.save(os.path.join(self.carpeta, mejor + ".npy"), self.huellas[mejor])
                if c["veces"] % 20 == 0:
                    self._guardar()
                return mejor, c.get("nombre") or "", False, sim, caja_cara
            n = 1 + max([int(k.split("-")[1]) for k in self.caras] + [0])
            cid = f"CARA-{n:04d}"
            self.caras[cid] = {"nombre": "", "primera": ahora, "ultima": ahora, "veces": 1}
            self.huellas[cid] = huella[None, :]
            np.save(os.path.join(self.carpeta, cid + ".npy"), self.huellas[cid])
            cv2.imwrite(os.path.join(self.carpeta, cid + ".jpg"), cv2.resize(alineada, (112, 112)))
            self._guardar()
            return cid, "", True, sim, caja_cara

    # ---------- administrar (desde la app) ----------
    def lista(self):
        with self.lock:
            return [{"id": k, **v} for k, v in sorted(self.caras.items(), key=lambda kv: kv[1]["ultima"], reverse=True)]

    def nombrar(self, cid, nombre):
        with self.lock:
            if cid in self.caras:
                self.caras[cid]["nombre"] = nombre.strip()[:40]
                self._guardar()
                return True
        return False

    def borrar(self, cid=None):
        with self.lock:
            ids = list(self.caras) if cid is None else [cid]
            for k in ids:
                self.caras.pop(k, None)
                self.huellas.pop(k, None)
                for ext in (".npy", ".jpg"):
                    p = os.path.join(self.carpeta, k + ext)
                    if os.path.exists(p):
                        os.remove(p)
            self._guardar()


_BASE = None
_BASE_LOCK = threading.Lock()


def base():
    """Una sola base para todo el programa (la comparten la ventana, la app y todas las cámaras)."""
    global _BASE
    with _BASE_LOCK:
        if _BASE is None:
            _BASE = BaseCaras()
        return _BASE


if __name__ == "__main__":
    b = base()
    print(f"{len(b.caras)} caras guardadas en {b.carpeta}")
    for c in b.lista()[:20]:
        print(c)
