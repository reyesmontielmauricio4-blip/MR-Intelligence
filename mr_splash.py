"""Pantalla de entrada de MR Intelligence con el logo de MR Technologies (ojo plateado, iris rojo de red neuronal).
Secuencia (~3.6 s): retícula · el ojo se abre como un párpado · el iris enciende con un pulso rojo y un anillo que gira ·
línea de escaneo · "MR TECHNOLOGIES" letra por letra · barra de carga roja · desvanecido."""
import math
import os
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QWidget

AQUI = os.path.dirname(os.path.abspath(__file__))
FONDO_A = QColor(52, 57, 63)       # gris del logo (#3C4147) un poco más oscuro
FONDO_B = QColor(20, 23, 27)
PLATA = QColor(214, 219, 225)
GRIS_T = QColor(150, 158, 170)
ROJO = QColor(232, 52, 60)
DURACION = 4.2


def _f(t, a, b):
    """Avance 0..1 entre los segundos a y b, con salida suave."""
    if t <= a:
        return 0.0
    if t >= b:
        return 1.0
    x = (t - a) / (b - a)
    return x * x * x * (x * (6 * x - 15) + 10)      # quíntica: arranca y frena suave (sin tirones)


class Entrada(QWidget):
    terminada = Signal()

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.SplashScreen)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(960, 560)
        self.ojo = QPixmap(os.path.join(AQUI, "app_datos", "logo_ojo.png"))
        self.t0 = time.perf_counter()
        self.timer = QTimer(self, timeout=self._tic)
        self.timer.start(16)

    def centrar(self, pantalla):
        g = pantalla.availableGeometry()
        self.move(g.center().x() - self.width() // 2, g.center().y() - self.height() // 2)

    def _tic(self):
        t = time.perf_counter() - self.t0
        if t > DURACION:
            self.timer.stop()
            self.terminada.emit()
            self.close()
            return
        self.setWindowOpacity(_f(t, 0.0, 0.35) * (1.0 - _f(t, DURACION - 0.5, DURACION)))
        self.update()

    def paintEvent(self, _):
        t = time.perf_counter() - self.t0
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        W, H = self.width(), self.height()
        r = QRectF(0, 0, W, H)
        fondo = QRadialGradient(W / 2, H * 0.42, W * 0.7)
        fondo.setColorAt(0, FONDO_A)
        fondo.setColorAt(1, FONDO_B)
        p.setPen(Qt.NoPen)
        p.setBrush(fondo)
        p.drawRoundedRect(r, 6, 6)
        # retícula
        a = _f(t, 0.0, 0.8)
        p.setPen(QPen(QColor(255, 255, 255, int(14 * a)), 1))
        for x in range(0, W, 40):
            p.drawLine(QPointF(x, 0), QPointF(x, H))
        for y in range(0, H, 40):
            p.drawLine(QPointF(0, y), QPointF(W, y))
        cx, cy = W / 2, H * 0.40
        # ojo que se abre (párpado): recorte vertical que crece desde la línea central
        if not self.ojo.isNull():
            ew = 430.0
            eh = ew * self.ojo.height() / self.ojo.width()
            k = _f(t, 0.2, 1.5)
            esc = 0.92 + 0.08 * k
            dw, dh = ew * esc, eh * esc
            dst = QRectF(cx - dw / 2, cy - dh / 2, dw, dh)
            abre = dh * k
            p.save()
            p.setClipRect(QRectF(dst.left() - 4, cy - abre / 2, dw + 8, abre))
            p.setOpacity(0.3 + 0.7 * k)
            p.drawPixmap(dst, self.ojo, QRectF(self.ojo.rect()))
            p.restore()
            # brillo del iris: pulso rojo
            pulso = _f(t, 1.0, 1.9) * (0.85 + 0.15 * math.sin(t * 2.2))
            ir = dh * 0.36
            g = QRadialGradient(cx, cy, ir * 1.9)
            g.setColorAt(0, QColor(232, 52, 60, int(95 * pulso)))
            g.setColorAt(1, QColor(232, 52, 60, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawEllipse(QPointF(cx, cy), ir * 1.9, ir * 1.9)
            # anillo de marcas que gira alrededor del iris
            o = _f(t, 1.1, 2.0) * (1 - _f(t, 3.3, 3.9))
            if o > 0:
                p.setPen(QPen(QColor(214, 219, 225, int(150 * o)), 1.4))
                ang0 = t * 14.0
                for i in range(48):
                    ang = math.radians(ang0 + i * 7.5)
                    l = 7 if i % 6 == 0 else 3
                    r1 = ir * 1.42
                    p.drawLine(QPointF(cx + r1 * math.cos(ang), cy + r1 * math.sin(ang)),
                               QPointF(cx + (r1 + l) * math.cos(ang), cy + (r1 + l) * math.sin(ang)))
            # escaneo horizontal
            e = _f(t, 1.3, 2.6)
            if 0 < e < 1:
                xs = dst.left() + e * dw
                gr = QLinearGradient(xs - 30, 0, xs, 0)
                gr.setColorAt(0, QColor(232, 52, 60, 0))
                gr.setColorAt(1, QColor(232, 52, 60, 60))
                p.fillRect(QRectF(xs - 30, dst.top(), 30, dh), gr)
                p.setPen(QPen(QColor(255, 120, 125, 200), 1))
                p.drawLine(QPointF(xs, dst.top()), QPointF(xs, dst.bottom()))
        # texto
        base = cy + 130
        texto = "MR TECHNOLOGIES"
        f2 = QFont("Segoe UI Variable", 26, QFont.DemiBold)
        f2.setLetterSpacing(QFont.AbsoluteSpacing, 6 + 5 * _f(t, 1.5, 3.2))
        p.setFont(f2)
        fm = p.fontMetrics()
        x0 = W / 2 - fm.horizontalAdvance(texto) / 2
        for i, ch in enumerate(texto):            # cada letra aparece con fundido y sube 8 px
            a_l = _f(t, 1.5 + i * 0.045, 2.1 + i * 0.045)
            if a_l <= 0:
                continue
            p.setOpacity(a_l)
            p.setPen(QColor(236, 239, 242))
            p.drawText(QPointF(x0 + fm.horizontalAdvance(texto[:i]), base + 32 + 8 * (1 - a_l)), ch)
        p.setOpacity(1.0)
        f3 = QFont("Segoe UI Variable", 10)
        f3.setLetterSpacing(QFont.AbsoluteSpacing, 5)
        p.setFont(f3)
        p.setOpacity(_f(t, 2.4, 3.1))
        p.setPen(GRIS_T)
        p.drawText(QRectF(0, base + 46, W, 22), Qt.AlignCenter, "ARTIFICIAL INTELLIGENCE  ·  INTELLIGENCE PLATFORM")
        # barra de carga roja
        bar = _f(t, 1.6, DURACION - 0.5)
        bw = 300
        bx, by = W / 2 - bw / 2, H - 62
        p.setOpacity(_f(t, 1.3, 1.7))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 25))
        p.drawRect(QRectF(bx, by, bw, 2))
        p.setBrush(ROJO)
        p.drawRect(QRectF(bx, by, bw * bar, 2))
        estados = ("INICIANDO SISTEMAS", "CARGANDO MOTOR DE IA", "CALIBRANDO SEGUIMIENTO", "SISTEMA EN LÍNEA")
        p.setFont(QFont("Consolas", 9))
        p.setPen(GRIS_T)
        p.drawText(QRectF(bx, by + 9, bw, 18), Qt.AlignLeft, estados[min(3, int(bar * 4))])
        p.drawText(QRectF(bx, by + 9, bw, 18), Qt.AlignRight, f"{int(bar * 100):3d} %")
        # esquinas y encabezado
        p.setOpacity(_f(t, 0.2, 0.8))
        p.setPen(QPen(QColor(110, 118, 130), 1.2))
        for sx, sy in ((0, 0), (1, 0), (0, 1), (1, 1)):
            x, y = 14 + sx * (W - 28), 14 + sy * (H - 28)
            dx, dy = (1 if sx == 0 else -1) * 18, (1 if sy == 0 else -1) * 18
            p.drawLine(QPointF(x, y), QPointF(x + dx, y))
            p.drawLine(QPointF(x, y), QPointF(x, y + dy))
        p.setPen(QColor(130, 138, 150))
        p.drawText(QRectF(24, 20, 400, 18), Qt.AlignLeft, "MR TECHNOLOGIES · MR INTELLIGENCE v1.6")
        p.drawText(QRectF(W - 324, 20, 300, 18), Qt.AlignRight, time.strftime("%Y-%m-%d  %H:%M:%S"))
        p.end()
