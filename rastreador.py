"""MR Technology con HUD.

Detecta seres vivos y vehículos con su SILUETA exacta, dice si están ACTIVOS (se mueven) o
INACTIVOS (quietos, en rojo), dice qué animal/raza/tipo es, estima distancia y velocidad (≈),
dibuja el rastro de su movimiento y permite fijar (lock) un objetivo y seguirlo.

Uso:
  py -3 rastreador.py                       # webcam 0
  py -3 rastreador.py --fuente video.mp4    # un video
  py -3 rastreador.py --fuente rtsp://...   # cámara IP
  py -3 rastreador.py --fuente video.mp4 --guardar salida.mp4 --sin-ventana --auto-lock

Controles: clic = fijar ese objetivo | TAB = siguiente activo | L = el activo más
cercano al centro | U = soltar | P = pausa | F = pantalla completa / ventana | Q o ESC = salir
"""
import argparse
import csv
import math
import os
import threading
import random
import time
from collections import deque
from datetime import datetime

import cv2
import numpy as np
from ultralytics import YOLO

import hud as H
import detector_mr
import modelos_mr
import nucleo
import reticula as RT
import seguidor_rapido as SR  # ByteTrack con IoU ampliado + compensación de sacudidas

from clases import (ALTURA_TIPICA, CLASES, COCO_A_NUESTRA, IMAGENET_POR_CLASE,
                    MODELO_ESPECIE, MODELO_PROPIO, SERES_VIVOS, nombre_clase)

AQUI = os.path.dirname(os.path.abspath(__file__))

# Colores (BGR): los del HUD
VERDE, CIAN, ROJO, AMBAR, BLANCO, GRIS = H.VERDE, H.CIAN, H.ROJO, H.AMBAR, H.BLANCO, H.GRIS
VLOCK = H.VERDE_LOCK     # el objetivo fijado va en un cuadro verde
AMARILLO = NARANJA = AMBAR
# seguidor: "bytetrack" (el nuestro, por defecto), "botsort", "botsort_reid" u "ocsort" (MR_SEGUIDOR para pruebas)
# v1.9: "mr" = el seguidor en C++ (nucleo/), 40 veces más rápido y con las mismas respuestas; si no está compilado, bytetrack en Python (solo con modelos YOLO)
SEGUIDOR = os.environ.get("MR_SEGUIDOR") or ("mr" if nucleo.disponible() else "bytetrack")
TRACKER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "trackers",
                       {"botsort": "botsort_mr.yaml", "botsort_reid": "botsort_mr_reid.yaml"}.get(SEGUIDOR, "bytetrack_lock.yaml"))
TRACKER = os.environ.get("MR_TRACKER_YAML") or TRACKER
CONF_DETECTOR = 0.10     # las detecciones débiles solo sirven para continuar pistas (ver trackers/)
ADQUISICION_SEG = 0.6    # animación de adquisición del lock
RASTRO_LOCK_SEG = 6.0    # rastro largo del objetivo fijado
MAX_LADO = 1920          # lado máximo con el que trabaja el motor (1080p se queda nítido; 4K baja a 1080p)
FAMILIA_ANIMAL = ("perro", "gato", "animal")
# índice de ImageNet -> (tipo en español, acuerdo mínimo entre votos para decirlo)
TIPO_VEHICULO = {436: ("familiar", 0.5), 468: ("sedán", 0.5), 511: ("convertible", 0.6), 609: ("SUV / jeep", 0.5),
                 627: ("sedán", 0.5), 656: ("minivan", 0.5), 661: ("clásico", 0.7), 717: ("pickup", 0.5),
                 734: ("van", 0.5), 751: ("deportivo", 0.6), 817: ("deportivo", 0.6), 864: ("grúa", 0.7),
                 407: ("ambulancia", 0.75), 555: ("bomberos", 0.75), 569: ("camión de basura", 0.6),
                 654: ("autobús", 0.5), 675: ("mudanza", 0.6), 779: ("autobús escolar", 0.6), 867: ("tráiler", 0.5),
                 665: ("motoneta", 0.5), 670: ("moto", 0.5)}
AJUSTES_SEG = {k: float(os.environ["MR_S_" + k.upper()]) for k in nucleo.PARAM if "MR_S_" + k.upper() in os.environ}      # para pruebas: MR_S_HM=1 ...
VISUAL_MAX_SEG = 2.0     # cuánto puede seguir el lock solo con la imagen (sin detección de YOLO)
VISUAL_MIN_SCORE = 0.62  # parecido mínimo (correlación normalizada) para aceptar la posición visual

CONF_NUEVA_PERSONA = float(os.environ.get("MR_CONFP", 0.50))  # una persona nueva necesita más seguridad (evita plantas/sombras con forma de persona)
CONFIRMAR_N = int(os.environ.get("MR_CONFN", 4))   # cuadros para confirmar una persona nueva (4+ reduce falsos positivos de plantas/sombras)
CONF_NUEVA_PERSONA_NOCHE = 0.40   # de noche la IA está menos segura: se acepta un poco menos
REALCE_NOCHE = False       # medido: aclarar la imagen NO mejoró la detección (63.9 % -> 63.7 %); se deja apagado
UMBRAL_NOCHE = 75          # brillo medio (0-255) por debajo del cual se activa el modo noche
PAD_PERSONA = 0.02         # el cuadro queda del tamaño del objeto (solo un margen mínimo)
UMBRAL_ACTIVO = 0.25     # velocidad / diagonal de la caja por segundo -> ACTIVO
UMBRAL_INACTIVO = 0.10   # por debajo -> INACTIVO (histéresis para que no parpadee)
UMBRAL_CRECE = 0.10      # la caja crece/encoge >10%/s = se acerca o se aleja
UMBRAL_ENERGIA = 6.0     # movimiento interno (piernas, brazos) por encima del fondo
LAG_ENERGIA = 0.2        # comparar la imagen contra la de hace 0.2 s
VENTANA_SEG = 0.6        # cuánto tiempo mirar hacia atrás para medir el movimiento
RASTRO_SEG = 4.0         # largo del rastro
TIEMPO_BUSQUEDA = 3.0    # segundos que el lock busca al objetivo perdido
CONTINUAR_SEG = float(os.environ.get("MR_CONT", 0.25))  # (19 dic: 0.25 s = parpadeos 31->20) la caja sigue por predicción hasta este tiempo si el detector la pierde
CRUCE = os.environ.get("MR_CRUCE", "0") == "1"   # (medido 19 dic: EMPEORA, apagado) congelar tamaño en cruces
CRUCE_TRASLAPE = float(os.environ.get("MR_CRUCE_T", 0.15))   # fracción de la caja tapada por otra para contar como cruce
CRUCE_MEDIDA = float(os.environ.get("MR_CRUCE_M", 0.3))      # cuánto se cree a la detección durante el cruce
CRUCE_SEG = 2.0
CONTINUAR_EDAD = 1.0
CONTINUAR_TAPADO = float(os.environ.get("MR_TAPADO", 0.3))   # (19 dic 22h: 0.8 bajaba MOT16 MOTA ~1.7, cruces casi igual)   # s que sigue la caja de un objeto tapado por otro    # ...solo si la pista ya lleva este tiempo vista y verificada (no sostiene errores nuevos)
EURO_CENTRO = tuple(float(x) for x in os.environ.get("MR_EURO", "4,0.15").split(","))
EURO_TAM = tuple(float(x) for x in os.environ.get("MR_TAM", "0.4,0.02").split(","))
REID_SEG = 3.0          # una pista perdida hasta 3 s se puede re-enganchar por apariencia
REID_UMBRAL = 0.88      # parecido mínimo de huellas para re-enganchar
OLVIDAR_SEG = 10.0       # se borra una pista que no se ve en este tiempo
ESPECIE_CADA = 0.7       # segundos entre clasificaciones de raza/tipo por objetivo
ESPECIES_POR_CUADRO = 3  # máximo de recortes a clasificar por cuadro


GRIS_HUD = (222, 216, 211)   # gris claro de los instrumentos (BGR)
# ---- paleta de entidades (estilo centro de inteligencia): un color por familia ----
FAMILIA = {"persona": "PER", "coche": "VEH", "camion": "VEH", "moto": "VEH", "bicicleta": "VEH",
           "perro": "ANI", "gato": "ANI", "animal": "ANI", "ave": "AIR", "avion": "AIR"}
# estilo de cajas (19 dic): CAJAS_SIMPLES = caja completa sin ficha, azul para personas/animales, amarillo para el resto
# v1.9 (24 dic, pedido de Mau): "mr" = retícula propia (reticula.py), tecnológica pero sin tapar la escena; se aligera sola en multitudes
CAJAS = os.environ.get("MR_CAJAS", "mr")
CAJAS_SIMPLES = CAJAS == "simples"   # (19 dic tarde: Mau pidió regresar a las esquinas)
SERES_VIVOS_CAJA = {"persona", "perro", "gato", "animal", "ave"}
AZUL_VIVOS, AMARILLO_VEH = (240, 144, 76), (38, 183, 240)   # BGR
COLOR_FAMILIA = {"PER": (240, 144, 76), "VEH": (38, 183, 240), "ANI": (103, 164, 50), "AIR": (214, 159, 214),
                 "OBJ": (170, 170, 170)}   # BGR: azul, dorado, verde, violeta


def _traslape(a, b):
    """Qué fracción de la caja a está cubierta por b."""
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    return ix * iy / max(1.0, (a[2] - a[0]) * (a[3] - a[1]))


def familia(clase):
    return FAMILIA.get(clase, "OBJ")


VISTA_SUAVE = os.environ.get("MR_VISTA", "0") == "1"   # (19 dic noche: apagado = cajas básicas; la inercia dejaba la caja atrás de quien corre)
VISTA_ACEL = float(os.environ.get("MR_VISTA_ACEL", 0.45))   # px/cuadro²: tope del temblor de lo dibujado por el motor (0.45 reduce oscilación de 2-4 cuadros)
VISTA_SEGUIR = float(os.environ.get("MR_VISTA_SEG", 0.25))


def _vista(p):
    """Caja que DIBUJA el motor (videos analizados, visor): inercia con tope de aceleración, como la app de PC.
    La velocidad cambia como mucho VISTA_ACEL px por cuadro (eso es el temblor); si la caja se despega más de un 3 %
    del tamaño del objeto, se le permite corregir más rápido. No toca la caja del tracker (info/seguimiento)."""
    import numpy as _np
    obj = _np.asarray(p.caja_suave or p.caja, float)
    d = getattr(p, "_vd", None)
    if d is None or _np.abs(obj - d).max() > 0.8 * max(obj[2] - obj[0], obj[3] - obj[1], 1.0):   # nuevo / brinco real
        p._vd, p._vdv, p._vprev, p._verr = obj.copy(), _np.zeros(4), obj.copy(), _np.zeros(4)
        p.caja_vista = tuple(obj)
        return
    v = obj - p._vprev
    p._vprev = obj.copy()
    p._vvel = 0.6 * getattr(p, "_vvel", v) + 0.4 * v
    lado = max(obj[2] - obj[0], obj[3] - obj[1], 1.0)
    err = obj - d
    p._verr = 0.75 * getattr(p, "_verr", err) + 0.25 * err          # despegue SOSTENIDO (el ruido se promedia)
    quiere = p._vvel + VISTA_SEGUIR * p._verr
    tope = VISTA_ACEL * _np.maximum(1.0, (_np.abs(p._verr) / (0.04 * lado)) ** 2)
    p._vdv = p._vdv + _np.clip(quiere - p._vdv, -tope, tope)
    p._vd = d + p._vdv
    p.caja_vista = tuple(p._vd)


def caja_dibujo(p):
    """Caja para dibujar: las personas un poco más grandes (PAD_PERSONA) para ver bien dónde están."""
    x1, y1, x2, y2 = getattr(p, "caja_vista", None) or p.caja_suave or p.caja
    if p.clase != "persona":
        return (x1, y1, x2, y2)
    px, py = (x2 - x1) * PAD_PERSONA, (y2 - y1) * PAD_PERSONA * 0.6
    return (x1 - px, y1 - py, x2 + px, y2 + py)


def quitar_partes(detecciones):
    """Quita detecciones de 'persona' que en realidad son un brazo, una pierna o una mano de otra
    persona: cajas chicas que caen casi completas dentro de otra persona mucho más grande.
    detecciones = [(tid, nombre, caja, silueta, conf)]."""
    personas = [d for d in detecciones if d[1] == "persona"]
    if len(personas) < 2:
        return detecciones
    fuera = set()
    for i, (_, _, a, _, ca) in enumerate(personas):
        aw, ah = a[2] - a[0], a[3] - a[1]
        area_a = max(1.0, aw * ah)
        for j, (_, _, b, _, cb) in enumerate(personas):
            if i == j:
                continue
            bw, bh = b[2] - b[0], b[3] - b[1]
            area_b = bw * bh
            if area_b < area_a * 3.0:          # la otra debe ser mucho más grande
                continue
            ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
            iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
            dentro = ix * iy / area_a          # qué parte de la chica cae dentro de la grande
            # solo si además es una detección floja: una persona real detrás de otra suele tener confianza
            # alta y NO se debe quitar (antes a veces juntaba a dos personas en una)
            if dentro >= 0.85 and ah < 0.65 * bh and ca < 0.6 and ca <= cb - 0.1:
                fuera.add(id(personas[i]))
                break
    return [d for d in detecciones if id(d) not in fuera]


def _mover(A, x, y):
    return A[0, 0] * x + A[0, 1] * y + A[0, 2], A[1, 0] * x + A[1, 1] * y + A[1, 2]


def _mover_caja(A, z, c):
    x, y = _mover(A, (c[0] + c[2]) / 2, (c[1] + c[3]) / 2)
    mw, mh = (c[2] - c[0]) * z / 2, (c[3] - c[1]) * z / 2
    return (x - mw, y - mh, x + mw, y + mh)


