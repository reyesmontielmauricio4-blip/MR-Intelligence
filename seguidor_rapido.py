"""Asociación con IoU 'ampliado' (idea de C-BIoU, Yang et al. 2023) para objetivos rápidos.

ByteTrack une detecciones de un cuadro al siguiente por IoU: si un avión o un ave se mueve más
que su propio tamaño entre cuadros, las cajas no se tocan, la pista nunca se confirma y el
objetivo "no existe". Aquí cada caja se agranda un margen proporcional a su tamaño antes de
medir el IoU; el IoU normal sigue mandando cuando las cajas sí se tocan, así que en multitudes
quietas el comportamiento es el mismo de antes.
"""
import threading

import numpy as np
from ultralytics.trackers import byte_tracker
from ultralytics.trackers.utils import matching

AMPLIAR = float(__import__("os").environ.get("MR_AMPLIAR", 0.6))      # cada lado crece 0.6 x ancho/alto
PESO_AMPLIADO = 0.85


def _iou(a, b):
    ix = np.clip(np.minimum(a[:, None, 2], b[None, :, 2]) - np.maximum(a[:, None, 0], b[None, :, 0]), 0, None)
    iy = np.clip(np.minimum(a[:, None, 3], b[None, :, 3]) - np.maximum(a[:, None, 1], b[None, :, 1]), 0, None)
    inter = ix * iy
    aa = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    ab = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return inter / np.maximum(aa[:, None] + ab[None, :] - inter, 1e-6)


def _ampliar(c, f):
    w, h = c[:, 2] - c[:, 0], c[:, 3] - c[:, 1]
    return np.stack([c[:, 0] - f * w, c[:, 1] - f * h, c[:, 2] + f * w, c[:, 3] + f * h], 1)


def _banda(c, alto=0.3, ancho=0.7):
    w, h = c[:, 2] - c[:, 0], c[:, 3] - c[:, 1]
    m = (1 - ancho) / 2 * w
    return np.stack([c[:, 0] + m, c[:, 1], c[:, 2] - m, c[:, 1] + alto * h], 1)


def _banda_abajo(c, alto=0.4, margen=0.1):
    w, h = c[:, 2] - c[:, 0], c[:, 3] - c[:, 1]
    return np.stack([c[:, 0] + margen * w, c[:, 3] - alto * h, c[:, 2] - margen * w, c[:, 3]], 1)


