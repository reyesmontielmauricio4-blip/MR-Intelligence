"""Retícula MR v1.9: la marca de cada objeto, igual en la app de PC, los videos guardados y el celular (movil/app/reticula.js).

Todo va en el borde o por fuera: por dentro no se dibuja nada. Entre más objetos hay, menos se dibuja en cada uno:
  nivel 2 (hasta 8)   marco finísimo, muescas de mira, punta de rumbo y placa con número y certeza
  nivel 1 (9 a 24)    esquinas y punta; placa solo en los grandes
  nivel 0 (25 o más)  dos esquinas finas en diagonal: se ve la multitud, no las cajas"""
import math

import cv2
import numpy as np

AZUL, AMBAR, ROJO = (92, 196, 255), (255, 197, 61), (255, 74, 82)       # RGB: seres vivos, vehículos y lo demás, objetivo fijado
VIVOS = ("persona", "perro", "gato", "animal", "ave")
PLACA, LETRA = (15, 20, 25), (242, 245, 247)


def color(clase):
    return AZUL if clase in VIVOS else AMBAR


def nivel_para(n, antes=None):
    """Con margen: si el número de objetos va y viene en el límite, el estilo no parpadea."""
    v = 0 if n > 24 else 1 if n > 8 else 2
    return v if antes is None or v < antes else antes if n > (20 if antes == 0 else 6) else v


def atras(cajas):
    """¿A cuáles los tapa alguien más cercano? (más abajo en la imagen = más cerca). -> [bool]; esas se dibujan más tenues."""
    if len(cajas) < 2:
        return [False] * len(cajas)
    c = np.asarray(cajas, float)
    w = np.clip(np.minimum(c[:, None, 2], c[None, :, 2]) - np.maximum(c[:, None, 0], c[None, :, 0]), 0, None)
    h = np.clip(np.minimum(c[:, None, 3], c[None, :, 3]) - np.maximum(c[:, None, 1], c[None, :, 1]), 0, None)
    a = np.maximum((c[:, 2] - c[:, 0]) * (c[:, 3] - c[:, 1]), 1e-6)
    return ((w * h > 0.45 * a[:, None]) & (c[None, :, 3] > c[:, None, 3])).any(1).tolist()


def forma(caja, k=1.0, nivel=2, fijo=False, entrada=1.0, rumbo=None, detras=False):
    """Geometría pura (sin dibujar), en píxeles. k = escala de la pantalla; entrada 0..1 = animación al aparecer."""
    N = 2 if fijo else nivel
    x, y, R, B = (float(v) for v in caja)
    w, h = max(1.0, R - x), max(1.0, B - y)
    m = min(w, h)
    chico = m < 26 * k
    ab = (1 - entrada) * min(18 * k, m * 0.3)                            # las esquinas llegan desde afuera y cierran sobre el objeto
    x, y, R, B, w, h = x - ab, y - ab, R + ab, B + ab, w + 2 * ab, h + 2 * ab
    q = max(2 * k, min(9 * k, m * 0.09))
    L = max(4 * k, min(24 * k, m * (0.19, 0.18, 0.2)[N]))
    M = L * 0.62
    f = {"chico": chico, "nivel": N, "grosor": (2.2 if fijo else 1.3 if chico else (1.5, 1.5, 1.7)[N]) * k, "alfa": (0.3 + 0.7 * entrada) * (0.5 if detras else 1.0),
         "esquinas": [[(x, y + q + L), (x, y + q), (x + q, y), (x + q + L, y)], [(R, B - q - L), (R, B - q), (R - q, B), (R - q - L, B)]],
         "marco": [], "muescas": [], "punta": None, "placa": None}
    if N:
        f["esquinas"] += [[(R - M, y), (R, y), (R, y + M)], [(x + M, B), (x, B), (x, B - M)]]
    if chico or not N:
        return f
    if N == 2:
        f["marco"] = [((x + q + L, y), (R - M, y)), ((R, y + M), (R, B - q - L)), ((R - q - L, B), (x + M, B)), ((x, B - M), (x, y + q + L))]
        f["muescas"] = [((x - 2 * k, y + h / 2), (x - 6 * k, y + h / 2)), ((R + 2 * k, y + h / 2), (R + 6 * k, y + h / 2))]
    if rumbo is not None and not detras:
        n = math.hypot(*rumbo)
        if n > 1e-6 and math.isfinite(n):
            ux, uy = rumbo[0] / n, rumbo[1] / n
            t = min(w / 2 / max(1e-3, abs(ux)), h / 2 / max(1e-3, abs(uy))) + 5 * k
            a, b, l = x + w / 2 + ux * t, y + h / 2 + uy * t, (7 if N == 2 else 5.5) * k
            z = l * 0.6
            f["punta"] = [(a + ux * l, b + uy * l), (a - uy * z, b + ux * z), (a + uy * z, b - ux * z)]
    if not detras and w > (30 if N == 2 else 64) * k:
        f["placa"] = (x + q + k, y - 18 * k, B + 4 * k)                  # x; y si va arriba; y si no cabe arriba
    return f