def _pendiente_segura(hist):
    """Velocidad (pendiente por mínimos cuadrados) solo si es mayor que su propio ruido; si no, 0."""
    a = np.asarray(hist, float)
    x, y = a[:, 0] - a[:, 0].mean(), a[:, 1] - a[:, 1].mean()
    sx = float(x @ x)
    if sx < 1e-9:
        return 0.0
    m = float(x @ y) / sx
    err = math.sqrt(max(0.0, float(((y - m * x) ** 2).sum())) / max(1, len(a) - 2) / sx)
    return m if abs(m) > 3 * err else 0.0


class Pista:
    def __init__(self, tid, clase):
        self.id = tid
        self.clase = clase
        self.puntos = deque()          # (t, x_mundo, y_mundo, alto_caja)
        self.caja = None
        self.silueta = None            # polígono Nx2 en píxeles
        self.activo = False
        self.velocidad = (0.0, 0.0)    # px/s en coordenadas de mundo
        self.rel = 0.0
        self.crece = 0.0
        self.energia = 0.0
        self.visto = 0.0
        self.nacio = 0.0               # cuándo se vio por primera vez
        self.ya_activo_alguna_vez = False
        self._cambio_desde = None
        self.n_det = 0                 # cuántas veces la detectó YOLO
        self.conf_media = 0.0          # confianza promedio (suavizada)
        self.anunciada = False         # ya se mostró / registró como "aparece"
        # quieto: casi sin moverse (sin temblor); en movimiento: beta alta = sigue al objeto sin retraso
        self.f_caja = H.FiltroEuro(0.35 if clase in ("coche", "camion", "moto") else 0.5, 0.03)
        self.f_centro = H.FiltroEuro(*EURO_CENTRO)  # centro: pegado al objeto, casi sin retraso
        self.f_tam = H.FiltroEuro(*EURO_TAM)       # tamaño: estable, no "respira"
        self.caja_suave = None
        self.votos = {}                # índice ImageNet -> suma de probabilidad
        self.n_votos = 0
        self.ult_especie = -1e9
        self.intentos_especie = 0
        self.distancia = None          # metros (≈)
        self.kmh = None                # km/h (≈)
        self._dist_hist = deque()      # (t, distancia) para la velocidad de acercamiento
        self.conf = 0.0
        self.f_mira = H.FiltroEuro(1.2, 0.015)   # punto de mira suavizado
        self.f_gate = H.FiltroEuro(1.0, 0.012)   # compuerta suavizada
        self.mira = None               # (x, y) en pantalla
        self.gate = None               # (x1, y1, x2, y2) en pantalla
        self.rastro_mira = deque()     # (t, x_mundo, y_mundo) del punto de mira
        self.firma = None              # histograma de color para re-enganchar
        self.f_rastro = H.FiltroEuro(0.5, 0.003)  # el recorrido se suaviza más que la mira
        self.ult_firma = -1e9
        self.plantilla = None          # (gris reducido, escala, ancho, alto) para el seguimiento visual
        self.cara_id = None            # CARA-0003 si se le vio la cara
        self.cara_nombre = ""
        self.ult_cara = -1e9
        self.visual = False            # la última posición vino de la imagen, no de YOLO
        self.votos_clase = {}
        self.off = [0.0, 0.0]          # cuánto ha movido la cámara a ESTE objeto (px); con giro o zoom no es igual en toda la imagen
        self.esc = 1.0                 # zoom acumulado de la cámara desde que apareció

    def votar_clase(self, clase, conf):
        """v1.8: el tipo se decide por votos (confianza acumulada que se va olvidando). Antes se quedaba para siempre el de
        la primera detección: un coche visto de lejos como 'camión' nunca se corregía."""
        for k in self.votos_clase:
            self.votos_clase[k] *= 0.97
        self.votos_clase[clase] = self.votos_clase.get(clase, 0.0) + conf
        mejor = max(self.votos_clase, key=self.votos_clase.get)
        if mejor != self.clase and self.votos_clase[mejor] > 1.5 * self.votos_clase.get(self.clase, 0.0) + 0.5:
            if familia(mejor) != familia(self.clase):
                self.verif, self.v_intentos, self.v_votos = None, 0, 0       # otra familia: que la IA grande lo confirme
            self.clase = mejor
            self.votos, self.n_votos, self.distancia = {}, 0, None
            self._dist_hist.clear()

    def mover_camara(self, A):
        """Corre todo lo que se dibuja o se predice con el movimiento de la cámara (giro + zoom + traslación) medido en el
        lugar del objeto. Antes se usaba la traslación de la esquina (0, 0) para todos: al girar o hacer zoom (dron,
        celular en la mano) las cajas se despegaban y los coches estacionados salían como ACTIVOS."""
        if A is None or self.caja is None:
            return
        z = math.sqrt(abs(A[0, 0] * A[1, 1] - A[0, 1] * A[1, 0])) or 1.0
        cx, cy = self.centro()
        nx, ny = _mover(A, cx, cy)
        self.off = [self.off[0] + nx - cx, self.off[1] + ny - cy]
        self.esc *= z
        self.caja = _mover_caja(A, z, self.caja)
        if self.caja_suave is not None:
            self.caja_suave = _mover_caja(A, z, self.caja_suave)
        for f in (self.f_mira, self.f_gate):       # la mira y la compuerta del lock van en px de pantalla
            if f.x is not None:
                f.x = f.x + np.resize((nx - cx, ny - cy), f.x.shape)

    def actualizar(self, t, caja, offset, energia=None, silueta=None, conf=None):
        x1, y1, x2, y2 = [float(v) for v in caja]
        if not all(math.isfinite(v) for v in (x1, y1, x2, y2)):
            return
        if x2 < x1:
            x1, x2 = x2, x1
        if y2 < y1:
            y1, y2 = y2, y1
        if energia is not None and math.isfinite(energia):
            self.energia = 0.7 * self.energia + 0.3 * energia
        self.caja = (x1, y1, x2, y2)
        self.silueta = silueta
        self.visto = t
        if conf is not None and math.isfinite(conf):
            self.conf = float(conf)
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        self.puntos.append((t, cx - offset[0], cy - offset[1], (y2 - y1) / self.esc))
        while self.puntos and t - self.puntos[0][0] > RASTRO_SEG:
            self.puntos.popleft()
        self._medir(t)

    def _medir(self, t):
        recientes = [p for p in self.puntos if t - p[0] <= VENTANA_SEG]
        if len(recientes) < 3:
            return
        dt = recientes[-1][0] - recientes[0][0]
        if dt <= 1e-6:
            return
        vx = (recientes[-1][1] - recientes[0][1]) / dt
        vy = (recientes[-1][2] - recientes[0][2]) / dt
        self.velocidad = (vx, vy)
        x1, y1, x2, y2 = self.caja
        diag = max(20.0, math.hypot(x2 - x1, y2 - y1))
        self.rel = math.hypot(vx, vy) / diag
        self.crece = abs(math.log(max(1.0, recientes[-1][3]) / max(1.0, recientes[0][3]))) / dt
        vehiculo = self.clase in ("coche", "camion", "moto", "avion")
        # un vehículo estacionado "tiembla" con la cámara del celular y por los reflejos: para él solo cuenta
        # el desplazamiento real (no la energía interna) y con un umbral más alto
        if vehiculo:
            mueve = self.rel > UMBRAL_ACTIVO * 1.6 or self.crece > UMBRAL_CRECE * 2
            quieto = self.rel < UMBRAL_INACTIVO * 1.5 and self.crece < UMBRAL_CRECE
        else:
            mueve = self.rel > UMBRAL_ACTIVO or self.energia > UMBRAL_ENERGIA or self.crece > UMBRAL_CRECE
            quieto = (self.rel < UMBRAL_INACTIVO and self.energia < UMBRAL_ENERGIA * 0.6
                      and self.crece < UMBRAL_CRECE * 0.5)
        # cambiar de estado solo si la condición se mantiene 0.4 s (antes un coche estacionado
        # parpadeaba ACTIVO/INACTIVO varias veces por segundo con el ruido de la cámara del celular)
        quiere = (not quieto) if self.activo else mueve
        if quiere != self.activo:
            if self._cambio_desde is None:
                self._cambio_desde = t
            elif t - self._cambio_desde >= (1.0 if vehiculo else 0.4):
                self.activo = quiere
                self._cambio_desde = None
        else:
            self._cambio_desde = None

    def centro(self):
        x1, y1, x2, y2 = self.caja
        return (x1 + x2) / 2, (y1 + y2) / 2

    def estimar_medidas(self, foco_px, t=None):
        """Distancia y velocidad aproximadas usando la altura típica de la clase."""
        alto_real = ALTURA_TIPICA.get(self.clase)
        alto_px = self.caja[3] - self.caja[1]
        if not alto_real or alto_px < 8:
            self.distancia = self.kmh = None
            return
        m_por_px = alto_real / alto_px
        d = alto_real * foco_px / alto_px
        lateral = math.hypot(*self.velocidad) * m_por_px          # m/s de lado
        radial = 0.0                                               # m/s acercándose o alejándose
        if t is not None and math.isfinite(d):
            self._dist_hist.append((t, d * self.esc))      # sin el zoom de la cámara: solo lo que se acerca el objeto
            while self._dist_hist and t - self._dist_hist[0][0] > 1.0:
                self._dist_hist.popleft()
            if len(self._dist_hist) >= 5 and t - self._dist_hist[0][0] > 0.3:
                radial = _pendiente_segura(self._dist_hist) / self.esc
        # v1.8: INACTIVO = 0 km/h (antes un coche estacionado lejano marcaba 10-50 km/h por el temblor de su caja)
        v = math.hypot(lateral, radial) * 3.6 if self.activo else 0.0
        self.distancia = d if self.distancia is None else 0.8 * self.distancia + 0.2 * d
        self.kmh = v if self.kmh is None else 0.8 * self.kmh + 0.2 * v

    def especie(self, nombres):
        if self.n_votos < 2 or not self.votos:
            return None
        total = sum(self.votos.values())
        idx, val = max(self.votos.items(), key=lambda kv: kv[1])
        if total <= 0 or val / total < 0.30:
            return None
        if self.clase in ("coche", "camion", "moto"):
            # el clasificador de ImageNet confunde mucho los tipos de coche de lejos ("ambulance", "limousine"):
            # pedir más votos y más acuerdo, y decirlo en español con tipos generales
            nombre, minimo = TIPO_VEHICULO.get(idx, (None, 1.0))
            if nombre is None or self.n_votos < 4 or val / total < minimo:
                return None
            return nombre
        return nombres[idx].replace("_", " ")


import threading as _threading
_CANDADO_VERIF = _threading.Lock()
_VERIF = [None, None]
# v1.8: la segunda opinión solo se pide en objetos grandes y dudosos. El verificador no conoce tomas aéreas y escondía más de la
# mitad de lo que el detector sí veía: dron encuentra 25.9 % -> 59.8 % (MOTA 25.1 -> 55.4), personas MOTA 49.5 -> 51.8.
VERIF_CONF = float(os.environ.get("MR_VERIF_CONF", 0.55))
VERIF_MIN_PX = float(os.environ.get("MR_VERIF_MIN", 64))


def _verificador_compartido():
    """YOLO11x del verificador, cargado UNA vez para todas las fuentes (antes cada cámara cargaba el suyo)."""
    with _CANDADO_VERIF:
        if _VERIF[0] is None:
            ruta = os.path.join(AQUI, "modelos", os.environ.get("MR_VERIFICADOR", "yolo11x_640.engine"))
            if not os.path.exists(ruta):
                return None, None
            _VERIF[0] = YOLO(ruta, task="detect")
            _VERIF[1] = dict(_VERIF[0].names)
        return _VERIF[0], _VERIF[1]


CABEZA = os.environ.get("MR_CABEZA", "0") == "1"   # (19 dic noche: Mau pidió QUITAR el punto rojo; satura y fija peor) punto pegado a la cabeza (modelo de pose: nariz/ojos/orejas)
CABEZA_DEF = (0.5, 0.08)                              # si no se ve la cara: arriba al centro del cuadro (medido en CrowdHuman)
_POSE = [None]
_CANDADO_POSE = threading.Lock()


def _pose_compartido():
    """YOLO11s-pose (TensorRT si existe), cargado UNA vez para todas las fuentes. None si no hay modelo."""
    with _CANDADO_POSE:
        if _POSE[0] is None:
            for nombre, tarea in (("yolo11s-pose_640.engine", "pose"), ("yolo11s-pose.pt", "pose")):
                ruta = os.path.join(AQUI, "modelos", nombre)
                if os.path.exists(ruta):
                    _POSE[0] = YOLO(ruta, task=tarea)
                    break
            else:
                _POSE[0] = False
        return _POSE[0] or None


_PRECARGADOS = {}
_CANDADO_PRE = threading.Lock()


def _tomar_precargado(ruta):
    """Un modelo ya cargado y calentado por precargar() (se entrega una sola vez: cada motor tiene el suyo)."""
    with _CANDADO_PRE:
        return _PRECARGADOS.pop(os.path.abspath(ruta), None)


def precargar(rutas, especies=True):
    """Carga y calienta (TensorRT tarda en su primera inferencia) los modelos ANTES de que el usuario abra un video:
    los del detector, el de especies, el verificador y la pose. Así el primer video arranca al instante."""
    negro = np.zeros((720, 1280, 3), np.uint8)
    lista = list(rutas) + ([MODELO_ESPECIE] if especies else [])
    for ruta in lista:
        if not ruta or not os.path.exists(ruta):
            continue
        clave = os.path.abspath(ruta)
        with _CANDADO_PRE:
            if clave in _PRECARGADOS:
                continue
        try:
            m = detector_mr.abrir(ruta)
            m.predict(negro, imgsz=224 if ruta == MODELO_ESPECIE else (640 if "640" in ruta else 1280), verbose=False)
            with _CANDADO_PRE:
                _PRECARGADOS[clave] = m
        except Exception:
            pass
    for f in ((_verificador_compartido, _pose_compartido) if CABEZA else (_verificador_compartido,)):
        try:
            r = f()
            m = r[0] if isinstance(r, tuple) else r
            if m is not None:
                m.predict(negro, imgsz=640, verbose=False)
        except Exception:
            pass


