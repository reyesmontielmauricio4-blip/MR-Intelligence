"""Pruebas unitarias rápidas de MR Intelligence (sin GPU). Uso: py -3 pruebas/unitarias.py  -> 'TODO BIEN' o la lista de fallas."""
import os
import sys
import traceback

AQUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, AQUI)
os.chdir(AQUI)
FALLAS, OK = [], []


def prueba(f):
    try:
        f()
        OK.append(f.__name__)
    except Exception:
        FALLAS.append((f.__name__, traceback.format_exc(limit=3)))
    return f


class P:
    """Pista mínima para probar funciones del motor."""
    def __init__(self, i, clase, caja):
        self.id, self.clase, self.caja, self.caja_suave = i, clase, caja, None


@prueba
def contador_de_flujo_cuenta_una_vez_por_sentido():
    import rastreador as R
    m = R.Motor.__new__(R.Motor); m.pistas = {}; m.linea = None
    R.Motor.poner_linea(m, (0, 100, 200, 100))
    vis = [P(0, "coche", (90, 40, 110, 60)), P(1, "coche", (90, 140, 110, 160)), P(2, "persona", (90, 40, 110, 60))]
    m._contar(vis, {0, 1, 2})
    vis[0].caja = (90, 140, 110, 160); vis[1].caja = (90, 40, 110, 60); vis[2].caja = (90, 70, 110, 90)
    for _ in range(3):
        m._contar(vis, {0, 1, 2})
    assert m.conteo["ab"] == 1 and m.conteo["ba"] == 1 and m.conteo["VEH"] == 2 and m.conteo["PER"] == 0, m.conteo
    R.Motor.poner_linea(m, None)
    assert m.linea is None


@prueba
def contador_ignora_cruces_fuera_del_segmento():
    import rastreador as R
    m = R.Motor.__new__(R.Motor); m.pistas = {}; m.linea = None
    R.Motor.poner_linea(m, (0, 100, 100, 100))
    p = P(0, "coche", (290, 40, 310, 60))
    m._contar([p], {0}); p.caja = (290, 140, 310, 160); m._contar([p], {0})
    assert m.conteo["ab"] + m.conteo["ba"] == 0, m.conteo


@prueba
def vista_suave_no_tiembla_con_ruido():
    import numpy as np
    import rastreador as R
    rng = np.random.default_rng(0)
    p = P(0, "coche", (100, 100, 200, 160))
    salidas = []
    for k in range(120):
        x = 100 + 3 * k
        p.caja_suave = (x + rng.normal(0, 2), 100 + rng.normal(0, 2), x + 100 + rng.normal(0, 2), 160 + rng.normal(0, 2))
        R._vista(p)
        salidas.append(np.array(p.caja_vista))
    s = np.array(salidas[10:])
    jit = np.abs(s[2:] - 2 * s[1:-1] + s[:-2]).max(axis=1)
    assert np.percentile(jit, 90) < 1.5, np.percentile(jit, 90)
    assert abs(s[-1][0] - (100 + 3 * 119)) < 15, s[-1][0]          # sigue al objeto


@prueba
def seguidor_distancia_forma_y_rango():
    import numpy as np
    import seguidor_rapido as SR

    class T:
        def __init__(self, xyxy, v):
            self.xyxy = np.array(xyxy, float)
            self.mean = np.array([0, 0, 1, 1, v[0], v[1], 0, 0], float)
            self._tlwh = np.array([xyxy[0], xyxy[1], xyxy[2] - xyxy[0], xyxy[3] - xyxy[1]], float)
    tr = [T((0, 0, 10, 10), (2, 0)), T((8, 0, 18, 10), (-2, 0))]
    de = [T((2, 0, 12, 10), (0, 0)), T((6, 0, 16, 10), (0, 0))]
    d = SR.distancia(tr, de)
    assert d.shape == (2, 2) and (d >= 0).all() and (d <= 1).all(), d
    assert d[0, 0] < d[0, 1] and d[1, 1] < d[1, 0], d                # la dirección favorece al correcto


@prueba
def traslape_calcula_fraccion():
    import rastreador as R
    assert abs(R._traslape((0, 0, 10, 10), (5, 0, 15, 10)) - 0.5) < 1e-6
    assert R._traslape((0, 0, 10, 10), (20, 20, 30, 30)) == 0


@prueba
def app_pc_v2_abre_y_cuenta():
    sys.argv = ["x"]
    from PySide6.QtWidgets import QApplication
    import mr_intelligence as M
    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(M.ESTILO)
    v = M.CentroMando()
    v.ult_info = {"objetivos": [{"id": 1, "familia": "VEH", "activo": True}], "conteo": {"ab": 3, "ba": 1}}
    v._refrescar_mando()
    for _ in range(120):            # los números cuentan animados hasta su valor
        v._animar()
    assert v.kpi["AB"].text() == "3" and v.kpi["BA"].text() == "1"
    v.entrada_escalonada()          # la entrada animada no truena
    v._modo_linea(True)
    assert v._puntos_linea == []
    v._modo_linea(False)
    v.close()


@prueba
def entrada_animada_se_dibuja():
    from PySide6.QtWidgets import QApplication
    import time
    import mr_splash as S
    app = QApplication.instance() or QApplication([])
    e = S.Entrada(); e.timer.stop()
    for t in (0.1, 1.0, 2.0, 3.0):
        e.t0 = time.perf_counter() - t
        assert not e.grab().isNull()
    e.close()


