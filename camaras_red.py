"""Cámaras Wi-Fi (RTSP / ONVIF) para MR Technology.

La cámara sigue funcionando normal con su app (por ejemplo Steren Home): aquí solo se LEE su video por la red
local, se analiza con nuestro modelo en la PC y:
  - se ve en el monitor de la PC y en la pestaña "Cámaras" de la app MR Technology,
  - graba sola cuando hay algo ACTIVO (y 10 s después),
  - guarda cuadros reales en datos_celular/ para entrenar el modelo con lo que ve tu casa.

La lista vive en app_datos/camaras.json (solo en esta PC; la contraseña la escribe Mau con agregar_camara.py).
"""
import json
import os
import threading
import time

os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")   # RTSP por TCP: sin cuadros rotos
import cv2  # noqa: E402

AQUI = os.path.dirname(os.path.abspath(__file__))
ARCHIVO = os.environ.get("MR_CAMARAS") or os.path.join(AQUI, "app_datos", "camaras.json")
FPS_ANALISIS = 15        # cuadros por segundo que se analizan por cámara (sobra para seguridad)


def leer_lista():
    try:
        return json.load(open(ARCHIVO, encoding="utf-8"))
    except (OSError, ValueError):
        return []


def guardar_lista(lista):
    os.makedirs(os.path.dirname(ARCHIVO), exist_ok=True)
    json.dump(lista, open(ARCHIVO, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def sin_clave(url):
    """La URL sin la contraseña (para mostrar o registrar)."""
    if "@" in url and "://" in url:
        esquema, resto = url.split("://", 1)
        return esquema + "://***@" + resto.split("@", 1)[1]
    return url


class Camara(threading.Thread):
    """Lee una cámara de red en un hilo (siempre el cuadro más nuevo) y lo analiza a FPS_ANALISIS.
    procesar(frame) -> vista se le pasa desde la app (usa el hilo único de la IA)."""

    def __init__(self, nombre, url, procesar, al_cuadro):
        super().__init__(daemon=True, name=f"camara_{nombre}")
        self.nombre, self.url = nombre, url
        self.procesar, self.al_cuadro = procesar, al_cuadro
        self.ultimo, self.t_ultimo = None, 0.0
        self.estado = "conectando"
        self.vivo = True

    def _leer(self, cap):
        archivo = os.path.exists(str(self.url))          # pruebas con un video: a su velocidad real y en bucle
        ritmo = 1.0 / (cap.get(cv2.CAP_PROP_FPS) or 30) if archivo else 0
        while self.vivo:
            ok, f = cap.read()
            if (not ok or f is None) and archivo:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, f = cap.read()
            if not ok or f is None:
                return
            self.ultimo, self.t_ultimo = f, time.time()
            if ritmo:
                time.sleep(ritmo)

    def run(self):
        while self.vivo:
            fuente = int(self.url) if str(self.url).isdigit() else self.url
            cap = cv2.VideoCapture(fuente, cv2.CAP_FFMPEG) if not isinstance(fuente, int) else cv2.VideoCapture(fuente)
            if not cap.isOpened():
                self.estado = "sin conexión (reintentando)"
                time.sleep(5)
                continue
            self.estado = "en vivo"
            lector = threading.Thread(target=self._leer, args=(cap,), daemon=True)
            lector.start()
            usado = None
            while self.vivo and lector.is_alive():
                t0 = time.time()
                f = self.ultimo
                if f is not None and f is not usado:
                    usado = f
                    try:
                        self.al_cuadro(self, f, self.procesar(self, f))
                    except Exception as e:      # un cuadro raro no debe tumbar la cámara
                        self.estado = f"error: {e}"
                time.sleep(max(0.0, 1.0 / FPS_ANALISIS - (time.time() - t0)))
            cap.release()
            if self.vivo:
                self.estado = "se cortó (reconectando)"
                time.sleep(3)

    def detener(self):
        self.vivo = False