def _cabeza_rel(kp, caja):
    """Centro de la cabeza (promedio de nariz, ojos y orejas visibles) relativo al cuadro: (u, v) en 0..1."""
    v = kp[:5][kp[:5, 2] > 0.5]
    if len(v) == 0:
        return None
    x1, y1, x2, y2 = caja
    w, h = max(1.0, x2 - x1), max(1.0, y2 - y1)
    u, vv = (float(v[:, 0].mean()) - x1) / w, (float(v[:, 1].mean()) - y1) / h
    if not (-0.1 <= u <= 1.1 and -0.1 <= vv <= 0.6):
        return None
    return (min(1.0, max(0.0, u)), min(1.0, max(0.0, vv)))


class CompensadorCamara:
    """Mide el movimiento de la cámara (para no confundirlo con movimiento real) y la
    diferencia de imagen ya compensada (para notar piernas y brazos que se mueven)."""

    def __init__(self, lado=480, lag=5):
        self.lado = lado          # el análisis de cámara se hace a este tamaño (más rápido)
        self.escala = None
        self.prev = None
        self.historial = deque(maxlen=max(1, lag))
        self.offset = [0.0, 0.0]
        self.afin = None
        self.dif = None
        self.fondo = 0.0

    @staticmethod
    def _afin(a, b, mascara):
        pts = cv2.goodFeaturesToTrack(a, 160, 0.01, 10, mask=mascara)
        if pts is None or len(pts) < 10:
            return None
        nxt, st, _ = cv2.calcOpticalFlowPyrLK(a, b, pts, None, winSize=(15, 15), maxLevel=3)
        if nxt is None:
            return None
        ok = st.ravel() == 1
        if ok.sum() < 10:
            return None
        m, inl = cv2.estimateAffinePartial2D(pts[ok], nxt[ok], method=cv2.RANSAC, ransacReprojThreshold=2.0)
        if m is None or inl is None or int(inl.sum()) < max(12, 0.4 * ok.sum()):
            return None   # pocos puntos de fondo coinciden: mejor no mover (evita que el rastro se desvíe)
        return m

    def actualizar(self, frame, cajas):
        escala = min(1.0, self.lado / max(frame.shape[:2]))
        if escala != self.escala:   # primera vez o cambió la resolución
            self.escala, self.prev, self.dif = escala, None, None
            self.historial.clear()
        gris = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)     # gris primero: reducir 1 canal es 3x más rápido
        gris = cv2.resize(gris, None, fx=self.escala, fy=self.escala, interpolation=cv2.INTER_AREA)
        self.n = getattr(self, "n", 0) + 1
        if self.prev is not None and self.prev.shape != gris.shape:  # cambió la resolución
            self.prev, self.dif = None, None
            self.historial.clear()
        mascara = np.full(gris.shape, 255, np.uint8)
        for x1, y1, x2, y2 in cajas:   # mirar solo el fondo, no los objetos
            cv2.rectangle(mascara, (int(x1 * self.escala), int(y1 * self.escala)),
                          (int(x2 * self.escala), int(y2 * self.escala)), 0, -1)
        self.afin = None
        if self.prev is not None:
            m = self._afin(self.prev, gris, mascara)
            if m is not None:
                a = m.copy()
                a[:, 2] /= self.escala                       # movimiento completo (giro + zoom + traslación)
                self.afin = a
                self.offset[0] += m[0, 2] / self.escala
                self.offset[1] += m[1, 2] / self.escala
            if len(self.historial) == self.historial.maxlen and (self.n % 2 == 0 or self.dif is None):
                # el movimiento interno (piernas, brazos) se mide cada 2 cuadros: sobra y ahorra tiempo
                viejo = self.historial[0]
                m2 = self._afin(viejo, gris, mascara)
                if m2 is not None:
                    alineado = cv2.warpAffine(viejo, m2, (gris.shape[1], gris.shape[0]),
                                              borderMode=cv2.BORDER_REPLICATE)
                    self.dif = cv2.absdiff(cv2.GaussianBlur(gris, (5, 5), 0), cv2.GaussianBlur(alineado, (5, 5), 0))
                    fondo = self.dif[mascara > 0]
                    self.fondo = float(np.median(fondo)) if fondo.size else 0.0
        self.prev = gris
        self.historial.append(gris)
        return tuple(self.offset)

    def energia(self, caja):
        if self.dif is None:
            return None
        x1, y1, x2, y2 = [int(v * self.escala) for v in caja]
        zona = self.dif[max(0, y1):max(0, y2), max(0, x1):max(0, x2)]
        if zona.size < 16:
            return None
        return max(0.0, float(np.percentile(zona, 75)) - self.fondo)


class Registro:
    def __init__(self, carpeta):
        os.makedirs(os.path.join(carpeta, "capturas"), exist_ok=True)
        self.carpeta, self.f = carpeta, None
        self._abrir(datetime.now().date())

    def _abrir(self, dia):
        """Un archivo por día. evento() vuelve a llamar aquí si el programa sigue abierto después de medianoche."""
        nombre = os.path.join(self.carpeta, f"eventos_{dia:%Y-%m-%d}.csv")
        if os.path.exists(nombre):   # archivo con formato viejo: se aparta para no mezclar columnas
            with open(nombre, encoding="utf-8") as f:
                viejo = "especie" not in f.readline()
            if viejo:
                try:
                    os.replace(nombre, nombre[:-4] + f"_viejo_{datetime.now():%H%M%S}.csv")
                except OSError:   # otro programa lo tiene abierto: usar otro nombre
                    nombre = nombre[:-4] + "_v2.csv"
        nuevo = not os.path.exists(nombre)
        f = open(nombre, "a", newline="", encoding="utf-8")
        if self.f:
            self.f.close()
        self.f, self.w, self.dia = f, csv.writer(f), dia
        if nuevo:
            self.w.writerow(["hora", "id", "clase", "especie", "evento", "x", "y", "distancia_m"])
            f.flush()      # si no, el motor siguiente ve el archivo vacío, cree que es del formato viejo y escribe aparte

    def evento(self, pista, evento, especie=None, frame=None):
        ahora = datetime.now()
        if ahora.date() != self.dia:
            try:
                self._abrir(ahora.date())
            except OSError:      # otro programa tiene bloqueado el de hoy: se sigue en el anterior y se reintenta en el próximo evento
                pass
        cx, cy = pista.centro()
        d = f"{pista.distancia:.1f}" if pista.distancia else ""
        self.w.writerow([ahora.isoformat(timespec="seconds"), pista.id, pista.clase, especie or "",
                         evento, int(cx), int(cy), d])
        self.f.flush()
        if frame is not None:
            x1, y1, x2, y2 = [int(v) for v in pista.caja]
            recorte = frame[max(0, y1):max(0, y2), max(0, x1):max(0, x2)]
            if recorte.size:
                cv2.imwrite(os.path.join(self.carpeta, "capturas",
                                         f"{datetime.now():%Y%m%d_%H%M%S}_{pista.clase}_{pista.id}.jpg"), recorte)

    def cerrar(self):
        self.f.close()


# ---------------- motor ----------------