@prueba
def app_celular_paginas_responden():
    import app_celular as A
    c = A.app.test_client()
    assert c.get("/").status_code == 403                             # sin clave no entra
    c.set_cookie("clave", A.CLAVE)
    for ruta in ("/", "/manifest.json", "/sw.js", "/camaras", "/grabaciones", "/caras", "/eventos"):
        r = c.get(ruta)
        assert r.status_code == 200, (ruta, r.status_code)
    assert b"MR TECHNOLOGIES" in c.get("/").data
    assert c.get("/dron").status_code == 404                         # lo del dron ya no existe


@prueba
def sin_restos_del_dron():
    for f in ("mr_desktop.py", "mr_intelligence.py", "app_celular.py"):
        t = open(f, encoding="utf-8").read().lower()
        assert "fuente_dron" not in t and "dron.control" not in t, f
    assert not os.path.exists("dron") and not os.path.exists("fuente_dron.py")



@prueba
def punto_cabeza_relativo_al_cuadro():
    import numpy as np
    import rastreador as R
    kp = np.zeros((17, 3))
    kp[:5] = [[50, 20, .9], [47, 18, .9], [53, 18, .9], [44, 20, .9], [56, 20, .9]]   # nariz, ojos, orejas
    u, v = R._cabeza_rel(kp, (30, 10, 70, 130))
    assert abs(u - 0.5) < 0.01 and abs(v - (19.2 - 10) / 120) < 0.01
    kp[:5, 2] = 0.1                                   # cara no visible -> None (se usa el punto por defecto)
    assert R._cabeza_rel(kp, (30, 10, 70, 130)) is None


@prueba
def banda_cabeza_hombros_separa_personas_encimadas():
    import numpy as np
    import seguidor_rapido as S

    class T:
        def __init__(self, b):
            self.xyxy, self.cls, self.mean = np.array(b, float), 0, None
    tr, de = [T([0, 0, 40, 120]), T([25, 10, 65, 130])], [T([2, 0, 42, 120]), T([27, 10, 67, 130])]
    viejo = S.BANDA
    try:
        S.BANDA = 0
        c0 = S.distancia(tr, de)
        S.BANDA = 0.6
        c1 = S.distancia(tr, de)
    finally:
        S.BANDA = viejo
    assert (c1[0, 1] - c1[0, 0]) > (c0[0, 1] - c0[0, 0])   # la persona correcta queda más clara
    assert c1[0, 0] < c1[0, 1] and c1[1, 1] < c1[1, 0]


# ---------- v1.8 ----------
def _girar(ang, esc, w=1280, h=720):
    import cv2
    return cv2.getRotationMatrix2D((w / 2, h / 2), ang, esc)


@prueba
def camara_que_gira_no_despega_la_caja():
    """Un coche quieto en una esquina, con la cámara girando y haciendo zoom: la caja debe quedar encima y estar INACTIVO."""
    import numpy as np
    import rastreador as R
    A = _girar(0.8, 1.004)
    p = R.Pista(1, "coche"); c = np.array([1000.0, 600.0]); tam = np.array([80.0, 50.0]); t = 0.0
    for k in range(60):
        if k:
            p.mover_camara(A)
            c = A[:, :2] @ c + A[:, 2]; tam = tam * 1.004
            u, v = p.centro()
            assert abs(u - c[0]) < 0.01 and abs(v - c[1]) < 0.01, (k, u, v, c)      # la predicción ya cae encima
        t += 1 / 30
        p.actualizar(t, (*(c - tam / 2), *(c + tam / 2)), p.off, None, None, 0.9)
        p.estimar_medidas(1000, t)
    assert not p.activo and p.kmh == 0, (p.activo, p.kmh, p.rel, p.crece)


@prueba
def objeto_que_si_se_mueve_sale_activo_con_camara_girando():
    import numpy as np
    import rastreador as R
    A = _girar(0.5, 1.0); p = R.Pista(1, "coche"); c = np.array([300.0, 300.0]); t = 0.0
    for k in range(60):
        if k:
            p.mover_camara(A); c = A[:, :2] @ c + A[:, 2] + (4, 0)
        t += 1 / 30
        p.actualizar(t, (c[0] - 40, c[1] - 25, c[0] + 40, c[1] + 25), p.off, None, None, 0.9); p.estimar_medidas(1000, t)
    assert p.activo and p.kmh > 1


@prueba
def el_tipo_se_corrige_por_votos():
    import rastreador as R
    p = R.Pista(1, "camion")
    p.votar_clase("camion", 0.5)
    for _ in range(3):
        p.votar_clase("coche", 0.9)
    assert p.clase == "coche"
    p.votar_clase("camion", 0.9)
    assert p.clase == "coche"                      # un solo voto en contra no lo cambia


@prueba
def camaras_en_hilos_distintos_no_se_mezclan():
    import threading
    import numpy as np
    import seguidor_rapido as S

    class T:
        def __init__(self):
            self.mean = np.array([10.0, 10, 1, 20, 0, 0, 0, 0])
    a, b = T(), T(); listo, sigue = threading.Event(), threading.Event()

    def otra():
        S.poner_camara((50.0, 0.0)); listo.set(); sigue.wait(5); S._mover_con_camara([b]); S.poner_camara()
    h = threading.Thread(target=otra); h.start(); listo.wait(5)
    S._mover_con_camara([a]); sigue.set(); h.join()
    assert a.mean[0] == 10 and b.mean[0] == 60, (a.mean[0], b.mean[0])


