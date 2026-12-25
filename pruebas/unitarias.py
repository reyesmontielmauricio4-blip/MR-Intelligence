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
        assert tam == t and ruta.endswith((".engine", ".pt")), (ruta, tam)
    assert M.tam("x/mr_v18_640.engine") == 640 and M.tam("mr_v18.pt", "rapido") == 640
    for f in ("mr_desktop.py", "mr_intelligence.py", "app_celular.py"):
        assert "yolo11m_960" not in open(f, encoding="utf-8").read(), f        # nadie se queda con un modelo fijo viejo


if __name__ == "__main__":
    for n in OK:
        print("  ok   ", n)
    for n, tb in FALLAS:
        print("  FALLA", n, "\n", tb)
    print(f"\nPRUEBAS: {len(OK) + len(FALLAS)}  FALLAS: {len(FALLAS)}")
    print("TODO BIEN" if not FALLAS else "HAY FALLAS")
    sys.stdout.flush()
    os._exit(0 if not FALLAS else 1)