class Motor:
    """Procesa cuadro por cuadro. Lo usan la ventana de la PC, la app del celular y las pruebas."""

    def __init__(self, modelo=None, conf=0.35, fps=30.0, especies=True, fov=65.0,
                 auto_lock=False, registro=True, dispositivo=None, caras=False):
        self.caras = None
        if caras:
            try:
                import caras as _caras   # base de caras local (seguridad de la casa)
                self.caras = _caras.base()
            except Exception as e:       # sin los modelos de caras el rastreador sigue funcionando
                print(f"(caras desactivadas: {e})")
        ruta_propio = os.path.join(AQUI, MODELO_PROPIO)
        ruta, tam = (modelo, None) if modelo else ((ruta_propio, None) if os.path.exists(ruta_propio) else modelos_mr.modelo("preciso"))
        self.ruta_modelo = ruta
        if detector_mr.es_mio(ruta) and (SEGUIDOR != "mr" or not nucleo.disponible()):   # D-FINE no trae .track(): fallaría en cada cuadro
            raise RuntimeError(f"{os.path.basename(ruta)} solo funciona con el seguidor en C++. " + (
                f"Quita MR_SEGUIDOR={SEGUIDOR} o usa un modelo YOLO." if nucleo.disponible() else
                "Falta compilar el núcleo: py -3 nucleo/compilar.py (en Mac o Linux, python3; antes, pip install ziglang)."))
        self.modelo = _tomar_precargado(ruta) or detector_mr.abrir(ruta)
        self.nombres = dict(self.modelo.names)   # copia: .names se recalcula en cada acceso (lento)
        self.es_propio = list(self.nombres.values()) == CLASES
        self.filtro = None if self.es_propio else sorted(COCO_A_NUESTRA)
        self.usar_reid = True       # (medido en MOT16: sin mejora; listo para activarse) re-enganche por apariencia (StrongSORT / AIC2018 / CMU): menos cambios de ID
        self.cls = None
        if especies:
            try:
                self.cls = _tomar_precargado(MODELO_ESPECIE) or YOLO(MODELO_ESPECIE)
            except Exception as e:   # no está y no hay internet para bajarlo: se sigue sin raza/tipo y sin huellas (usan el mismo archivo)
                print(f"(sin {MODELO_ESPECIE}: no se dirá la raza ni el tipo, ni se re-enganchará por apariencia: {e})")
                self.usar_reid = False
        self.nombres_cls = dict(self.cls.names) if self.cls else {}
        self.conf, self.fov, self.auto_lock = conf, fov, auto_lock
        self.dispositivo = dispositivo
        self.comp = CompensadorCamara(lag=max(1, round(fps * LAG_ENERGIA)))
        self.reg = Registro(os.path.join(AQUI, "registros")) if registro else None
        self.pistas = {}
        self.lock = None
        self.t_lock = 0.0
        self.perdido_desde = None
        self.fps, self._ult = 0.0, None
        self.escala_entrada = 1.0
        self.linea = None            # (x1, y1, x2, y2) en px del cuadro: línea de conteo de flujo (None = apagada)
        self.conteo = {"ab": 0, "ba": 0, "PER": 0, "VEH": 0, "ANI": 0, "OTR": 0}
        self._huellas = None
        self._seg = None
        self._alias = {}             # id del seguidor -> id de la pista que continúa
        self.verificar = True        # segunda opinión de YOLO11x (IA local más grande) antes de mostrar un objetivo nuevo
        self._verif = None
        self.usar_lock = False       # lock APAGADO por defecto en todo (pedido de Mau); se activa si se quiere
        self.hud_limpio = False      # True = sin bloque de estado ni ayuda (lo usa la app/monitor)
        self.alto_hud = 0            # >0: dibujar instrumentos sobre la imagen escalada a este alto mínimo (1080 = nítido)
        self._t_prev = None
        # None = automático: 960 en video grande (ve más objetivos chicos), 640 en chico. Un .engine es de tamaño fijo.
        self.imgsz = tam or (modelos_mr.tam(ruta) if ruta.endswith(".engine") else None)
        # v1.8, tomas de dron o cámaras muy lejanas: el cuadro se analiza en pedazos a tamaño real (idea de SAHI, licencia MIT)
        # y luego se juntan. Ve objetos mucho más chicos; cuesta una pasada de la IA por pedazo. 0 = apagado.
        # Medido con la v1.8 en VisDrone: entera 0.555, pedazos de 1280 0.524 (peor), de 960 0.564: casi no gana, por eso va apagado.
        self.mosaico = int(os.environ.get("MR_MOSAICO", 0))
        try:   # media precisión en la tarjeta de video: casi el doble de rápido, misma precisión
            import torch
            self.medio = bool(torch.cuda.is_available()) and dispositivo in (None, 0, "0", "cuda", "cuda:0")
        except Exception:
            self.medio = False

    def reiniciar(self):
        """Deja el motor listo para otra fuente (otro video u otra cámara) sin volver a cargar la IA."""
        self.pistas, self.lock, self.perdido_desde, self._alias = {}, None, None, {}
        self._t_prev, self._cajas_prev, self._oc, self._seg = None, [], None, None
        self.comp = CompensadorCamara(lag=self.comp.historial.maxlen)      # antes se comparaba con el último cuadro del video anterior
        self.poner_linea(self.linea)
        for x in ("brillo", "noche"):
            self.__dict__.pop(x, None)
        pred = getattr(self.modelo, "predictor", None)
        if pred is not None:
            pred.trackers = []

    def _evento(self, p, evento, frame=None):
        if self.reg:
            self.reg.evento(p, evento, p.especie(self.nombres_cls) if self.cls else None, frame)

    def especie_de(self, p):
        return p.especie(self.nombres_cls) if self.cls else None

    def _clasificar(self, frame, visibles, t):
        if self.cls is None:
            return
        cands = [p for p in visibles if p.clase in IMAGENET_POR_CLASE and t - p.ult_especie >= ESPECIE_CADA
                 and min(p.caja[2] - p.caja[0], p.caja[3] - p.caja[1]) >= 40]
        cands.sort(key=lambda p: (p.id != self.lock, p.ult_especie))
        cands = cands[:ESPECIES_POR_CUADRO]
        if not cands:
            return
        h, w = frame.shape[:2]
        recortes = []
        for p in cands:
            x1, y1, x2, y2 = p.caja
            mx, my = (x2 - x1) * 0.1, (y2 - y1) * 0.1
            recortes.append(frame[int(max(0, y1 - my)):int(min(h, y2 + my)), int(max(0, x1 - mx)):int(min(w, x2 + mx))])
        res = self.cls.predict(recortes, verbose=False, device=self.dispositivo, quantize=(16 if self.medio else None))
        for p, r in zip(cands, res):
            probs = r.probs.data.cpu().numpy()
            ids = IMAGENET_POR_CLASE[p.clase]
            if p.clase == "animal" and probs[ids].sum() < 0.15:   # solo "animal" genérico busca en todas las familias
                # YOLO a veces duda entre perro y animal: solo si no se parece a su propia familia,
                # buscar en las tres (antes un perro salía como "hog")
                ids = sorted({i for c in FAMILIA_ANIMAL for i in IMAGENET_POR_CLASE.get(c, [])})
            sub = probs[ids]
            if sub.sum() > 0.05:   # el clasificador cree que sí es de esa familia
                for i in np.argsort(sub)[-3:]:
                    p.votos[ids[i]] = p.votos.get(ids[i], 0.0) + float(sub[i])
                p.n_votos += 1
            p.ult_especie = t
            p.intentos_especie += 1

    def _realce_noche(self, frame):
        """Si la escena está oscura, devuelve una copia aclarada (gamma + contraste local CLAHE en la luminancia)
        para que YOLO vea a las personas y coches en sombras. Se decide con el brillo medio (suavizado)."""
        peq = cv2.resize(frame, (64, 36), interpolation=cv2.INTER_AREA)
        brillo = float(cv2.cvtColor(peq, cv2.COLOR_BGR2GRAY).mean())
        self.brillo = brillo if not hasattr(self, "brillo") else 0.9 * self.brillo + 0.1 * brillo
        self.noche = self.brillo < UMBRAL_NOCHE
        if not self.noche or not REALCE_NOCHE:
            return frame
        if getattr(self, "_clahe", None) is None:
            self._clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
        g = max(0.45, min(0.85, self.brillo / 110))          # más oscuro = más aclarado
        if getattr(self, "_lut_g", None) != round(g, 2):
            self._lut_g = round(g, 2)
            self._lut = (np.power(np.arange(256) / 255.0, self._lut_g) * 255).astype(np.uint8)
        lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
        lab[..., 0] = self._clahe.apply(cv2.LUT(lab[..., 0], self._lut))
        return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)

    def _confirmada(self, p, t):
        """¿Ya es seguro que es real? Personas: vistas en 4+ cuadros con confianza media >= 0.45
        (o muy seguras desde el inicio). Una 'persona' que nunca se mueve y con confianza floja después de
        5 s se oculta: suele ser una planta, un poste o una sombra con forma de persona."""
        if p.id == self.lock:
            return True
        if p.clase != "persona":
            return p.n_det >= 2 or p.conf_media >= 0.6
        if p.conf_media >= 0.7:
            return True
        if p.n_det < CONFIRMAR_N or p.conf_media < 0.45:
            return False
        if not p.ya_activo_alguna_vez and p.conf_media < 0.55 and p.puntos and t - p.puntos[0][0] > 5.0:
            return False
        return True

    def _reenganchar(self, frame, detecciones, t, offset):
        """Une una pista NUEVA del seguidor con una pista que se perdió hace poco si está donde debería estar
        y se parece (huella de apariencia). Además actualiza la huella (EMA) de las pistas visibles."""
        if self._huellas is None:
            try:
                import reid as _reid
                h = _reid.compartido()
                h.calcular(frame, [(0, 0, 32, 32)])      # aquí se carga la red: si falta, se sabe ahora y no en cada cuadro
                self._huellas, self._parecido = h, _reid.parecido
            except Exception as e:
                # sin la red (yolo11m-cls.pt) o sin reid.py: se sigue sin re-enganche por apariencia
                print(f"(re-enganche por apariencia apagado: {e})")
                self.usar_reid = False
                return detecciones
        h, w = frame.shape[:2]
        out, usados = [], set()
        nuevas = []
        for d in detecciones:
            tid = self._alias.get(d[0], d[0])
            if tid in usados:                   # el seguidor recuperó la pista vieja: el alias ya no hace falta
                self._alias.pop(d[0], None)
                tid = d[0]
            usados.add(tid)
            out.append((tid,) + tuple(d[1:]))
            if tid not in self.pistas and d[0] not in self._alias:
                nuevas.append(len(out) - 1)
        perdidas = [p for p in self.pistas.values() if p.id not in usados and getattr(p, "huella", None) is not None
                    and 0 < t - p.visto <= REID_SEG and p.caja is not None]
        if nuevas and perdidas:
            cajas = [out[i][2] for i in nuevas]
            hs = self._huellas.calcular(frame, cajas)
            pares = []
            for i, hv in zip(nuevas, hs):
                c = out[i][2]
                cw, ch = c[2] - c[0], c[3] - c[1]
                cx, cy = (c[0] + c[2]) / 2, (c[1] + c[3]) / 2
                for p in perdidas:
                    if familia(p.clase) != familia(out[i][1]):
                        continue
                    pw, ph = p.caja[2] - p.caja[0], p.caja[3] - p.caja[1]
                    if not (0.6 < (cw * ch) / max(1.0, pw * ph) < 1.7):
                        continue
                    espera = t - p.visto
                    px, py = self._prediccion(p, espera, p.off, p.id == self.lock)
                    if math.hypot(cx - px, cy - py) > max(pw, ph) * (0.7 + 1.5 * espera):
                        continue
                    sim = self._parecido(hv, p.huella)
                    if sim >= REID_UMBRAL:
                        pares.append((sim, i, p.id))
            for sim, i, pid in sorted(pares, reverse=True):
                if pid in usados or out[i][0] in self.pistas:
                    continue
                viejo = out[i][0]
                self._alias[viejo] = pid
                usados.add(pid)
                out[i] = (pid,) + tuple(out[i][1:])
        # huella EMA de las pistas visibles (cada 0.4 s, solo recortes buenos, máximo 4 por cuadro)
        todas = [d[2] for d in out]
        cand = []
        for d in out:
            p = self.pistas.get(d[0])
            if p is not None and t - getattr(p, "t_huella", -9.0) >= 0.4 and \
                    self._huellas.recorte_bueno(d[2], w, h, [c for c in todas if c is not d[2]]):
                cand.append((getattr(p, "t_huella", -9.0), p, d[2]))
        cand.sort(key=lambda x: x[0])
        cand = cand[:4]
        if cand:
            for (_, p, _c), hv in zip(cand, self._huellas.calcular(frame, [c[2] for c in cand])):
                v = hv if getattr(p, "huella", None) is None else 0.9 * p.huella + 0.1 * hv
                p.huella = v / (np.linalg.norm(v) + 1e-6)
                p.t_huella = t
        if len(self._alias) > 3000:
            self._alias = {k: v for k, v in self._alias.items() if v in self.pistas}
        return out

    def _verificada(self, frame, p, t):
        """Segunda opinión: YOLO11x (TensorRT) mira de cerca un recorte alrededor del objetivo nuevo.
        Se muestra solo si también lo ve (misma familia, confianza >= 0.5, o >= 0.3 en 2 de 3 miradas).
        Medido en 2 000 fotos nunca vistas: quita los errores de 'cosas que no existen' (manchas, estatuas,
        sombras) con muy poca pérdida de aciertos. Una vez verificado, se queda verificado."""
        if not self.verificar or p.id == self.lock or getattr(p, "verif", None) == "si":
            return True
        if getattr(p, "verif", None) == "no" and t - p.t_verif < 3.0:
            return False                       # rechazado: se vuelve a revisar en 3 s
        if t - getattr(p, "t_verif", -9.0) < 0.1 or self._presupuesto_v <= 0:
            return False                       # máximo 2 revisiones por cuadro (no baja los fps)
        chico = max(p.caja[2] - p.caja[0], p.caja[3] - p.caja[1]) < VERIF_MIN_PX * max(1.0, frame.shape[1] / 1280)
        if p.n_det >= 3 and (chico or (VERIF_CONF and p.conf_media >= VERIF_CONF)):
            p.verif = "si"                     # el detector ya está muy seguro: no hace falta la segunda opinión
            return True
        if self._verif is None:
            self._verif, self._nombres_v = _verificador_compartido()
            if self._verif is None:
                # No desactivar verificar permanentemente: intentar de nuevo la próxima vez
                return True
        self._presupuesto_v -= 1
        h, w = frame.shape[:2]
        x1, y1, x2, y2 = (float(v) for v in p.caja)
        pad = max(x2 - x1, y2 - y1) * 0.6 + 16
        X1, Y1, X2, Y2 = int(max(0, x1 - pad)), int(max(0, y1 - pad)), int(min(w, x2 + pad)), int(min(h, y2 + pad))
        mejor = 0.0
        if X2 - X1 > 8 and Y2 - Y1 > 8:
            with _CANDADO_VERIF:          # un solo YOLO11x para todas las fuentes (VRAM) y sin choques entre hilos
                r = self._verif.predict(frame[Y1:Y2, X1:X2], imgsz=640, conf=0.1, verbose=False, agnostic_nms=True,
                                        device=self.dispositivo)[0]
            fam = familia(p.clase)
            for b, c, sc in zip(r.boxes.xyxy.tolist(), r.boxes.cls.tolist(), r.boxes.conf.tolist()):
                n = nombre_clase(False, int(c), self._nombres_v)
                if n is None or familia(n) != fam:
                    continue
                g = (b[0] + X1, b[1] + Y1, b[2] + X1, b[3] + Y1)
                ix = max(0, min(g[2], x2) - max(g[0], x1)) * max(0, min(g[3], y2) - max(g[1], y1))
                u = (g[2] - g[0]) * (g[3] - g[1]) + (x2 - x1) * (y2 - y1) - ix
                # a una persona medio tapada YOLO11x le marca solo lo visible, y nuestra caja es el cuerpo entero: vale si queda dentro
                if ix / max(u, 1e-6) >= 0.4 or (p.clase == "persona" and g[2] - g[0] >= 0.5 * (x2 - x1)
                                                and ix >= 0.8 * (g[2] - g[0]) * (g[3] - g[1])):
                    mejor = max(mejor, float(sc))
        p.t_verif = t
        p.v_intentos = getattr(p, "v_intentos", 0) + 1
        p.v_votos = getattr(p, "v_votos", 0) + (mejor >= 0.3)
        if mejor >= 0.5 or p.v_votos >= 2:
            p.verif = "si"
            return True
        if p.v_intentos >= 3:
            p.verif, p.v_intentos, p.v_votos = "no", 0, 0
        return False

    def _buscar_caras(self, frame, visibles, t):
        """Hasta 2 personas por cuadro: busca su cara y la compara con la base local."""
        if self.caras is None:
            return
        cands = [p for p in visibles if p.clase == "persona" and p.caja[3] - p.caja[1] >= 90
                 and t - p.ult_cara >= (2.0 if p.cara_id else 0.6)]
        cands.sort(key=lambda p: (p.id != self.lock, p.ult_cara))
        for p in cands[:2]:
            p.ult_cara = t
            try:
                r = self.caras.buscar_en_persona(frame, p.caja)
            except Exception:
                r = None
            if r is None:
                continue
            cid, nombre, nueva, _, _ = r
            if cid != p.cara_id:
                p.cara_id, p.cara_nombre = cid, nombre
                self._evento(p, f"cara_nueva {cid}" if nueva else f"cara_conocida {cid}{' ' + nombre if nombre else ''}",
                             frame if nueva else None)
            else:
                p.cara_nombre = nombre

    def procesar(self, frame, t, clic=None, accion=None, dibujar=True):
        """frame BGR -> (vista con HUD, info). clic=(x, y) en píxeles del frame.
        accion: 'siguiente' | 'centro' | 'soltar' | None.
        Los cuadros de más de MAX_LADO px se reducen antes de todo (4K -> 1280): la detección
        y el HUD son igual de buenos y va 3-4 veces más rápido. La vista sale ya reducida."""
        h0, w0 = frame.shape[:2]
        self.escala_entrada = min(1.0, (2 * MAX_LADO if self.mosaico else MAX_LADO) / max(h0, w0))     # en mosaico se aprovecha el 4K
        if self.escala_entrada < 1:
            frame = cv2.resize(frame, (int(w0 * self.escala_entrada), int(h0 * self.escala_entrada)),
                               interpolation=cv2.INTER_LINEAR)
            if clic is not None:
                clic = (clic[0] * self.escala_entrada, clic[1] * self.escala_entrada)
        h, w = frame.shape[:2]
        pin = H.Pincel(max(1.0, w / 1280, h / 900))
        foco = (max(w, h) / 2) / math.tan(math.radians(self.fov) / 2)

        self._presupuesto_v = 2
        frame_ia = self._realce_noche(frame)       # de noche: imagen aclarada SOLO para la IA
        # movimiento de la cámara ANTES de seguir: las pistas se corren con la sacudida (resistencia a golpes)
        off_antes = tuple(self.comp.offset)
        offset = self.comp.actualizar(frame, getattr(self, "_cajas_prev", []))
        mov = (offset[0] - off_antes[0], offset[1] - off_antes[1])
        afin = self.comp.afin if mov != (0.0, 0.0) else None
        if afin is not None:                        # se juzga en el centro de la imagen, no en la esquina
            cxm, cym = _mover(afin, w / 2, h / 2)
            if abs(cxm - w / 2) > w or abs(cym - h / 2) > h:      # cambio de escena / resolución: no es una sacudida
                mov, afin = (0.0, 0.0), None
        SR.poner_camara(mov, afin)
        siluetas = None
        for p in self.pistas.values():
            p.mover_camara(afin)
        if SEGUIDOR == "ocsort":
            if getattr(self, "_oc", None) is None:
                import seguidor_oc
                self._oc = seguidor_oc.SeguidorOC()
            res = self.modelo.predict(frame_ia, conf=min(self.conf, CONF_DETECTOR), classes=self.filtro, verbose=False,
                                      device=self.dispositivo, agnostic_nms=True,
                                      imgsz=self.imgsz or (960 if max(w, h) >= 1200 else 640))[0]
            res = self._oc(res, h, w)
        elif SEGUIDOR == "mr" and not self.es_propio:
            extra = {"tile": self.mosaico, "tile_overlap": 0.2} if self.mosaico and max(w, h) > self.mosaico else {}
            res = self.modelo.predict(frame_ia, **extra, conf=min(self.conf, CONF_DETECTOR), classes=self.filtro, verbose=False, device=self.dispositivo,
                                      agnostic_nms=True, quantize=(16 if self.medio and not self.ruta_modelo.endswith(".engine") else None),
                                      imgsz=self.imgsz or (960 if max(w, h) >= 1200 else 640))[0]
            if self._seg is None:
                self._seg = nucleo.SeguidorMR(**{**modelos_mr.ajustes(self.ruta_modelo), **AJUSTES_SEG})
            mascaras = getattr(res, "masks", None)      # solo con un modelo -seg
            res = nucleo.Resultado(self._seg.paso(res.boxes.data.cpu().numpy(), afin if afin is not None else [1, 0, mov[0], 0, 1, mov[1]] if mov != (0.0, 0.0) else None))
            if mascaras is not None:
                siluetas = [mascaras.xy[int(i)] for i in res.boxes.idx.numpy()]      # el seguidor dice de qué detección salió cada pista
        else:
            extra = {"tile": self.mosaico, "tile_overlap": 0.2} if self.mosaico and max(w, h) > self.mosaico else {}
            res = self.modelo.track(frame_ia, persist=True, **extra, conf=min(self.conf, CONF_DETECTOR), classes=self.filtro,
                                tracker=TRACKER, verbose=False, device=self.dispositivo,
                                agnostic_nms=True,   # un objeto = un cuadro (antes el mismo coche salía como "coche" y "camión" a la vez)
                                quantize=(16 if self.medio and not self.ruta_modelo.endswith(".engine") else None), imgsz=self.imgsz or (960 if max(w, h) >= 1200 else 640))[0]
        detecciones = []
        if res.boxes is not None and res.boxes.id is not None and len(res.boxes):
            if siluetas is None:
                siluetas = res.masks.xy if res.masks is not None else [None] * len(res.boxes)
            for caja, cls, tid, sil, cf in zip(res.boxes.xyxy.cpu().numpy(), res.boxes.cls.cpu().numpy().astype(int),
                                               res.boxes.id.cpu().numpy().astype(int), siluetas,
                                               res.boxes.conf.cpu().numpy()):
                nombre = nombre_clase(self.es_propio, int(cls), self.nombres)
                if nombre is None:
                    continue
                minimo = (CONF_NUEVA_PERSONA_NOCHE if getattr(self, "noche", False) else CONF_NUEVA_PERSONA) \
                    if nombre == "persona" else self.conf
                if self._alias.get(int(tid), int(tid)) not in self.pistas and float(cf) < minimo:
                    continue   # una pista nueva necesita una detección segura
                detecciones.append((int(tid), nombre, caja, sil, float(cf)))
        detecciones = quitar_partes(detecciones)
        SR.poner_camara()
        self._cajas_prev = [d[2] for d in detecciones]
        if self.usar_reid and detecciones:
            detecciones = self._reenganchar(frame, detecciones, t, offset)

        ids_visibles = set()
        for tid, nombre, caja, sil, cf in detecciones:
            p = self.pistas.get(tid)
            nueva = p is None
            if nueva:
                p = self.pistas[tid] = Pista(tid, nombre)
                p.nacio = t
            antes = p.activo
            offset = p.off                 # v1.8: lo que se ha movido la cámara EN EL LUGAR de este objeto
            p.actualizar(t, caja, offset, self.comp.energia(caja), sil, cf)
            if p.caja is None:
                continue
            p.estimar_medidas(foco, t)
            p.votar_clase(nombre, cf)
            p.n_det += 1
            p.conf_media = cf if p.n_det == 1 else 0.8 * p.conf_media + 0.2 * cf
            if not self._confirmada(p, t):
                continue        # todavía no se muestra: hay que verla unos cuadros seguidos
            if not self._verificada(frame, p, t):
                continue        # la IA grande todavía no confirma que de verdad es eso
            # suavizado en coordenadas del MUNDO (sin la sacudida de la cámara): la caja se queda pegada al objeto
            # aunque la cámara brinque. El CENTRO se sigue rápido (pegado al centro del objeto); el TAMAÑO, lento.
            # (v1.8: caja_suave ya se corrió con la cámara en p.mover_camara, con giro y zoom)
            bx1, by1, bx2, by2 = (float(v) for v in p.caja)
            cxw, cyw = p.f_centro(((bx1 + bx2) / 2 - offset[0], (by1 + by2) / 2 - offset[1]), t)
            ww, hh = (v * p.esc for v in p.f_tam(((bx2 - bx1) / p.esc, (by2 - by1) / p.esc), t))
            cxi, cyi = cxw + offset[0], cyw + offset[1]
            nueva = (cxi - ww / 2, cyi - hh / 2, cxi + ww / 2, cyi + hh / 2)
            # CRUCE (pedido de Mau): si la caja de este objetivo se traslapa con la de otro (se juntan, se cruzan o uno
            # pasa enfrente), la detección se contamina (se encoge, se estira o se va hacia el otro). Mientras dure el
            # cruce (máx. CRUCE_SEG) el TAMAÑO se congela y el CENTRO sigue la trayectoria que traía (predicción), usando
            # la medición solo un poco. Así la caja no brinca ni se pasa al otro objeto.
            otro = None
            if CRUCE and p.caja_suave is not None:
                for d in detecciones:
                    if d[0] != tid and _traslape(p.caja, d[2]) > CRUCE_TRASLAPE:
                        otro = d
                        break
            cs = p.caja_suave
            if cs is not None:
                ccx, ccy = (cs[0] + cs[2]) / 2, (cs[1] + cs[3]) / 2
                dtc = max(1e-3, t - getattr(p, "t_vimg", t - 0.04))
            if otro is not None and (getattr(p, "t_cruce", None) is None or t - p.t_cruce < CRUCE_SEG):
                if getattr(p, "t_cruce", None) is None:
                    p.t_cruce = t
                w0, h0 = cs[2] - cs[0], cs[3] - cs[1]
                vx, vy = getattr(p, "v_img", (0.0, 0.0))
                px, py = ccx + vx * dtc, ccy + vy * dtc                       # donde debería estar
                mx, my = (nueva[0] + nueva[2]) / 2, (nueva[1] + nueva[3]) / 2  # lo que dice la detección
                cx = px + CRUCE_MEDIDA * (mx - px)
                cy = py + CRUCE_MEDIDA * (my - py)
                nueva = (cx - w0 / 2, cy - h0 / 2, cx + w0 / 2, cy + h0 / 2)
                p.en_cruce = True
            else:
                if otro is None:
                    p.t_cruce = None
                p.en_cruce = False
                if cs is not None:                                            # velocidad en imagen (solo sin cruce)
                    ncx, ncy = (nueva[0] + nueva[2]) / 2, (nueva[1] + nueva[3]) / 2
                    v0 = getattr(p, "v_img", (0.0, 0.0))
                    p.v_img = (0.7 * v0[0] + 0.3 * (ncx - ccx) / dtc, 0.7 * v0[1] + 0.3 * (ncy - ccy) / dtc)
            p.t_vimg = t
            # oclusión: si la caja se achica de golpe (otro objetivo le pasa enfrente y solo se ve una parte), se
            # conserva el tamaño anterior centrado en lo visible durante ~0.6 s, en vez de encogerse y brincar
            if p.caja_suave is not None and not getattr(p, "en_cruce", False):
                w0, h0 = p.caja_suave[2] - p.caja_suave[0], p.caja_suave[3] - p.caja_suave[1]
                w1, h1 = nueva[2] - nueva[0], nueva[3] - nueva[1]
                tt = getattr(p, "t_tapado", None)
                if w1 * h1 < 0.65 * w0 * h0 and (tt is None or t - tt < 0.6):
                    if tt is None:
                        p.t_tapado = t
                    cx = min(max((nueva[0] + nueva[2]) / 2, p.caja_suave[0] + w0 / 2 - w0 * 0.25), p.caja_suave[0] + w0 / 2 + w0 * 0.25)
                    cy = (p.caja_suave[1] + p.caja_suave[3]) / 2
                    nueva = (cx - w0 / 2, cy - h0 / 2, cx + w0 / 2, cy + h0 / 2)
                else:
                    p.t_tapado = None
            # anclaje: si el objetivo está QUIETO (coche estacionado) y el cuadro solo "respira" por el ruido de la
            # detección, se queda exactamente donde estaba. Solo se mueve si cambia más de un 3 % de su tamaño.
            if p.caja_suave is not None and not p.activo:
                tol = 0.03 * max(nueva[2] - nueva[0], nueva[3] - nueva[1], 1.0)
                if all(abs(a - b) < tol for a, b in zip(nueva, p.caja_suave)):
                    nueva = p.caja_suave
            p.caja_suave = nueva
            if not p.anunciada:
                p.anunciada = True
                self._evento(p, "aparece")
            if p.activo != antes:
                self._evento(p, "activo" if p.activo else "inactivo",
                             frame if p.activo and not p.ya_activo_alguna_vez else None)
                p.ya_activo_alguna_vez |= p.activo
            ids_visibles.add(tid)
        for tid in [k for k, p in self.pistas.items() if t - p.visto > OLVIDAR_SEG and k != self.lock]:
            del self.pistas[tid]
        visibles = [self.pistas[i] for i in ids_visibles]
        # seguimiento continuo: si el detector "parpadea" (oclusión corta, desenfoque) la caja sigue por
        # predicción hasta CONTINUAR_SEG en vez de desaparecer y reaparecer (idea de interpolación de CMU/StrongSORT)
        dt_c = 0.0 if self._t_prev is None else max(0.0, t - self._t_prev)
        for p in self.pistas.values():
            if p.id in ids_visibles or p.caja_suave is None or not getattr(p, "mostrada", False):
                continue
            edad = p.visto - (p.puntos[0][0] if p.puntos else p.visto)
            # tapado por otro (su última caja se traslapaba con una visible): puede seguir más tiempo por predicción
            tapado = CONTINUAR_TAPADO > 0 and any(_traslape(p.caja_suave, q.caja_suave or q.caja) > 0.2
                                                 for q in visibles if q.id != p.id and q.id in ids_visibles)
            limite = max(CONTINUAR_SEG, CONTINUAR_TAPADO) if tapado else CONTINUAR_SEG
            if t - p.visto > limite or p.id == self.lock or edad < CONTINUAR_EDAD \
                    or (self.verificar and getattr(p, "verif", None) != "si"):
                p.mostrada = False
                continue
            dx, dy = p.velocidad[0] * dt_c, p.velocidad[1] * dt_c      # la cámara ya se aplicó en mover_camara
            c = p.caja_suave
            nc = (c[0] + dx, c[1] + dy, c[2] + dx, c[3] + dy)
            if nc[2] < 0 or nc[0] > w or nc[3] < 0 or nc[1] > h:   # se salió de la imagen
                p.mostrada = False
                continue
            p.caja_suave = nc
            visibles.append(p)
        for p in visibles:
            p.mostrada = True
            if VISTA_SUAVE:
                _vista(p)
        if CABEZA:
            self._cabezas(frame, [p for p in visibles if p.clase == "persona" and p.id in ids_visibles])
        if self.linea is not None:
            self._contar(visibles, ids_visibles)
        self._clasificar(frame, [p for p in visibles if p.id in ids_visibles], t)
        self._buscar_caras(frame, [p for p in visibles if p.id in ids_visibles], t)
        self._t_prev = t

        # ----- elegir objetivo -----
        if not self.usar_lock:          # lock apagado (opción de la cámara): solo vigilancia, sin cuadro grande
            clic, accion, self.lock, self.perdido_desde = None, None, None, None
        if clic is not None:
            cx, cy = clic
            dentro = [p for p in visibles if p.caja[0] <= cx <= p.caja[2] and p.caja[1] <= cy <= p.caja[3]]
            if dentro:
                # preferir aquel cuya silueta contiene el clic; luego el más chico
                def dentro_sil(p):
                    if p.silueta is None or len(p.silueta) < 3:
                        return False
                    return cv2.pointPolygonTest(np.asarray(p.silueta, np.float32).reshape(-1, 1, 2),
                                                (float(cx), float(cy)), False) >= 0
                p = min(dentro, key=lambda p: (not dentro_sil(p), (p.caja[2] - p.caja[0]) * (p.caja[3] - p.caja[1])))
                self._fijar(p, t, frame)
        if accion == "soltar":
            self.lock, self.perdido_desde = None, None
        elif accion in ("siguiente", "centro") and visibles:
            activos = [p for p in visibles if p.activo] or visibles
            if accion == "siguiente":
                ids = sorted(p.id for p in activos)
                sig = next((i for i in ids if self.lock is None or i > self.lock), ids[0])
                self._fijar(self.pistas[sig], t, frame)
            else:
                c = (w / 2, h / 2)
                self._fijar(min(activos, key=lambda p: math.dist(p.centro(), c)), t, frame)
        if self.auto_lock and self.usar_lock and self.lock is None:
            activos = [p for p in visibles if p.activo and len(p.puntos) > 6]
            if activos:
                self._fijar(max(activos, key=lambda p: (p.clase in SERES_VIVOS, math.hypot(*p.velocidad))), t, frame)

        # ----- lock: seguir o buscar -----
        perdido, pos_pred = False, None
        if self.lock is not None:
            p = self.pistas.get(self.lock)
            if p is None:
                self.lock, self.perdido_desde = None, None
            elif self.lock in ids_visibles:
                self.perdido_desde = None
                p.visual = False
                self._guardar_plantilla(frame, p)
                if t - p.ult_firma > 0.5:   # actualizar la huella de color poco a poco
                    nueva = H.firma_color(frame, p.silueta, p.caja)
                    if nueva is not None:
                        p.firma = nueva if p.firma is None else 0.85 * p.firma + 0.15 * nueva
                    p.ult_firma = t
            else:
                if self.perdido_desde is None:
                    self.perdido_desde = t
                    self._evento(p, "perdido")
                espera = t - self.perdido_desde
                pos_pred = self._prediccion(p, t - p.visto, p.off)
                # solo alguien visto en este cuadro y que apareció al perderlo: un vecino que ya estaba ahí no es el objetivo
                nuevos = [q for q in visibles if q.id in ids_visibles and q.nacio >= self.perdido_desde]
                q = self._buscar_reenganche(p, nuevos, pos_pred, espera, frame)
                if q is None and espera <= VISUAL_MAX_SEG and self._seguir_visual(frame, p, pos_pred, t, p.off):
                    ids_visibles.add(p.id)       # YOLO no lo vio (desenfoque, muy rápido): lo sigue la imagen
                    pos_pred = p.centro()
                if q is not None:
                    self._transferir(p, q)
                    self.lock, self.perdido_desde = q.id, None
                    self._evento(q, "reenganche")
                if self.lock not in ids_visibles:
                    if espera > TIEMPO_BUSQUEDA:
                        self.lock, self.perdido_desde = None, None
                    else:
                        perdido = True

        # punto de mira y compuerta del objetivo fijado (suavizados)
        if self.lock is not None and self.lock in ids_visibles:
            lp = self.pistas[self.lock]
            cs = lp.caja_suave or lp.caja
            mx, my = H.punto_de_mira(lp.silueta, H.caja_de_silueta(lp.silueta) or cs)
            lp.mira = tuple(lp.f_mira((mx, my), t))
            m = max(pin.g(4), (PAD_PERSONA if lp.clase == "persona" else 0.025) * max(cs[2] - cs[0], cs[3] - cs[1]))
            lp.gate = tuple(lp.f_gate((cs[0] - m, cs[1] - m, cs[2] + m, cs[3] + m), t))
            rx, ry = lp.f_rastro((lp.mira[0] - lp.off[0], lp.mira[1] - lp.off[1]), t)
            paso = max(pin.g(2), 0.015 * math.hypot(cs[2] - cs[0], cs[3] - cs[1]))
            if not lp.rastro_mira or math.dist(lp.rastro_mira[-1][1:], (rx, ry)) >= paso:
                lp.rastro_mira.append((t, rx, ry))   # sin el temblor de cuando está quieto
            while lp.rastro_mira and t - lp.rastro_mira[0][0] > RASTRO_LOCK_SEG:
                lp.rastro_mira.popleft()

        datos_lock = None
        if self.lock is not None and self.lock in self.pistas:
            datos_lock = self._datos_lock(self.pistas[self.lock], t, perdido, pos_pred)
        ahora = time.time()
        if self._ult is not None:
            self.fps = 0.9 * self.fps + 0.1 / max(1e-3, ahora - self._ult)
        self._ult = ahora

        # ----- dibujo (la app del celular dibuja ella misma: dibujar=False) -----
        vista = None
        if dibujar:
            # instrumentos SIEMPRE nítidos: si la imagen es chica (celular 640-960 px), se escala primero a 1080p y los
            # cuadros y letras se dibujan encima en alta resolución (antes se pixelaban al agrandar el video)
            esc = max(1.0, self.alto_hud / max(1, min(h, w))) if self.alto_hud else 1.0
            if esc > 1.01:
                vista = cv2.resize(frame, (int(w * esc) // 2 * 2, int(h * esc) // 2 * 2), interpolation=cv2.INTER_LINEAR)
                pin_v = H.Pincel(max(1.0, vista.shape[1] / 1280, vista.shape[0] / 900))
            else:
                vista, pin_v = frame.copy(), pin
            guardadas = []
            if esc > 1.01:              # pasar las cajas a la escala de la vista (y regresarlas después)
                for q in visibles:
                    guardadas.append((q, q.caja, q.caja_suave, getattr(q, "caja_vista", None)))
                    q.caja = tuple(v * esc for v in q.caja)
                    if q.caja_suave is not None:
                        q.caja_suave = tuple(v * esc for v in q.caja_suave)
                    if getattr(q, "caja_vista", None) is not None:
                        q.caja_vista = tuple(v * esc for v in q.caja_vista)
                if datos_lock is not None:
                    datos_lock = dict(datos_lock, gate=tuple(v * esc for v in datos_lock["gate"]))
            try:
                muchos = len(visibles) > 6          # más de 6: fichas compactas
                self._ocupado = [(0, 0, pin_v.g(220), pin_v.g(70))]   # la barra de inteligencia
                ver = sorted(visibles, key=lambda q: q.caja[1])
                cajas_v = [caja_dibujo(q) for q in ver]
                self._nivel = RT.nivel_para(len(ver), getattr(self, "_nivel", None))
                for p, cd, det in zip(ver, cajas_v, RT.atras(cajas_v)):
                    if p.id == self.lock:
                        continue
                    if CAJAS == "mr":
                        RT.dibujar_cv(vista, pin_v, cd, RT.color(p.clase), p.id, p.conf_media or p.conf, self._nivel, tuple(p.velocidad) if p.activo else None, det)
                        continue
                    color = self._color(p)
                    if CAJAS_SIMPLES:   # pedido de Mau (19 dic): caja completa sin texto; azul = seres vivos, amarillo = vehículos
                        col = AZUL_VIVOS if p.clase in SERES_VIVOS_CAJA else AMARILLO_VEH
                        cv2.rectangle(vista, (int(cd[0]), int(cd[1])), (int(cd[2]), int(cd[3])), col,
                                      max(1, round(1.5 * pin_v.k)), cv2.LINE_AA)
                        continue
                    gr = max(0.85, min(1.3, min(cd[2] - cd[0], cd[3] - cd[1]) / (110 * pin_v.k)))   # lejos = un poco más fino
                    pin_v.cuadro_lock(vista, cd, GRIS_HUD, gr)   # solo esquinas, gris claro (estilo Palantir)
                    self._etiqueta(vista, pin_v, p, color, muchos, len(visibles) <= 3)
                if datos_lock is not None:
                    self._dibujar_lock(vista, pin_v, self.pistas[self.lock], t, datos_lock)
                self._dibujar_estado(vista, pin_v, visibles, t)
            finally:
                for q, c0, c1, c2 in guardadas:
                    q.caja, q.caja_suave, q.caja_vista = c0, c1, c2
                if esc > 1.01 and datos_lock is not None:
                    datos_lock = dict(datos_lock, gate=tuple(v / esc for v in datos_lock["gate"]))

        estado_lock = None
        if self.lock is not None and self.lock in self.pistas:
            lp = self.pistas[self.lock]
            estado_lock = "buscando" if perdido else ("visual" if lp.visual else "fijo")
        hexa = lambda c: "#%02x%02x%02x" % (c[2], c[1], c[0]) if c else None  # noqa: E731
        info = {
            "tam": [w, h],
            "fps": round(self.fps, 1),
            "linea": [round(v, 1) for v in self.linea] if self.linea else None,
            "conteo": dict(self.conteo) if self.linea else None,
            "lock_hud": None if datos_lock is None else {
                "gate": [round(float(v), 1) for v in datos_lock["gate"]], "modo": datos_lock["modo"],
                "titulo": datos_lock["titulo"], "filas": [[e, v, hexa(c)] for e, v, c in datos_lock["filas"]]},
            "lock": self.lock,
            "lock_estado": estado_lock,
            "lock_caja": ([round(float(v), 1) for v in self.pistas[self.lock].caja]
                          if estado_lock in ("fijo", "visual") else None),
            "objetivos": [{"id": p.id, "clase": p.clase, "especie": self.especie_de(p), "activo": p.activo,
                           "color": hexa(self._color(p)), "caja": [round(float(v)) for v in (p.caja_suave or p.caja)],
                           "distancia_m": round(p.distancia, 1) if p.distancia else None,
                           "kmh": round(p.kmh, 1) if p.kmh is not None else None,
                           "cara": (p.cara_nombre or p.cara_id) if p.cara_id else None,
                           "conf": round(float(p.conf_media or p.conf), 2), "rumbo": [round(float(v), 1) for v in p.velocidad] if p.activo else None, "familia": familia(p.clase),
                           "cabeza": ([round(v, 3) for v in (getattr(p, "cab_rel", None) or CABEZA_DEF)]
                                      if p.clase == "persona" and CABEZA else None)} for p in visibles],
        }
        return vista, info

    # ---------- lock ----------
    @staticmethod
    def _color(p):
        if not p.activo:
            return ROJO
        return AMBAR if p.clase in SERES_VIVOS else CIAN

    @staticmethod
    def _prediccion(p, espera, offset, usar_mira=True):
        """Dónde debería estar el objetivo perdido: última posición en el mundo + velocidad
        (frenada con el tiempo) + movimiento actual de la cámara.
        usar_mira: solo para el fijado; al soltar el lock, el rastro de la mira se queda donde se soltó."""
        if usar_mira and p.rastro_mira:
            _, wx, wy = p.rastro_mira[-1]
        else:
            _, wx, wy, _ = p.puntos[-1] if p.puntos else (0, *p.centro(), 0)
        e = min(max(0.0, espera), 1.2)
        return wx + p.velocidad[0] * e + offset[0], wy + p.velocidad[1] * e + offset[1]

    def _buscar_reenganche(self, p, visibles, pos_pred, espera, frame):
        familia = {"perro", "gato", "animal"} if p.clase in ("perro", "gato", "animal") else {p.clase}
        x1, y1, x2, y2 = p.caja
        tam = max(x2 - x1, y2 - y1, 30)
        rapidez = math.hypot(*p.velocidad)      # un avión rápido puede reaparecer lejos
        radio = tam * (1.5 + 1.5 * min(1.0, espera / TIEMPO_BUSQUEDA)) + 0.6 * rapidez * min(espera, 1.2)
        mejor, mejor_costo = None, 1e9
        for q in visibles:
            if q.id == self.lock or q.clase not in familia:
                continue
            d = math.dist(q.centro(), pos_pred)
            if d > radio:
                continue
            qt = max(q.caja[2] - q.caja[0], q.caja[3] - q.caja[1], 1)
            escala = abs(math.log(qt / tam))
            if escala > 0.9:          # tamaño muy distinto: no es el mismo
                continue
            fd = H.distancia_firma(p.firma, H.firma_color(frame, q.silueta, q.caja))
            if p.firma is not None and fd > 0.55:
                continue              # colores distintos: no es el mismo
            costo = d / radio + 1.5 * fd + 0.5 * escala
            if costo < mejor_costo:
                mejor, mejor_costo = q, costo
        return mejor

    @staticmethod
    def _guardar_plantilla(frame, p):
        """Recorte en gris (reducido a ~40 px) del objetivo, para buscarlo con la imagen
        cuando YOLO no lo detecta un instante (desenfoque por velocidad, giro, oclusión breve)."""
        h, w = frame.shape[:2]
        x1, y1, x2, y2 = p.caja
        x1, y1, x2, y2 = int(max(0, x1)), int(max(0, y1)), int(min(w, x2)), int(min(h, y2))
        if x2 - x1 < 8 or y2 - y1 < 8:
            p.plantilla = None
            return
        s = min(1.0, 40.0 / max(x2 - x1, y2 - y1))
        rec = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
        if s < 1:
            rec = cv2.resize(rec, (max(4, int((x2 - x1) * s)), max(4, int((y2 - y1) * s))), interpolation=cv2.INTER_AREA)
        if float(rec.std()) < 4:      # plano (cielo liso): no sirve para buscar
            p.plantilla = None
            return
        p.plantilla = (rec, s, x2 - x1, y2 - y1)

    def _seguir_visual(self, frame, p, pos_pred, t, offset):
        """Busca la plantilla alrededor de la posición predicha. Si la encuentra con buen
        parecido, actualiza la pista con esa posición (sin cambiar la plantilla, para no derivar)."""
        if p.plantilla is None or pos_pred is None or not all(math.isfinite(v) for v in pos_pred):
            return False
        rec, s, pw, ph = p.plantilla
        h, w = frame.shape[:2]
        dt = 1 / 30 if self._t_prev is None else max(1 / 120, min(0.5, t - self._t_prev))
        margen = max(0.5 * max(pw, ph), 2.5 * math.hypot(*p.velocidad) * dt) + 8
        cx, cy = pos_pred
        x1, y1 = int(max(0, cx - pw / 2 - margen)), int(max(0, cy - ph / 2 - margen))
        x2, y2 = int(min(w, cx + pw / 2 + margen)), int(min(h, cy + ph / 2 + margen))
        if x2 - x1 < pw * 0.9 or y2 - y1 < ph * 0.9:
            return False
        zona = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
        if s < 1:
            zona = cv2.resize(zona, (max(1, int((x2 - x1) * s)), max(1, int((y2 - y1) * s))), interpolation=cv2.INTER_AREA)
        if zona.shape[0] < rec.shape[0] or zona.shape[1] < rec.shape[1]:
            return False
        r = cv2.matchTemplate(zona, rec, cv2.TM_CCOEFF_NORMED)
        _, score, _, loc = cv2.minMaxLoc(r)
        if not math.isfinite(score) or score < VISUAL_MIN_SCORE:
            return False
        nx1, ny1 = x1 + loc[0] / s, y1 + loc[1] / s
        p.actualizar(t, (nx1, ny1, nx1 + pw, ny1 + ph), offset, None, None, None)
        p.visual = True
        return True

    @staticmethod
    def _transferir(p, q):
        """El objetivo re-enganchado hereda la mira, la huella y el rastro: la mira se desliza
        en lugar de saltar."""
        q.f_mira, q.f_gate = p.f_mira, p.f_gate
        p.f_mira, p.f_gate = H.FiltroEuro(1.2, 0.015), H.FiltroEuro(1.0, 0.012)      # compartidos, la cámara los corría dos veces por cuadro
        q.mira, q.gate = p.mira, p.gate
        q.firma = p.firma
        dx, dy = p.off[0] - q.off[0], p.off[1] - q.off[1]      # cada pista tiene su propio origen
        q.rastro_mira = deque((t, x + dx, y + dy) for t, x, y in p.rastro_mira)
        q.f_rastro.reiniciar()
        if q.plantilla is None:
            q.plantilla = p.plantilla
        if p.n_votos > q.n_votos:
            q.votos, q.n_votos = dict(p.votos), p.n_votos
        if p.cara_id and not q.cara_id:
            q.cara_id, q.cara_nombre = p.cara_id, p.cara_nombre

    def poner_linea(self, linea):
        """Activa/cambia la línea de conteo (x1, y1, x2, y2 en px) y reinicia los contadores. None la apaga."""
        self.linea = tuple(float(v) for v in linea) if linea else None
        self.conteo = {"ab": 0, "ba": 0, "PER": 0, "VEH": 0, "ANI": 0, "OTR": 0}
        for p in self.pistas.values():
            p._lado = None

    def _cabezas(self, frame, personas):
        """Punto de la cabeza de cada persona, guardado RELATIVO a su cuadro (así se mueve pegado al cuadro suave).
        Se suaviza poco (0.35) para que no tiemble pero siga a la cabeza cuando la persona se agacha o voltea."""
        if not personas:
            return
        m = _pose_compartido()
        if m is None:
            return
        try:
            r = m.predict(frame, imgsz=640, conf=0.25, half=True, verbose=False)[0]
        except Exception:
            return
        if r.keypoints is None or r.boxes is None or len(r.boxes) == 0:
            return
        kp = r.keypoints.data.cpu().numpy()
        bx = r.boxes.xyxy.cpu().numpy()
        for p in personas:
            c = p.caja                      # la medición de ESTE cuadro (misma imagen que la pose): sin retraso del suavizado
            mejor, k_m = 0.4, None
            for k, b in zip(kp, bx):
                o = _traslape(c, b)
                if o > mejor:
                    mejor, k_m = o, k
            rel = _cabeza_rel(k_m, c) if k_m is not None else None
            prev = getattr(p, "cab_rel", None)
            if rel is None:
                continue
            if prev is None:
                p.cab_rel = rel
                continue
            # suavizado adaptativo: cambios chicos (ruido de la pose) casi no mueven el punto; cambios grandes (voltea,
            # se agacha) lo mueven rápido. Así se ve pegado sin temblar.
            d = abs(rel[0] - prev[0]) + abs(rel[1] - prev[1])
            a = 0.15 if d < 0.02 else (0.4 if d < 0.08 else 0.75)
            p.cab_rel = (prev[0] + a * (rel[0] - prev[0]), prev[1] + a * (rel[1] - prev[1]))

    def _contar(self, visibles, ids_visibles):
        """Conteo de flujo: un objetivo confirmado cuenta UNA vez cuando su centro cruza el segmento (por sentido)."""
        x1, y1, x2, y2 = self.linea
        dx, dy = x2 - x1, y2 - y1
        largo2 = dx * dx + dy * dy
        if largo2 < 25:
            return
        for p in visibles:
            if p.id not in ids_visibles or p.caja is None:
                continue
            c = p.caja_suave or p.caja
            cx, cy = (c[0] + c[2]) / 2, (c[1] + c[3]) / 2
            lado = dx * (cy - y1) - dy * (cx - x1)
            s = 1 if lado > 0 else -1
            prev = getattr(p, "_lado", None)
            proy = ((cx - x1) * dx + (cy - y1) * dy) / largo2       # dentro del segmento (con un margen)
            if prev is not None and s != prev and -0.05 <= proy <= 1.05 and not getattr(p, "_contado", False):
                self.conteo["ab" if s > 0 else "ba"] += 1
                fam = familia(p.clase)
                self.conteo[fam if fam in ("PER", "VEH", "ANI") else "OTR"] += 1
                p._contado = True                                    # un objeto cuenta una sola vez
            p._lado = s

    def _fijar(self, p, t, frame):
        if p is None or p.id == self.lock:
            return
        self.lock, self.t_lock, self.perdido_desde = p.id, t, None
        p.firma = H.firma_color(frame, p.silueta, p.caja)
        p.ult_firma = t
        self._guardar_plantilla(frame, p)
        p.rastro_mira.clear()
        p.f_mira.reiniciar()
        p.f_gate.reiniciar()
        p.f_rastro.reiniciar()
        self._evento(p, "lock", frame)

    # ---------- dibujo ----------
    CODIGO = {"persona": "PER", "perro": "K9", "gato": "CAT", "ave": "AVE", "animal": "ANI", "coche": "VEH",
              "moto": "MOT", "bicicleta": "BIC", "camion": "TRK", "avion": "AIR"}

    def _etiqueta(self, img, pin, p, color, muchos, pocos):
        """Ficha mínima pegada a la esquina: ● VEH 012 (poca info: se ve el entorno)."""
        x1, y1, x2, y2 = caja_dibujo(p)
        txt = f"{self.CODIGO.get(p.clase, 'OBJ')} {p.id:03d}"
        tw, th = pin.medir(txt, 9)
        wt, alto = tw + pin.g(17), th + pin.g(3)
        H_, W_ = img.shape[:2]
        x = int(min(max(pin.g(2), x1), W_ - wt - pin.g(2)))
        ocup = getattr(self, "_ocupado", [])
        def choca(yy):
            return sum(max(0, min(x + wt, o[2]) - max(x, o[0])) * max(0, min(yy + alto, o[3]) - max(yy, o[1])) for o in ocup)
        ops = [yy for yy in (int(y1 - alto - pin.g(2)), int(y1 + pin.g(2)), int(y2 + pin.g(2))) if 0 <= yy <= H_ - alto] \
            or [int(max(0, y1))]
        y = min(ops, key=lambda yy: (choca(yy), ops.index(yy)))
        ocup.append((x, y, x + wt, y + alto))
        pin.caja_translucida(img, x, y, x + wt, y + alto, 0.55, (19, 15, 12))
        cv2.circle(img, (int(x + pin.g(7)), int(y + alto / 2)), max(2, pin.g(2.3)), COLOR_FAMILIA[familia(p.clase)], -1, cv2.LINE_AA)
        pin.texto(img, txt, x + pin.g(12), y + pin.g(1), GRIS_HUD if p.activo else (168, 158, 150), 9, sombra=False)

    def _datos_lock(self, lp, t, perdido, pos_pred):
        """Cuadro y panel del objetivo fijado (los usa el dibujo de la PC y la app del celular).
        Devuelve {"gate", "titulo", "filas", "modo"} o None."""
        esp = self.especie_de(lp)
        if perdido:
            if pos_pred is None or not all(math.isfinite(v) for v in pos_pred):
                return None
            g = lp.gate or lp.caja
            gw, gh = g[2] - g[0], g[3] - g[1]
            cx, cy = pos_pred
            gate = (cx - gw / 2, cy - gh / 2, cx + gw / 2, cy + gh / 2)
            resta = max(0.0, TIEMPO_BUSQUEDA - (t - self.perdido_desde))
            return {"gate": gate, "modo": "buscando", "titulo": f"COAST  TGT-{lp.id:03d}",
                    "filas": [("CLASE", lp.clase.upper(), None), ("TIPO", esp or "—", None),
                              ("ESTADO", "OBJETIVO PERDIDO", AMBAR), ("BUSQUEDA", f"{resta:.1f} s", AMBAR)]}
        if lp.gate is None:
            return None
        gate = lp.gate
        e = (t - self.t_lock) / ADQUISICION_SEG
        adquiriendo = e < 1.0
        if adquiriendo:   # el cuadro se cierra sobre el objetivo
            s = 1 + 0.9 * (1 - max(0.0, e)) ** 3
            cx, cy = (gate[0] + gate[2]) / 2, (gate[1] + gate[3]) / 2
            gate = (cx + (gate[0] - cx) * s, cy + (gate[1] - cy) * s, cx + (gate[2] - cx) * s, cy + (gate[3] - cy) * s)
            titulo = "ADQUIRIENDO" if int(t * 8) % 2 == 0 else "ADQUIRIENDO ·"
        else:
            titulo = f"LOCK  TGT-{lp.id:03d}"
        seg = t - self.t_lock
        filas = [("CLASE", lp.clase.upper(), None),
                 ("TIPO", esp or ("analizando…" if lp.intentos_especie < 8 else "sin identificar"),
                  None if esp else GRIS),
                 ("ESTADO", "ACTIVO" if lp.activo else "INACTIVO", VLOCK if lp.activo else ROJO)]
        if lp.cara_id:
            filas.append(("CARA", lp.cara_nombre or f"{lp.cara_id} (sin nombre)", VLOCK if lp.cara_nombre else AMBAR))
        if lp.visual:
            filas.append(("SENSOR", "SEGUIMIENTO VISUAL", AMBAR))
        if lp.distancia:
            filas += [("DIST", f"≈ {lp.distancia:.1f} m", None), ("VEL", f"≈ {lp.kmh:.0f} km/h", None)]
        vx, vy = lp.velocidad
        diag = max(20.0, math.hypot(lp.caja[2] - lp.caja[0], lp.caja[3] - lp.caja[1]))
        if math.hypot(vx, vy) / diag > UMBRAL_INACTIVO:
            filas.append(("RUMBO", f"{math.degrees(math.atan2(vx, -vy)) % 360:03.0f}°", None))
        filas += [("CONF", f"{lp.conf:.2f}", None), ("T-LOCK", f"{int(seg // 60):02d}:{seg % 60:04.1f}", None)]
        return {"gate": gate, "modo": "adquiriendo" if adquiriendo else "fijo", "titulo": titulo, "filas": filas}

    def _dibujar_lock(self, img, pin, lp, t, datos):
        if datos is None:
            return
        H_, W_ = img.shape[:2]
        gate, titulo, filas = datos["gate"], datos["titulo"], datos["filas"]
        if datos["modo"] == "buscando":
            if int(t * 5) % 2 == 0:
                pin.cuadro_lock(img, gate, VLOCK, discontinua=True)
        else:
            mg = pin.g(6)   # el cuadro nunca se sale de la pantalla: sus esquinas siempre se ven
            gate = (max(mg, gate[0]), max(mg, gate[1]), min(W_ - mg, gate[2]), min(H_ - mg, gate[3]))
            if gate[2] - gate[0] < pin.g(12) or gate[3] - gate[1] < pin.g(12):
                return
            pin.fijado(img, gate)   # el fijado: blanco con doble marco
        # panel pegado al cuadro verde (arriba, a un lado o abajo), donde tape menos a los demás
        ancho_est = pin.g(190)
        pw, ph = pin.medir_panel(titulo, filas, ancho_est)
        sep = pin.g(5)
        borde = pin.g(4)
        arriba_min = pin.g(110)
        etq = pin.g(36)    # también evitar las etiquetas que van sobre cada recuadro
        otros = [(q.caja[0], q.caja[1] - etq, max(q.caja[2], q.caja[0] + pin.g(150)), q.caja[3])
                 for q in self.pistas.values() if q.id != lp.id and t - q.visto < 0.2]
        cands = [(gate[2] + sep, gate[1]), (gate[0] - sep - pw, gate[1]),
                 (gate[0], gate[1] - sep - ph), (gate[0], gate[3] + sep),
                 (gate[2] + sep, gate[3] - ph), (gate[0] - sep - pw, gate[3] - ph)]

        def costo(c):
            x, y = c
            x = min(max(borde, x), W_ - pw - borde)
            y = min(max(arriba_min, y), H_ - ph - borde)
            def tapa(b):
                return max(0, min(x + pw, b[2]) - max(x, b[0])) * max(0, min(y + ph, b[3]) - max(y, b[1]))
            movido = abs(x - c[0]) + abs(y - c[1])      # se tuvo que mover: ya no queda pegado
            return tapa(gate) * 3 + sum(tapa(b) for b in otros) + movido * pw * 0.5, (x, y)
        _, (px, py) = min((costo(c) for c in cands), key=lambda z: z[0])
        pin.panel(img, px, py, titulo, filas, VLOCK, ancho_est)

    def _dibujar_estado(self, img, pin, visibles, t):
        H_, W_ = img.shape[:2]
        if self.hud_limpio:   # monitor / grabaciones: barra de inteligencia compacta + hora
            m = pin.g(12)
            cont = {}
            for q in visibles:
                cont[familia(q.clase)] = cont.get(familia(q.clase), 0) + 1
            fams = [f for f in ("PER", "VEH", "ANI", "AIR", "OBJ") if cont.get(f)]
            tw = pin.medir("MR INTELLIGENCE", 12, True)[0]
            chips = [(f"{f} {cont[f]}", COLOR_FAMILIA[f]) for f in fams]
            ancho = max(tw + pin.g(30), sum(pin.medir(c, 11, True)[0] + pin.g(18) for c, _ in chips) + pin.g(14))
            alto = pin.g(50) if chips else pin.g(28)
            pin.caja_translucida(img, m, m, m + ancho, m + alto, 0.72, (18, 12, 8))
            cv2.rectangle(img, (int(m + pin.g(9)), int(m + pin.g(8))), (int(m + pin.g(11)), int(m + pin.g(19))), GRIS_HUD, -1)
            pin.texto(img, "MR INTELLIGENCE", m + pin.g(17), m + pin.g(6), (246, 238, 232), 12, True, sombra=False)
            cx = m + pin.g(9)
            for c, col in chips:
                w = pin.medir(c, 11, True)[0] + pin.g(14)
                pin.caja_translucida(img, cx, m + pin.g(28), cx + w, m + pin.g(44), 0.3, col)
                pin.texto(img, c, cx + pin.g(7), m + pin.g(29), col, 11, True, sombra=False)
                cx += w + pin.g(5)
            reloj = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            rw, rh = pin.medir(reloj, 12)
            pin.caja_translucida(img, W_ - m - rw - pin.g(8), H_ - m - rh - pin.g(4), W_ - m + pin.g(2), H_ - m + pin.g(2), 0.45)
            pin.texto(img, reloj, W_ - m - rw - pin.g(3), H_ - m - rh - pin.g(1), BLANCO, 12)
            return
        pin.marco_pantalla(img)
        vivos = sum(1 for p in visibles if p.clase in SERES_VIVOS)
        activos = sum(1 for p in visibles if p.activo)
        m = pin.g(22)
        x, y = m, m
        lineas = [("MR TECHNOLOGY", VLOCK, True),
                  (f"MODO {'LOCK' if self.lock is not None else 'VIGILANCIA'}", BLANCO, False),
                  (f"OBJ {len(visibles):02d}   VIVOS {vivos:02d}", BLANCO, False),
                  (f"ACT {activos:02d}   INACT {len(visibles) - activos:02d}", BLANCO, False),
                  (f"FPS {self.fps:4.1f}", GRIS, False)]
        alto = pin.medir("Hg", 13)[1]
        ancho = max(pin.medir(s, 13, b)[0] for s, _, b in lineas) + pin.g(14)
        pin.caja_translucida(img, x, y, x + ancho, y + alto * len(lineas) + pin.g(10), 0.45)
        for i, (s, c, b) in enumerate(lineas):
            pin.texto(img, s, x + pin.g(7), y + pin.g(5) + i * alto, c, 13, b)
        # reloj y lista de objetivos (arriba a la derecha)
        reloj = datetime.now().strftime("%Y-%m-%d  %H:%M:%S")
        tc = f"T+{int(t // 60):02d}:{t % 60:05.2f}"
        rw = max(pin.medir(reloj, 13)[0], pin.medir(tc, 13)[0])
        pin.texto(img, reloj, W_ - m - rw, m + pin.g(4), BLANCO, 13)
        pin.texto(img, tc, W_ - m - rw, m + pin.g(4) + alto, GRIS, 13)
        orden = sorted(visibles, key=lambda p: (p.id != self.lock, not p.activo, p.id))[:6]
        yy = m + pin.g(10) + 2 * alto
        for p in orden:
            marca = ">" if p.id == self.lock else " "
            d = f"{p.distancia:5.1f}m" if p.distancia else "   -- "
            s = f"{marca}{p.id:03d} {p.clase.upper()[:8]:<8} {'ACT' if p.activo else 'INA'} {d}"
            sw = pin.medir(s, 12)[0]
            pin.caja_translucida(img, W_ - m - sw - pin.g(6), yy, W_ - m + pin.g(2), yy + alto, 0.4)
            pin.texto(img, s, W_ - m - sw - pin.g(2), yy, VLOCK if p.id == self.lock else self._color(p), 12)
            yy += alto
        ayuda = ("K lock " + ("SÍ" if self.usar_lock else "NO") + " · CLIC fijar · TAB siguiente · U soltar · F pantalla completa · ESC salir")
        pin.texto(img, ayuda, m, H_ - m - pin.g(16), GRIS, 11)

    def cerrar(self):
        if self.reg:
            self.reg.cerrar()


class LectorVideo:
    """Lee (decodifica) los cuadros en otro hilo, unos cuadros por delante: mientras la tarjeta
    de video analiza un cuadro, el siguiente ya está listo."""

    def __init__(self, cap, adelanto=6):
        import queue
        import threading
        self.cap, self.q, self.vivo = cap, queue.Queue(maxsize=adelanto), True
        self.pedir_inicio = False
        self.hilo = threading.Thread(target=self._leer, daemon=True)
        self.hilo.start()

    def _leer(self):
        while self.vivo:
            if self.pedir_inicio:
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                self.pedir_inicio = False
            ok, f = self.cap.read()
            self.q.put((ok, f))
            if not ok:
                if not self.pedir_inicio:
                    return

    def read(self):
        return self.q.get()

    def reiniciar(self):
        """Volver al inicio (modo --repetir): vacía lo leído y relee desde el cuadro 0."""
        self.pedir_inicio = True
        self.hilo.join(timeout=2)
        while not self.q.empty():
            self.q.get_nowait()
        self.pedir_inicio = True
        import threading
        self.hilo = threading.Thread(target=self._leer, daemon=True)
        self.hilo.start()

    def release(self):
        self.vivo = False
        try:
            while True:
                self.q.get_nowait()
        except Exception:
            pass
        self.cap.release()


_NVENC = None


def hay_nvenc():
    """¿La tarjeta NVIDIA puede codificar el video? (NVENC: no gasta procesador ni la parte de IA de la GPU)"""
    global _NVENC
    if _NVENC is None:
        try:
            import subprocess
            import imageio_ffmpeg
            r = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                                "-i", "color=size=256x256:rate=30", "-t", "0.2", "-c:v", "h264_nvenc", "-f", "null", "-"],
                               capture_output=True, timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            _NVENC = r.returncode == 0
        except Exception:
            _NVENC = False
    return _NVENC


class EscritorVideo:
    """Guarda directo en H.264 de buena calidad con ffmpeg, a la resolución y los cuadros por
    segundo del original. Usa el codificador de la tarjeta NVIDIA (NVENC) si está; si no, x264 CRF 18.
    El MP4 sale listo para verse en el celular."""

    def __init__(self, ruta, fps, tam, crf=18):
        import imageio_ffmpeg
        w, h = tam[0] // 2 * 2, tam[1] // 2 * 2
        self.tam = (w, h)
        if hay_nvenc():
            codec, params = "h264_nvenc", ["-preset", "p5", "-rc", "vbr", "-cq", str(crf + 1), "-b:v", "0",
                                           "-movflags", "+faststart"]
        else:
            codec, params = "libx264", ["-crf", str(crf), "-preset", "veryfast", "-movflags", "+faststart"]
        self.gen = imageio_ffmpeg.write_frames(ruta, (w, h), fps=fps, codec=codec, pix_fmt_in="bgr24",
                                               pix_fmt_out="yuv420p", quality=None, macro_block_size=2,
                                               output_params=params)
        self.gen.send(None)

    def write(self, img):
        if (img.shape[1], img.shape[0]) != self.tam:
            img = cv2.resize(img, self.tam, interpolation=cv2.INTER_AREA)
        self.gen.send(np.ascontiguousarray(img))

    def release(self):
        try:
            self.gen.close()
        except Exception:
            pass


def procesar_video(entrada, salida, motor=None, progreso=None, max_cuadros=0, ceder=None, **opciones):
    """Procesa un archivo completo y guarda el video con HUD. Devuelve un resumen."""
    cap = cv2.VideoCapture(entrada)
    if not cap.isOpened():
        raise ValueError(f"No pude abrir el video: {entrada}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    if not (1 <= fps <= 240):
        fps = 30
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
    motor = motor or Motor(fps=fps, **opciones)
    cap = LectorVideo(cap)
    escritor, n, vistos = None, 0, {}
    while True:
        ok, frame = cap.read()
        if not ok or frame is None:
            break
        n += 1
        if ceder:          # la app: si alguien está usando la cámara en vivo, el video subido espera su turno
            ceder()
        vista, info = motor.procesar(frame, n / fps)
        for o in info["objetivos"]:
            vistos.setdefault(o["id"], o)
            if o["especie"]:
                vistos[o["id"]]["especie"] = o["especie"]
        if escritor is None:
            escritor = EscritorVideo(salida, fps, (vista.shape[1], vista.shape[0]))
        escritor.write(vista)
        if progreso and (n % 10 == 0):
            progreso(n, total)
        if max_cuadros and n >= max_cuadros:
            break
    cap.release()
    if escritor:
        escritor.release()
    motor.cerrar()
    conteo = {}
    for o in vistos.values():
        clave = o["clase"] + (f" ({o['especie']})" if o["especie"] else "")
        conteo[clave] = conteo.get(clave, 0) + 1
    return {"cuadros": n, "objetivos_distintos": len(vistos), "conteo": conteo}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fuente", default="0", help="número de webcam, archivo de video o rtsp://")
    ap.add_argument("--modelo", default=None, help="por defecto modelos/mi_rastreador.pt si existe")
    ap.add_argument("--conf", type=float, default=0.35)
    ap.add_argument("--guardar", default=None, help="guardar el video con el HUD")
    ap.add_argument("--sin-ventana", action="store_true")
    ap.add_argument("--sin-especies", action="store_true")
    ap.add_argument("--fov", type=float, default=65.0, help="campo de visión de la cámara (grados, lado largo)")
    ap.add_argument("--auto-lock", action="store_true", help="fijar solo el objetivo activo más rápido")
    ap.add_argument("--caos", action="store_true", help="prueba: clics y teclas al azar en cada cuadro")
    ap.add_argument("--max-cuadros", type=int, default=0)
    ap.add_argument("--sin-caras", action="store_true", help="no buscar ni guardar caras")
    ap.add_argument("--lock", action="store_true", help="empezar con el lock activado (K lo cambia)")
    ap.add_argument("--ventana", action="store_true", help="abrir en ventana en vez de pantalla completa (F cambia)")
    ap.add_argument("--repetir", action="store_true", help="repetir el video en bucle")
    ap.add_argument("--elegir", action="store_true", help="abrir una ventana para elegir el video")
    args = ap.parse_args()
    if args.elegir:
        import tkinter as tk
        from tkinter import filedialog
        raiz = tk.Tk()
        raiz.withdraw()
        raiz.attributes("-topmost", True)
        ruta = filedialog.askopenfilename(title="Elige un video para rastrear",
                                          initialdir=os.path.join(os.path.expanduser("~"), "Downloads"),
                                          filetypes=[("Videos", "*.mp4 *.mov *.avi *.mkv *.webm *.m4v"), ("Todos", "*.*")])
        raiz.destroy()
        if not ruta:
            raise SystemExit("No elegiste ningún video.")
        args.fuente = ruta

    fuente = int(args.fuente) if args.fuente.isdigit() else args.fuente
    cap = cv2.VideoCapture(fuente)
    if not cap.isOpened():
        raise SystemExit(f"No pude abrir la fuente: {args.fuente}")
    es_archivo = isinstance(fuente, str) and os.path.exists(fuente)
    fps_video = cap.get(cv2.CAP_PROP_FPS) or 30
    if not (1 <= fps_video <= 240):
        fps_video = 30
    motor = Motor(args.modelo, args.conf, fps_video, not args.sin_especies, args.fov, args.auto_lock,
                  caras=not args.sin_caras and not es_archivo)   # caras solo de cámaras en vivo, no de videos
    print(f"Modelo: {motor.ruta_modelo}")
    motor.usar_lock = args.lock
    if es_archivo:
        cap = LectorVideo(cap)

    ventana, estado = "MR Technology", {"clic": None, "escala": 1.0, "ox": 0, "oy": 0,
                                         "completa": not args.ventana}
    try:   # tamaño real de la pantalla (sin el escalado de Windows)
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
        pantalla = (ctypes.windll.user32.GetSystemMetrics(0), ctypes.windll.user32.GetSystemMetrics(1))
    except Exception:
        pantalla = (1920, 1080)

    def modo_ventana():
        cv2.setWindowProperty(ventana, cv2.WND_PROP_FULLSCREEN,
                              cv2.WINDOW_FULLSCREEN if estado["completa"] else cv2.WINDOW_NORMAL)
    if not args.sin_ventana:
        cv2.namedWindow(ventana, cv2.WINDOW_NORMAL)
        modo_ventana()
        try:
            cv2.setWindowProperty(ventana, cv2.WND_PROP_TOPMOST, 1)
        except cv2.error:
            pass
        cv2.setMouseCallback(ventana, lambda e, x, y, *_: estado.update(
            clic=((x - estado["ox"]) / estado["escala"], (y - estado["oy"]) / estado["escala"]))
            if e == cv2.EVENT_LBUTTONDOWN else None)
    escritor, n, pausa, t0, vista, accion = None, 0, False, time.time(), None, None
    rnd = random.Random(0)
    ritmo = {"t": time.perf_counter()}
    while True:
        if not pausa or vista is None:
            ok, frame = cap.read()
            if (not ok or frame is None) and args.repetir and es_archivo:
                cap.reiniciar()
                ok, frame = cap.read()
            if not ok or frame is None:
                break
            n += 1
            t = n / fps_video if es_archivo else time.time() - t0
            clic, estado["clic"] = estado["clic"], None
            if args.caos:
                h, w = frame.shape[:2]
                clic = (rnd.uniform(-50, w + 50), rnd.uniform(-50, h + 50)) if rnd.random() < 0.1 else None
                accion = rnd.choice([None] * 12 + ["siguiente", "centro", "soltar"])
            if clic is not None:   # el clic viene en píxeles de la vista (ya reducida por el motor)
                e = getattr(motor, "escala_entrada", 1.0)
                clic = (clic[0] / e, clic[1] / e)
            vista, _ = motor.procesar(frame, t, clic, accion)
            vista_hd = vista
            accion = None
            h, w = vista.shape[:2]
            if estado["completa"]:   # pantalla completa: el video ocupa toda la pantalla sin deformarse
                sw, sh = pantalla
                e = min(sw / w, sh / h)
                nw, nh = int(w * e), int(h * e)
                lienzo = np.zeros((sh, sw, 3), np.uint8)
                ox, oy = (sw - nw) // 2, (sh - nh) // 2
                lienzo[oy:oy + nh, ox:ox + nw] = cv2.resize(vista, (nw, nh), interpolation=cv2.INTER_LINEAR)
                vista = lienzo
                estado.update(escala=e, ox=ox, oy=oy)
            else:
                estado.update(escala=min(1.0, 1280 / w, 900 / h), ox=0, oy=0)
                if estado["escala"] < 1:
                    vista = cv2.resize(vista, (int(w * estado["escala"]), int(h * estado["escala"])))
            if args.guardar:
                if escritor is None:
                    escritor = EscritorVideo(args.guardar, fps_video if es_archivo else 20,
                                             (vista_hd.shape[1], vista_hd.shape[0]))
                escritor.write(vista_hd)
        if not args.sin_ventana:
            cv2.imshow(ventana, vista)
            if es_archivo and not pausa:   # a velocidad real: ni más rápido ni más lento que el video
                ritmo["t"] = max(ritmo["t"] + 1 / fps_video, time.perf_counter() - 0.25)
                time.sleep(max(0.0, ritmo["t"] - time.perf_counter()))
            k = cv2.waitKey(1) & 0xFF
            if k in (ord("q"), 27):
                break
            accion = {ord("p"): None, ord("u"): "soltar", 9: "siguiente", ord("l"): "centro"}.get(k)
            if k == ord("p"):
                pausa = not pausa
            if k == ord("k"):        # K = lock sí / no
                motor.usar_lock = not motor.usar_lock
            if k == ord("f"):        # F = pantalla completa / ventana
                estado["completa"] = not estado["completa"]
                modo_ventana()
        if args.max_cuadros and n >= args.max_cuadros:
            break
    cap.release()
    if escritor:
        escritor.release()
    motor.cerrar()
    cv2.destroyAllWindows()
    print(f"Listo: {n} cuadros. Registro en {os.path.join(AQUI, 'registros')}")


if __name__ == "__main__":
    main()