@prueba
def la_caja_sale_pegada_a_la_deteccion():
    """El seguidor entrega la caja del detector, no la del filtro de Kalman (que se atrasa cuando el objeto frena)."""
    import numpy as np
    import torch
    import seguidor_rapido as S
    from ultralytics.engine.results import Boxes
    from ultralytics.trackers.byte_tracker import BYTETracker
    from ultralytics.utils import IterableSimpleNamespace, YAML
    tr = BYTETracker(IterableSimpleNamespace(**YAML.load("trackers/bytetrack_lock.yaml")))
    for k in range(30):
        x = 10.0 * min(k, 20)                      # avanza y frena en seco
        d = np.array([[x, 50, x + 60, 90, 0.9, 2]], np.float32)
        r = tr.update(Boxes(torch.from_numpy(d), (720, 1280)).numpy(), None)
        assert S.CRUDA == 0 or np.abs(r[0][:4] - d[0, :4]).max() < 0.5, (k, r[0][:4], d[0, :4])
    assert int(r[0][4]) == 1


@prueba
def la_app_dibuja_la_caja_encima_aunque_la_camara_gire_y_la_ia_vaya_atrasada():
    import numpy as np
    import mr_desktop as D
    A = _girar(1.0, 1.003); o = type("T", (), {})(); o._res = None
    c, tam, hist = np.array([1050.0, 620.0]), np.array([90.0, 60.0]), {}
    for n in range(1, 90):
        c = A[:, :2] @ c + A[:, 2]; tam = tam * 1.003
        hist[n] = [*(c - tam / 2), *(c + tam / 2)]
        if n > 2 and n % 2 == 0:                                   # resultado de hace 2 cuadros
            o._res = (n - 2, {"objetivos": [{"id": 1, "caja": hist[n - 2]}]})
        D.Trabajador._mover_camara(o, n, A)
        r = D.Trabajador._proyectar(o, n)
        if n > 4:
            e = np.abs(np.array(r["objetivos"][0]["caja"]) - hist[n]).max()
            assert e < 1.0, (n, e)
    D.Trabajador._mover_camara(o, 90, None)                        # cámara quieta: no truena ni acumula de más
    assert len(o._cam) <= 40


@prueba
def cada_programa_usa_el_modelo_activo():
    import modelos_mr as M
    for nivel, t in M.TAM.items():
        ruta, tam = M.modelo(nivel)
        assert tam == t and ruta.endswith((".engine", ".onnx", ".pt")), (ruta, tam)
    assert M.tam("x/mr_v18_640.engine") == 640 and M.tam("mr_v18.pt", "rapido") == 640
    for f in ("mr_desktop.py", "mr_intelligence.py", "app_celular.py"):
        assert "yolo11m_960" not in open(f, encoding="utf-8").read(), f        # nadie se queda con un modelo fijo viejo


# ---------- v1.9 ----------
def _seguir(pasos, camara=None, **k):
    """pasos = lista de listas de cajas; devuelve los números que dio el seguidor en C++ en cada cuadro, en el orden de las cajas."""
    import numpy as np
    from nucleo import SeguidorMR
    s, sal = SeguidorMR(**k), []
    for cajas in pasos:
        r = s.paso(np.array([[*c, 0.9, 0] for c in cajas], np.float32).reshape(-1, 6), camara)
        o = {int(f[7]): int(f[4]) for f in r}
        sal.append([o.get(i) for i in range(len(cajas))])
    return sal


@prueba
def nucleo_conserva_el_numero_al_cruzarse_y_al_taparse():
    # dos personas se cruzan de frente
    r = _seguir([[(100 + 8 * i, 100, 140 + 8 * i, 220), (400 - 8 * i, 104, 440 - 8 * i, 224)] for i in range(38)])
    assert r[-1] == r[2], (r[2], r[-1])
    # una se tapa 20 cuadros y vuelve
    v = lambda i: (100 + 3 * i, 100, 140 + 3 * i, 220)
    r = _seguir([[v(i)] if not 15 <= i < 35 else [] for i in range(50)])
    assert r[45] == r[10], (r[10], r[45])


@prueba
def nucleo_aguanta_basura():
    import numpy as np
    from nucleo import SeguidorMR, juntar
    s = SeguidorMR()
    for d in (np.zeros((0, 6)), np.array([[5, 5, 5, 5, .9, 0]]), np.array([[np.nan, 0, 10, 10, .9, 0]]), np.array([[0, 0, np.inf, 10, .9, 0]]), np.random.rand(900, 6) * 1000):
        r = s.paso(d)
        assert np.isfinite(r).all() and len(r) <= 1024
    assert len(juntar(np.zeros((0, 6)))) == 0
    c = np.array([[0, 0, 100, 50, .9, 2], [2, 1, 101, 51, .6, 7], [300, 0, 400, 50, .8, 2]], np.float32)
    assert len(juntar(c)) == 2                              # coche y camión en el mismo lugar = un solo objeto