def distancia(tracks, dets):
    if not tracks or not dets:
        return np.zeros((len(tracks), len(dets)), np.float32)
    a = np.asarray([t.xyxy for t in tracks], np.float64)
    b = np.asarray([d.xyxy for d in dets], np.float64)
    normal = _iou(a, b)
    amp = _iou(_ampliar(a, AMPLIAR), _ampliar(b, AMPLIAR))
    # cuando dos objetivos se cruzan, el IoU normal manda: el ampliado solo se usa para pistas que no tocan
    # ninguna detección (objetivo rápido que se "brincó" su propia caja). Así no se intercambian al cruzarse.
    if BANDA > 0 and len(tracks) > 1 and len(dets) > 1:
        # Multitudes: los cuerpos se enciman pero cabeza y hombros casi nunca (CrowdHuman, 894 866 pares de personas:
        # cuerpo completo encimado >0.3 en 1.47 %, banda superior del cuerpo en 0.16 %, 9 veces menos). Cuando una
        # persona toca a varias, se compara también la banda superior (30 % de arriba, 70 % central del ancho).
        ca = np.asarray([getattr(t, "cls", -1) for t in tracks]) == 0
        cb = np.asarray([getattr(d, "cls", -1) for d in dets]) == 0
        amb = ((normal > 0.1).sum(1, keepdims=True) > 1) | ((normal > 0.1).sum(0, keepdims=True) > 1)
        usar = amb & ca[:, None] & cb[None, :]
        if usar.any():
            normal = np.where(usar, (1 - BANDA) * normal + BANDA * _iou(_banda(a), _banda(b)), normal)
    if BANDA_VEH > 0 and len(tracks) > 1 and len(dets) > 1:
        # Vehículos y demás (no personas): en UA-DETRAC (47 508 pares que se tocan) el cuadro completo se encima >0.3 en
        # 3.35 %, la banda de abajo (ruedas, 40 %) en 0.25 %: 13 veces menos. Se usa igual que la de cabeza-hombros.
        ca = np.asarray([getattr(t, "cls", -1) for t in tracks]) != 0
        cb = np.asarray([getattr(d, "cls", -1) for d in dets]) != 0
        amb = ((normal > 0.1).sum(1, keepdims=True) > 1) | ((normal > 0.1).sum(0, keepdims=True) > 1)
        usar = amb & ca[:, None] & cb[None, :]
        if usar.any():
            normal = np.where(usar, (1 - BANDA_VEH) * normal + BANDA_VEH * _iou(_banda_abajo(a), _banda_abajo(b)), normal)
    sin_contacto = (normal.max(axis=1, keepdims=True) < 0.05)
    costo = 1 - np.where(sin_contacto, np.maximum(normal, PESO_AMPLIADO * amp), normal)
    if OCM > 0 and len(tracks) > 1 and len(dets) > 1:
        # OC-SORT (Cao et al. 2023, "momento centrado en la observación"): cuando hay ambigüedad (una pista toca
        # varias detecciones o una detección toca varias pistas, típico de un cruce), castigar la detección que queda
        # en contra de la dirección en que venía la pista. Así dos carros que se cruzan no intercambian cajas.
        amb = ((normal > 0.1).sum(1, keepdims=True) > 1) | ((normal > 0.1).sum(0, keepdims=True) > 1)
        if amb.any():
            for i, t in enumerate(tracks):
                m = getattr(t, "mean", None)
                if m is None:
                    continue
                v = np.array([m[4], m[5]], float)
                nv = np.linalg.norm(v)
                if nv < 0.5:                       # quieto: la dirección no dice nada
                    continue
                o = np.asarray(t._tlwh, float)
                oc = np.array([o[0] + o[2] / 2, o[1] + o[3] / 2])
                for j in range(len(dets)):
                    if not amb[i, j] or normal[i, j] <= 0:
                        continue
                    dc = (b[j, :2] + b[j, 2:]) / 2 - oc
                    nd = np.linalg.norm(dc)
                    if nd < 1.0:
                        continue
                    cos = float(v @ dc / (nv * nd))
                    costo[i, j] += OCM * (1 - cos) / 2
    return np.clip(costo, 0, 1).astype(np.float32)


import os as _os
OCM = float(_os.environ.get("MR_OCM", "0"))   # peso de la dirección en los cruces (0 = apagado; 19 dic 22h: 0.2 bajaba MOT16 IDF1 57.5->55.0 y en cruces daba igual)
BANDA_VEH = float(_os.environ.get("MR_BANDA_VEH", "0"))  # banda de ruedas para vehículos (0 = apagado; medir con DETRAC/cruces)
BANDA = float(_os.environ.get("MR_BANDA", "0"))  # peso de la banda cabeza-hombros en multitudes (0 = apagado; se mide con MOT16)


def _get_dists(self, tracks, detections):
    if tracks and getattr(tracks[0], "angle", None) is not None:
        d = matching.iou_distance(tracks, detections)
    else:
        d = distancia(tracks, detections)
    if self.args.fuse_score:
        d = matching.fuse_score(d, detections)
    return d


# Movimiento de la cámara entre el cuadro anterior y este (px). Lo pone el motor ANTES de llamar al seguidor:
# así una sacudida brusca de la cámara mueve también las pistas predichas y nadie pierde su objetivo.
# v1.8: es propio de CADA HILO. Antes era una variable global y, con varias cámaras a la vez, la sacudida de una movía
# las pistas de otra.
CAMARA = threading.local()
USAR_AFIN = True


def poner_camara(mov=(0.0, 0.0), afin=None):
    """mov = (dx, dy) y afin = matriz 2x3 (giro + zoom + traslación) o None, del cuadro anterior a este."""
    CAMARA.mov, CAMARA.afin = tuple(mov), afin


def _multi_predict(self, tracks):
    byte_tracker.STrack.multi_predict(tracks)
    _mover_con_camara(tracks)


