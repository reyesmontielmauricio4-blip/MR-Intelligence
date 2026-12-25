"""HUD del MR Technology: diseño propio estilo cámara de vigilancia / puntería.

Todo se dibuja con sombra para leerse en cualquier fondo, texto en fuente monoespaciada
(Consolas) y filtros One-Euro para que la mira quede quieta cuando el objetivo está quieto
y lo siga sin retraso cuando se mueve brusco.
"""
import math
import os
from collections import OrderedDict

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Colores (BGR)
BLANCO = (238, 242, 242)
SOMBRA = (12, 12, 12)
AMBAR = (0, 186, 255)       # lock
VERDE = (120, 235, 95)      # activo, ser vivo
CIAN = (240, 205, 70)       # activo, vehículo
ROJO = (70, 60, 240)        # inactivo
GRIS = (165, 170, 170)
VERDE_LOCK = (80, 255, 60)  # cuadro verde del objetivo fijado (verde fósforo)
FONDO_PANEL = (18, 20, 22)

_FUENTES = {
    False: [r"C:\Windows\Fonts\consola.ttf", r"C:\Windows\Fonts\lucon.ttf", "DejaVuSansMono.ttf"],
    True: [r"C:\Windows\Fonts\consolab.ttf", r"C:\Windows\Fonts\consola.ttf", "DejaVuSansMono-Bold.ttf"],
}


def _cargar_fuente(px, negrita):
    for ruta in _FUENTES[negrita]:
        try:
            return ImageFont.truetype(ruta, px)
        except OSError:
            continue
    return ImageFont.load_default()


class FiltroEuro:
    """Filtro One-Euro (Casiez et al. 2012): suaviza el temblor a baja velocidad y casi no
    tiene retraso a alta velocidad. Sirve para escalares o vectores."""

    def __init__(self, min_corte=1.0, beta=0.02, d_corte=1.0):
        self.min_corte, self.beta, self.d_corte = min_corte, beta, d_corte
        self.x = None
        self.dx = None
        self.t = None

    @staticmethod
    def _alfa(corte, dt):
        r = 2 * math.pi * corte * dt
        return r / (r + 1)

    def reiniciar(self):
        self.x = self.dx = self.t = None

    def __call__(self, x, t):
        x = np.asarray(x, dtype=np.float64)
        if not np.all(np.isfinite(x)):
            return self.x if self.x is not None else x
        if self.x is None or self.t is None or x.shape != self.x.shape:
            self.x, self.dx, self.t = x.copy(), np.zeros_like(x), t
            return self.x
        dt = t - self.t
        if dt <= 1e-6:
            return self.x
        dx = (x - self.x) / dt
        ad = self._alfa(self.d_corte, dt)
        self.dx = ad * dx + (1 - ad) * self.dx
        corte = self.min_corte + self.beta * np.abs(self.dx)
        r = 2 * math.pi * corte * dt
        a = r / (r + 1)
        self.x = a * x + (1 - a) * self.x
        self.t = t
        return self.x


def caja_de_silueta(sil):
    if sil is None or len(sil) < 3:
        return None
    s = np.asarray(sil, dtype=np.float64)
    if not np.all(np.isfinite(s)):
        return None
    x1, y1 = s.min(axis=0)
    x2, y2 = s.max(axis=0)
    if x2 - x1 < 2 or y2 - y1 < 2:
        return None
    return float(x1), float(y1), float(x2), float(y2)