@prueba
def nucleo_sigue_con_la_camara_en_movimiento():
    A = [1, 0, 60, 0, 1, -25]                               # la cámara brinca 65 px por cuadro: más que la persona de ancha
    r = _seguir([[(100 + 60 * i, 900 - 25 * i, 130 + 60 * i, 970 - 25 * i)] for i in range(20)], A)
    assert len({x[0] for x in r[1:]}) == 1, r


@prueba
def nucleo_mide_el_movimiento_de_la_camara():
    import ctypes as C
    import cv2
    import numpy as np
    from nucleo import _cargar
    L, p = _cargar(), lambda a, t: a.ctypes.data_as(C.POINTER(t))
    im = cv2.GaussianBlur(np.random.default_rng(3).integers(0, 255, (54, 96), np.uint8), (0, 0), 1)
    im = cv2.resize(im, (1280, 720), interpolation=cv2.INTER_CUBIC)
    M = cv2.getRotationMatrix2D((640, 360), 1.5, 1.02); M[:, 2] += (18, -9)
    b = cv2.warpAffine(im, M, (1280, 720), borderMode=cv2.BORDER_REFLECT)
    q = [cv2.resize(x, (192, 108), interpolation=cv2.INTER_AREA).copy() for x in (im, b)]
    A = np.zeros(6, np.float32)
    assert L.mr_camara(p(q[0], C.c_ubyte), p(q[1], C.c_ubyte), 192, 108, p(A, C.c_float)) > 10
    A = A.reshape(2, 3).astype(float); A[:, 2] *= 1280 / 192
    x = np.array([[200, 200, 1], [1000, 500, 1.0]])
    assert np.abs(x @ A.T - x @ M.T).max() < 2.5, A
    assert L.mr_camara(p(np.zeros((108, 192), np.uint8), C.c_ubyte), p(q[1], C.c_ubyte), 192, 108, p(np.zeros(6, np.float32), C.c_float)) == 0


@prueba
def detector_devuelve_las_cajas_en_su_lugar():
    import numpy as np
    import detector_mr as D
    for ruta, forma in (("mr_v19_1280x736.engine", (720, 1280)), ("mr_v19_1280x736.engine", (1080, 1920)), ("mr_v19_640x640.engine", (720, 1280)), ("mr_v19_1280x736.engine", (900, 506))):
        d = D.DetectorMR.__new__(D.DetectorMR); d.ruta, (d.h, d.w), d._parado = ruta, D.medidas(ruta), False
        h, w = forma; caja = np.array([w * .25, h * .5, w * .35, h * .9])
        im = np.zeros((h, w, 3), np.uint8); im[int(caja[1]):int(caja[3]), int(caja[0]):int(caja[2])] = 255

        def red(x):                                         # red de mentira: encuentra el rectángulo blanco
            y, xx = np.nonzero(x[..., 0] > 200)
            a, b, c, e = xx.min(), y.min(), xx.max() + 1, y.max() + 1
            return np.array([[(a + c) / 2 / d.w, (b + e) / 2 / d.h, (c - a) / d.w, (e - b) / d.h, .9, 0], [.5, .5, .1, .1, .05, 0]], np.float32)
        d.red = red
        r = d.predict(im, conf=.3, classes=[0])[0].boxes.data.cpu().numpy()
        assert len(r) == 1 and np.abs(r[0, :4] - caja).max() < 4, (ruta, forma, r, caja)
    assert D.es_mio("mr_v19_640x640.onnx") and not D.es_mio("mr_v18_640.engine") and not D.es_mio("yolo11m.pt")


@prueba
def ia_local_recibe_los_datos_ya_contados():
    import ia_local as I
    t = I.en_pantalla({"objetivos": [{"clase": "persona", "activo": True}] * 3 + [{"clase": "coche", "activo": False}] * 2})
    assert "persona: 3 en total, 3 moviéndose y ninguno sin moverse" in t and "coche: 2 en total, ninguno moviéndose y 2 sin moverse" in t, t
    assert "no se ve" in I.en_pantalla(None) and "no se ve" in I.en_pantalla({"objetivos": []})
    assert I.preguntar("   ") == "Escribe una pregunta."
    assert not I._S.vivo()                                  # nada de esto prende la IA


# ---------- v1.9: defectos del motor ----------
class _Detector:
    """Detector de mentira: entrega las cajas que la prueba le ponga en .d"""
    masks = None

    def __init__(self):
        import detector_mr as D
        self.names, self.d, self._r = D.DetectorMR.names, [], D._Resultado

    def predict(self, im, **_):
        import numpy as np
        return [self._r(np.array(self.d, np.float32).reshape(-1, 6))]


def _motor(**ajustes):
    """El Motor de verdad con el detector de mentira, sin verificador, huellas ni registro (la prueba prende lo que necesite)."""
    import rastreador as R
    d = _Detector(); R._PRECARGADOS[os.path.abspath("prueba.onnx")] = d
    m = R.Motor("prueba.onnx", especies=False, registro=False, caras=False)
    m.verificar = m.usar_reid = False
    for k, v in ajustes.items():
        setattr(m, k, v)
    return m, d


