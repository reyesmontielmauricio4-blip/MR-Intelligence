"""MR Intelligence — app de escritorio (Windows) de MR Technology.

Abre un video, la webcam, una cámara Wi-Fi (RTSP) o mira los celulares conectados a la app, y analiza con la IA en
la tarjeta de video (TensorRT). El video y TODOS los instrumentos se dibujan con Qt (QPainter con suavizado): esquinas
verdes finas, etiquetas tipo píldora, panel de objetivo fijado (opcional), barra de instrumentos y lista de objetivos.

  pyw -3 mr_desktop.py            (o el acceso "MR Intelligence (PC)" del escritorio)
Teclas: Espacio pausa · K lock sí/no · F pantalla completa · R grabar · S captura · Esc salir de pantalla completa
"""
import os
import subprocess
import sys
import threading
import time
from datetime import datetime

import cv2
import numpy as np

import reticula as RT
from PySide6.QtCore import QPointF, QRectF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (QAction, QBrush, QColor, QFont, QFontMetricsF, QIcon, QImage, QKeySequence, QLinearGradient,
                           QPainter, QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import (QApplication, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
                               QListWidget, QListWidgetItem, QMainWindow, QPushButton, QSizePolicy, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget, QComboBox)

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
os.chdir(AQUI)

# --- que la app NUNCA se cierre sola ---
# Abierta con pythonw (acceso directo) no hay consola: sys.stdout/stderr son None y cualquier librería que escriba
# (YOLO, TensorRT, barras de progreso) tumbaba la app sin aviso. Todo va a un archivo de registro.
import faulthandler  # noqa: E402
import traceback  # noqa: E402
os.makedirs(os.path.join(AQUI, "app_datos"), exist_ok=True)
_LOG = open(os.path.join(AQUI, "app_datos", "mr_desktop.log"), "a", encoding="utf-8", buffering=1)
if sys.stdout is None:
    sys.stdout = _LOG
if sys.stderr is None:
    sys.stderr = _LOG
faulthandler.enable(_LOG)      # hasta los errores graves de bajo nivel quedan anotados


def _excepcion(tipo, valor, tb):
    _LOG.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}] ERROR (la app sigue abierta)\n")
    traceback.print_exception(tipo, valor, tb, file=_LOG)


sys.excepthook = _excepcion
threading.excepthook = lambda a: _excepcion(a.exc_type, a.exc_value, a.exc_traceback)

SERVIDOR = os.environ.get("MR_SERVIDOR", "https://localhost:8443")   # la app del celular corriendo en esta PC
CERT = os.path.join(AQUI, "certs", "cert.pem")     # su certificado (incluye "localhost")
def leer_clave():
    return os.environ.get("MR_CLAVE") or open(os.path.join(AQUI, "app_datos", "clave.txt")).read().strip()


VERDE = QColor(211, 216, 222)     # color de marca MR: gris claro (estilo Palantir); el verde solo indica "en vivo"
VERDE_T = QColor(88, 166, 255, 40)
VIVO = QColor(61, 255, 110)
AMBAR = QColor(255, 186, 0)
ROJO = QColor(255, 77, 77)
CIAN = QColor(56, 214, 255)
TXT = QColor(232, 241, 243)
MUT = QColor(127, 144, 153)
FONDO = "#111418"

ESTILO = f"""
* {{ font-family: 'Segoe UI Variable', 'Segoe UI'; color: #e5e8eb; }}
QMainWindow, QWidget#raiz, QWidget#pagina {{ background: {FONDO}; }}
QFrame#lateral, QFrame#derecha {{ background: #1c2127; border: none; }}
QFrame#barra {{ background: #1c2127; border-top: 1px solid #2f343c; }}
QLabel#titulo {{ font-size: 13px; font-weight: 700; letter-spacing: 3px; }}
QLabel#sub {{ color: #8f99a8; font-size: 11px; letter-spacing: 2px; }}
QLabel#seccion {{ color: #8f99a8; font-size: 10px; font-weight: 700; letter-spacing: 2px; padding: 14px 4px 4px; }}
QLabel#h1 {{ font-size: 20px; font-weight: 700; letter-spacing: 1px; }}
QPushButton {{ background: #252a31; border: 1px solid #2f343c; border-radius: 8px; padding: 9px 12px; font-size: 13px; text-align: left; }}
QPushButton:hover {{ background: #2f343c; border-color: #404854; }}
QPushButton:pressed {{ background: #383e47; }}
QPushButton:checked {{ background: rgba(211,216,222,0.16); border-color: #c5cbd3; color: #f6f7f9; }}
QPushButton#accion {{ text-align: center; padding: 8px 14px; }}
QPushButton#primario {{ background: #c5cbd3; color: #111418; border: none; font-weight: 700; text-align: center; padding: 10px 16px; }}
QPushButton#primario:hover {{ background: #d3d8de; }}
QPushButton#rec:checked {{ background: rgba(255,77,77,0.15); border-color: #ff4d4d; color: #ff6b6b; }}
QListWidget, QTableWidget {{ background: transparent; border: none; font-size: 12px; }}
QListWidget::item {{ padding: 7px 6px; border-radius: 6px; }}
QListWidget::item:hover {{ background: #252a31; }}
QListWidget::item:selected {{ background: rgba(211,216,222,0.14); color: #f6f7f9; }}
QHeaderView {{ background: transparent; }} QTableCornerButton::section {{ background: transparent; border: none; }}
QHeaderView::section {{ background: transparent; color: #8f99a8; border: none; font-size: 10px; font-weight: 700; padding: 4px; }}
QTableWidget::item {{ padding: 3px; border-bottom: 1px solid #252a31; }}
QComboBox {{ background: #252a31; border: 1px solid #2f343c; border-radius: 8px; padding: 7px 10px; }}
QComboBox QAbstractItemView {{ background: #252a31; selection-background-color: #383e47; }}
QProgressBar {{ background: #252a31; border: none; border-radius: 4px; height: 8px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ border-radius: 4px; background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #8f99a8, stop:1 #e5e8eb); }}
QFrame#soltar {{ border: 2px dashed #404854; border-radius: 14px; background: #161a1f; }}
QFrame#soltar:hover {{ border-color: #8f99a8; }}
QFrame#trabajo {{ background: #1c2127; border: 1px solid #2f343c; border-radius: 10px; }}
QScrollArea {{ border: none; background: transparent; }}
"""


# ============================ modelos activos ============================
def modelos_activos():
    """Rutas de los modelos que usa la app (ver modelos_mr.py)."""
    import modelos_mr
    return {k: modelos_mr.modelo(k)[0] for k in ("rapido", "preciso")}


# ============================ hilos que se están cerrando ============================
_RETIRADOS = set()     # Qt cierra TODO el programa si se destruye un hilo que sigue corriendo: aquí se guardan


def retirar(hilo):
    """Detiene un hilo sin bloquear la ventana y lo conserva hasta que termine de verdad."""
    if hilo is None:
        return
    hilo.vivo = False
    cerrar = getattr(hilo, "cerrar", None)
    if cerrar:
        cerrar()
    if hilo.isRunning():
        _RETIRADOS.add(hilo)
        hilo.finished.connect(lambda h=hilo: _RETIRADOS.discard(h))


# ============================ motor en otro hilo ============================
ALFA_CAJA, BETA_CAJA = 0.6, 0.2      # filtro alfa-beta de las cajas, en el cuadro que midió la IA (24 dic, banco_dibujo: 0.5 -> 0.6)
SEGUIR_CAJA = float(os.environ.get("MR_SEGUIR", 0.16))                  # qué tanto corrige lo dibujado hacia la estimación en cada cuadro de video
ACEL_CAJA = float(os.environ.get("MR_ACEL", 0.45))   # px/cuadro²: tope del temblor de las esquinas
# (19 dic noche, pedido de Mau: "cajas más básicas"): sin la capa de inercia. La inercia dejaba la caja atrás de las
# personas que corren (banco_corredores: MOTA de lo dibujado 14.9 -> 42.0 al quitarla). MR_INERCIA=1 la regresa.
# (20 dic) medido en la app real con carros: sin inercia el temblor volvió (p90 4.4 px, p99 40); con inercia 0.5 / 4.0.
# Se regresa con el escape a 1.5 % de despegue (antes 3 %) para que no se quede atrás de lo que acelera. MR_INERCIA=0 la quita.
CAMARA_APP = os.environ.get("MR_CAMARA_APP", "1") == "1"      # v1.8: las cajas dibujadas siguen también el giro, zoom y temblor de la cámara
CAMARA_MIN = float(os.environ.get("MR_CAMARA_MIN", 0.003))
INERCIA_CAJA = os.environ.get("MR_INERCIA", "1") == "1"
DESPEGUE_CAJA = float(os.environ.get("MR_DESPEGUE", 0.015))   # desde qué despegue (fracción del tamaño) se suelta el tope