def punto_de_mira(sil, caja):
    """Punto más 'adentro' del cuerpo (máximo de la transformada de distancia), con una leve
    preferencia por el centro de masa. Siempre cae SOBRE el objetivo, a diferencia del centro
    de la caja, que en un perro de lado o una persona con brazos abiertos puede caer en el aire."""
    x1, y1, x2, y2 = caja
    w, h = x2 - x1, y2 - y1
    if sil is None or len(sil) < 3 or w < 6 or h < 6:
        return (x1 + x2) / 2, (y1 + y2) / 2
    s = min(1.0, 96.0 / max(w, h))
    mw, mh = int(w * s) + 3, int(h * s) + 3
    m = np.zeros((mh, mw), np.uint8)
    pts = ((np.asarray(sil, np.float64) - (x1, y1)) * s + 1).astype(np.int32)
    cv2.fillPoly(m, [pts.reshape(-1, 1, 2)], 255)
    if m.max() == 0:
        return (x1 + x2) / 2, (y1 + y2) / 2
    dist = cv2.distanceTransform(m, cv2.DIST_L2, 3)
    mo = cv2.moments(m, binaryImage=True)
    if mo["m00"] <= 0:
        return (x1 + x2) / 2, (y1 + y2) / 2
    gx, gy = mo["m10"] / mo["m00"], mo["m01"] / mo["m00"]
    yy, xx = np.indices(dist.shape)
    puntaje = dist - 0.25 * np.hypot(xx - gx, yy - gy)
    puntaje[m == 0] = -1e9
    py, px = np.unravel_index(int(np.argmax(puntaje)), puntaje.shape)
    return x1 + (px - 1) / s, y1 + (py - 1) / s