def _escena(cajas, corrida=0):
    """Imagen con textura y un bloque con otra textura por cada caja; corrida = cuánto se ha movido la cámara."""
    import cv2
    import numpy as np
    if not hasattr(_escena, "fondo"):
        r = np.random.default_rng(0); t = lambda h, w, s: cv2.normalize(cv2.GaussianBlur(r.integers(0, 255, (h, w, 3), np.uint8), (0, 0), s), None, 0, 255, cv2.NORM_MINMAX)
        _escena.fondo, _escena.ropa = t(720, 2000, 3), t(300, 120, 4)
    im = _escena.fondo[:, corrida:corrida + 1280].copy()
    for x1, y1, x2, y2 in cajas:
        im[y1:y2, x1:x2] = cv2.resize(_escena.ropa, (x2 - x1, y2 - y1))
    return im


@prueba
def persona_bien_vista_no_se_pierde_por_un_cuerpo_flojo():
    """La caja visible trae 0.90 y su cuerpo completo casi nada: sale UNA persona con 0.90, en la app y en el banco."""
    import numpy as np
    import detector_mr as D
    for flojo in (0.12, 0.004):
        d = D.DetectorMR.__new__(D.DetectorMR); d.ruta, d.h, d.w, d._parado = "", 736, 1280, False
        d.red = lambda x: np.array([[.5, .5, .1, .40, .90, 0], [.5, .5, .1, .42, flojo, 80]], np.float32)
        r = d.predict(np.zeros((720, 1280, 3), np.uint8), conf=0.10, classes=[0])[0].boxes.data.cpu().numpy()
        assert len(r) == 1 and r[0, 4] > 0.89 ** D.ESCALA, (flojo, r)


@prueba
def persona_reenganchada_sigue_visible_con_poca_confianza():
    """Vuelve con número nuevo y se une a su pista vieja: ya no es "nueva", así que no se le pide 0.50 en cada cuadro."""
    import numpy as np

    class Huellas:
        recorte_bueno = staticmethod(lambda *a: True)
        def calcular(self, im, cajas): return [np.ones(4) / 2 for _ in cajas]
    m, d = _motor(usar_reid=True, _huellas=Huellas(), _parecido=lambda a, b: float(a @ b)); b, ve = (500, 200, 580, 440), []
    for i in range(200):
        falta = 40 <= i < 110                                 # el seguidor la olvida, el motor todavía no
        d.d = [] if falta else [[*b, 0.8 if i < 40 or i < 130 else 0.42, 0]]
        n = len(m.procesar(_escena([] if falta else [b]), i / 30, dibujar=False)[1]["objetivos"])
        if i >= 135:
            ve.append(n)
    assert m._alias and min(ve) == 1, (m._alias, np.mean(ve))


@prueba
def verificador_acepta_a_una_persona_medio_tapada():
    """YOLO11x marca solo lo visible (un tercio) y D-FINE el cuerpo entero: es la misma persona. Una caja de otro lado no la confirma."""
    import torch
    from types import SimpleNamespace as N
    for vista, debe in (((600, 200, 690, 300), True), ((640, 420, 780, 520), False)):
        m, d = _motor(verificar=True); caja, n = (600, 200, 700, 500), 0; x0, y0 = 600 - 196, 200 - 196      # el recorte empieza 0.6 del lado + 16 antes
        r = N(boxes=N(xyxy=torch.tensor([[vista[0] - x0, vista[1] - max(0, y0), vista[2] - x0, vista[3] - max(0, y0)]]).float(), cls=torch.tensor([0.0]), conf=torch.tensor([0.95])))
        m._verif, m._nombres_v = N(predict=lambda *a, **k: [r]), {0: "person"}
        for i in range(60):
            d.d = [[*caja, 0.52, 0]]
            n += len(m.procesar(_escena([(600, 200, 690, 300)]), i / 30, dibujar=False)[1]["objetivos"])
        assert (n > 40) == debe, (vista, n)


@prueba
def el_lock_no_se_cae_ni_brinca_al_vecino_por_un_cuadro_fallado():
    a, b = (500, 200, 580, 440), (600, 200, 680, 440)
    for vecino in (False, True):                             # en el cuadro 60 no se ve a nadie, o solo al vecino
        m, d = _motor(usar_lock=True)
        for i in range(70):
            d.d = [[*a, .9, 0], [*b, .9, 0]] if i != 60 else [[*b, .9, 0]] if vecino else []
            info = m.procesar(_escena([a, b]), i / 30, clic=(540, 300) if i == 40 else None, dibujar=False)[1]
            if i == 45:
                fijado = info["lock"]
        assert fijado is not None and info["lock"] == fijado, (vecino, fijado, info["lock"])


@prueba
def al_soltar_el_lock_la_prediccion_sigue_a_la_persona():
    m, d = _motor(usar_lock=True)
    for i in range(90):
        x = 100 + 6 * i; d.d = [[x, 200, x + 80, 440, .9, 0]]
        m.procesar(_escena([(x, 200, x + 80, 440)]), i / 30, clic=(x + 40, 300) if i == 20 else None, accion="soltar" if i == 30 else None, dibujar=False)
    p = next(iter(m.pistas.values()))
    assert m.lock is None and abs(m._prediccion(p, 0, p.off, p.id == m.lock)[0] - p.centro()[0]) < 30, (m._prediccion(p, 0, p.off, False), p.centro())