def _antes_de_asociar(self, strack_pool, unconfirmed, img, results_high):
    """Las pistas todavía sin confirmar (vistas una sola vez) también se corren con la cámara. Antes no: con un dron en
    movimiento un objeto nuevo no coincidía con su segunda detección y tardaba en aparecer."""
    _ANTES(self, strack_pool, unconfirmed, img, results_high)
    _mover_con_camara(unconfirmed)


def _mover_con_camara(tracks):
    A = getattr(CAMARA, "afin", None) if USAR_AFIN else None
    if A is not None:                     # idea de BoT-SORT/StrongSORT (GMC/ECC): giro y zoom también
        L = A[:, :2]
        esc = float(np.sqrt(abs(np.linalg.det(L)))) or 1.0
        for st in tracks:
            if st.mean is not None:
                st.mean[:2] = L @ st.mean[:2] + A[:, 2]
                st.mean[4:6] = L @ st.mean[4:6]
                st.mean[3] *= esc
        return
    dx, dy = getattr(CAMARA, "mov", (0.0, 0.0))
    if dx or dy:
        for st in tracks:
            if st.mean is not None:
                st.mean[0] += dx
                st.mean[1] += dy


NSA = False    # (medido: sin mejora) StrongSORT: ruido de medición escalado por (1 - confianza)


def _con_nsa(orig):
    def f(self, new_track, frame_id, *a, **k):
        kf = self.kalman_filter
        if not NSA or kf is None:
            return orig(self, new_track, frame_id, *a, **k)
        base = kf._std_weight_position
        kf._std_weight_position = base * max(0.3, (1.0 - float(new_track.score))) ** 0.5 * 1.4
        try:
            return orig(self, new_track, frame_id, *a, **k)
        finally:
            kf._std_weight_position = base
    return f


# Caja que sale del seguidor: 0 = la del filtro de Kalman (se atrasa al frenar o crecer), 1 = la del detector tal cual.
# Medido 24 dic (banco_v18): cámaras MOTA 67.4 -> 70.4 y hitbox 0.840 -> 0.855; personas 0.799 -> 0.807; dron 0.804 -> 0.815.
CRUDA = float(_os.environ.get("MR_CRUDA", "1"))


def _guardar_medida(orig):
    def f(self, *a, **k):
        # activate(kalman, cuadro) -> la detección es la propia pista; update / re_activate(nueva, cuadro) -> es "nueva"
        d = a[0] if a and isinstance(a[0], byte_tracker.STrack) else self
        medida = np.array(d.xyxy, float) if d.angle is None else None
        r = orig(self, *a, **k)
        self.medida = medida
        return r
    return f


_RESULTADO = byte_tracker.STrack.result.fget


def _resultado(self):
    r = _RESULTADO(self)
    m = getattr(self, "medida", None)
    if CRUDA > 0 and m is not None:
        r[:4] = [(1 - CRUDA) * float(x) + CRUDA * float(y) for x, y in zip(r[:4], m)]
    return r


_ANTES = byte_tracker.BYTETracker._pre_first_associate


def activar():
    byte_tracker.BYTETracker.get_dists = _get_dists
    byte_tracker.BYTETracker.multi_predict = _multi_predict
    byte_tracker.BYTETracker._pre_first_associate = _antes_de_asociar
    if not getattr(byte_tracker.STrack, "_nsa", False):
        byte_tracker.STrack.update = _con_nsa(byte_tracker.STrack.update)
        byte_tracker.STrack.re_activate = _con_nsa(byte_tracker.STrack.re_activate)
        for n in ("activate", "update", "re_activate"):
            setattr(byte_tracker.STrack, n, _guardar_medida(getattr(byte_tracker.STrack, n)))
        byte_tracker.STrack.result = property(_resultado)
        byte_tracker.STrack._nsa = True


activar()


# Ruido del filtro de Kalman de ByteTrack (personas que corren cambian de velocidad rápido). None = el de ultralytics.
_KV = _os.environ.get("MR_KAL_VEL")
_KP = _os.environ.get("MR_KAL_POS")
if _KV or _KP:
    from ultralytics.trackers.utils.kalman_filter import KalmanFilterXYAH as _K
    _ini = _K.__init__

    def _init_k(self, *a, **k):
        _ini(self, *a, **k)
        if _KV:
            self._std_weight_velocity = float(_KV)
        if _KP:
            self._std_weight_position = float(_KP)
    _K.__init__ = _init_k