class Trabajador(QThread):
    """Reproduce la fuente a su velocidad real (60 fps) y, EN PARALELO, la IA analiza el cuadro más reciente.
    Las cajas se proyectan con la velocidad de cada objeto hasta el cuadro que se muestra: el modelo Preciso
    (más lento que 60 fps) se ve fluido y sin retraso."""
    cuadro = Signal(object, object)
    aviso = Signal(str)

    def __init__(self, fuente, motor, precision):
        super().__init__()
        self.fuente, self.motor, self.precision = fuente, motor, precision
        self.vivo, self.pausa = True, False
        self.clic, self.accion = None, None
        self.es_archivo = isinstance(fuente, str) and os.path.isfile(fuente)
        self._para_ia = None            # (n, cuadro, t) más reciente esperando a la IA
        self._res = None                # (n, info) último resultado de la IA
        self._hist = {}                 # id -> (n, caja) para estimar velocidad
        self._vel = {}                  # id -> velocidad de la caja en px por cuadro

    def _bucle_ia(self):
        while self.vivo:
            tarea = self._para_ia
            if tarea is None:
                time.sleep(0.002)
                continue
            self._para_ia = None
            n, f, t = tarea
            clic, accion, self.clic, self.accion = self.clic, self.accion, None, None
            try:
                _, info = self.motor.procesar(f, t, clic, accion, dibujar=False)
            except Exception as e:
                self.aviso.emit(f"Error de la IA: {e}")
                continue
            for o in info["objetivos"]:          # velocidad de cada caja (px/cuadro), suavizada
                h = self._hist.get(o["id"])
                if h is not None and n > h[0]:
                    v = [(a - b) / (n - h[0]) for a, b in zip(o["caja"], h[1])]
                    v0 = self._vel.get(o["id"], v)
                    self._vel[o["id"]] = [0.6 * x + 0.4 * y for x, y in zip(v, v0)]
                self._hist[o["id"]] = (n, list(o["caja"]))
            if len(self._hist) > 400:
                vivos = {o["id"] for o in info["objetivos"]}
                self._hist = {k: v for k, v in self._hist.items() if k in vivos}
                self._vel = {k: v for k, v in self._vel.items() if k in vivos}
            self._res = (n, info)

    def _mover_camara(self, n, A):
        """v1.8: corre todas las cajas con lo que se movió la cámara entre el cuadro anterior y este (A = matriz 2x3 o None).
        Antes la app no sabía que la cámara giraba o temblaba y la caja se quedaba atrás del objeto."""
        if not hasattr(self, "_ab"):
            self._ab = {}
        self._cam = [x for x in getattr(self, "_cam", []) if x[0] > n - 40]
        if A is None:
            return
        self._cam.append((n, A))
        L = A[:, :2]
        z = float(np.sqrt(abs(np.linalg.det(L)))) or 1.0
        R = np.array([[(L[0, 0] + z) / 2, L[0, 1] / 2, (L[0, 0] - z) / 2, L[0, 1] / 2], [L[1, 0] / 2, (L[1, 1] + z) / 2, L[1, 0] / 2, (L[1, 1] - z) / 2],
                      [(L[0, 0] - z) / 2, L[0, 1] / 2, (L[0, 0] + z) / 2, L[0, 1] / 2], [L[1, 0] / 2, (L[1, 1] - z) / 2, L[1, 0] / 2, (L[1, 1] + z) / 2]])
        b = np.array([A[0, 2], A[1, 2], A[0, 2], A[1, 2]])     # la caja (x1, y1, x2, y2): el centro gira, el tamaño solo hace zoom
        self._cam[-1] = (n, R, b)
        for st in self._ab.values():
            st["xm"], st["v"] = R @ st["xm"] + b, R @ st["v"]
            if st["d"] is not None:
                st["d"], st["dv"] = R @ st["d"] + b, R @ st["dv"]

    def _medir_camara(self, f, n):
        """Movimiento de la cámara entre los dos últimos cuadros mostrados (a 384 px: 2-4 ms). None si está quieta."""
        s = 384 / max(f.shape[:2])
        g = cv2.resize(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        antes, self._gris = getattr(self, "_gris", None), g
        if antes is None or antes.shape != g.shape or self._res is None:
            return None
        import rastreador as R
        m = np.full(g.shape, 255, np.uint8)
        e = (getattr(self.motor, "escala_entrada", 1.0) or 1.0)
        for o in self._res[1]["objetivos"]:                    # solo el fondo
            x1, y1, x2, y2 = (int(v * s / e) for v in o["caja"])
            cv2.rectangle(m, (x1, y1), (x2, y2), 0, -1)
        A = R.CompensadorCamara._afin(antes, g, m)
        if A is None:
            return None
        A = A.copy()
        A[:, 2] *= e / s                                       # px de las cajas
        h, w = f.shape[0] * e, f.shape[1] * e
        q = np.array([[0, 0, 1], [w, 0, 1], [0, h, 1], [w, h, 1]], float)
        d = np.abs(q @ A.T - q[:, :2]).max()
        # quieta (solo ruido de la medición, < 0.3 % del cuadro) o cambio de escena: no se toca
        return A if CAMARA_MIN * max(w, h) < d < 0.5 * max(w, h) else None

    def _proyectar(self, n):
        """Cajas para el cuadro n que se va a mostrar: filtro alfa-beta en TIEMPO DE VIDEO (no de pantalla).
        Entre resultados de la IA la caja avanza con su velocidad; cuando llega un resultado nuevo se corrige
        solo una parte del error. Así no hay brincos aunque la IA vaya más lenta que el video."""
        if self._res is None:
            return None
        n0, info = self._res
        if not hasattr(self, "_ab"):
            self._ab = {}
        objs, vivos = [], set()
        cam = [c for c in getattr(self, "_cam", ()) if n0 < c[0] <= n]
        for o in info["objetivos"]:
            k = o["id"]
            vivos.add(k)
            med = np.asarray(o["caja"], float)
            for c in cam:                                 # la IA midió en el cuadro n0: se lleva a donde ya está la cámara
                med = c[1] @ med + c[2]
            st = self._ab.get(k)
            if st is None:
                st = self._ab[k] = {"xm": med.copy(), "v": np.zeros(4), "m": n0, "d": None, "n": n0, "k": 0}
            if n0 > st["m"]:                              # medición nueva de la IA (del cuadro n0)
                # El filtro vive en el cuadro que MIDIÓ la IA (n0), no en el que se muestra: así el retraso
                # de la IA (2-4 cuadros) no entra al lazo del filtro (antes oscilaba: brincos de hasta 190 px).
                dm = min(n0 - st["m"], 12)
                pred = st["xm"] + st["v"] * dm
                r = med - pred
                lado = max(med[2] - med[0], med[3] - med[1], 1.0)
                if np.abs(r).max() > 0.6 * lado:            # brinco enorme (otra pista / reaparece): se pega
                    st["xm"], st["v"], st["d"] = med.copy(), np.zeros(4), None
                else:
                    st["xm"] = pred + ALFA_CAJA * r
                    st["v"] = st["v"] + BETA_CAJA * r / dm
                st["m"] = n0
                st["k"] += 1
            objetivo = st["xm"] + st["v"] * min(max(0, n - st["m"]), 8)   # llevado al cuadro que se muestra
            if not INERCIA_CAJA:                          # caja básica: va justo donde la IA dice (proyectada)
                st["d"], st["dv"] = objetivo.copy(), st["v"].copy()
            elif st["d"] is None:
                st["d"], st["dv"] = objetivo.copy(), st["v"].copy()
            elif n > st["n"]:
                # lo dibujado se mueve como un objeto con inercia: su velocidad cambia como mucho ACEL_CAJA px por
                # cuadro (eso ES el temblor), y se dirige a la estimación de la IA con un resorte amortiguado
                lado = max(objetivo[2] - objetivo[0], objetivo[3] - objetivo[1], 1.0)
                for _ in range(min(n - st["n"], 8)):
                    err = objetivo - st["d"]
                    quiere = st["v"] + SEGUIR_CAJA * err
                    if st["k"] < 4:                       # pista nueva: la caja toma ya la velocidad del objeto
                        st["dv"] = quiere
                    else:                                  # tope de 0.45 px; más solo si se despega (>3 % del tamaño)
                        tope = ACEL_CAJA * np.maximum(1.0, (np.abs(err) / (DESPEGUE_CAJA * lado)) ** 2)
                        st["dv"] = st["dv"] + np.clip(quiere - st["dv"], -tope, tope)
                    st["d"] = st["d"] + st["dv"]
            st["n"] = max(st["n"], n)
            objs.append(dict(o, caja=[float(v) for v in st["d"]]))
        if len(self._ab) > 300:
            self._ab = {k: v for k, v in self._ab.items() if k in vivos}
        return dict(info, objetivos=objs)

    def run(self):
        if isinstance(self.fuente, str) and self.fuente.startswith("rtsp"):
            os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
        cap = cv2.VideoCapture(self.fuente) if not isinstance(self.fuente, int) else cv2.VideoCapture(self.fuente, cv2.CAP_DSHOW)
        if not cap.isOpened():
            self.aviso.emit("No pude abrir esa fuente.")
            return
        fps = cap.get(cv2.CAP_PROP_FPS) or 30
        fps = fps if 1 <= fps <= 240 else 30
        if self.es_archivo:
            import rastreador as R
            cap = R.LectorVideo(cap, adelanto=16)        # decodifica en otro hilo
        hilo_ia = threading.Thread(target=self._bucle_ia, daemon=True)
        hilo_ia.start()
        t0, n, reloj, ultimo = time.perf_counter(), 0, None, None
        e = None
        while self.vivo:
            if self.pausa and ultimo is not None:
                time.sleep(0.03)
                reloj = None
                if self.clic is not None or self.accion is not None:
                    self._para_ia = (n, ultimo, n / fps)
                    time.sleep(0.05)
                    self.cuadro.emit(self._mostrar(ultimo, e), self._proyectar(n))
                continue
            ok, f = cap.read()
            if not ok or f is None:
                if self.es_archivo:
                    cap.reiniciar()
                    reloj = None
                    continue
                self.aviso.emit("Se cortó la fuente.")
                break
            n += 1
            ahora = time.perf_counter()
            if self.es_archivo:
                if reloj is None:
                    reloj = (ahora, n)
                if (ahora - reloj[0]) * fps - (n - reloj[1]) > 1.5:     # atrasados: se descarta (nunca se acelera)
                    continue
            ultimo = f
            t = n / fps if self.es_archivo else ahora - t0
            self._para_ia = (n, f, t)                    # la IA toma siempre el cuadro más nuevo
            e = getattr(self.motor, "escala_entrada", 1.0)
            if CAMARA_APP:
                self._mover_camara(n, self._medir_camara(f, n))
            self.cuadro.emit(self._mostrar(f, e), self._proyectar(n))
            if self.es_archivo and reloj is not None:
                espera = reloj[0] + (n - reloj[1]) / fps - time.perf_counter()
                if espera > 0:
                    time.sleep(espera)
        self.vivo = False
        hilo_ia.join(timeout=3.0)      # que la IA termine su cuadro antes de soltar el hilo (evita cierres raros)
        cap.release()

    @staticmethod
    def _mostrar(f, e):
        if e and e < 1:
            return cv2.resize(f, (int(f.shape[1] * e), int(f.shape[0] * e)), interpolation=cv2.INTER_AREA)
        return f


class FlujoServidor(QThread):
    """Muestra un celular/cámara conectado a la app (MJPEG del servidor, ya analizado)."""
    cuadro = Signal(object, object)
    aviso = Signal(str)

    def __init__(self, base, clave, fuente):
        super().__init__()
        self.base, self.clave, self.fuente, self.vivo, self.r = base, clave, fuente, True, None

    def cerrar(self):
        try:                     # corta la descarga que está esperando para que el hilo termine ya
            if self.r is not None:
                self.r.close()
        except Exception:
            pass

    def run(self):
        import requests
        s = requests.Session()
        s.verify = CERT          # el certificado propio de la app (no se desactiva la verificación)
        try:
            s.get(f"{self.base}/monitor?k={self.clave}", timeout=5)
            r = self.r = s.get(f"{self.base}/monitor.mjpg?fuente={self.fuente}", stream=True, timeout=10)
        except Exception as e:
            self.aviso.emit(f"No pude conectar con la app del celular: {e}")
            return
        buf = b""
        try:
            partes = r.iter_content(65536)
        except Exception:
            return
        for ch in self._seguro(partes):
            if not self.vivo:
                break
            buf += ch
            a, b = buf.find(b"\xff\xd8"), buf.find(b"\xff\xd9")
            while a != -1 and b != -1 and b > a:
                img = cv2.imdecode(np.frombuffer(buf[a:b + 2], np.uint8), cv2.IMREAD_COLOR)
                buf = buf[b + 2:]
                if img is not None:
                    self.cuadro.emit(img, None)
                a, b = buf.find(b"\xff\xd8"), buf.find(b"\xff\xd9")
        try:
            r.close()
        except Exception:
            pass

    @staticmethod
    def _seguro(it):
        try:
            for x in it:
                yield x
        except Exception:
            return


# ============================ estilo en vivo ============================
ESTILO_HUD = {"color_cuadro": "#D3D8DE", "grosor_esquina": 1.5, "largo_esquina": 0.16, "contorno": False, "relleno": 0,
              "brillo": False, "punto_familia": True, "ficha_color": "#D3D8DE", "ficha_texto": "#0B0E12",
              "ficha_fondo": 150, "ficha_tam": 7, "segunda_linea_max": 3, "reticula": "mr"}       # "mr" = retícula v1.9 (reticula.py); "clasica" = esquinas con ficha
_ESTILO = {"t": 0.0, "mt": 0.0}


def estilo():
    """Lee app_datos/estilo_hud.json (cada segundo, si cambió): los instrumentos cambian en vivo sin reiniciar."""
    ahora = time.time()
    if ahora - _ESTILO["t"] > 1.0:
        _ESTILO["t"] = ahora
        ruta = os.path.join(AQUI, "app_datos", "estilo_hud.json")
        try:
            mt = os.path.getmtime(ruta)
            if mt != _ESTILO["mt"]:
                import json
                ESTILO_HUD.update(json.load(open(ruta, encoding="utf-8")))
                _ESTILO["mt"] = mt
        except (OSError, ValueError):
            pass
    return ESTILO_HUD


# ============================ lienzo con instrumentos ============================
MULTITUD = int(os.environ.get("MR_MULTITUD", "30"))   # con más objetivos: modo multitud (cuadros finos, sin ficha)

class Lienzo(QWidget):
    clic = Signal(float, float)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(640, 360)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.img, self.info, self.rect_img = None, None, QRectF()
        self.fps_ia, self.fps_vista, self._t = 0.0, 0.0, None
        self.gpu, self.rec, self.lock_on, self.fuente_txt = "", False, False, "SIN SEÑAL"
        self.f_mono = QFont("Cascadia Mono", 9)
        self.f_mono.setStyleHint(QFont.Monospace)
        self.f_et = QFont("Segoe UI Variable", 9, QFont.DemiBold)
        self.f_tit = QFont("Segoe UI Variable", 10, QFont.Bold)
        self._disp, self._t_pint = {}, time.perf_counter()     # cajas mostradas (se deslizan hacia la detección)
        self._t_rep = QTimer(self, timeout=self.update)
        self._t_rep.start(16)                                   # repinta a ~60 Hz: instrumentos siempre fluidos

    def poner(self, img, info):
        h, w = img.shape[:2]
        img = np.ascontiguousarray(img)
        self._buf = img                                    # Qt usa la memoria del cuadro directo (sin copiar)
        self.img = QImage(img.data, w, h, 3 * w, QImage.Format_BGR888)
        self.info = info
        ahora = time.perf_counter()
        if self._t:
            self.fps_vista = 0.9 * self.fps_vista + 0.1 / max(1e-3, ahora - self._t)
        self._t = ahora
        if info:
            self.fps_ia = info.get("fps", 0.0)
        self.update()

    def cuadro_limpio(self):
        """El último cuadro sin instrumentos encima (para la IA local). None si no hay video."""
        b = getattr(self, "_buf", None)
        return None if b is None else b.copy()

    def limpiar(self):
        self.img, self.info, self._buf, self.fuente_txt = None, None, None, "SIN SEÑAL"
        self.update()

    def mousePressEvent(self, ev):
        if self.img is None or not self.rect_img.contains(ev.position()):
            return
        r = self.rect_img
        self.clic.emit((ev.position().x() - r.x()) / r.width() * self.img.width(),
                       (ev.position().y() - r.y()) / r.height() * self.img.height())

    # ---------- dibujo ----------
    def paintEvent(self, _):
        p = QPainter(self)
        self._pintar(p, self.width(), self.height(), guardar_rect=True)
        p.end()

    def _pintar(self, p, W, H, guardar_rect=False):
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        p.fillRect(QRectF(0, 0, W, H), QColor(FONDO))
        if self.img is None:
            p.setPen(MUT)
            p.setFont(QFont("Segoe UI Variable", 12, QFont.DemiBold))
            p.drawText(QRectF(0, 0, W, H), Qt.AlignCenter, "SIN SEÑAL\n\nAbre un video, la webcam o una cámara a la izquierda")
            return
        iw, ih = self.img.width(), self.img.height()
        e = min(W / iw, H / ih)
        r = QRectF((W - iw * e) / 2, (H - ih * e) / 2, iw * e, ih * e)
        if guardar_rect:
            self.rect_img = r
        p.drawImage(r, self.img)
        if self.info:
            X = lambda x: r.x() + x * e   # noqa: E731
            Y = lambda y: r.y() + y * e   # noqa: E731
            muchos = len(self.info["objetivos"]) > 6
            self._ocupadas = [(r.left(), r.top(), r.left() + 900, r.top() + 44)]   # barra de instrumentos
            ver = sorted(self.info["objetivos"], key=lambda q: q["caja"][1])
            self._nivel = RT.nivel_para(len(ver), getattr(self, "_nivel", None))
            for o, o["detras"] in zip(ver, RT.atras([q["caja"] for q in ver])):
                if o["id"] == self.info.get("lock") and self.info.get("lock_hud"):
                    continue
                x1, y1, x2, y2 = self._suave(o["id"], o["caja"])
                if o["clase"] == "persona":
                    px, py = (x2 - x1) * 0.02, (y2 - y1) * 0.01      # cuadro del tamaño del objeto
                    x1, y1, x2, y2 = x1 - px, y1 - py, x2 + px, y2 + py
                self._reticula(p, QRectF(X(x1), Y(y1), (x2 - x1) * e, (y2 - y1) * e), o, muchos,
                               len(self.info["objetivos"]) <= 3, r)
                cab = o.get("cabeza")
                if cab:                                   # punto pegado a la cabeza (relativo al cuadro suave)
                    self._punto_cabeza(p, X(x1 + cab[0] * (x2 - x1)), Y(y1 + cab[1] * (y2 - y1)), (x2 - x1) * e)
            ln = self.info.get("linea")
            if ln:                                   # línea de conteo de flujo
                p.setPen(QPen(QColor(197, 203, 211, 210), 1.6, Qt.DashLine))
                p.drawLine(QPointF(X(ln[0]), Y(ln[1])), QPointF(X(ln[2]), Y(ln[3])))
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(197, 203, 211))
                for (qx, qy) in ((ln[0], ln[1]), (ln[2], ln[3])):
                    p.drawRect(QRectF(X(qx) - 3, Y(qy) - 3, 6, 6))
                cn = self.info.get("conteo") or {}
                txt = f"FLUJO  ▶ {cn.get('ab', 0)}   ◀ {cn.get('ba', 0)}   ·   VEH {cn.get('VEH', 0)}  PER {cn.get('PER', 0)}"
                p.setFont(QFont("Consolas", 9, QFont.Bold))
                fm = p.fontMetrics()
                ancho = fm.horizontalAdvance(txt) + 16
                bx, by = X((ln[0] + ln[2]) / 2) - ancho / 2, min(Y(ln[1]), Y(ln[3])) - 26
                p.setBrush(QColor(14, 17, 20, 215))
                p.setPen(QPen(QColor(197, 203, 211, 120), 1))
                p.drawRect(QRectF(bx, by, ancho, 20))
                p.setPen(QColor(229, 232, 235))
                p.drawText(QRectF(bx, by, ancho, 20), Qt.AlignCenter, txt)
            lh = self.info.get("lock_hud")
            if lh:
                g = lh["gate"]
                rg = QRectF(X(g[0]), Y(g[1]), (g[2] - g[0]) * e, (g[3] - g[1]) * e).intersected(r.adjusted(4, 4, -4, -4))
                self._esquinas(p, rg, 2.4, discontinua=lh["modo"] == "buscando", relleno=True, color=QColor(245, 245, 245))
                if lh["modo"] != "buscando":
                    self._esquinas(p, rg.adjusted(-6, -6, 6, 6), 1.0, color=QColor(120, 200, 245, 220))
                self._panel(p, rg, lh, r)
        self._marco(p, r)

    COLFAM = {"PER": QColor(76, 144, 240), "VEH": QColor(240, 183, 38), "ANI": QColor(50, 164, 103),
              "AIR": QColor(214, 159, 214), "OBJ": QColor(170, 170, 170)}
    CODIGO = {"persona": "PER", "perro": "K9", "gato": "CAT", "ave": "AVE", "animal": "ANI", "coche": "VEH",
              "moto": "MOT", "bicicleta": "BIC", "camion": "TRK", "avion": "AIR"}

    ROJO_MR = QColor(232, 52, 60)

    def _punto_cabeza(self, p, cx, cy, ancho):
        """Punto rojo MR con anillo plata: tamaño según la persona (lejos = más chico)."""
        rr = max(2.2, min(5.0, ancho * 0.035))
        p.save()
        p.setPen(Qt.NoPen)
        g = QColor(self.ROJO_MR)
        g.setAlpha(70)
        p.setBrush(g)
        p.drawEllipse(QPointF(cx, cy), rr * 2.1, rr * 2.1)
        p.setBrush(self.ROJO_MR)
        p.setPen(QPen(QColor(235, 238, 242, 230), max(1.0, rr * 0.35)))
        p.drawEllipse(QPointF(cx, cy), rr, rr)
        p.restore()

    def _suave(self, k, caja):
        """Las cajas ya vienen filtradas por cuadro de video (Trabajador._proyectar): se dibujan tal cual, así
        imagen y esquinas van siempre juntas (sin temblor por el reloj de pantalla)."""
        return caja

    def _reticula(self, p, rc, o, muchos, pocos, area):
        """Retícula MR: esquinas finas (estilo en vivo desde estilo_hud.json), entrada animada y ficha pegada."""
        E = estilo()
        if E.get("cajas_simples", False):   # (apagado: Mau pidió regresar a las esquinas con ficha)
            vivo = o.get("clase") in ("persona", "perro", "gato", "animal", "ave")
            p.save()
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(76, 144, 240) if vivo else QColor(240, 183, 38), 1.5, Qt.SolidLine, Qt.SquareCap, Qt.MiterJoin))
            p.drawRect(rc)
            p.restore()
            return
        if E.get("reticula", "mr") == "mr":
            ahora, vistos = time.perf_counter(), self.__dict__.setdefault("_t0", {})
            if len(vistos) > 800:
                vistos.clear()
            ent = min(1.0, (ahora - vistos.setdefault(o["id"], ahora)) / 0.26)
            RT.dibujar_qt(p, (rc.left(), rc.top(), rc.right(), rc.bottom()), RT.color(o.get("clase")), o["id"], o.get("conf"), self._nivel,
                          o.get("rumbo"), o.get("detras", False), entrada=1 - (1 - ent) ** 3, k=max(0.9, min(1.6, area.height() / 760)))
            return
        n_obj = len(self.info["objetivos"]) if self.info else 0
        if n_obj > MULTITUD and o["id"] != (self.info or {}).get("lock"):
            # modo multitud (+30): cuadro completo fino y semitransparente del color de su familia, sin ficha;
            # así se ven 50-100 objetivos sin tapar la escena. El fijado sigue con su retícula completa.
            fam = QColor(self.COLFAM.get(o.get("familia", "OBJ"), self.COLFAM["OBJ"]))
            fam.setAlpha(205 if o.get("activo") else 140)
            p.save()
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(fam, 1.1 if n_obj > 60 else 1.3, Qt.SolidLine, Qt.SquareCap, Qt.MiterJoin))
            p.drawRect(rc)
            p.restore()
            return
        if not hasattr(self, "_t0"):
            self._t0 = {}
        ahora = time.perf_counter()
        t0 = self._t0.setdefault(o["id"], ahora)
        if len(self._t0) > 500:
            self._t0 = {o["id"]: t0}
        k = min(1.0, (ahora - t0) / 0.28)
        ease = 1 - (1 - k) ** 3
        ex = (1 - ease) * min(26.0, rc.width() * 0.25)
        rc = rc.adjusted(-ex, -ex, ex, ex)
        L = max(8.0, min(28.0, min(rc.width(), rc.height()) * float(E["largo_esquina"])))
        cam = QPainterPath()
        for (px, py, dx, dy) in ((rc.left(), rc.top(), 1, 1), (rc.right(), rc.top(), -1, 1),
                                 (rc.left(), rc.bottom(), 1, -1), (rc.right(), rc.bottom(), -1, -1)):
            cam.moveTo(px + dx * L, py)
            cam.lineTo(px, py)
            cam.lineTo(px, py + dy * L)
        lado = min(rc.width(), rc.height())
        G = float(E["grosor_esquina"]) * max(0.75, min(1.0, lado / 120.0))   # lejos/pequeño = más fino
        C = QColor(E["color_cuadro"])
        FAM = self.COLFAM.get(o.get("familia", "OBJ"), self.COLFAM["OBJ"])
        def ca(a, base=None):
            q = QColor(base or C)
            q.setAlpha(a)
            return q
        p.save()
        p.setOpacity(0.35 + 0.65 * ease)
        if E["relleno"] or E["contorno"]:
            p.setPen(QPen(ca(110), 1) if E["contorno"] else Qt.NoPen)
            p.setBrush(ca(int(E["relleno"])) if E["relleno"] else Qt.NoBrush)
            p.drawRect(rc)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(0, 0, 0, 100), G + 1.4, Qt.SolidLine, Qt.RoundCap, Qt.MiterJoin))
        p.drawPath(cam)
        if E["brillo"]:
            p.setPen(QPen(ca(70), G + 3, Qt.SolidLine, Qt.RoundCap, Qt.MiterJoin))
            p.drawPath(cam)
        p.setPen(QPen(ca(250), G, Qt.SolidLine, Qt.RoundCap, Qt.MiterJoin))
        p.drawPath(cam)
        if E.get("ficha_minima", True):          # ficha mínima: ● VEH 012 (poca info, se ve el entorno)
            fm_ = QFont("Cascadia Mono", int(E["ficha_tam"]), QFont.DemiBold)
            txt = f"{self.CODIGO.get(o['clase'], 'OBJ')} {o['id']:03d}"
            wt, hT = QFontMetricsF(fm_).horizontalAdvance(txt) + 18, 13.0
            tx = min(max(area.left() + 2, rc.left()), area.right() - wt - 2)
            if not hasattr(self, "_ficha"):
                self._ficha = {}
            ocup = getattr(self, "_ocupadas", [])
            def choca_min(yy):
                return sum(max(0, min(tx + wt, q[2]) - max(tx, q[0])) * max(0, min(yy + hT, q[3]) - max(yy, q[1])) for q in ocup)
            cand = [(y, k) for y, k in ((rc.top() - hT - 2, 0), (rc.top() + 2, 1), (rc.bottom() + 2, 2))
                    if area.top() <= y <= area.bottom() - hT] or [(max(area.top(), rc.top()), 0)]
            prev = self._ficha.get(o["id"])
            y_obj, k_obj = min(cand, key=lambda c: (choca_min(c[0]), 0 if prev and c[1] == prev[2] else 1, c[1]))
            if prev is not None:
                tx, ty = prev[0] + (tx - prev[0]) * 0.45, prev[1] + (y_obj - prev[1]) * 0.45
            else:
                ty = y_obj
            self._ficha[o["id"]] = (tx, ty, k_obj)
            ocup.append((tx, ty, tx + wt, ty + hT))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(12, 15, 19, int(E["ficha_fondo"])))
            p.drawRoundedRect(QRectF(tx, ty, wt, hT), 6.5, 6.5)
            p.setBrush(FAM)
            p.drawEllipse(QPointF(tx + 7, ty + hT / 2), 2.3, 2.3)
            p.setFont(fm_)
            p.setPen(QColor(E["color_cuadro"]) if o["activo"] else QColor(150, 158, 168))
            p.drawText(QRectF(tx + 12, ty, wt - 12, hT), Qt.AlignVCenter | Qt.AlignLeft, txt)
            p.restore()
            return
        # ficha legible: [PERSONA] 001 · 88% · ACTIVO  (+ tipo · cara · distancia · velocidad)
        nombre = self.CODIGO.get(o["clase"], "OBJ") if muchos else o["clase"].upper()
        l1 = f"{o['id']:03d}" if muchos else f"{o['id']:03d} · {round((o.get('conf') or 0) * 100)}% · "
        est = "" if muchos else ("ACTIVO" if o["activo"] else "QUIETO")
        extra = " · ".join(x for x in (o.get("especie"), o.get("cara"),
                                       f"{o['distancia_m']} m" if o.get("distancia_m") else None,
                                       f"{round(o['kmh'])} km/h" if o["activo"] and o.get("kmh") else None) if x)
        dos = (not muchos) and len(self.info["objetivos"]) <= int(E["segunda_linea_max"]) and bool(extra)
        tf = int(E["ficha_tam"])
        fb, fn, f2 = QFont("Cascadia Mono", tf, QFont.Bold), QFont("Cascadia Mono", tf, QFont.DemiBold), QFont("Cascadia Mono", tf, QFont.DemiBold)
        wc = QFontMetricsF(fb).horizontalAdvance(nombre) + (20 if E["punto_familia"] else 12)
        w1 = QFontMetricsF(fn).horizontalAdvance(l1)
        we = QFontMetricsF(fb).horizontalAdvance(est) if est else 0
        wt, hT = w1 + we + 12, 15.0
        tx = min(max(area.left() + 2, rc.left()), area.right() - wc - wt - 2)
        htot = hT + (17 if dos else 0)
        ocup = getattr(self, "_ocupadas", [])

        def choca(yy):
            return sum(max(0, min(tx + wc + wt, o2[2]) - max(tx, o2[0])) * max(0, min(yy + htot, o2[3]) - max(yy, o2[1]))
                       for o2 in ocup)
        cand = [(rc.top() - htot - 3, 0), (rc.top() + 3, 1), (rc.bottom() + 3, 2), (rc.top() - 2 * htot - 5, 3)]
        cand = [(y, k) for y, k in cand if area.top() <= y <= area.bottom() - htot] or [(max(area.top(), rc.top()), 0)]
        if not hasattr(self, "_ficha"):
            self._ficha = {}
        previo = self._ficha.get(o["id"])
        # se queda en su lugar anterior mientras no choque (no salta de arriba a abajo); si choca busca otro
        y_obj, k_obj = min(cand, key=lambda c: (choca(c[0]), 0 if previo and c[1] == previo[2] else 1, c[1]))
        # deslizamiento suave hacia el lugar elegido (las fichas se mueven fluido, no a saltos)
        if previo is not None:
            tx = previo[0] + (tx - previo[0]) * 0.45
            ty = previo[1] + (y_obj - previo[1]) * 0.45
        else:
            ty = y_obj
        self._ficha[o["id"]] = (tx, ty, k_obj)
        if len(self._ficha) > 400:
            self._ficha = {o["id"]: self._ficha[o["id"]]}
        ocup.append((tx, ty, tx + wc + wt, ty + htot))
        p.setPen(Qt.NoPen)
        p.setBrush(ca(240, QColor(E["ficha_color"])))
        p.drawRoundedRect(QRectF(tx, ty, wc, hT), 4, 4)
        if E["punto_familia"]:                     # puntito de color = tipo de objetivo
            p.setBrush(FAM)
            p.drawEllipse(QPointF(tx + 7, ty + hT / 2), 2.6, 2.6)
        p.setBrush(QColor(8, 12, 18, int(E["ficha_fondo"])))
        p.drawRoundedRect(QRectF(tx + wc, ty, wt, hT), 4, 4)
        p.setFont(fb)
        p.setPen(QColor(E["ficha_texto"]))
        p.drawText(QRectF(tx + (8 if E["punto_familia"] else 0), ty, wc - (8 if E["punto_familia"] else 0), hT), Qt.AlignCenter, nombre)
        p.setFont(fn)
        p.setPen(QColor(232, 238, 246))
        p.drawText(QRectF(tx + wc + 7, ty, w1 + 2, hT), Qt.AlignVCenter | Qt.AlignLeft, l1)
        if est:
            p.setFont(fb)
            p.setPen(QColor(255, 194, 58) if o["activo"] else QColor(154, 168, 180))
            p.drawText(QRectF(tx + wc + 7 + w1, ty, we + 4, hT), Qt.AlignVCenter | Qt.AlignLeft, est)
        if dos:
            w2 = min(QFontMetricsF(f2).horizontalAdvance(extra) + 12, area.right() - tx - 2)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(8, 12, 18, 200))
            p.drawRoundedRect(QRectF(tx, ty + hT + 1, w2, 15), 4, 4)
            p.setFont(f2)
            p.setPen(QColor(180, 194, 207))
            p.drawText(QRectF(tx + 6, ty + hT + 1, w2 - 6, 15), Qt.AlignVCenter | Qt.AlignLeft, extra)
        p.restore()

    def _esquinas(self, p, rc, grosor, discontinua=False, relleno=False, color=None):
        L = max(10.0, min(rc.width(), rc.height()) * 0.18)
        cam = QPainterPath()
        for (px, py, dx, dy) in ((rc.left(), rc.top(), 1, 1), (rc.right(), rc.top(), -1, 1),
                                 (rc.left(), rc.bottom(), 1, -1), (rc.right(), rc.bottom(), -1, -1)):
            cam.moveTo(px + dx * L, py)
            cam.lineTo(px, py)
            cam.lineTo(px, py + dy * L)
        if relleno:
            p.fillRect(rc, QColor(245, 245, 245, 12))
        p.setBrush(Qt.NoBrush)        # solo trazo: sin esto el ángulo de la esquina se rellenaba de color
        p.setPen(QPen(QColor(0, 0, 0, 150), grosor + 2.2, Qt.SolidLine, Qt.RoundCap, Qt.MiterJoin))
        p.drawPath(cam)
        pen = QPen(color or VERDE, grosor, Qt.DashLine if discontinua else Qt.SolidLine, Qt.RoundCap, Qt.MiterJoin)
        p.setPen(pen)
        p.drawPath(cam)

    def _pildora(self, p, x, y, texto, color_txt, fuente, fondo=QColor(8, 12, 14, 190), borde=None):
        fm = QFontMetricsF(fuente)
        w, h = fm.horizontalAdvance(texto) + 12, fm.height() + 4
        rc = QRectF(x, y, w, h)
        p.setPen(QPen(borde, 1) if borde else Qt.NoPen)
        p.setBrush(fondo)
        p.drawRoundedRect(rc, h / 2, h / 2)
        p.setFont(fuente)
        p.setPen(color_txt)
        p.drawText(rc, Qt.AlignCenter, texto)
        return rc

    def _etiqueta(self, p, o, x, y, muchos):
        estado_col = AMBAR if o["activo"] else ROJO
        if muchos:
            self._pildora(p, x, y - 19, f"{o['id']:03d}", TXT, self.f_mono)
            return
        t = f"{o['id']:03d}  {o['clase'].upper()}" + (f" · {o['especie']}" if o.get("especie") else "") + \
            (f" · {o['cara']}" if o.get("cara") else "")
        rc = self._pildora(p, x, y - 21, t, TXT, self.f_et)
        self._pildora(p, rc.right() + 4, y - 21, "ACTIVO" if o["activo"] else "QUIETO", QColor(10, 10, 10),
                      self.f_et, fondo=estado_col)

    def _panel(self, p, rg, lh, r):
        f, ft = self.f_mono, self.f_tit
        fm = QFontMetricsF(f)
        col = max(fm.horizontalAdvance(e) for e, _, _ in lh["filas"]) + 14
        ancho = max(200, col + max(fm.horizontalAdvance(v) for _, v, _ in lh["filas"]) + 28)
        alto = 34 + len(lh["filas"]) * (fm.height() + 3) + 10
        x = rg.right() + 8
        if x + ancho > r.right() - 4:
            x = rg.left() - 8 - ancho
        if x < r.left() + 4:
            x = max(r.left() + 4, min(rg.left(), r.right() - ancho - 4))
        y = min(max(r.top() + 46, rg.top()), r.bottom() - alto - 4)   # debajo de la barra de instrumentos
        caja = QRectF(x, y, ancho, alto)
        g = QLinearGradient(caja.topLeft(), caja.bottomLeft())
        g.setColorAt(0, QColor(18, 24, 33, 235))
        g.setColorAt(1, QColor(8, 11, 16, 235))
        p.setPen(QPen(QColor(88, 166, 255, 150), 1))
        p.setBrush(QBrush(g))
        p.drawRoundedRect(caja, 10, 10)
        p.setPen(Qt.NoPen)
        p.setBrush(VERDE)
        p.drawRoundedRect(QRectF(x + 10, y + 10, 4, 16), 2, 2)
        p.setFont(ft)
        p.setPen(QColor(240, 245, 250))
        p.drawText(QPointF(x + 20, y + 23), lh["titulo"])
        p.setFont(f)
        yy = y + 34 + fm.ascent()
        for etq, val, colhex in lh["filas"]:
            p.setPen(MUT)
            p.drawText(QPointF(x + 14, yy), etq)
            p.setPen(QColor(colhex) if colhex else TXT)
            p.drawText(QPointF(x + 14 + col, yy), val)
            yy += fm.height() + 3

    def _marco(self, p, r):
        # esquinas del encuadre + barra superior de instrumentos
        L = 26
        p.setPen(QPen(QColor(255, 255, 255, 120), 1.4))
        for (px, py, dx, dy) in ((r.left() + 10, r.top() + 10, 1, 1), (r.right() - 10, r.top() + 10, -1, 1),
                                 (r.left() + 10, r.bottom() - 10, 1, -1), (r.right() - 10, r.bottom() - 10, -1, -1)):
            p.drawLine(QPointF(px, py), QPointF(px + dx * L, py))
            p.drawLine(QPointF(px, py), QPointF(px, py + dy * L))
        x, y = r.left() + 18, r.top() + 16
        n = len(self.info["objetivos"]) if self.info else 0
        act = sum(1 for o in self.info["objetivos"] if o["activo"]) if self.info else 0
        partes = [(self.fuente_txt, TXT), (f"IA {self.fps_ia:4.0f} FPS", VERDE), (f"VISTA {self.fps_vista:4.0f}", TXT),
                  (f"OBJ {n:02d}", TXT), (f"ACT {act:02d}", AMBAR), (f"LOCK {'SÍ' if self.lock_on else 'NO'}", VERDE if self.lock_on else MUT)]
        if self.gpu:
            partes.append((self.gpu, CIAN))
        for t, c in partes:
            rc = self._pildora(p, x, y, t, c, self.f_mono)
            x = rc.right() + 6
        reloj = datetime.now().strftime("%Y-%m-%d  %H:%M:%S")
        fm = QFontMetricsF(self.f_mono)
        self._pildora(p, r.right() - 18 - fm.horizontalAdvance(reloj) - 12, y, reloj, TXT, self.f_mono)
        if self.rec and int(time.time() * 2) % 2 == 0:
            self._pildora(p, r.right() - 18 - fm.horizontalAdvance(reloj) - 80, y, "● REC", QColor(255, 255, 255),
                          self.f_mono, fondo=QColor(210, 30, 30, 220))

    def render_imagen(self):
        """Lo que se ve (video + instrumentos) como imagen, para grabar o capturar."""
        if self.img is None:
            return None
        k = max(1.0, 1080 / max(1, min(self.img.width(), self.img.height())))   # instrumentos nítidos en 1080p
        q = QImage(int(self.img.width() * k), int(self.img.height() * k), QImage.Format_RGB888)
        p = QPainter(q)
        self._pintar(p, q.width(), q.height())
        p.end()
        arr = np.frombuffer(q.constBits(), np.uint8).reshape(q.height(), q.bytesPerLine())[:, :q.width() * 3]
        return cv2.cvtColor(arr.reshape(q.height(), q.width(), 3), cv2.COLOR_RGB2BGR)