@prueba
def el_lock_reenganchado_no_comparte_filtros_con_la_pista_vieja():
    """Compartidos, la cámara corría la mira dos veces por cuadro y el cuadro fijado se despegaba."""
    import rastreador as R
    p, q = R.Pista(1, "persona"), R.Pista(2, "persona")
    for x in (p, q):
        x.actualizar(0.0, (100, 100, 150, 220), x.off, None, None, 0.9)
    f, g = p.f_mira, p.f_gate
    R.Motor._transferir(p, q)
    assert q.f_mira is f and q.f_gate is g and p.f_mira is not f and p.f_gate is not g


# ---------- v1.9: defectos de la medición (con esto se decide qué modelo se instala) ----------
def _v19():
    for d in ("v19", "pruebas"):
        if os.path.join(AQUI, d) not in sys.path:
            sys.path.insert(1, os.path.join(AQUI, d))


@prueba
def el_banco_no_cobra_motos_ni_bicis_que_nadie_etiqueto():
    _v19()
    import banco_v18 as B
    o = [{"clase": c, "familia": "VEH"} for c in ("coche", "moto", "bicicleta", "camion")]
    assert [x["clase"] for x in B.cuentan("camaras", o)] == ["coche", "camion"]
    assert B.cuentan("dron", o) == o and B.cuentan("personas", o) == o              # VisDrone sí las etiqueta


@prueba
def el_banco_distingue_con_que_motor_se_midio():
    """banco_dibujo guarda lo que da el motor: si cambia el código, una perilla o las detecciones, hay que rehacerlo."""
    _v19()
    import tempfile
    import banco_v18 as B
    a = B.huella(); assert a == B.huella()
    os.environ["MR_PRUEBA"] = "1"
    try:
        assert B.huella() != a
    finally:
        del os.environ["MR_PRUEBA"]
    with tempfile.TemporaryDirectory() as t:
        f = os.path.join(t, "d.npz"); r = []
        for x in (b"uno", b"dos"):
            with open(f, "wb") as s:
                s.write(x)
            r.append(B.huella(f))
    assert len({a, *r}) == 3


@prueba
def el_banco_del_dibujo_da_la_misma_huella_a_dos_modelos():
    """Lo guardado depende de las detecciones, pero la huella que se imprime es solo del motor: si no, nunca se podrían comparar dos modelos."""
    _v19()
    import concurrent.futures as F
    import pickle
    import shutil
    import tempfile
    argv, ejecutor, vueltas = sys.argv, F.ProcessPoolExecutor, []

    class Falso:
        def __init__(self, n): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def map(self, f, tareas):
            vueltas.append(1); return ["resultado"]
    sys.argv = ["x", "uno"]
    try:
        import banco_dibujo as D
        cache, D.B.CACHE, nombre, F.ProcessPoolExecutor = D.B.CACHE, tempfile.mkdtemp(), D.CACHE_N, Falso
        try:
            con, dentro = [], []
            for D.CACHE_N in ("uno", "dos", "dos"):
                n = f"{D.B.CACHE}/{D.CACHE_N}"
                with open(n + "_dron.npz", "wb") as a:
                    a.write(D.CACHE_N.encode())
                sec, h = D.del_motor(n + "_motor.pkl", [("dron", "dron", "x")]); con.append(h)
                assert sec == ["resultado"]
                with open(n + "_motor.pkl", "rb") as a:
                    dentro.append(pickle.load(a)["con"])
        finally:
            shutil.rmtree(D.B.CACHE); D.B.CACHE, D.CACHE_N = cache, nombre
    finally:
        sys.argv, F.ProcessPoolExecutor = argv, ejecutor; os.environ.pop("MR_CACHE_DIBUJO", None)
    assert len(set(con)) == 1 and len(set(dentro)) == 2 and len(vueltas) == 2, (con, dentro, vueltas)


@prueba
def unir_modelos_no_le_quita_confianza_al_cuerpo_completo():
    _v19()
    import numpy as np
    import juez as J
    con = np.array([[10, 10, 50, 110, .9, 0], [10, 10, 50, 120, .9, 80]], float); sin = np.array([[10, 10, 50, 110, .9, 0]], float)
    r = {int(x[5]): x[4] for x in J.unir([con, sin], [1.0, 1.0])}
    assert abs(r[0] - .9) < 1e-6 and abs(r[80] - .9) < 1e-6, r
    solo = np.array([[200, 10, 240, 110, .9, 2]], float)      # un coche que solo vio uno de los dos: ahí sí vale la mitad
    assert abs(J.unir([con, solo], [1.0, 1.0])[:, 4][J.unir([con, solo], [1.0, 1.0])[:, 5] == 2][0] - .45) < 1e-6


