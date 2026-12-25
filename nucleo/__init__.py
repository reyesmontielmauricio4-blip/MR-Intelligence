"""Núcleo en C++ de MR Intelligence. SeguidorMR se usa igual que el BYTETracker de Ultralytics: .update(detecciones, imagen)."""
import ctypes as C
import os
import sys

import numpy as np

_AQUI = os.path.dirname(os.path.abspath(__file__))
_RUTA = os.path.join(_AQUI, "mr_seguidor" + {"win32": ".dll", "darwin": ".dylib"}.get(sys.platform, ".so"))
PARAM = ["alta", "baja", "nueva", "memoria", "umbral", "umbral2", "umbral3", "ampliar", "hm", "conf", "ang", "nace", "fam", "freno", "kpos", "kvel"]
_F = C.POINTER(C.c_float)
_lib = None


def _cargar():
    global _lib
    if _lib is None:
        L = C.CDLL(_RUTA)
        L.mr_crear.restype = C.c_void_p
        L.mr_borrar.argtypes = L.mr_reiniciar.argtypes = [C.c_void_p]
        L.mr_ajustar.argtypes = [C.c_void_p, C.c_int, C.c_float]
        L.mr_paso.argtypes = [C.c_void_p, _F, C.c_int, _F, _F, C.c_int]
        _lib = L
    return _lib


def disponible():
    try:
        return bool(_cargar())
    except OSError:
        return False


class SeguidorMR:
    def __init__(self, **ajustes):
        self.L = _cargar()
        self.s = self.L.mr_crear()
        self.sal = np.zeros((1024, 10), np.float32)
        for k, v in ajustes.items():
            self.L.mr_ajustar(self.s, PARAM.index(k), float(v))

    def __del__(self):
        if getattr(self, "s", None):
            self.L.mr_borrar(self.s); self.s = None

    def reset(self):
        self.L.mr_reiniciar(self.s)

    def paso(self, dets, camara=None):
        """dets (n, 6): x1 y1 x2 y2 confianza clase. camara: matriz 2x3 del cuadro anterior a este. -> (m, 10): caja, id, confianza, clase, índice, vx, vy"""
        d = np.ascontiguousarray(dets, np.float32).reshape(-1, 6)
        A = None if camara is None else np.ascontiguousarray(camara, np.float32).reshape(6)
        n = self.L.mr_paso(self.s, d.ctypes.data_as(_F), len(d), None if A is None else A.ctypes.data_as(_F), self.sal.ctypes.data_as(_F), len(self.sal))
        return self.sal[:n].copy()


def juntar(dets, iou=0.7, dentro=9.0):
    """Quita cajas repetidas sin importar la clase (un mismo coche visto como coche y como camión). dentro < 1 también quita las que quedan
    casi dentro de otra de su familia (al analizar por pedazos)."""
    d = np.array(dets, np.float32).reshape(-1, 6)
    n = _cargar().mr_juntar(d.ctypes.data_as(_F), len(d), C.c_float(iou), C.c_float(dentro))
    return d[:n]


class _Col:
    """Columna de resultados con la misma forma que las de Ultralytics (.cpu().numpy())."""
    def __init__(self, a): self.a = a
    def cpu(self): return self
    def numpy(self): return self.a
    def __len__(self): return len(self.a)


class Resultado:
    """Lo que el motor espera de un seguidor: .boxes.xyxy / .id / .conf / .cls / .idx"""
    masks = None

    def __init__(self, f):
        self.boxes = self
        self.xyxy, self.id, self.conf, self.cls, self.idx = _Col(f[:, :4]), _Col(f[:, 4]), _Col(f[:, 5]), _Col(f[:, 6]), _Col(f[:, 7])

    def __len__(self): return len(self.xyxy)