# ============================ multipantalla ============================
class Mosaico(QWidget):
    """Todas las fuentes conectadas a la vez, en cuadrícula. Clic en una = verla en grande."""
    elegir = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.tiles = {}        # id -> {"nombre", "img", "buf", "hilo", "t"}
        self.rects = {}
        self.f = QFont("Segoe UI Variable", 9, QFont.DemiBold)
        self.t_rep = QTimer(self, timeout=self.update)
        self.t_rep.start(33)    # repinta a ~30 fps aunque lleguen cuadros más seguido

    def sincronizar(self, fuentes, clave):
        ids = {f["id"] for f in fuentes}
        for k in list(self.tiles):
            if k not in ids:
                retirar(self.tiles.pop(k)["hilo"])
        for f in fuentes:
            if f["id"] not in self.tiles:
                h = FlujoServidor(SERVIDOR, clave, f["id"])
                tile = {"nombre": f["nombre"], "img": None, "buf": None, "hilo": h, "obj": f["objetivos"]}
                h.cuadro.connect(lambda img, _i, k=f["id"]: self._cuadro(k, img))
                self.tiles[f["id"]] = tile
                h.start()
            else:
                self.tiles[f["id"]]["obj"] = f["objetivos"]

    def detener(self):
        for t in self.tiles.values():
            retirar(t["hilo"])
        self.tiles.clear()

    def _cuadro(self, k, img):
        t = self.tiles.get(k)
        if t is None:
            return
        h, w = img.shape[:2]
        t["buf"] = np.ascontiguousarray(img)
        t["img"] = QImage(t["buf"].data, w, h, 3 * w, QImage.Format_BGR888)

    def mousePressEvent(self, ev):
        for k, r in self.rects.items():
            if r.contains(ev.position()) and k in self.tiles:
                self.elegir.emit(k, self.tiles[k]["nombre"])
                return

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        p.fillRect(self.rect(), QColor(FONDO))
        n = len(self.tiles)
        if n == 0:
            p.setPen(MUT)
            p.setFont(QFont("Segoe UI Variable", 12, QFont.DemiBold))
            p.drawText(self.rect(), Qt.AlignCenter, "MULTIPANTALLA\n\nNo hay celulares ni cámaras en vivo.\n"
                       "Abre la app en un celular y toca Cámara.")
            return
        cols = 1 if n == 1 else 2 if n <= 4 else 3 if n <= 9 else 4
        filas = (n + cols - 1) // cols
        m = 8
        cw, ch = (self.width() - m * (cols + 1)) / cols, (self.height() - m * (filas + 1)) / filas
        self.rects = {}
        for i, (k, t) in enumerate(self.tiles.items()):
            x, y = m + (i % cols) * (cw + m), m + (i // cols) * (ch + m)
            celda = QRectF(x, y, cw, ch)
            self.rects[k] = celda
            p.setPen(QPen(QColor(255, 255, 255, 25), 1))
            p.setBrush(QColor(0, 0, 0))
            p.drawRoundedRect(celda, 10, 10)
            if t["img"] is not None:
                iw, ih = t["img"].width(), t["img"].height()
                e = min(cw / iw, ch / ih)
                r = QRectF(x + (cw - iw * e) / 2, y + (ch - ih * e) / 2, iw * e, ih * e)
                p.save()
                pth = QPainterPath()
                pth.addRoundedRect(celda, 10, 10)
                p.setClipPath(pth)
                p.drawImage(r, t["img"])
                p.restore()
            else:
                p.setPen(MUT)
                p.drawText(celda, Qt.AlignCenter, "conectando…")
            etq = f"●  {t['nombre']}  ·  {t['obj']} obj"
            fm = QFontMetricsF(self.f)
            rc = QRectF(x + 10, y + 10, fm.horizontalAdvance(etq) + 16, fm.height() + 6)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(8, 12, 14, 200))
            p.drawRoundedRect(rc, rc.height() / 2, rc.height() / 2)
            p.setFont(self.f)
            p.setPen(VIVO)
            p.drawText(rc, Qt.AlignCenter, etq)