@prueba
def el_juez_cuenta_a_las_personas_inventadas():
    """Un maniquí que solo sale como "cuerpo completo" (0.60) es una persona inventada; con 0.45 solo cuenta de noche."""
    _v19()
    import tempfile
    import cv2
    import numpy as np
    import detector_mr as D
    import juez as J
    antes = J.fotos, J.como_app
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(t + "/images"); os.makedirs(t + "/labels"); L = []
        for i, et in enumerate(("0 .5 .5 .2 .4\n", "56 .5 .5 .2 .4\n", None)):      # con gente, una silla y sin nada etiquetado
            L.append(f"{t}/images/{i}.jpg"); cv2.imwrite(L[-1], np.full((48, 64, 3), 100 + i, np.uint8))
            if et:
                with open(f"{t}/labels/{i}.txt", "w") as f:
                    f.write(et)

        def app(s, nivel):
            d = D.DetectorMR.__new__(D.DetectorMR); d.ruta, d.h, d.w, d._parado = "", 640, 640, False
            d.red = lambda x: np.array([[.5, .5, .2, .4, .1, 0], [.5, .5, .2, .4, (.6 if x[0, 0, 0] < 102 else .45) ** (1 / D.ESCALA), 80]], np.float32)
            return lambda im: d.predict(im, conf=.1, classes=[0])[0].boxes.data.cpu().numpy()
        try:
            J.fotos, J.como_app = lambda c, tam: L, app
            r = J.medir("x", "inventadas", "busca", t + "/hoja.jpg"); hoja = cv2.imread(t + "/hoja.jpg")
        finally:
            J.fotos, J.como_app = antes
    assert r["n"] == 2 and r["0.5"] == (1, 1) and r["0.4"] == (2, 2) and r["0.7"] == (0, 0), r
    assert "conf 0.5: 1 personas en 1 fotos" in J.texto("inventadas", r)
    assert hoja.shape == (220, 7 * 204, 3) and hoja[:200, :204].max() > 90 and hoja[:, 204:].max() < 20      # un solo recorte: el de 0.60


@prueba
def el_juez_mide_a_cada_modelo_como_se_instala():
    """640 estirado y 1280x736 en franja, con las fotos verticales en el modelo parado; y se niega a comparar uno a 640 con otro a 1280."""
    _v19()
    import numpy as np
    import dfine_mr as N
    import juez as J
    s, vio, antes = "dfine:x:640,1280x736:estira,franja:modelos/mr_v19.pth", [], N.Predictor

    class Falso:
        def __init__(self, pesos, letra="x", tam=640, ajuste="estira"):
            vio.append((pesos, tam, ajuste))
        def lote(self, ims): return []
        def red(self, x):
            vio.append(x.shape[1:3]); return np.zeros((1, 400, 6), np.float32)
    try:
        N.Predictor = Falso
        J.abrir(s, "general"); J.abrir(s, "dron")
        assert vio == [("modelos/mr_v19.pth", 640, "estira"), ("modelos/mr_v19.pth", (736, 1280), "franja")], vio
        f = J.como_app(s); vio.clear()                       # el nombre final de los pesos no se confunde con un modelo convertido
        f(np.zeros((720, 1280, 3), np.uint8)); f(np.zeros((640, 480, 3), np.uint8))
        assert vio == [(736, 1280), (1280, 736)], vio
    finally:
        N.Predictor = antes
    for m in (s, "modelos/mr_v18.pt"):
        for k in ("general", "dron", "inventadas", "inventadas_hd"):
            J.revisar(m, k)
    for m, k in (("modelos/mr_v18_640.engine", "inventadas_hd"), ("modelos/mr_v19_1280x736.engine", "inventadas"), ("dfine:x:640:estira:a.pth", "inventadas_hd"), ("modelos/mr_v19_640x640.engine", "general")):
        try:
            J.revisar(m, k)
        except AssertionError:
            continue
        raise AssertionError(f"dejó medir {m} en {k}")


@prueba
def d_fine_se_mide_con_la_forma_y_las_cajas_de_la_app():
    """Video 4:3 a 1280x736 como el modelo instalado, y 175 personas con sus dos cajas: ninguna se queda fuera del corte."""
    _v19()
    import numpy as np
    import torch
    import detector_mr as D
    import dfine_mr as N
    import instalar_modelos as I
    import juez as J
    assert J.PRECISO == I.MEDIDAS["preciso"][::-1] and J.lado("1280x736") == J.PRECISO and J.lado("640") == 640

    def red(x):
        l, b = torch.full((1, 300, 81), -9.0), torch.rand(1, 300, 4, generator=torch.Generator().manual_seed(0)) * .2 + .4
        l[0, :175, 0], l[0, 125:, 80] = 2.0, 1.0               # 175 visibles y 175 cuerpos en las 300 consultas
        return {"pred_logits": l, "pred_boxes": b}
    p = N.Predictor.__new__(N.Predictor); p.alto, p.ancho, p.ajuste, p.d, p.m = 736, 1280, "franja", "cpu", red
    im = np.random.default_rng(0).integers(0, 255, (480, 640, 3), np.uint8)
    d = D.DetectorMR.__new__(D.DetectorMR); d.h, d.w = 736, 1280
    x, e = p.preparar(im); y, *f = d._preparar(im)
    assert np.array_equal(x, y) and np.allclose(e, f)
    r = p.lote([im])[0]
    assert (r[r[:, 4] > .5][:, 5] == 0).sum() == 175 and (r[r[:, 4] > .5][:, 5] == 80).sum() == 175, len(r)
    assert r[:, :4].max() <= 640 and r[:, [1, 3]].max() <= 480