def firma_color(frame, sil, caja):
    """Histograma HSV de la silueta: la 'huella' de apariencia para re-enganchar el lock."""
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = [int(round(v)) for v in caja]
    x1, y1, x2, y2 = max(0, x1), max(0, y1), min(w, x2), min(h, y2)
    if x2 - x1 < 6 or y2 - y1 < 6:
        return None
    recorte = frame[y1:y2, x1:x2]
    mascara = None
    if sil is not None and len(sil) >= 3:
        mascara = np.zeros(recorte.shape[:2], np.uint8)
        cv2.fillPoly(mascara, [(np.asarray(sil) - (x1, y1)).astype(np.int32).reshape(-1, 1, 2)], 255)
        if cv2.countNonZero(mascara) < 20:
            mascara = None
    if mascara is None:   # sin silueta: elipse central (deja fuera casi todo el fondo de las esquinas)
        rh, rw = recorte.shape[:2]
        mascara = np.zeros((rh, rw), np.uint8)
        cv2.ellipse(mascara, (rw // 2, rh // 2), (max(2, int(rw * 0.38)), max(2, int(rh * 0.42))), 0, 0, 360, 255, -1)
    hsv = cv2.cvtColor(recorte, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], mascara, [18, 8], [0, 180, 0, 256])
    cv2.normalize(hist, hist, 1.0, 0.0, cv2.NORM_L1)
    return hist


def distancia_firma(a, b):
    if a is None or b is None:
        return 0.5
    return float(cv2.compareHist(a, b, cv2.HISTCMP_BHATTACHARYYA))


class Pincel:
    """Primitivas del HUD escaladas por k (k=1 para 1280 px de ancho)."""

    _cache = OrderedDict()
    _fuentes = {}

    def __init__(self, k):
        self.k = k

    def g(self, n=1.0):
        return max(1, int(round(n * self.k)))

    # ---------- texto ----------
    def _mascara_texto(self, s, px, negrita):
        clave = (s, px, negrita)
        m = self._cache.get(clave)
        if m is not None:
            self._cache.move_to_end(clave)
            return m
        f = self._fuentes.get((px, negrita))
        if f is None:
            f = self._fuentes[(px, negrita)] = _cargar_fuente(px, negrita)
        l, t, r, b = f.getbbox(s, stroke_width=1) if s else (0, 0, 1, 1)
        alto = max(1, int(px * 1.2))
        tam = (max(1, r - l) + 4, alto + 4)
        im = Image.new("L", tam, 0)
        ImageDraw.Draw(im).text((2 - l, 2), s, font=f, fill=255)
        m = np.asarray(im, dtype=np.uint8)
        im2 = Image.new("L", tam, 0)
        ImageDraw.Draw(im2).text((2 - l, 2), s, font=f, fill=255, stroke_width=1, stroke_fill=255)
        sombra = np.asarray(im2, dtype=np.uint8)
        self._cache[clave] = (m, sombra)
        if len(self._cache) > 800:
            self._cache.popitem(last=False)
        return m, sombra

    @staticmethod
    def _mezclar(img, mascara, x, y, color, alfa=1.0):
        mh, mw = mascara.shape
        H, W = img.shape[:2]
        x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + mw), min(H, y + mh)
        if x1 <= x0 or y1 <= y0:
            return
        a = mascara[y0 - y:y1 - y, x0 - x:x1 - x].astype(np.float32)[..., None] * (alfa / 255.0)
        roi = img[y0:y1, x0:x1]
        roi[:] = (roi * (1 - a) + np.array(color, np.float32) * a).astype(np.uint8)

    def medir(self, s, tam=14, negrita=False):
        m, _ = self._mascara_texto(s, max(8, int(tam * self.k)), negrita)
        return m.shape[1], m.shape[0]

    def texto(self, img, s, x, y, color=BLANCO, tam=14, negrita=False, sombra=True):
        """(x, y) = esquina superior izquierda."""
        m, sm = self._mascara_texto(s, max(8, int(tam * self.k)), negrita)
        x, y = int(x), int(y)
        if sombra:
            self._mezclar(img, sm, x, y, SOMBRA, 0.8)
        self._mezclar(img, m, x, y, color)
        return m.shape[1], m.shape[0]

    # ---------- líneas ----------
    def linea(self, img, a, b, color, grosor=1.0, sombra=True):
        a = (int(a[0]), int(a[1]))
        b = (int(b[0]), int(b[1]))
        g = self.g(grosor)
        if sombra:
            cv2.line(img, a, b, SOMBRA, g + 2, cv2.LINE_AA)
        cv2.line(img, a, b, color, g, cv2.LINE_AA)

    def discontinua(self, img, a, b, color, grosor=1.0, trazo=8, hueco=6):
        largo = math.dist(a, b)
        if largo < 1:
            return
        ux, uy = (b[0] - a[0]) / largo, (b[1] - a[1]) / largo
        d, tr, hu = 0.0, trazo * self.k, hueco * self.k
        while d < largo:
            e = min(largo, d + tr)
            self.linea(img, (a[0] + ux * d, a[1] + uy * d), (a[0] + ux * e, a[1] + uy * e), color, grosor)
            d = e + hu

    def caja_translucida(self, img, x1, y1, x2, y2, alfa=0.62, color=FONDO_PANEL):
        H, W = img.shape[:2]
        x1, y1, x2, y2 = max(0, int(x1)), max(0, int(y1)), min(W, int(x2)), min(H, int(y2))
        if x2 <= x1 or y2 <= y1:
            return
        roi = img[y1:y2, x1:x2]
        roi[:] = (roi * (1 - alfa) + np.array(color, np.float32) * alfa).astype(np.uint8)

    # ---------- elementos ----------
    def compuerta(self, img, caja, color, grosor=2.0, discontinua=False):
        """Compuerta de seguimiento: 4 escuadras + marcas al centro de cada lado."""
        x1, y1, x2, y2 = caja
        w, h = x2 - x1, y2 - y1
        L = max(self.g(10), min(w, h) * 0.14)
        f = self.discontinua if discontinua else self.linea
        for px, py, dx, dy in ((x1, y1, 1, 1), (x2, y1, -1, 1), (x1, y2, 1, -1), (x2, y2, -1, -1)):
            f(img, (px, py), (px + dx * L, py), color, grosor)
            f(img, (px, py), (px, py + dy * L), color, grosor)
        if not discontinua:
            t = self.g(6)
            cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
            self.linea(img, (cx, y1), (cx, y1 + t), color, 1)
            self.linea(img, (cx, y2), (cx, y2 - t), color, 1)
            self.linea(img, (x1, cy), (x1 + t, cy), color, 1)
            self.linea(img, (x2, cy), (x2 - t, cy), color, 1)

    def cuadro_lock(self, img, caja, color, grosor=2.0, discontinua=False):
        """Cuadro verde del lock: solo las 4 esquinas, con línea fina (pedido de Mau: nada que
        tape al objetivo). discontinua=True se usa mientras lo busca (parpadea)."""
        if caja is None or not all(math.isfinite(v) for v in caja):
            return
        x1, y1, x2, y2 = caja
        w, h = x2 - x1, y2 - y1
        if discontinua:
            grosor = 1.0
        L = max(self.g(9), min(w, h) * 0.18)     # solo esquinas, finas: se ve todo el objetivo
        S = 16                                     # dibujo con precisión de 1/16 de píxel (bordes suaves)
        esquinas = []
        for px, py, dx, dy in ((x1, y1, 1, 1), (x2, y1, -1, 1), (x1, y2, 1, -1), (x2, y2, -1, -1)):
            esquinas.append(np.array([[px + dx * L, py], [px, py], [px, py + dy * L]], np.float64))
        pts = [np.round(e * S).astype(np.int32).reshape(-1, 1, 2) for e in esquinas]
        g = max(1, int(round(self.g(grosor))))
        # sombra suave (más ancha y translúcida) para que se lea en fondos claros, luego el trazo verde
        x0, y0 = int(max(0, min(x1, x2) - L)), int(max(0, min(y1, y2) - L))
        xa, ya = int(min(img.shape[1], max(x1, x2) + L)), int(min(img.shape[0], max(y1, y2) + L))
        if xa > x0 and ya > y0:
            roi = img[y0:ya, x0:xa]
            capa = roi.copy()
            off = np.array([x0 * S, y0 * S], np.int32)
            cv2.polylines(capa, [q - off for q in pts], False, SOMBRA, g + 1, cv2.LINE_AA, shift=4)
            cv2.addWeighted(capa, 0.55, roi, 0.45, 0, roi)
            cv2.polylines(roi, [q - off for q in pts], False, color, g, cv2.LINE_AA, shift=4)
            if not discontinua and min(w, h) > self.g(40):   # punto fino en cada vértice (acabado de instrumento)
                for e in esquinas:
                    c = (int(round((e[1][0] - x0) * S)), int(round((e[1][1] - y0) * S)))
                    cv2.circle(roi, c, max(1, g) * S // 2 + S // 2, color, -1, cv2.LINE_AA, shift=4)

    def entidad(self, img, caja, color):
        """Cuadro de entidad: rectángulo fino completo (tenue) + relleno muy suave + esquinas marcadas."""
        if caja is None or not all(math.isfinite(v) and abs(v) < 1e6 for v in caja):
            return
        x1, y1, x2, y2 = caja
        H, W = img.shape[:2]
        a1, b1, a2, b2 = int(max(0, x1)), int(max(0, y1)), int(min(W, x2)), int(min(H, y2))
        if a2 - a1 < 2 or b2 - b1 < 2:
            return
        roi = img[b1:b2, a1:a2]
        capa = roi.copy()
        capa[:] = color
        cv2.addWeighted(capa, 0.04, roi, 0.96, 0, roi)                  # relleno 4 % (se ve el ambiente)
        S = 16
        rect = np.round(np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2]]) * S).astype(np.int32).reshape(-1, 1, 2)
        borde = img.copy()
        cv2.polylines(borde, [rect], True, color, 1, cv2.LINE_AA, shift=4)
        cv2.addWeighted(borde, 0.55, img, 0.45, 0, img)                  # contorno al 55 %
        self.cuadro_lock(img, caja, color, 1.6)                          # esquinas al 100 %

    def fijado(self, img, caja):
        """Objetivo fijado: esquinas blancas gruesas + un segundo marco de esquinas por fuera."""
        if caja is None or not all(math.isfinite(v) for v in caja):
            return
        x1, y1, x2, y2 = caja
        d = self.g(6)
        self.cuadro_lock(img, caja, (245, 245, 245), 2.2)
        self.cuadro_lock(img, (x1 - d, y1 - d, x2 + d, y2 + d), (245, 200, 120), 1.0)

    def caja_simple(self, img, caja, color, grosor=1.0):
        """Recuadro fino de los objetivos que no están fijados."""
        if caja is None or not all(math.isfinite(v) and abs(v) < 1e6 for v in caja):
            return
        x1, y1, x2, y2 = [int(round(v)) for v in caja]
        g = self.g(grosor)
        cv2.rectangle(img, (x1, y1), (x2, y2), SOMBRA, g + 2, cv2.LINE_AA)
        cv2.rectangle(img, (x1, y1), (x2, y2), color, g, cv2.LINE_AA)

    def mira(self, img, cx, cy, color, caja=None):
        """Retícula abierta: 4 trazos con hueco central y un punto fino en el blanco.
        Si se da la compuerta, prolonga trazos finos hasta sus bordes."""
        hueco, largo = self.g(7), self.g(13)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            self.linea(img, (cx + dx * hueco, cy + dy * hueco), (cx + dx * (hueco + largo), cy + dy * (hueco + largo)),
                       color, 2)
        c = (int(cx), int(cy))
        cv2.circle(img, c, self.g(2.5), SOMBRA, -1, cv2.LINE_AA)
        cv2.circle(img, c, self.g(1.5), color, -1, cv2.LINE_AA)

    def silueta(self, img, capa, sil, color, grosor=1.0, relleno=True, puntos=False):
        if sil is None or len(sil) < 3:
            return
        pol = np.asarray(sil, np.float64)
        if not np.all(np.isfinite(pol)):
            return
        pol = pol.astype(np.int32).reshape(-1, 1, 2)
        if relleno:
            cv2.fillPoly(capa, [pol], color)
        cv2.polylines(img, [pol], True, SOMBRA, self.g(grosor) + 2, cv2.LINE_AA)
        cv2.polylines(img, [pol], True, color, self.g(grosor), cv2.LINE_AA)
        if puntos:
            paso = max(1, len(pol) // 32)
            for p in pol[::paso]:
                cv2.circle(img, (int(p[0][0]), int(p[0][1])), self.g(2), color, -1, cv2.LINE_AA)

    def rastro(self, img, pts, color, grosor=2.0, marcas=True, paso_marca=0.5):
        """pts = [(t, x, y)] en pantalla, del más viejo al más nuevo. Línea suavizada que se
        desvanece con la edad, con marcas de tiempo cada paso_marca segundos."""
        n = len(pts)
        if n < 2:
            return
        arr = np.array([(x, y) for _, x, y in pts], np.float64)
        if not np.all(np.isfinite(arr)):
            return
        if n >= 5:   # media móvil para quitar el temblor de la detección
            k = 5
            pad = np.vstack([arr[:1].repeat(k // 2, 0), arr, arr[-1:].repeat(k // 2, 0)])
            arr = np.vstack([pad[i:i + n] for i in range(k)]).reshape(k, n, 2).mean(axis=0)
        H, W = img.shape[:2]
        tiempos = [t for t, _, _ in pts]
        t_fin, t_ini = tiempos[-1], tiempos[0]
        dur = max(1e-3, t_fin - t_ini)
        x0, y0 = np.clip(arr.min(0) - 12 * self.k, 0, [W, H]).astype(int)
        x1, y1 = np.clip(arr.max(0) + 12 * self.k, 0, [W, H]).astype(int)
        if x1 <= x0 or y1 <= y0:
            return
        roi = img[y0:y1, x0:x1]
        base = roi.copy()
        cortes = 4
        for c in range(cortes):    # 4 tramos con opacidad creciente
            lo, hi = int(n * c / cortes), int(n * (c + 1) / cortes) + 1
            seg = (arr[lo:hi] - (x0, y0)).astype(np.int32).reshape(-1, 1, 2)
            if len(seg) < 2:
                continue
            capa = roi.copy()
            cv2.polylines(capa, [seg], False, SOMBRA, self.g(grosor) + 2, cv2.LINE_AA)
            cv2.polylines(capa, [seg], False, color, self.g(grosor), cv2.LINE_AA)
            a = 0.25 + 0.75 * (c + 1) / cortes
            cv2.addWeighted(capa, a, roi, 1 - a, 0, roi)
        if marcas and n >= 3:
            sig = t_fin - paso_marca
            j = n - 1
            while sig > t_ini:
                while j > 0 and tiempos[j] > sig:
                    j -= 1
                if j <= 0:
                    break
                p, q = arr[j], arr[min(n - 1, j + 1)]
                d = q - p
                L = math.hypot(*d)
                if L > 1e-3:
                    nx, ny = -d[1] / L, d[0] / L
                    r = self.g(4)
                    a = 0.3 + 0.7 * (1 - (t_fin - sig) / dur)
                    capa = roi.copy()
                    pa = (int(p[0] - x0 + nx * r), int(p[1] - y0 + ny * r))
                    pb = (int(p[0] - x0 - nx * r), int(p[1] - y0 - ny * r))
                    cv2.line(capa, pa, pb, color, self.g(1.5), cv2.LINE_AA)
                    cv2.addWeighted(capa, a, roi, 1 - a, 0, roi)
                sig -= paso_marca
        del base

    def medir_panel(self, titulo, filas, ancho_min=0):
        tam, tam_t, pad = 13, 14, self.g(7)
        alto_f = self.medir("Hg", tam)[1]
        alto_t = self.medir("Hg", tam_t, True)[1]
        col = max([self.medir(e, tam)[0] for e, _, _ in filas] + [0]) + self.g(10)
        ancho = max(ancho_min, self.medir(titulo, tam_t, True)[0] + 2 * pad,
                    max([col + self.medir(v, tam)[0] for _, v, _ in filas] + [0]) + 2 * pad)
        return ancho, alto_t + pad + len(filas) * alto_f + 2 * pad

    def panel(self, img, x, y, titulo, filas, color_titulo, ancho_min=0):
        """Bloque de datos: barra de título y filas (etiqueta, valor, color)."""
        tam, tam_t = 13, 14
        pad = self.g(7)
        alto_f = self.medir("Hg", tam)[1]
        alto_t = self.medir("Hg", tam_t, True)[1]
        col = max([self.medir(e, tam)[0] for e, _, _ in filas] + [0]) + self.g(10)
        ancho = max(ancho_min, self.medir(titulo, tam_t, True)[0] + 2 * pad,
                    max([col + self.medir(v, tam)[0] for _, v, _ in filas] + [0]) + 2 * pad)
        alto = alto_t + pad + len(filas) * alto_f + 2 * pad
        H, W = img.shape[:2]
        x = int(min(max(self.g(4), x), W - ancho - self.g(4)))
        y = int(min(max(self.g(4), y), H - alto - self.g(4)))
        self.caja_translucida(img, x, y, x + ancho, y + alto)
        self.caja_translucida(img, x, y, x + ancho, y + alto_t + pad, 0.85, color_titulo)
        self.texto(img, titulo, x + pad, y + pad // 2, SOMBRA, tam_t, True, sombra=False)
        cv2.rectangle(img, (x, y), (x + ancho, y + alto), color_titulo, 1, cv2.LINE_AA)
        yy = y + alto_t + pad + pad // 2
        for etq, val, color in filas:
            self.texto(img, etq, x + pad, yy, GRIS, tam)
            self.texto(img, val, x + pad + col, yy, color or BLANCO, tam)
            yy += alto_f
        return x, y, ancho, alto

    def marco_pantalla(self, img):
        """Esquinas del cuadro y referencia de eje óptico al centro."""
        H, W = img.shape[:2]
        m, L = self.g(14), self.g(34)
        for px, py, dx, dy in ((m, m, 1, 1), (W - m, m, -1, 1), (m, H - m, 1, -1), (W - m, H - m, -1, -1)):
            self.linea(img, (px, py), (px + dx * L, py), BLANCO, 1.5)
            self.linea(img, (px, py), (px, py + dy * L), BLANCO, 1.5)
        cx, cy, r = W // 2, H // 2, self.g(10)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            self.linea(img, (cx + dx * r * 0.4, cy + dy * r * 0.4), (cx + dx * r, cy + dy * r), GRIS, 1)