# ============================ analizador de videos ============================
class Analizador(QThread):
    """Analiza videos uno tras otro con la IA y guarda cada uno con el tracker puesto (1080p, instrumentos nítidos)."""
    progreso = Signal(str, float, float)       # ruta, fracción 0-1, cuadros por segundo
    listo = Signal(str, str, int)              # ruta original, ruta resultado, objetivos distintos
    fallo = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.cola, self.vivo = [], True

    def agregar(self, ruta):
        self.cola.append(ruta)

    def run(self):
        import rastreador as R
        import modelos_mr
        ruta_ia, tam_ia = modelos_mr.modelo("preciso")   # v1.8: el modelo activo (antes siempre usaba YOLO11m a 960, sin importar cuál estuviera instalado)
        motor = None
        while self.vivo:
            if not self.cola:
                time.sleep(0.2)
                continue
            ruta = self.cola.pop(0)
            try:
                if motor is None:
                    motor = R.Motor(ruta_ia, fps=30, registro=False, caras=False)
                    motor.imgsz, motor.hud_limpio, motor.alto_hud = tam_ia, True, 1080
                else:
                    motor.reiniciar()
                cap = cv2.VideoCapture(ruta)
                fps = cap.get(cv2.CAP_PROP_FPS) or 30
                fps = fps if 1 <= fps <= 240 else 30
                total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
                cap = R.LectorVideo(cap, adelanto=12)          # decodifica en otro hilo mientras la IA trabaja
                d = os.path.join(AQUI, "app_datos", "analizados")
                os.makedirs(d, exist_ok=True)
                salida = os.path.join(d, os.path.splitext(os.path.basename(ruta))[0][:60] + "_MR.mp4")
                esc, n, t0, ids = None, 0, time.time(), set()
                while self.vivo:
                    ok, f = cap.read()
                    if not ok or f is None:
                        break
                    n += 1
                    v, info = motor.procesar(f, n / fps)
                    ids.update(o["id"] for o in info["objetivos"])
                    if esc is None:          # siempre 1080p a 60 fps
                        esc = R.EscritorVideo(salida, 60, (v.shape[1], v.shape[0]), crf=19)
                        rep_n, acum = 60.0 / fps, 0.0
                    acum += rep_n                    # 30 fps -> cada cuadro se escribe 2 veces; 60 fps -> 1 vez
                    while acum >= 1.0:
                        esc.write(v)
                        acum -= 1.0
                    if n % 15 == 0:
                        self.progreso.emit(ruta, n / total, n / max(1e-3, time.time() - t0))
                cap.release()
                if esc:
                    esc.release()
                self.listo.emit(ruta, salida, len(ids))
            except Exception as e:
                self.fallo.emit(ruta, str(e))