def _red_chica():
    """Una entrada como las de D-FINE con una varianza que no cabe en 16 bits."""
    import torch
    from collections import OrderedDict
    from types import SimpleNamespace as N
    torch.manual_seed(0); s = torch.nn.Sequential(OrderedDict(conv=torch.nn.Conv2d(3, 4, 1, bias=False), norm=torch.nn.BatchNorm2d(4))).eval()
    s.norm.running_var[:] = torch.tensor([1.0, 40.0, 9e4, 1.7e5]); s.norm.running_mean[:] = torch.tensor([0.0, 1.0, -30.0, 50.0])
    return N(encoder=N(input_proj=torch.nn.ModuleList([s])), decoder=N(input_proj=torch.nn.ModuleList([torch.nn.Identity()]), reg_scale=torch.nn.Parameter(torch.tensor([8]), requires_grad=False)))


@prueba
def exportar_no_mata_canales_al_pasar_a_16_bits():
    import torch
    import exportar as X
    r, x = _red_chica(), torch.rand(1, 3, 8, 8) * 500
    a = r.encoder.input_proj[0](x)
    assert X.rotos({k: v.half() for k, v in r.encoder.input_proj.state_dict().items() if v.is_floating_point()})      # así se dañaba
    X.fundir(r); b = r.encoder.input_proj[0](x)
    assert torch.allclose(a, b, atol=1e-4) and isinstance(r.encoder.input_proj[0], torch.nn.Conv2d) and isinstance(r.decoder.input_proj[0], torch.nn.Identity)
    assert r.decoder.reg_scale.is_floating_point()            # entero, en 16 bits detenía la red por mezclar tipos
    c = r.encoder.input_proj.half()[0](x.half())
    assert c.isfinite().all() and (b - c).abs().max() < 0.002 * b.abs().max() and c[0, 3].std() > 0.1, (b - c).abs().max()


@prueba
def reparar_regresa_las_estadisticas_que_no_caben_en_16_bits():
    import tempfile
    import torch
    import exportar as X
    k, dec = "encoder.input_proj.2.norm.running_var", "decoder.input_proj.0.norm.running_var"
    base = {k: torch.tensor([1.0, 9e4]), dec: torch.tensor([4.0, 8.0]), "a.weight": torch.tensor([1.0, 2.0])}
    fino = {k: base[k].half(), dec: torch.tensor([2.75, 5.5]).half(), "a.weight": torch.tensor([1.5, 2.5]).half()}
    with tempfile.TemporaryDirectory() as t:
        p, e, s = t + "/partida.pth", t + "/final.pt", t + "/listo.pth"
        torch.save({"model": base}, p); torch.save({"ema": {"module": fino}}, e)
        X.reparar(e, p, s); r = X.leer(s)
        assert not X.rotos(r) and torch.equal(r[k], base[k]) and torch.equal(r["a.weight"], fino["a.weight"])
        assert torch.equal(r[dec], fino[dec])                 # la del decodificador sí se entrena: no se pisa
        for mal in ({**fino, "a.weight": torch.tensor([float("nan"), 1.0])}, {**fino, k: torch.tensor([3.0, 9e4])}):      # otro daño, u otra partida
            torch.save({"ema": {"module": mal}}, e)
            try:
                X.reparar(e, p, s)
            except AssertionError:
                continue
            raise AssertionError("aceptó unos pesos que no debía")


@prueba
def la_caja_es_la_misma_en_pc_y_celular():
    """reticula.py y movil/app/reticula.js dibujan las mismas esquinas: lejos dos, muy cerca o fijado cuatro."""
    import json, shutil, subprocess
    import reticula as RT
    casos = [((100, 100, 130, 180), False), ((100, 100, 200, 300), False), ((50, 60, 250, 500), False), ((100, 100, 200, 300), True), ((5, 5, 15, 20), False)]
    assert [len(RT.forma(c, 1.0, f)["esquinas"]) for c, f in casos] == [2, 2, 4, 4, 2]
    if not shutil.which("node"):
        return
    js = """const { reticula } = await import("file:///" + process.argv[1]); const S = [];
    for (const [[x, y, R, B], fijo] of JSON.parse(process.argv[2])) { let P = []; const c = new Proxy({ globalAlpha: 1, moveTo(a, b) { P.push([[a, b]]); }, lineTo(a, b) { P.at(-1).push([a, b]); } }, { get: (o, k) => k in o ? o[k] : () => { }, set: (o, k, v) => (o[k] = v, true) }); reticula(c, x, y, R - x, B - y, 1, { color: "#fff", fijo }); S.push(P); }
    console.log(JSON.stringify(S));"""
    r = subprocess.run(["node", "--input-type=module", "-e", js, os.path.join(AQUI, "movil", "app", "reticula.js").replace("\\", "/"), json.dumps(casos)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-400:]
    for (c, f), d in zip(casos, json.loads(r.stdout)):
        p = RT.forma(c, 1.0, f)["esquinas"]
        assert len(p) == len(d) and all(abs(a - b) < 1e-6 for e, g in zip(p, d) for u, v in zip(e, g) for a, b in zip(u, v)), (c, f)


if __name__ == "__main__":
    for n in OK:
        print("  ok   ", n)
    for n, tb in FALLAS:
        print("  FALLA", n, "\n", tb)
    print(f"\nPRUEBAS: {len(OK) + len(FALLAS)}  FALLAS: {len(FALLAS)}")
    print("TODO BIEN" if not FALLAS else "HAY FALLAS")
    sys.stdout.flush()
    os._exit(0 if not FALLAS else 1)