def dibujar_cv(img, pincel, caja, rgb, num, conf, nivel=2, rumbo=None, detras=False, fijo=False):
    """La retícula en una imagen de OpenCV (videos guardados)."""
    if caja is None or not all(math.isfinite(v) and abs(v) < 1e6 for v in caja):
        return
    k, (H, W) = pincel.k, img.shape[:2]
    f = forma(caja, k, nivel, fijo, 1.0, rumbo, detras)
    col = np.array((ROJO if fijo else rgb)[::-1], np.float32)
    for (x0, y0), (x1, y1) in f["marco"]:                                # línea finísima: se mezcla con la imagen, no la tapa
        xa, xb, ya, yb = int(round(min(x0, x1))), int(round(max(x0, x1))) + 1, int(round(min(y0, y1))), int(round(max(y0, y1))) + 1
        r = img[max(0, ya):max(0, yb), max(0, xa):max(0, xb)]
        if r.size:
            r[:] = (r * 0.7 + col * 0.3).astype(np.uint8)
    S, xs, ys = 16, [p[0] for e in f["esquinas"] for p in e], [p[1] for e in f["esquinas"] for p in e]
    c = tuple(int(v) for v in col)
    g, d = max(1, int(f["grosor"] + 0.3)), int(8 * k)
    X, Y = max(0, int(min(xs)) - d), max(0, int(min(ys)) - d)
    roi = img[Y:min(H, int(max(ys)) + d), X:min(W, int(max(xs)) + d)]
    if roi.size:
        pts = [np.round((np.array(e) - (X, Y)) * S).astype(np.int32).reshape(-1, 1, 2) for e in f["esquinas"]]
        for tono, gr, a in ((PLACA[::-1], g + 1, 0.45 * f["alfa"]), (c, g, f["alfa"])):
            if a > 0.98:
                cv2.polylines(roi, pts, False, tono, gr, cv2.LINE_AA, shift=4)
            else:
                capa = roi.copy()
                cv2.polylines(capa, pts, False, tono, gr, cv2.LINE_AA, shift=4)
                cv2.addWeighted(capa, a, roi, 1 - a, 0, roi)
    for a, b in f["muescas"]:
        cv2.line(img, tuple(int(round(v)) for v in a), tuple(int(round(v)) for v in b), c, max(1, int(round(1.2 * k))), cv2.LINE_AA)
    if f["punta"]:
        cv2.fillPoly(img, [np.round(np.array(f["punta"]) * S).astype(np.int32)], c, cv2.LINE_AA, shift=4)
    if f["placa"]:
        t = f"{num:03d}"
        tw, th = pincel.medir(t, 9)
        w, h = int(tw + 11 * k), int(max(15 * k, th + 4 * k))
        x, y = int(f["placa"][0]), int(f["placa"][1] if f["placa"][1] > 0 else f["placa"][2])
        x = max(0, min(W - w, x))
        r = img[y:y + h, x:x + w]
        if r.shape[:2] == (h, w):
            z, m = int(4 * k), np.full((h, w), 194, np.uint8)
            cv2.fillPoly(m, [np.array([(0, 0), (z, 0), (0, z)])], 0)      # esquina cortada, como la retícula
            a = m[..., None].astype(np.float32) / 255
            r[:] = (r * (1 - a) + np.array(PLACA[::-1], np.float32) * a).astype(np.uint8)
            b = max(1, int(round(1.6 * k)))
            r[h - b:, :max(2, int(w * min(1.0, max(0.12, conf or 0))))] = c
            pincel.texto(img, t, x + 6 * k, y + (h - th) / 2 - 0.5 * k, LETRA[::-1], 9, sombra=False)


def dibujar_qt(p, caja, rgb, num, conf, nivel=2, rumbo=None, detras=False, fijo=False, entrada=1.0, k=1.0, fuente=None):
    """La retícula con QPainter (app de PC)."""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPen, QPolygonF
    f = forma(caja, k, nivel, fijo, entrada, rumbo, detras)
    P = lambda q: QPolygonF([QPointF(*v) for v in q])                    # noqa: E731
    col = QColor(*(ROJO if fijo else rgb))
    p.save()
    p.setBrush(Qt.NoBrush)
    if f["marco"]:
        p.setOpacity(0.28 * f["alfa"])
        p.setPen(QPen(col, max(1.0, 0.8 * k)))
        for a, b in f["marco"]:
            p.drawLine(QPointF(*a), QPointF(*b))
    for c, g, a in ((QColor(10, 13, 16), f["grosor"] + 1.5 * k, 0.45), (col, f["grosor"], 1.0)):
        p.setOpacity(a * f["alfa"])
        p.setPen(QPen(c, g, Qt.SolidLine, Qt.FlatCap, Qt.MiterJoin))
        for e in f["esquinas"]:
            p.drawPolyline(P(e))
    p.setPen(QPen(col, 1.2 * k))
    for a, b in f["muescas"]:
        p.drawLine(QPointF(*a), QPointF(*b))
    p.setPen(Qt.NoPen)
    if f["punta"]:
        p.setBrush(col)
        p.drawPolygon(P(f["punta"]))
    if f["placa"]:
        q = QFont(fuente or "Segoe UI Variable", 1)
        q.setPixelSize(max(8, round(10.5 * k)))
        q.setWeight(QFont.DemiBold)
        t = f"{num:03d}"
        w, h, z = QFontMetricsF(q).horizontalAdvance(t) + 11 * k, 15 * k, 4 * k
        x, y = f["placa"][0], f["placa"][1] if f["placa"][1] > 0 else f["placa"][2]
        p.setOpacity(0.76 * f["alfa"])
        p.setBrush(QColor(*PLACA))
        p.drawPolygon(P([(x + z, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y + z)]))
        p.setOpacity(f["alfa"])
        p.setBrush(col)
        p.drawRect(QRectF(x, y + h - 1.6 * k, w * min(1.0, max(0.12, conf or 0)), 1.6 * k))
        p.setFont(q)
        p.setPen(QColor(*LETRA))
        p.drawText(QRectF(x + 5.5 * k, y - 0.5 * k, w, h), Qt.AlignVCenter | Qt.AlignLeft, t)
    p.restore()