class Soltar(QFrame):
    """Zona para arrastrar videos (o hacer clic para elegirlos)."""
    archivos = Signal(list)

    def __init__(self):
        super().__init__(objectName="soltar")
        self.setAcceptDrops(True)
        self.setMinimumHeight(170)
        v = QVBoxLayout(self)
        t = QLabel("⤓\n\nArrastra tus videos aquí\no haz clic para elegirlos")
        t.setAlignment(Qt.AlignCenter)
        t.setStyleSheet("color:#8f99a8;font-size:14px;")
        v.addWidget(t)

    def mousePressEvent(self, _):
        rutas, _ = QFileDialog.getOpenFileNames(self, "Videos para analizar", os.path.join(os.path.expanduser("~"), "Downloads"),
                                                "Videos (*.mp4 *.mov *.avi *.mkv *.webm *.m4v)")
        if rutas:
            self.archivos.emit(rutas)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        rutas = [u.toLocalFile() for u in e.mimeData().urls() if u.toLocalFile().lower().endswith((".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"))]
        if rutas:
            self.archivos.emit(rutas)


class PaginaAnalizador(QWidget):
    def __init__(self):
        super().__init__(objectName="pagina")
        from PySide6.QtWidgets import QProgressBar, QScrollArea
        self.QProgressBar = QProgressBar
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 22, 28, 22)
        v.addWidget(QLabel("ANALIZADOR DE VIDEOS", objectName="seccion"))
        v.addWidget(QLabel("La IA analiza tus videos y les pone el tracker automáticamente", objectName="h1"))
        self.zona = Soltar()
        self.zona.archivos.connect(self.agregar)
        v.addWidget(self.zona)
        v.addWidget(QLabel("COLA Y RESULTADOS", objectName="seccion"))
        area = QScrollArea()
        area.setWidgetResizable(True)
        cont = QWidget(objectName="pagina")
        self.lista = QVBoxLayout(cont)
        self.lista.addStretch()
        area.setWidget(cont)
        v.addWidget(area, 1)
        self.filas = {}
        self.hilo = Analizador()
        self.hilo.progreso.connect(self._progreso)
        self.hilo.listo.connect(self._listo)
        self.hilo.fallo.connect(self._fallo)
        self.hilo.start()

    def agregar(self, rutas):
        for r in rutas:
            if r in self.filas:
                continue
            caja = QFrame(objectName="trabajo")
            h = QHBoxLayout(caja)
            h.setContentsMargins(14, 10, 14, 10)
            info = QVBoxLayout()
            nom = QLabel(os.path.basename(r))
            nom.setStyleSheet("font-weight:600;")
            est = QLabel("En cola…")
            est.setStyleSheet("color:#8f99a8;font-size:11px;")
            barra = self.QProgressBar()
            barra.setRange(0, 1000)
            barra.setFixedHeight(8)
            info.addWidget(nom)
            info.addWidget(barra)
            info.addWidget(est)
            h.addLayout(info, 1)
            abrir = QPushButton("Abrir", objectName="primario")
            abrir.setEnabled(False)
            abrir.setFixedWidth(90)
            h.addWidget(abrir)
            self.lista.insertWidget(self.lista.count() - 1, caja)
            self.filas[r] = (barra, est, abrir)
            self.hilo.agregar(r)
            self._aparecer(caja)

    def _aparecer(self, w):        # animación de entrada (se desvanece hacia adentro)
        from PySide6.QtWidgets import QGraphicsOpacityEffect
        from PySide6.QtCore import QPropertyAnimation, QEasingCurve
        ef = QGraphicsOpacityEffect(w)
        w.setGraphicsEffect(ef)
        an = QPropertyAnimation(ef, b"opacity", w)
        an.setDuration(450)
        an.setStartValue(0.0)
        an.setEndValue(1.0)
        an.setEasingCurve(QEasingCurve.OutCubic)
        an.finished.connect(lambda: w.setGraphicsEffect(None))
        an.start()
        w._anim = an

    def _progreso(self, r, k, fps):
        if r in self.filas:
            b, e, _ = self.filas[r]
            b.setValue(int(k * 1000))
            e.setText(f"Analizando… {k * 100:4.1f} %  ·  {fps:4.0f} cuadros/s")

    def _listo(self, r, salida, n):
        if r in self.filas:
            b, e, a = self.filas[r]
            b.setValue(1000)
            e.setText(f"Listo · {n} objetivos distintos · {os.path.basename(salida)}")
            a.setEnabled(True)
            a.clicked.connect(lambda: os.startfile(salida))

    def _fallo(self, r, msg):
        if r in self.filas:
            self.filas[r][1].setText("No se pudo analizar: " + msg[:120])

    def cerrar(self):
        self.hilo.vivo = False
        self.hilo.wait(3000)


