"""Retícula MR: la marca de cada objeto, igual en la app de PC, los videos guardados y el celular (movil/app/reticula.js, se cambian juntas).

Dos esquinas finas en diagonal, siempre igual haya una persona o cien (pedido de Mau, 25 dic 2026). Si está muy cerca lleva las
cuatro, para que se entienda el cuadro. No lleva flecha, marco ni número. El objeto fijado va en rojo. Por dentro de la caja no se dibuja nada."""
import math

import cv2
import numpy as np

AZUL, AMBAR, ROJO = (92, 196, 255), (255, 197, 61), (255, 74, 82)       # RGB: seres vivos, vehículos y lo demás, objetivo fijado
VIVOS = ("persona", "perro", "gato", "animal", "ave")
SOMBRA = (15, 20, 25)


def color(clase):
    return AZUL if clase in VIVOS else AMBAR


def atras(cajas):
    """¿A cuáles los tapa alguien más cercano? (más abajo en la imagen = más cerca). -> [bool]; esas se dibujan más tenues."""
    if len(cajas) < 2:
        return [False] * len(cajas)
    c = np.asarray(cajas, float)
    w = np.clip(np.minimum(c[:, None, 2], c[None, :, 2]) - np.maximum(c[:, None, 0], c[None, :, 0]), 0, None)
    h = np.clip(np.minimum(c[:, None, 3], c[None, :, 3]) - np.maximum(c[:, None, 1], c[None, :, 1]), 0, None)
    a = np.maximum((c[:, 2] - c[:, 0]) * (c[:, 3] - c[:, 1]), 1e-6)
    return ((w * h > 0.45 * a[:, None]) & (c[None, :, 3] > c[:, None, 3])).any(1).tolist()


def forma(caja, k=1.0, fijo=False, entrada=1.0, detras=False):
    """Geometría pura (sin dibujar), en píxeles. k = escala de la pantalla; entrada 0..1 = animación al aparecer."""
    x, y, R, B = (float(v) for v in caja)
    m = min(max(1.0, R - x), max(1.0, B - y))
    ab = (1 - entrada) * min(18 * k, m * 0.3)                            # las esquinas llegan desde afuera y cierran sobre el objeto
    x, y, R, B = x - ab, y - ab, R + ab, B + ab
    q = max(2 * k, min(9 * k, m * 0.09))
    L = max(4 * k, min(24 * k, m * 0.19))
    M = L * 0.62
    f = {"grosor": (2.2 if fijo else 1.3 if m < 26 * k else 1.5) * k, "alfa": (0.3 + 0.7 * entrada) * (0.5 if detras else 1.0),
         "esquinas": [[(x, y + q + L), (x, y + q), (x + q, y), (x + q + L, y)], [(R, B - q - L), (R, B - q), (R - q, B), (R - q - L, B)]]}
    if fijo or m > 120 * k:
        f["esquinas"] += [[(R - M, y), (R, y), (R, y + M)], [(x + M, B), (x, B), (x, B - M)]]
    return f


def dibujar_cv(img, pincel, caja, rgb, detras=False, fijo=False):
    """La retícula en una imagen de OpenCV (videos guardados)."""
    if caja is None or not all(math.isfinite(v) and abs(v) < 1e6 for v in caja):
        return
    k, (H, W) = pincel.k, img.shape[:2]
    f = forma(caja, k, fijo, 1.0, detras)
    c = tuple((ROJO if fijo else rgb)[::-1])
    S, xs, ys = 16, [p[0] for e in f["esquinas"] for p in e], [p[1] for e in f["esquinas"] for p in e]
    g, d = max(1, int(f["grosor"] + 0.3)), int(8 * k)
    X, Y = max(0, int(min(xs)) - d), max(0, int(min(ys)) - d)
    roi = img[Y:max(0, min(H, int(max(ys)) + d)), X:max(0, min(W, int(max(xs)) + d))]
    if not roi.size:
        return
    pts = [np.round((np.array(e) - (X, Y)) * S).astype(np.int32).reshape(-1, 1, 2) for e in f["esquinas"]]
    for tono, gr, a in ((SOMBRA[::-1], g + 1, 0.45 * f["alfa"]), (c, g, f["alfa"])):
        if a > 0.98:
            cv2.polylines(roi, pts, False, tono, gr, cv2.LINE_AA, shift=4)
        else:
            capa = roi.copy()
            cv2.polylines(capa, pts, False, tono, gr, cv2.LINE_AA, shift=4)
            cv2.addWeighted(capa, a, roi, 1 - a, 0, roi)


def dibujar_qt(p, caja, rgb, detras=False, fijo=False, entrada=1.0, k=1.0):
    """La retícula con QPainter (app de PC)."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QColor, QPen, QPolygonF
    f = forma(caja, k, fijo, entrada, detras)
    p.save()
    p.setBrush(Qt.NoBrush)
    for c, g, a in ((QColor(10, 13, 16), f["grosor"] + 1.5 * k, 0.45), (QColor(*(ROJO if fijo else rgb)), f["grosor"], 1.0)):
        p.setOpacity(a * f["alfa"])
        p.setPen(QPen(c, g, Qt.SolidLine, Qt.FlatCap, Qt.MiterJoin))
        for e in f["esquinas"]:
            p.drawPolyline(QPolygonF([QPointF(*v) for v in e]))
    p.restore()