# ============================ ventana principal ============================
class Ventana(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("MR Intelligence")
        icono = os.path.join(AQUI, "app_datos", "icono_mr.png")
        if os.path.exists(icono):
            self.setWindowIcon(QIcon(icono))
        self.resize(1500, 880)
        self.setAcceptDrops(True)
        self.motor, self.trab, self.escritor, self.ult_info = None, None, None, None
        raiz = QWidget(objectName="raiz")
        self.setCentralWidget(raiz)
        fila = QHBoxLayout(raiz)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(0)

        # ---- lateral izquierdo: fuentes ----
        lat = QFrame(objectName="lateral")
        lat.setFixedWidth(250)
        lv = QVBoxLayout(lat)
        lv.setContentsMargins(14, 16, 14, 14)
        logo = QLabel()
        logo.setPixmap(self._logo(30))
        cab = QHBoxLayout()
        cab.addWidget(logo)
        tt = QVBoxLayout()
        tt.addWidget(QLabel("MR INTELLIGENCE", objectName="titulo"))
        tt.addWidget(QLabel("CENTRO DE MONITOREO", objectName="sub"))
        cab.addLayout(tt)
        cab.addStretch()
        lv.addLayout(cab)
        lv.addWidget(QLabel("FUENTES", objectName="seccion"))
        for txt, fn in (("▶   Abrir video…", self.abrir_video), ("◉   Webcam", self.abrir_webcam),
                        ("⌁   Cámara Wi-Fi (RTSP)…", self.abrir_rtsp), ("▣   Analizar videos", self.ver_analizador),
                        ("◫   Ver en vivo", self.ver_vivo)):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            lv.addWidget(b)
        lv.addWidget(QLabel("CONECTADOS A LA APP", objectName="seccion"))
        self.lista = QListWidget()
        self.lista.itemClicked.connect(self.ver_remoto)
        lv.addWidget(self.lista, 1)
        lv.addWidget(QLabel("MODELO", objectName="seccion"))
        self.modelo = QComboBox()
        self.modelo.addItems(["Rápido · 640 px", "Preciso · 1280 px"])
        self.modelo.setCurrentIndex(1)     # Preciso 960 (distingue mejor); el video va a 60 fps con la IA en paralelo
        lv.addWidget(self.modelo)
        fila.addWidget(lat)

        # ---- centro: lienzo + barra ----
        centro = QVBoxLayout()
        centro.setSpacing(0)
        self.lienzo = Lienzo()
        self.lienzo.clic.connect(self.clic_lienzo)
        from PySide6.QtWidgets import QStackedWidget
        self.pila = QStackedWidget()
        self.pila.addWidget(self.lienzo)
        self.mosaico = Mosaico()
        self.mosaico.elegir.connect(self.ver_desde_mosaico)
        self.pila.addWidget(self.mosaico)
        self.analizador = PaginaAnalizador()
        self.pila.addWidget(self.analizador)
        centro.addWidget(self.pila, 1)
        barra = QFrame(objectName="barra")
        bh = QHBoxLayout(barra)
        bh.setContentsMargins(12, 8, 12, 8)
        self.b_pausa = self._boton("⏯  Pausa", self.pausar, checable=True)
        self.b_lock = self._boton("◎  Lock", self.cambiar_lock, checable=True)
        self.b_rec = self._boton("●  Grabar", self.grabar, checable=True, nombre="rec")
        self.b_cap = self._boton("⤓  Captura", self.captura)
        self.b_full = self._boton("⛶  Pantalla completa", self.completa)
        self.b_cerrar = self._boton("✕  Quitar video", self.quitar)
        self.b_multi = self._boton("▦  Multipantalla", self.multipantalla, checable=True)
        for b in (self.b_multi, self.b_cerrar, self.b_pausa, self.b_lock, self.b_rec, self.b_cap):
            bh.addWidget(b)
        bh.addStretch()
        self.estado = QLabel("Listo")
        self.estado.setStyleSheet("color:#7f9099;font-size:12px")
        bh.addWidget(self.estado)
        bh.addWidget(self.b_full)
        centro.addWidget(barra)
        fila.addLayout(centro, 1)

        # ---- derecha: objetivos ----
        der = QFrame(objectName="derecha")
        der.setFixedWidth(300)
        dv = QVBoxLayout(der)
        dv.setContentsMargins(12, 16, 12, 12)
        dv.addWidget(QLabel("OBJETIVOS", objectName="seccion"))
        self.tabla = QTableWidget(0, 4)
        self.tabla.setHorizontalHeaderLabels(["ID", "CLASE", "ESTADO", "DIST"])
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tabla.setShowGrid(False)
        self.tabla.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabla.cellClicked.connect(self.fijar_desde_tabla)
        dv.addWidget(self.tabla, 1)
        dv.addWidget(QLabel("ATAJOS", objectName="seccion"))
        at = QLabel("Espacio pausa · K lock · R grabar\nS captura · F pantalla completa\nClic en un objetivo = fijarlo (con lock)")
        at.setStyleSheet("color:#7f9099;font-size:11px;line-height:150%")
        dv.addWidget(at)
        fila.addWidget(der)
        self.laterales = (lat, der, barra)

        for tecla, fn in ((Qt.Key_Space, lambda: self.b_pausa.click()), (Qt.Key_K, lambda: self.b_lock.click()),
                          (Qt.Key_R, lambda: self.b_rec.click()), (Qt.Key_S, self.captura), (Qt.Key_F, self.completa),
                          (Qt.Key_Escape, self.salir_completa)):
            a = QAction(self)
            a.setShortcut(QKeySequence(tecla))
            a.triggered.connect(fn)
            self.addAction(a)
        self.t_lista = QTimer(self, timeout=lambda: (self.actualizar_remotos(), self._sync_mosaico()))
        self.t_lista.start(3000)
        self.actualizar_remotos()
        threading.Thread(target=self._vigilar_gpu, daemon=True).start()

    # ---------- utilidades ----------
    def _logo(self, n):
        pm = QPixmap(n, n)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(12, 18, 21))
        p.setPen(QPen(QColor(211, 216, 222, 110), 1))
        p.drawRoundedRect(QRectF(0.5, 0.5, n - 1, n - 1), 8, 8)
        p.setPen(QPen(VERDE, 2.2, Qt.SolidLine, Qt.RoundCap))
        m, L = n * 0.25, n * 0.18
        for (px, py, dx, dy) in ((m, m, 1, 1), (n - m, m, -1, 1), (m, n - m, 1, -1), (n - m, n - m, -1, -1)):
            p.drawLine(QPointF(px, py), QPointF(px + dx * L, py))
            p.drawLine(QPointF(px, py), QPointF(px, py + dy * L))
        p.setBrush(VERDE)
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(n / 2, n / 2), n * 0.07, n * 0.07)
        p.end()
        return pm

    def _boton(self, txt, fn, checable=False, nombre="accion"):
        b = QPushButton(txt, objectName=nombre)
        b.setCheckable(checable)
        b.clicked.connect(fn)
        return b

    def _vigilar_gpu(self):
        while True:
            try:
                r = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader,nounits"],
                                   capture_output=True, text=True, timeout=5,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                u, m = [x.strip() for x in r.stdout.split(",")[:2]]
                self.lienzo.gpu = f"GPU {u}% · {int(m) / 1024:.1f} GB"
            except Exception:
                self.lienzo.gpu = ""
            time.sleep(2)

    def _crear_motor(self, en_vivo=True):
        import rastreador as R
        import modelos_mr
        # Preciso: 1280 px (medido en MOT16: MOTA 39.3 -> 42.6, IDF1 52.6 -> 57.7 frente a 960)
        ruta, tam = modelos_mr.modelo("rapido" if self.modelo.currentIndex() == 0 else "preciso")
        m = R.Motor(ruta, fps=30, registro=en_vivo, caras=en_vivo)
        m.imgsz = tam
        m.usar_lock = self.b_lock.isChecked()
        m.auto_lock = False
        return m

    # ---------- fuentes ----------
    def detener(self):
        if self.trab:
            viejo, self.trab = self.trab, None
            try:
                viejo.cuadro.disconnect()
            except Exception:
                pass
            retirar(viejo)
            if isinstance(viejo, Trabajador):
                viejo.wait(4000)      # el motor de la IA es compartido: esperar a que suelte el cuadro actual
        if self.escritor:
            self.b_rec.setChecked(False)
            self.grabar()
        self.ult_info = None              # que no quede nada de la fuente anterior (la IA local lo contaba como si fuera de ahora)
        self.lienzo.limpiar()
        self.tabla.setRowCount(0)

    def iniciar_local(self, fuente, nombre, en_vivo=None):
        """en_vivo=False: no es una cámara propia (YouTube), así que no entra al registro del día ni a la base de caras."""
        self.pila.setCurrentWidget(self.lienzo)
        self.detener()
        self.estado.setText("Cargando la IA…")
        QApplication.processEvents()
        if self.trab is not None:         # mientras tanto se eligió otra fuente: se queda esa (si no, corrían las dos a la vez)
            return
        if en_vivo is None:
            en_vivo = not (isinstance(fuente, str) and os.path.isfile(fuente))   # caras y eventos solo de cámaras en vivo
        clave = (self.modelo.currentIndex(), en_vivo)
        if self.motor is None or getattr(self, "_modelo_idx", None) != clave:
            if self.motor:
                self.motor.cerrar()
            self.motor = self._modelo_idx = None      # si el nuevo no carga, el que se cerró no se vuelve a usar
            try:
                self.motor = self._crear_motor(en_vivo)
            except Exception as e:
                _excepcion(type(e), e, e.__traceback__)
                self.estado.setText("No pude cargar el detector: la gráfica está llena o falta prepararlo con instalar.cmd")
                return
            self._modelo_idx = clave
        else:
            self.motor.reiniciar()
        self.trab = Trabajador(fuente, self.motor, self.modelo.currentIndex())
        self.trab.cuadro.connect(self.nuevo_cuadro)
        self.trab.aviso.connect(self.estado.setText)
        self.trab.start()
        self.lienzo.fuente_txt = nombre.upper()[:24]
        self.estado.setText(f"Analizando: {nombre}")

    def abrir_video(self):
        ruta, _ = QFileDialog.getOpenFileName(self, "Elige un video", os.path.join(os.path.expanduser("~"), "Downloads"),
                                              "Videos (*.mp4 *.mov *.avi *.mkv *.webm *.m4v)")
        if ruta:
            self.iniciar_local(ruta, os.path.basename(ruta))

    def abrir_webcam(self):
        n, ok = QInputDialog.getInt(self, "Webcam", "Número de webcam (0 = la primera):", 0, 0, 9)
        if ok:
            self.iniciar_local(n, f"Webcam {n}")

    def abrir_rtsp(self):
        url, ok = QInputDialog.getText(self, "Cámara Wi-Fi", "Dirección RTSP (rtsp://usuario:clave@IP:554/…):")
        if ok and url.strip():
            self.iniciar_local(url.strip(), "Cámara Wi-Fi")

    def actualizar_remotos(self):
        def tarea():
            try:
                import requests
                clave = leer_clave()
                s = requests.Session()
                s.verify = CERT
                s.get(f"{SERVIDOR}/monitor?k={clave}", timeout=3)
                lista = s.get(f"{SERVIDOR}/monitor/estado", timeout=3).json()
            except Exception:
                lista = []
            self._remotos = lista
        threading.Thread(target=tarea, daemon=True).start()
        actuales = getattr(self, "_remotos", [])
        ids = [self.lista.item(i).data(Qt.UserRole) for i in range(self.lista.count())]
        if ids != [f["id"] for f in actuales]:
            self.lista.clear()
            for f in actuales:
                it = QListWidgetItem(f"●  {f['nombre']}   ·  {f['objetivos']} obj")
                it.setData(Qt.UserRole, f["id"])
                self.lista.addItem(it)
            if not actuales:
                it = QListWidgetItem("(ningún celular o cámara en vivo)")
                it.setFlags(Qt.NoItemFlags)
                self.lista.addItem(it)

    def ver_remoto(self, it):
        fid = it.data(Qt.UserRole)
        if not fid:
            return
        nombre = it.text().split("·")[0].replace("●", "").strip().upper()      # antes de atender lo pendiente: si la lista se refresca, «it» deja de existir
        self.detener()
        self.estado.setText("Conectando…")
        QApplication.processEvents()      # aquí se descartan los cuadros atrasados de la fuente anterior (ver nuevo_cuadro)
        if self.trab is not None:         # mientras tanto se eligió otra fuente: se queda esa
            return
        clave = leer_clave()
        self.trab = FlujoServidor(SERVIDOR, clave, fid)
        self.trab.cuadro.connect(self.nuevo_cuadro)
        self.trab.aviso.connect(self.estado.setText)
        self.trab.start()
        self.lienzo.fuente_txt = nombre
        self.estado.setText("Viendo en vivo desde la app del celular")

    def ver_analizador(self):
        self.pila.setCurrentWidget(self.analizador)
        self.estado.setText("Analizador: arrastra videos")

    def ver_vivo(self):
        self.pila.setCurrentWidget(self.lienzo)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):          # soltar videos en cualquier parte de la ventana = analizarlos
        rutas = [u.toLocalFile() for u in e.mimeData().urls()]
        if rutas:
            self.ver_analizador()
            self.analizador.agregar(rutas)

    def quitar(self):
        """Quita lo que se está viendo y deja la pantalla vacía."""
        self.detener()
        self.lienzo.limpiar()
        self.tabla.setRowCount(0)
        self.ult_info = None
        self.estado.setText("Sin fuente")

    def multipantalla(self):
        if self.b_multi.isChecked():
            self.detener()
            self.lienzo.limpiar()
            self.pila.setCurrentWidget(self.mosaico)
            self._sync_mosaico()
            self.estado.setText("Multipantalla: clic en una para verla en grande")
        else:
            self.mosaico.detener()
            self.pila.setCurrentWidget(self.lienzo)
            self.estado.setText("Listo")

    def _sync_mosaico(self):
        if self.b_multi.isChecked():
            try:
                clave = leer_clave()
            except OSError:
                return
            self.mosaico.sincronizar(getattr(self, "_remotos", []), clave)

    def ver_desde_mosaico(self, fid, nombre):
        self.b_multi.setChecked(False)
        self.mosaico.detener()
        self.pila.setCurrentWidget(self.lienzo)
        it = QListWidgetItem(f"●  {nombre}")
        it.setData(Qt.UserRole, fid)
        self.ver_remoto(it)

    # ---------- cuadros ----------
    def nuevo_cuadro(self, img, info):
        if self.trab is None:             # Qt entrega los cuadros que ya estaban en la cola aunque la fuente se haya desconectado
            return
        self.lienzo.lock_on = bool(self.motor and self.motor.usar_lock and isinstance(self.trab, Trabajador))
        self.lienzo.rec = self.escritor is not None
        self.lienzo.poner(img, info)
        self.ult_info = info
        ahora = time.perf_counter()
        if info is not None and self.tabla.isVisible() and ahora - getattr(self, "_t_tabla", 0) > 0.25:
            self._t_tabla = ahora            # la tabla se refresca 4 veces por segundo (no en cada cuadro)
            obj = info["objetivos"]
            self.tabla.setRowCount(len(obj))
            for i, o in enumerate(obj):
                vals = [f"{o['id']:03d}", o["clase"] + (f" · {o['especie']}" if o.get("especie") else ""),
                        "ACTIVO" if o["activo"] else "QUIETO", f"{o['distancia_m']} m" if o.get("distancia_m") else "—"]
                for j, v in enumerate(vals):
                    item = QTableWidgetItem(v)
                    if j == 2:
                        item.setForeground(AMBAR if o["activo"] else ROJO)
                    if o["id"] == info.get("lock"):
                        item.setForeground(VERDE)
                    self.tabla.setItem(i, j, item)
        if self.escritor is not None:
            vista = self.lienzo.render_imagen()
            if vista is not None:
                self.escritor.write(vista)

    def clic_lienzo(self, x, y):
        if isinstance(self.trab, Trabajador) and self.motor and self.motor.usar_lock:
            e = getattr(self.motor, "escala_entrada", 1.0)
            self.trab.clic = (x / e, y / e)

    def fijar_desde_tabla(self, fila, _):
        if not (self.ult_info and isinstance(self.trab, Trabajador) and self.motor and self.motor.usar_lock):
            return
        o = self.ult_info["objetivos"][fila]
        x1, y1, x2, y2 = o["caja"]
        e = getattr(self.motor, "escala_entrada", 1.0)
        self.trab.clic = ((x1 + x2) / 2 / e, (y1 + y2) / 2 / e)

    # ---------- botones ----------
    def pausar(self):
        if isinstance(self.trab, Trabajador):
            self.trab.pausa = self.b_pausa.isChecked()

    def cambiar_lock(self):
        if self.motor:
            self.motor.usar_lock = self.b_lock.isChecked()
        self.estado.setText("Lock activado: haz clic en un objetivo" if self.b_lock.isChecked() else "Lock desactivado")

    def grabar(self):
        if self.b_rec.isChecked() and self.lienzo.img is not None:
            import rastreador as R
            os.makedirs(os.path.join(AQUI, "app_datos", "grabaciones"), exist_ok=True)
            self.ruta_rec = os.path.join(AQUI, "app_datos", "grabaciones", f"pc_{datetime.now():%Y%m%d_%H%M%S}.mp4")
            ancho, alto = self.lienzo.img.width(), self.lienzo.img.height()
            k = max(1.0, 1080 / max(1, min(ancho, alto)))          # grabación en 1080p a 60 fps
            self.escritor = R.EscritorVideo(self.ruta_rec, 60, (int(ancho * k), int(alto * k)))
            self.estado.setText("Grabando…")
        else:
            if self.escritor:
                self.escritor.release()
                self.estado.setText(f"Guardado: {os.path.basename(self.ruta_rec)}")
            self.escritor = None
            self.b_rec.setChecked(False)

    def captura(self):
        img = self.lienzo.render_imagen()
        if img is None:
            return
        d = os.path.join(AQUI, "app_datos", "capturas")
        os.makedirs(d, exist_ok=True)
        ruta = os.path.join(d, f"captura_{datetime.now():%Y%m%d_%H%M%S}.png")
        cv2.imwrite(ruta, img)
        self.estado.setText(f"Captura guardada: {os.path.basename(ruta)}")

    def completa(self):
        if self.isFullScreen():
            self.salir_completa()
        else:
            for w in self.laterales:
                w.hide()
            self.showFullScreen()

    def salir_completa(self):
        if self.isFullScreen():
            self.showNormal()
            for w in self.laterales:
                w.show()

    def closeEvent(self, ev):
        self.analizador.cerrar()
        self.detener()
        self.mosaico.detener()
        for h in list(_RETIRADOS):
            h.wait(2000)
        if self.motor:
            self.motor.cerrar()
        ev.accept()


def main():
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("MR Intelligence")
    app.setStyleSheet(ESTILO)
    v = Ventana()
    v.show()
    if "--youtube" in sys.argv:          # analizar un video o EN VIVO de YouTube (se lee el stream, no se descarga)
        enlace = sys.argv[sys.argv.index("--youtube") + 1]

        def abrir_youtube():
            try:
                import yt_dlp
                with yt_dlp.YoutubeDL({"quiet": True, "format": "best[height<=1080]/best"}) as y:
                    info = y.extract_info(enlace, download=False)
                v.iniciar_local(info["url"], "YouTube · " + (info.get("title") or "en vivo")[:30], en_vivo=False)
            except Exception as e:
                v.estado.setText(f"No pude abrir YouTube: {e}")
        QTimer.singleShot(800, abrir_youtube)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
