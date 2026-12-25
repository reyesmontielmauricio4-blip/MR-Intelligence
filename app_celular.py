"""App del MR Technology para el celular (y cualquier navegador de la casa).

La PC hace el trabajo pesado (RTX 5060); el celular solo manda video o la cámara en vivo.
  py -3 app_celular.py          -> abre un código QR en la PC; escanéalo con el celular (mismo Wi-Fi)

- Subir video: lo procesa con el rastreador y te regresa el video con el HUD y un resumen.
- Cámara en vivo: usa la cámara del celular; toca un objetivo para fijarlo (lock).
- Eventos: lo último que registró el rastreador.

Seguridad: solo dentro de tu red, HTTPS con certificado propio (el celular avisará que "no es
seguro": es normal, es tu propia PC) y una clave nueva cada vez que se abre la app.
"""
import csv
import datetime as dt
import ipaddress
import os
import queue
import secrets
import socket
import sys
import subprocess
import threading
import time
import uuid

import cv2
import numpy as np
from flask import Flask, abort, jsonify, make_response, request, send_file

import rastreador as R

AQUI = os.path.dirname(os.path.abspath(__file__))
DATOS = os.path.join(AQUI, "app_datos")
SUBIDAS = os.path.join(DATOS, "subidas")
RESULTADOS = os.path.join(DATOS, "resultados")
GRABACIONES = os.path.join(DATOS, "grabaciones")
USAR_CARAS = os.environ.get("MR_SIN_CARAS") != "1"   # las pruebas automáticas no llenan la base de caras
FPS_GRAB = 60              # las grabaciones en vivo se guardan en 1080p a 60 cuadros por segundo
CERTS = os.path.join(AQUI, "certs")
PUERTO = int(os.environ.get("MR_PUERTO", "8443"))
def _clave_guardada():
    """La clave se guarda (solo en esta PC) para que el celular no tenga que volver a escanear el QR
    cada vez que se reinicia la app. Borra app_datos/clave.txt para generar otra."""
    ruta = os.path.join(AQUI, "app_datos", "clave.txt")
    try:
        k = open(ruta).read().strip()
        if len(k) >= 12:
            return k
    except OSError:
        pass
    k = secrets.token_urlsafe(12)
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    open(ruta, "w").write(k)
    return k


CLAVE = os.environ.get("MR_CLAVE") or _clave_guardada()
for d in (SUBIDAS, RESULTADOS, CERTS, GRABACIONES):
    os.makedirs(d, exist_ok=True)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 6 * 1024 * 1024 * 1024   # hasta 6 GB por video (videos de 1 hora)
GPU = threading.Lock()          # un trabajo pesado a la vez en la tarjeta
# TODA la IA en vivo corre en UN SOLO hilo fijo. Flask atiende cada pedido en un hilo nuevo y la IA
# (PyTorch/YOLO) llamada desde un hilo nuevo tarda ~1.6 s por cuadro en vez de ~27 ms: con esto el
# en vivo pasó de <1 cuadro/s y varios segundos de retraso a tiempo real.
from concurrent.futures import ThreadPoolExecutor
HILO_IA = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ia_en_vivo")
CELULAR = os.path.join(AQUI, "datos_celular")   # cuadros reales de la cámara del celular para entrenar
GUARDAR_CADA = 2.0              # un cuadro cada 2 s por celular
MAX_CUADROS_CELULAR = 40000     # tope para no llenar el disco
HILO_DISCO = ThreadPoolExecutor(max_workers=1, thread_name_prefix="disco")
_n_celular = [None]


MIN_LIBRE_GB = 25            # aviso si al disco le quedan menos de estos GB (no se borra nada solo)
AVISO_DISCO = os.path.join(DATOS, "aviso_disco.txt")


def vigilar_disco():
    """Solo AVISA cuando el disco se está llenando (las grabaciones 1080p60 pesan mucho). No borra nada."""
    import shutil as _sh
    while True:
        try:
            libre = _sh.disk_usage(AQUI).free / 1e9
            if libre < MIN_LIBRE_GB:
                msg = f"Quedan {libre:.0f} GB libres en el disco. Revisa app_datos/grabaciones y borra lo que no necesites."
                open(AVISO_DISCO, "w", encoding="utf-8").write(msg)
                print("(AVISO)", msg)
            elif os.path.exists(AVISO_DISCO):
                os.remove(AVISO_DISCO)
        except Exception as e:
            print("(vigilar disco falló:", e, ")")
        time.sleep(600)


def guardar_para_entrenar(frame, sid, hay_objetivos):
    """Guarda (sin HUD) cuadros de lo que de verdad ve la cámara del celular: con esto se entrena la IA
    para TU calle, tu luz y tu ángulo. Más seguido si hay objetivos; cada 10 s si la escena está vacía."""
    if _n_celular[0] is None:
        _n_celular[0] = sum(len(fs) for _, _, fs in os.walk(CELULAR)) if os.path.isdir(CELULAR) else 0
    if _n_celular[0] >= MAX_CUADROS_CELULAR:
        return
    d = os.path.join(CELULAR, dt.date.today().isoformat())
    os.makedirs(d, exist_ok=True)
    nombre = f"{dt.datetime.now():%H%M%S_%f}_{sid[:6]}{'_obj' if hay_objetivos else ''}.jpg"
    cv2.imwrite(os.path.join(d, nombre), frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
    _n_celular[0] += 1


import modelos_mr                                      # noqa: E402

MOTOR_TRT, TAM_TRT = modelos_mr.modelo("rapido")       # en vivo: 640 px (la PC usa 1280 en "Preciso"); ver modelos_mr.py


def crear_motor_vivo(auto):
    """Motor para el en vivo: usa la versión TensorRT de YOLO si existe (casi 2x más rápido) a 640 px."""
    ruta = os.path.join(AQUI, "yolo11m.pt") if os.environ.get("MR_SIN_TRT") == "1" else MOTOR_TRT
    m = R.Motor(ruta, fps=30, auto_lock=auto, caras=USAR_CARAS,
                registro=USAR_CARAS)   # las pruebas automáticas no escriben eventos
    m.imgsz = TAM_TRT   # el motor TensorRT es FP16 y de tamaño fijo
    m.hud_limpio = True
    m.alto_hud = 1080          # monitor y grabaciones: instrumentos dibujados en 1080p, nítidos
    return m


MOTORES_LISTOS = []             # motores ya cargados y calentados: el celular detecta desde el primer cuadro


def precalentar():
    """Carga la IA y corre un cuadro de prueba ANTES de que llegue el celular (se hace en HILO_IA)."""
    m = crear_motor_vivo(True)
    vacio = np.zeros((360, 640, 3), np.uint8)
    for i in range(3):
        m.procesar(vacio, i / 20, dibujar=(i == 0))
    m.reiniciar()
    MOTORES_LISTOS.append(m)


def motor_nuevo(auto):
    if MOTORES_LISTOS:
        m = MOTORES_LISTOS.pop()
        m.auto_lock = auto
        HILO_IA.submit(precalentar)       # dejar otro listo para el siguiente celular
        return m
    return crear_motor_vivo(auto)
trabajos = {}                   # id -> estado
cola = queue.Queue()
vivos = {}                      # sesión -> {"motor", "ult", "t0", "grab"}
VIVOS_LOCK = threading.Lock()


# ---------------- utilidades ----------------

def ip_local():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def certificado(ip):
    """Certificado HTTPS propio (el navegador del celular solo da la cámara por HTTPS)."""
    crt, key = os.path.join(CERTS, "cert.pem"), os.path.join(CERTS, "key.pem")
    marca = os.path.join(CERTS, "ip.txt")
    if os.path.exists(crt) and os.path.exists(marca) and open(marca).read() == ip + "|v2":
        return crt, key
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    nombre = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "MR Technology")])
    ahora = dt.datetime.now(dt.timezone.utc)
    c = (x509.CertificateBuilder().subject_name(nombre).issuer_name(nombre).public_key(k.public_key())
         .serial_number(x509.random_serial_number()).not_valid_before(ahora - dt.timedelta(days=1))
         .not_valid_after(ahora + dt.timedelta(days=820))      # el iPhone no acepta más de 825 días
         .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)   # para "Confianza de certificados" en iOS
         .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
         .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(ip)),
                                                     x509.DNSName("localhost")]), critical=False)
         .sign(k, hashes.SHA256()))
    open(crt, "wb").write(c.public_bytes(serialization.Encoding.PEM))
    open(key, "wb").write(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                          serialization.NoEncryption()))
    open(marca, "w").write(ip + "|v2")
    return crt, key


def a_h264(entrada, salida):
    """Los navegadores del celular solo reproducen H.264."""
    import imageio_ffmpeg
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", entrada, "-c:v", "libx264",
                    "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-movflags", "+faststart", salida],
                   check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def autorizado():
    return secrets.compare_digest(request.cookies.get("clave", ""), CLAVE)


@app.before_request
def revisar_clave():
    if request.path in ("/manifest.json", "/icono-180.png", "/icono-192.png", "/icono-512.png", "/certificado.crt",
                        "/sw.js", "/sin-conexion", "/logo-ojo.png"):
        return None   # el ícono y el manifiesto (para instalarla como app) no tienen nada privado
    if request.path in ("/", "/monitor") and secrets.compare_digest(request.args.get("k", ""), CLAVE):
        return None   # entra con el enlace del QR; aquí se le pone la cookie
    if not autorizado():
        return make_response("<h2 style='font-family:sans-serif'>Escanea el código QR que muestra la PC.</h2>", 403)


# ---------------- trabajos de video ----------------

def trabajador():
    while True:
        tid = cola.get()
        tr = trabajos[tid]
        try:
            tr["estado"] = "procesando"
            crudo = os.path.join(RESULTADOS, f"{tid}_crudo.mp4")

            def progreso(n, total):
                tr["progreso"] = round(100 * n / total) if total else None
            def ceder():
                # la cámara en vivo tiene prioridad: mientras llegan cuadros en vivo, el video subido
                # espera (así el en vivo no pierde fps) y sigue solo en cuanto se apaga la cámara
                while any(time.time() - v.get("ult", 0) < 0.4 for v in list(vivos.values())):
                    time.sleep(0.03)
            tr["resumen"] = R.procesar_video(tr["entrada"], crudo, progreso=progreso, ceder=ceder,
                                             auto_lock=tr["auto_lock"], registro=True, caras=USAR_CARAS)
            os.replace(crudo, os.path.join(RESULTADOS, f"{tid}.mp4"))   # ya sale en H.264 de buena calidad
            tr["estado"], tr["progreso"] = "listo", 100
        except Exception as e:  # el error se le muestra al usuario en la app
            tr["estado"], tr["error"] = "error", str(e)
        finally:
            cola.task_done()


@app.post("/subir")
def subir():
    f = request.files.get("video")
    if not f or not f.filename:
        abort(400)
    tid = uuid.uuid4().hex[:12]
    ext = os.path.splitext(f.filename)[1].lower()[:6] or ".mp4"
    ruta = os.path.join(SUBIDAS, tid + ext)
    f.save(ruta)
    cap = cv2.VideoCapture(ruta)
    ok = cap.isOpened() and cap.read()[0]
    cap.release()
    if not ok:
        os.remove(ruta)
        return jsonify(error="No pude leer ese video. Prueba con MP4 o MOV."), 400
    trabajos[tid] = {"estado": "en cola", "progreso": 0, "entrada": ruta, "nombre": f.filename,
                     "auto_lock": request.form.get("auto_lock") == "1", "resumen": None, "error": None}
    cola.put(tid)
    return jsonify(id=tid)


@app.get("/trabajo/<tid>")
def trabajo(tid):
    tr = trabajos.get(tid) or abort(404)
    return jsonify({k: tr[k] for k in ("estado", "progreso", "resumen", "error", "nombre")})


@app.get("/resultado/<tid>.mp4")
def resultado(tid):
    if tid not in trabajos or not tid.isalnum():
        abort(404)
    ruta = os.path.join(RESULTADOS, f"{tid}.mp4")
    if not os.path.exists(ruta):
        abort(404)
    return send_file(ruta, mimetype="video/mp4", conditional=True,
                     download_name=f"rastreado_{os.path.splitext(trabajos[tid]['nombre'])[0]}.mp4")


# ---------------- cámara en vivo ----------------

class Grabadora:
    """Graba lo que ve la cámara en vivo (con el HUD) en H.264 a 15 cuadros por segundo constantes.
    La escritura va en SU PROPIO HILO: el pedido del celular solo deja el último cuadro y regresa al
    instante (antes, rellenar los cuadros que faltaban frenaba la detección a menos de 1 cuadro por segundo)."""

    def __init__(self, tam):
        self.tam = tam
        self.nombre = f"vivo_{dt.datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:4]}"
        self.crudo = os.path.join(GRABACIONES, self.nombre + "_crudo.mp4")
        self.w = R.EscritorVideo(self.crudo, FPS_GRAB, tam, crf=20)
        self.ultimo = None
        self.escritos = 0
        self.vivo = True
        self.hilo = threading.Thread(target=self._bucle, daemon=True)
        self.hilo.start()

    def escribir(self, vista):
        self.ultimo = vista          # el hilo lo guarda a su ritmo

    def _bucle(self):
        t = time.perf_counter()
        while self.vivo:
            if self.ultimo is not None:
                try:
                    self.w.write(self.ultimo)
                    self.escritos += 1
                except Exception:
                    break
            t += 1.0 / FPS_GRAB
            espera = t - time.perf_counter()
            if espera > 0:
                time.sleep(espera)
            else:
                t = time.perf_counter()    # se atrasó: no intentar "alcanzar" escribiendo de más

    def cerrar(self):
        """Cierra el archivo (en otro hilo) y lo deja con su nombre final."""
        self.vivo = False
        crudo, final = self.crudo, os.path.join(GRABACIONES, self.nombre + ".mp4")

        def terminar():
            try:
                self.hilo.join(timeout=3)
                self.w.release()
                if self.escritos >= FPS_GRAB:   # menos de 1 s no vale la pena guardarlo
                    os.replace(crudo, final)
            except Exception:
                pass
            finally:
                if os.path.exists(crudo):
                    os.remove(crudo)
        threading.Thread(target=terminar, daemon=True).start()


def cerrar_sesion(v):
    if v.get("grab"):
        v["grab"].cerrar()
        v["grab"] = None


def vigilante():
    """Cierra grabaciones de sesiones que dejaron de mandar cuadros y libera motores viejos."""
    while True:
        time.sleep(3)
        ahora = time.time()
        with VIVOS_LOCK:
            for k, v in list(vivos.items()):
                if k.startswith("cam:"):
                    continue          # las cámaras Wi-Fi manejan su propia grabación
                if v.get("grab") and ahora - v["ult"] > 6:
                    cerrar_sesion(v)
                if ahora - v["ult"] > 120:
                    cerrar_sesion(v)
                    vivos.pop(k)["motor"].cerrar()


# ---------------- cámaras Wi-Fi (RTSP) ----------------
import camaras_red  # noqa: E402

CAMARAS = {}          # nombre -> Camara


def _procesar_camara(cam, frame):
    clave = "cam:" + cam.nombre
    with VIVOS_LOCK:
        v = vivos.get(clave)
        if v is None:
            v = vivos[clave] = {"motor": HILO_IA.submit(motor_nuevo, False).result(), "t0": time.time(),
                                "grab": None, "ult_grab": 0.0, "activo_hasta": 0.0}
            conf = next((c for c in camaras_red.leer_lista() if c.get("nombre") == cam.nombre), {})
            v["motor"].usar_lock = v["motor"].auto_lock = bool(conf.get("lock", False))   # cámaras: lock apagado por defecto
        v["ult"] = time.time()
    s = min(1.0, 960 / max(frame.shape[:2]))           # el análisis a 960 px de lado (rápido y nítido)
    if s < 1:
        frame = cv2.resize(frame, (int(frame.shape[1] * s), int(frame.shape[0] * s)), interpolation=cv2.INTER_AREA)
    vista, info = HILO_IA.submit(v["motor"].procesar, frame, time.time() - v["t0"], None, None, dibujar=True).result()
    v["ult_vista"], v["ult_frame"], v["info"] = vista, frame, info
    return vista, info, frame


def _al_cuadro_camara(cam, frame, res):
    vista, info, peq = res
    clave = "cam:" + cam.nombre
    v = vivos.get(clave)
    if v is None:
        return
    ahora = time.time()
    if any(o["activo"] for o in info["objetivos"]):
        v["activo_hasta"] = ahora + 10          # graba mientras hay algo activo y 10 s más
    with VIVOS_LOCK:
        if ahora < v["activo_hasta"]:
            tam = (vista.shape[1] // 2 * 2, vista.shape[0] // 2 * 2)
            if v["grab"] is None:
                v["grab"] = Grabadora(tam)
            v["grab"].escribir(vista)
        elif v["grab"] is not None:
            cerrar_sesion(v)
    hay = bool(info["objetivos"])
    if ahora - v.get("ult_guardado", 0) >= (GUARDAR_CADA if hay else 10.0):
        v["ult_guardado"] = ahora
        if USAR_CARAS:
            HILO_DISCO.submit(guardar_para_entrenar, peq.copy(), "cam" + cam.nombre[:8], hay)


def arrancar_camaras():
    for c in camaras_red.leer_lista():
        if c.get("nombre") and c.get("url") and c["nombre"] not in CAMARAS:
            cam = camaras_red.Camara(c["nombre"], c["url"], _procesar_camara, _al_cuadro_camara)
            CAMARAS[c["nombre"]] = cam
            cam.start()


def _nombre_cam(n):
    if n not in CAMARAS:
        abort(404)
    return n


@app.get("/camaras")
def camaras_lista():
    return jsonify([{"nombre": n, "estado": c.estado, "url": camaras_red.sin_clave(str(c.url)),
                     "objetivos": len((vivos.get("cam:" + n) or {}).get("info", {}).get("objetivos", []))}
                    for n, c in CAMARAS.items()])


@app.post("/config")
def config_fuente():
    """Cambia opciones de una fuente desde el monitor: lock encendido/apagado (las cámaras lo guardan)."""
    fuente = request.form.get("fuente", "")
    lock = request.form.get("lock") == "1"
    v = vivos.get(fuente)
    if v is None:
        abort(404)
    v["motor"].usar_lock = lock
    v["motor"].auto_lock = lock and fuente.startswith("cam:")
    if fuente.startswith("cam:"):
        lista = camaras_red.leer_lista()
        for c in lista:
            if c.get("nombre") == fuente[4:]:
                c["lock"] = lock
        camaras_red.guardar_lista(lista)
    return jsonify(ok=True, lock=lock)


@app.get("/monitor/estado")
def monitor_estado():
    ahora = time.time()
    fuentes = []
    for k, v in list(vivos.items()):
        if ahora - v.get("ult", 0) > 5:
            continue
        m = v["motor"]
        fuentes.append({"id": k, "nombre": k[4:] if k.startswith("cam:") else "Celular " + k[:4].upper(),
                        "tipo": "camara" if k.startswith("cam:") else "celular", "fps": round(m.fps, 1),
                        "objetivos": len([p for p in m.pistas.values() if ahora - v.get("t0", 0) - p.visto < 0.5]),
                        "lock": m.usar_lock, "rec": v.get("grab") is not None})
    return jsonify(fuentes)


@app.get("/camara/<n>.mjpg")
def camara_mjpg(n):
    clave = "cam:" + _nombre_cam(n)

    def flujo():
        ultimo = None
        while True:
            v = vivos.get(clave)
            img = v.get("ult_vista") if v else None
            if img is not None and img is not ultimo:
                ultimo = img
                jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()
                yield b"--f\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
            else:
                time.sleep(0.01)
    return app.response_class(flujo(), mimetype="multipart/x-mixed-replace; boundary=f")


@app.post("/cuadro")
def cuadro():
    sid = request.cookies.get("sesion") or "x"
    datos = request.files.get("img")
    if not datos:
        abort(400)
    frame = cv2.imdecode(np.frombuffer(datos.read(), np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        abort(400)
    h, w = frame.shape[:2]
    clic = None
    if request.form.get("cx"):
        try:
            clic = (float(request.form["cx"]) * w, float(request.form["cy"]) * h)
        except ValueError:
            clic = None
    accion = request.form.get("accion") or None
    if accion not in (None, "siguiente", "centro", "soltar"):
        accion = None
    auto = request.form.get("auto_lock") == "1"
    grabar = request.form.get("grabar") == "1"
    solo_datos = request.form.get("modo") == "json"   # la app nueva dibuja el HUD en el celular
    t_ini = time.perf_counter()
    with GPU:
        with VIVOS_LOCK:
            v = vivos.get(sid)
            if v is None:
                v = vivos[sid] = {"motor": HILO_IA.submit(motor_nuevo, auto).result(),
                                  "t0": time.time(), "grab": None, "ult_grab": 0.0}
            v["ult"] = time.time()
        v["motor"].auto_lock = auto
        v["motor"].usar_lock = request.form.get("usar_lock", "0") == "1"   # lock apagado salvo que se active
        v["ult_frame"] = frame
        # en modo datos solo se dibuja el HUD en la PC cuando toca guardar un cuadro de la grabación
        mirando = time.time() - MONITOR["ult"] < 3      # alguien ve el monitor en la PC: dibujar el HUD también
        intervalo = 1.0 / 30                                       # el HUD en 1080p se dibuja hasta 30 veces/s
        toca_grabar = (grabar or mirando) and time.time() - v.get("ult_grab", 0.0) >= intervalo
        vista, info = HILO_IA.submit(v["motor"].procesar, frame, time.time() - v["t0"], clic, accion,
                                     dibujar=(not solo_datos) or toca_grabar).result()
        with VIVOS_LOCK:
            if vista is not None:
                v["ult_vista"] = vista            # para el monitor de la PC (/monitor)
            if (grabar or mirando) and vista is not None:
                v["ult_grab"] = time.time()
            if grabar and vista is not None:
                tam = (vista.shape[1] // 2 * 2, vista.shape[0] // 2 * 2)
                if v["grab"] is not None and v["grab"].tam != tam:   # giró la cámara: archivo nuevo
                    cerrar_sesion(v)
                if v["grab"] is None:
                    v["grab"] = Grabadora(tam)
                v["grab"].escribir(vista)
            elif not grabar and v["grab"] is not None:
                cerrar_sesion(v)
            rec = v["grab"] is not None
    hay = bool(info["objetivos"])
    if time.time() - v.get("ult_guardado", 0) >= (GUARDAR_CADA if hay else 10.0):
        v["ult_guardado"] = time.time()
        if USAR_CARAS:      # (las pruebas automáticas no guardan)
            HILO_DISCO.submit(guardar_para_entrenar, frame.copy(), sid, hay)
    if solo_datos:
        info["rec"] = rec
        info["ms"] = round((time.perf_counter() - t_ini) * 1000, 1)
        return jsonify(info)
    ok, jpg = cv2.imencode(".jpg", vista, [cv2.IMWRITE_JPEG_QUALITY, 80])
    r = make_response(jpg.tobytes())
    r.headers["Content-Type"] = "image/jpeg"
    r.headers["X-Info"] = (str(len(info["objetivos"])) + "|" + (str(info["lock"]) if info["lock"] is not None else "")
                           + "|" + ("rec" if rec else ""))
    return r


@app.get("/grabaciones")
def grabaciones():
    lista = []
    for n in sorted(os.listdir(GRABACIONES), reverse=True):
        if n.endswith(".mp4") and not n.endswith("_crudo.mp4"):
            ruta = os.path.join(GRABACIONES, n)
            tam = os.path.getsize(ruta)
            if tam < 60_000:          # clips vacíos o de menos de un segundo: no se listan
                continue
            fin = os.path.getmtime(ruta)
            dur = None
            try:                      # la duración sale del nombre (hora de inicio) y la fecha del archivo (fin)
                ini = dt.datetime.strptime(n[5:20], "%Y%m%d_%H%M%S").timestamp()
                dur = max(1, int(fin - ini)) if fin > ini else None
            except ValueError:
                pass
            lista.append({"nombre": n, "mb": round(tam / 1e6, 1), "dur": dur,
                          "fecha": dt.datetime.fromtimestamp(fin).strftime("%Y-%m-%d %H:%M")})
    return jsonify(lista[:100])


@app.get("/grabacion/<nombre>")
def grabacion(nombre):
    if not nombre.endswith(".mp4") or "/" in nombre or "\\" in nombre or ".." in nombre:
        abort(404)
    ruta = os.path.join(GRABACIONES, os.path.basename(nombre))
    if not os.path.exists(ruta):
        abort(404)
    return send_file(ruta, mimetype="video/mp4", conditional=True, download_name=os.path.basename(nombre))


# ---------------- caras (base local de seguridad) ----------------

class _SinCaras:                    # sin los modelos de caras (no vienen en la descarga) la app funciona igual, con la lista vacía
    def lista(self): return []
    def nombrar(self, *_): return False
    def borrar(self, *_): return False


def _base_caras():
    import caras
    return caras.base() if os.path.exists(caras.DETECTOR) and os.path.exists(caras.RECONOCEDOR) else _SinCaras()


def _id_cara(cid):
    if not (cid.startswith("CARA-") and cid[5:].isdigit() and len(cid) <= 12):
        abort(404)
    return cid


@app.get("/caras")
def caras_lista():
    return jsonify(_base_caras().lista())


@app.get("/cara/<cid>.jpg")
def cara_foto(cid):
    ruta = os.path.join(AQUI, "app_datos", "caras", _id_cara(cid) + ".jpg")
    if not os.path.exists(ruta):
        abort(404)
    return send_file(ruta, mimetype="image/jpeg")


@app.post("/cara/<cid>/nombre")
def cara_nombre(cid):
    ok = _base_caras().nombrar(_id_cara(cid), (request.form.get("nombre") or "")[:40])
    return jsonify(ok=ok), (200 if ok else 404)


@app.post("/cara/<cid>/borrar")
def cara_borrar(cid):
    _base_caras().borrar(_id_cara(cid))
    return jsonify(ok=True)


@app.post("/caras/borrar_todo")
def caras_borrar_todo():
    _base_caras().borrar(None)
    return jsonify(ok=True)


MONITOR_HTML = r"""<!doctype html><html lang="es"><head><meta charset="utf-8"><title>MR Technologies · Centro de monitoreo</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--bg:#111418;--panel:#1c2127;--line:#2f343c;--txt:#e5e8eb;--mut:#8f99a8;--acc:#c5cbd3;--rec:#ff4d4d;--vivo:#3dff6e}
*{box-sizing:border-box}html,body{margin:0;height:100%;background:var(--bg);color:var(--txt);font:14px/1.3 "Segoe UI",system-ui,sans-serif;overflow:hidden}
.mono{font-family:Consolas,"Cascadia Mono",monospace;letter-spacing:.04em}
header{height:48px;display:flex;align-items:center;gap:18px;padding:0 16px;background:var(--panel);border-bottom:1px solid var(--line)}
.logo{display:flex;align-items:center;gap:10px}.logo b{letter-spacing:.22em;font-size:13px}.logo small{color:var(--mut);letter-spacing:.18em;font-size:10px;display:block}
#fuentes{display:flex;gap:6px;flex:1;justify-content:center}
.f{background:none;border:1px solid var(--line);color:var(--mut);padding:6px 12px;border-radius:6px;cursor:pointer;font:600 12px "Segoe UI";display:flex;gap:7px;align-items:center}
.f.on{color:var(--txt);border-color:var(--acc);background:rgba(211,216,222,.10)}
.f{transition:all .25s}.marco img{animation:aparece .6s cubic-bezier(.16,1,.3,1)}@keyframes aparece{from{opacity:0;transform:scale(.985)}}
.dot{width:7px;height:7px;border-radius:50%;background:var(--vivo);box-shadow:0 0 6px var(--vivo)}
#rec{display:none;align-items:center;gap:6px;color:var(--rec);font:700 12px Consolas}#rec i{width:8px;height:8px;border-radius:50%;background:var(--rec);animation:p 1s infinite}
@keyframes p{50%{opacity:.25}}
#reloj{color:var(--mut);font-size:13px}
main{position:absolute;top:48px;bottom:40px;left:0;right:0;display:flex;align-items:center;justify-content:center;padding:10px}
.marco{position:relative;max-width:100%;max-height:100%;height:100%;display:flex;align-items:center;justify-content:center}
.marco img{max-width:100%;max-height:100%;display:block;border:1px solid var(--line);background:#000}
.esq{position:absolute;width:22px;height:22px;border-color:var(--acc);border-style:solid;opacity:.8}
.e1{left:-4px;top:-4px;border-width:2px 0 0 2px}.e2{right:-4px;top:-4px;border-width:2px 2px 0 0}.e3{left:-4px;bottom:-4px;border-width:0 0 2px 2px}.e4{right:-4px;bottom:-4px;border-width:0 2px 2px 0}
#vacio{display:none;color:var(--mut);text-align:center;font-size:13px;letter-spacing:.1em}
footer{position:absolute;bottom:0;left:0;right:0;height:40px;display:flex;align-items:center;gap:22px;padding:0 16px;background:var(--panel);border-top:1px solid var(--line);font-size:12px}
footer span{color:var(--mut)}footer b{color:var(--txt);font-weight:600}
.sp{flex:1}
.sw{display:flex;align-items:center;gap:8px;cursor:pointer;color:var(--mut);user-select:none}
.sw i{width:34px;height:18px;border-radius:9px;background:#26313a;position:relative;transition:.2s}
.sw i:after{content:"";position:absolute;left:2px;top:2px;width:14px;height:14px;border-radius:50%;background:#9aa7ad;transition:.2s}
.sw.on i{background:rgba(211,216,222,.35)}.sw.on i:after{left:18px;background:var(--acc)}.sw.on{color:var(--txt)}
.btn{background:none;border:1px solid var(--line);color:var(--txt);border-radius:6px;padding:5px 10px;cursor:pointer;font:600 12px "Segoe UI"}
.btn:hover,.f:hover{border-color:#2c3a42}
</style></head><body>
<header>
  <div class="logo"><svg width="26" height="26" viewBox="0 0 26 26" fill="none" stroke="#d3d8de" stroke-width="2"><path d="M2 8V2h6M18 2h6v6M24 18v6h-6M8 24H2v-6"/><circle cx="13" cy="13" r="2.2" fill="#d3d8de" stroke="none"/></svg>
    <div><b>MR TECHNOLOGY</b><small>CENTRO DE MONITOREO</small></div></div>
  <div id="fuentes"></div>
  <div id="rec"><i></i>REC</div><div id="reloj" class="mono"></div>
</header>
<main><div class="marco"><img id="m" alt=""><div class="esq e1"></div><div class="esq e2"></div><div class="esq e3"></div><div class="esq e4"></div></div>
  <div id="vacio">SIN SEÑAL<br><br>Abre la app en el celular o conecta una cámara</div></main>
<footer>
  <span>FUENTE <b id="fn" class="mono">—</b></span><span>IA <b id="ffps" class="mono">—</b></span><span>OBJETIVOS <b id="fobj" class="mono">—</b></span>
  <div class="sp"></div>
  <div class="sw" id="swlock"><i></i>Lock</div>
  <button class="btn" id="full">Pantalla completa</button>
</footer>
<script>
const $=s=>document.querySelector(s);let actual=new URLSearchParams(location.search).get('fuente')||'',lista=[];
function ver(id){actual=id;$('#m').src='/monitor.mjpg?fuente='+encodeURIComponent(id)+'&t='+Date.now();pintar();}
function pintar(){
  const f=lista.find(x=>x.id===actual);
  $('#fuentes').innerHTML=lista.map(x=>`<button class="f ${x.id===actual?'on':''}" data-id="${x.id}"><span class="dot"></span>${x.nombre.replace(/[<>&]/g,'')}</button>`).join('');
  document.querySelectorAll('.f').forEach(b=>b.onclick=()=>ver(b.dataset.id));
  $('#vacio').style.display=lista.length?'none':'block';$('.marco').style.display=lista.length?'flex':'none';
  $('#fn').textContent=f?f.nombre:'—';$('#ffps').textContent=f?f.fps.toFixed(0)+' FPS':'—';$('#fobj').textContent=f?f.objetivos:'—';
  $('#swlock').classList.toggle('on',!!(f&&f.lock));$('#rec').style.display=f&&f.rec?'flex':'none';}
function estado(){fetch('/monitor/estado').then(r=>r.json()).then(l=>{lista=l;
  if(l.length&&!l.find(x=>x.id===actual))ver(l[0].id);else pintar();}).catch(()=>{});}
$('#swlock').onclick=()=>{const f=lista.find(x=>x.id===actual);if(!f)return;const fd=new FormData();fd.append('fuente',f.id);fd.append('lock',f.lock?'0':'1');
  fetch('/config',{method:'POST',body:fd}).then(estado);};
$('#full').onclick=()=>document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen();
setInterval(()=>{const d=new Date();$('#reloj').textContent=d.toLocaleDateString('es-MX')+'  '+d.toLocaleTimeString('es-MX');},500);
setInterval(estado,1000);estado();if(actual)ver(actual);
</script></body></html>"""


# ---------------- monitor en la PC ----------------
MONITOR = {"ult": 0.0}


@app.get("/monitor")
def monitor():
    """Página para ver en la PC lo que ven los celulares conectados, con el HUD, en vivo."""
    r = make_response(MONITOR_HTML)
    r.headers["Content-Type"] = "text/html; charset=utf-8"
    if request.args.get("k"):
        r.set_cookie("clave", CLAVE, httponly=True, secure=True, samesite="Strict", max_age=30 * 24 * 3600)
    return r


@app.get("/monitor.mjpg")
def monitor_mjpg():
    fuente = request.args.get("fuente", "")      # "cam:Steren" para ver solo esa cámara

    def flujo():
        ultimo = None
        espera = cv2.imencode(".jpg", np.full((360, 640, 3), 12, np.uint8))[1].tobytes()
        while True:
            MONITOR["ult"] = time.time()
            vistas = [v for k, v in list(vivos.items()) if time.time() - v.get("ult", 0) < 3
                      and v.get("ult_vista") is not None and (not fuente or k == fuente)]
            if vistas:
                v = max(vistas, key=lambda x: x["ult"])
                if v["ult_vista"] is not ultimo:
                    ultimo = v["ult_vista"]
                    jpg = cv2.imencode(".jpg", ultimo, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()
                    yield b"--f\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
                    continue
                time.sleep(0.004)      # revisar seguido: manda cada cuadro nuevo en cuanto existe
            else:
                yield b"--f\r\nContent-Type: image/jpeg\r\n\r\n" + espera + b"\r\n"
                time.sleep(0.5)
    return app.response_class(flujo(), mimetype="multipart/x-mixed-replace; boundary=f")


# ---------------- IA local (Ollama) ----------------

@app.post("/ia/resumen")
def ia_resumen():
    import ia_local
    return jsonify(texto=ia_local.resumir_eventos())


@app.post("/ia/describir")
def ia_describir():
    import ia_local
    v = vivos.get(request.cookies.get("sesion") or "x")
    if not v or v.get("ult_frame") is None:
        return jsonify(texto="Primero enciende la cámara en vivo.")
    return jsonify(texto=ia_local.describir(v["ult_frame"].copy()))


# ---------------- instalar como app (PWA) ----------------

@app.get("/manifest.json")
def manifiesto():
    return jsonify({"id": "/", "scope": "/", "description": "Centro de vigilancia inteligente MR Technology",
                    "name": "MR Technologies", "short_name": "MR Tech",
                    # el ícono de la pantalla de inicio abre con la clave (iPhone guarda las apps instaladas aparte de
                    # Safari y no comparte la cookie); solo se incluye si quien pide el manifiesto ya tiene la clave
                    "start_url": f"/?k={CLAVE}&app=1" if autorizado() else "/?app=1", "display": "standalone",
                    "orientation": "any", "background_color": "#05080a", "theme_color": "#05080a",
                    "icons": [{"src": "/icono-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
                              {"src": "/icono-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
                              {"src": "/icono-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]})


SW_JS = """// MR Intelligence: permite instalar la app y muestra un aviso si la PC no responde
const PAG = '/sin-conexion';
self.addEventListener('install', e => { e.waitUntil(caches.open('mr1').then(c => c.add(PAG))); self.skipWaiting(); });
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', e => {
  if (e.request.mode === 'navigate') e.respondWith(fetch(e.request).catch(() => caches.match(PAG)));
});"""


@app.get("/sw.js")
def service_worker():
    r = make_response(SW_JS)
    r.headers["Content-Type"] = "application/javascript"
    r.headers["Service-Worker-Allowed"] = "/"
    r.headers["Cache-Control"] = "no-cache"
    return r


@app.get("/sin-conexion")
def sin_conexion():
    return ("<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'><body style='margin:0;"
            "background:#111418;color:#e5e8eb;font:16px -apple-system,system-ui;display:grid;place-items:center;height:100vh;"
            "text-align:center'><div><div style='font-size:42px'>📡</div><b>MR Intelligence</b><p style='color:#7f9099'>"
            "No encuentro la PC.<br>Revisa que esté prendida, con la app abierta,<br>y que estés en el mismo Wi-Fi.</p>"
            "<button onclick='location.reload()' style='background:#c5cbd3;color:#111418;border:0;border-radius:12px;padding:12px 20px;"
            "font-weight:700'>Reintentar</button></div>")


def _icono(lado):
    logo = cv2.imread(os.path.join(AQUI, "app_datos", "icono_mr.png"))
    if logo is not None:                                         # iris del logo de MR Technologies
        return cv2.imencode(".png", cv2.resize(logo, (lado, lado), interpolation=cv2.INTER_AREA))[1].tobytes()
    img = np.full((lado, lado, 3), (24, 14, 9), np.uint8)       # grafito azulado
    g, m, L = max(2, lado // 40), lado // 8, lado // 4
    verde = (255, 166, 88)                                       # azul señal MR (BGR)
    for px, py, dx, dy in ((m, m, 1, 1), (lado - m, m, -1, 1), (m, lado - m, 1, -1), (lado - m, lado - m, -1, -1)):
        cv2.line(img, (px, py), (px + dx * L, py), verde, g, cv2.LINE_AA)
        cv2.line(img, (px, py), (px, py + dy * L), verde, g, cv2.LINE_AA)
    esc = lado / 120
    (tw, th), _ = cv2.getTextSize("MR", cv2.FONT_HERSHEY_DUPLEX, esc, max(1, lado // 60))
    cv2.putText(img, "MR", ((lado - tw) // 2, (lado + th) // 2), cv2.FONT_HERSHEY_DUPLEX, esc, verde,
                max(1, lado // 60), cv2.LINE_AA)
    return cv2.imencode(".png", img)[1].tobytes()


@app.get("/descargar/MR-Intelligence.apk")
def descargar_apk():
    """La app de Android (APK propio, sin Chrome). Se crea con crear_apk.py."""
    ruta = os.path.join(AQUI, "app_datos", "MR-Intelligence.apk")
    if not os.path.exists(ruta):
        abort(404)
    return send_file(ruta, mimetype="application/vnd.android.package-archive", download_name="MR-Intelligence.apk")


@app.get("/certificado.crt")
def certificado_descarga():
    """El certificado de la PC, para instalarlo y confiar en él en el iPhone (así la app se instala sin avisos)."""
    crt = os.path.join(CERTS, "cert.pem")
    if not os.path.exists(crt):
        abort(404)
    return send_file(crt, mimetype="application/x-x509-ca-cert", download_name="MR-Technology.crt")


@app.get("/logo-ojo.png")
def logo_ojo():
    return send_file(os.path.join(AQUI, "app_datos", "logo_ojo.png"), mimetype="image/png", max_age=86400)


@app.get("/icono-<int:lado>.png")
def icono(lado):
    if lado not in (180, 192, 512):
        abort(404)
    r = make_response(_icono(lado))
    r.headers["Content-Type"] = "image/png"
    return r


# ---------------- eventos ----------------

@app.get("/eventos")
def eventos():
    ruta = os.path.join(AQUI, "registros", f"eventos_{dt.date.today():%Y-%m-%d}.csv")
    filas = []
    if os.path.exists(ruta):
        with open(ruta, encoding="utf-8") as f:
            filas = [{k: v for k, v in fila.items() if isinstance(k, str)} for fila in csv.DictReader(f)][-150:]
    return jsonify(list(reversed(filas)))


# ---------------- página ----------------

PAGINA = r"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover,user-scalable=no">
<meta name="theme-color" content="#111418"><title>MR Technologies</title>
<link rel="manifest" href="/manifest.json" crossorigin="use-credentials"><link rel="apple-touch-icon" href="/icono-180.png">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="MR Intelligence"><meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<style>
:root{--f:#0e1114;--p:rgba(28,33,39,.94);--p2:#151a1f;--l:rgba(197,203,211,.10);--t:#f6f7f9;--m:#8f99a8;--a:#c5cbd3;--a2:#abb3bf;--vivo:#6fd08c;--acento:#c5cbd3;
--r:#ff6b6b;--c:#9fb3c8;--y:#e8c26a;--rad:4px}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}[hidden]{display:none!important}
html,body{margin:0;background:linear-gradient(rgba(47,52,60,.18) 1px,transparent 1px) 0 0/100% 40px,linear-gradient(90deg,rgba(47,52,60,.18) 1px,transparent 1px) 0 0/40px 100%,var(--f);color:var(--t);
font:15px/1.4 -apple-system,"SF Pro Text",system-ui,"Segoe UI",sans-serif;min-height:100%}
body{padding:env(safe-area-inset-top) 0 calc(78px + env(safe-area-inset-bottom))}
header{position:sticky;top:0;z-index:20;display:flex;align-items:center;gap:10px;padding:12px 18px;background:rgba(6,9,11,.78);
backdrop-filter:blur(18px);-webkit-backdrop-filter:blur(18px);border-bottom:1px solid var(--l)}
.logo{width:30px;height:30px;border-radius:9px;background:#1c2127;display:grid;place-items:center;border:1px solid rgba(197,203,211,.35)}
header .tt b{display:block;letter-spacing:.16em;font-size:13px}header .tt small{color:var(--m);font-size:11px}
#estado{margin-left:auto;font-size:11px;color:var(--m);display:flex;align-items:center;gap:6px;max-width:48%;text-align:right}
#estado:before{content:"";width:7px;height:7px;border-radius:50%;background:var(--vivo);box-shadow:0 0 8px var(--vivo);flex:none}
nav{position:fixed;left:0;right:0;bottom:0;z-index:30;display:flex;padding:6px 8px calc(6px + env(safe-area-inset-bottom));
background:rgba(10,14,16,.86);backdrop-filter:blur(20px);-webkit-backdrop-filter:blur(20px);border-top:1px solid var(--l)}
nav button{flex:1;background:none;border:0;color:var(--m);font:600 10px -apple-system,system-ui;display:flex;flex-direction:column;
align-items:center;gap:3px;padding:6px 0;border-radius:4px}
nav button svg{width:23px;height:23px;stroke:currentColor;fill:none;stroke-width:1.8}
nav button.on{color:#f6f7f9}
nav button{position:relative;transition:color .25s}nav button svg{transition:transform .35s cubic-bezier(.2,.9,.2,1.3)}
nav button.on svg{transform:translateY(-2px) scale(1.08)}
nav button:after{content:"";position:absolute;top:0;left:30%;right:30%;height:2px;border-radius:2px;background:#d3d8de;transform:scaleX(0);transition:transform .35s cubic-bezier(.2,.9,.2,1)}
nav button.on:after{transform:scaleX(1)}
section{display:none;padding:16px 16px 8px}section.on{display:block;animation:ap .45s cubic-bezier(.16,1,.3,1)}
@keyframes ap{from{opacity:0;transform:translateY(10px);filter:blur(4px)}to{opacity:1;transform:none;filter:none}}
/* entrada escalonada de tarjetas */
section.on .kpi,section.on .caja,section.on .clip,section.on .fuente,section.on .ent,section.on .ev{animation:entra .55s cubic-bezier(.16,1,.3,1) both}
section.on .grid>:nth-child(1){animation-delay:.03s}section.on .grid>:nth-child(2){animation-delay:.07s}
section.on .grid>:nth-child(3){animation-delay:.11s}section.on .grid>:nth-child(4){animation-delay:.15s}
section.on .clip:nth-child(2),section.on .ev:nth-child(2){animation-delay:.04s}section.on .clip:nth-child(3),section.on .ev:nth-child(3){animation-delay:.08s}
section.on .clip:nth-child(4),section.on .ev:nth-child(4){animation-delay:.12s}section.on .clip:nth-child(n+5),section.on .ev:nth-child(n+5){animation-delay:.16s}
@keyframes entra{from{opacity:0;transform:translateY(12px) scale(.985)}to{opacity:1;transform:none}}
.ent .bar i{transform-origin:left;animation:barra 1s cubic-bezier(.16,1,.3,1) both .15s}@keyframes barra{from{transform:scaleX(0)}}
.btn,.btn2,.clip,.kpi,.caja{transition:transform .18s cubic-bezier(.2,.9,.2,1),box-shadow .25s,background .25s,border-color .25s}
.btn:active,.btn2:active{transform:scale(.965)}.clip:active,.fuente:active{transform:scale(.985)}
.btn2:hover,.clip:hover{border-color:rgba(255,255,255,.16)}
.cargando{height:14px;border-radius:7px;margin:10px 0;background:linear-gradient(90deg,rgba(255,255,255,.04),rgba(255,255,255,.10),rgba(255,255,255,.04));background-size:200% 100%;animation:brillo 1.2s linear infinite}
@keyframes brillo{to{background-position:-200% 0}}
h2{font-size:24px;margin:4px 2px 12px;letter-spacing:-.02em;font-weight:700}h3{font-size:11px;color:var(--m);font-weight:700;letter-spacing:.14em;margin:20px 4px 8px}
.caja{background:var(--p);border:1px solid var(--l);border-radius:var(--rad);padding:14px;margin:10px 0;backdrop-filter:blur(10px)}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.kpi{background:var(--p);border:1px solid var(--l);border-radius:var(--rad);padding:14px}
.kpi{position:relative;overflow:hidden}.kpi:before{content:"";position:absolute;left:0;top:0;bottom:0;width:3px;background:linear-gradient(#d3d8de,#5f6b7c)}
.kpi b{display:block;font-size:28px;font-weight:700;letter-spacing:-.03em;font-variant-numeric:tabular-nums}.kpi span{color:var(--m);font-size:11px;letter-spacing:.06em;text-transform:uppercase}
.btn{background:linear-gradient(180deg,#d3d8de,#abb3bf);box-shadow:0 6px 20px rgba(0,0,0,.35),inset 0 1px 0 rgba(255,255,255,.5);color:#111418;border:0;border-radius:4px;padding:14px 16px;font:700 15px -apple-system,system-ui;width:100%}
.btn2{background:var(--p2);color:var(--t);border:1px solid var(--l);border-radius:4px;padding:11px 10px;font:600 14px -apple-system,system-ui;flex:1}
.btn2:active,.btn:active{transform:scale(.98)}
.fila{display:flex;gap:8px;margin:10px 0}
.barra{height:6px;background:rgba(255,255,255,.08);border-radius:6px;overflow:hidden}.barra i{display:block;height:100%;width:0;background:var(--a);transition:width .3s}
video,#vivo{width:100%;border-radius:var(--rad);background:#000;display:block}
label.chk{display:flex;justify-content:space-between;gap:10px;align-items:center;padding:12px 2px;border-bottom:1px solid var(--l);color:var(--t);font-size:14px}
label.chk:last-child{border:0}
label.chk{flex-direction:row-reverse}label.chk input{appearance:none;-webkit-appearance:none;width:46px;height:28px;border-radius:4px;background:#2a3439;position:relative;flex:none;transition:.2s}
label.chk input:after{content:"";position:absolute;top:3px;left:3px;width:22px;height:22px;border-radius:50%;background:#fff;transition:.2s}
label.chk input:checked{background:var(--a2)}label.chk input:checked:after{left:21px}
select{appearance:none;-webkit-appearance:none}
table{width:100%;border-collapse:collapse;font-size:13px}td{padding:8px 4px;border-bottom:1px solid var(--l)}
#pantalla{border:1px solid var(--l)}
#pantalla.completa{position:fixed;inset:0;z-index:50;border-radius:0;border:0}
#pantalla.completa #vista,#pantalla.completa video{max-height:none;height:100vh;width:100vw;aspect-ratio:auto!important}
#salirc{display:none;position:absolute;left:12px;top:calc(12px + env(safe-area-inset-top));z-index:3;background:rgba(0,0,0,.55);color:#fff;border:1px solid var(--a);border-radius:4px;padding:7px 12px;font:600 13px system-ui}
#pantalla.completa #salirc{display:block}
.act{color:var(--a)}.ina{color:var(--r)}.mut{color:var(--m);font-size:13px}
input[type=file]{width:100%;color:var(--m);margin:8px 0}
.fuente{position:relative;border-radius:var(--rad);overflow:hidden;background:#000;border:1px solid var(--l);margin:10px 0}
.fuente img{width:100%;display:block;min-height:120px}
.fuente .et{position:absolute;left:10px;top:10px;background:rgba(0,0,0,.55);padding:4px 9px;border-radius:9px;font:600 12px system-ui;display:flex;gap:6px;align-items:center}
.fuente .et:before{content:"";width:7px;height:7px;border-radius:50%;background:var(--r);animation:pl 1.2s infinite}
@keyframes pl{50%{opacity:.3}}
.menu a,.menu button{display:flex;align-items:center;gap:12px;width:100%;background:none;border:0;border-bottom:1px solid var(--l);color:var(--t);
font:500 15px -apple-system,system-ui;padding:14px 4px;text-decoration:none;text-align:left}
.menu a:last-child,.menu button:last-child{border:0}.menu .ic{width:32px;height:32px;border-radius:9px;display:grid;place-items:center;font-size:16px;flex:none}
.vacio{color:var(--m);text-align:center;padding:30px 10px;font-size:14px}
.clip{display:flex;align-items:center;gap:10px;background:var(--p);border:1px solid var(--l);border-radius:4px;padding:10px 12px;margin:8px 0}
.clip .ico{width:38px;height:38px;border-radius:4px;display:grid;place-items:center;background:rgba(88,166,255,.14);color:var(--a);font-size:13px;flex:none}
.clip .info{flex:1;min-width:0}.clip .info b{display:block;font:700 15px ui-monospace,Consolas,monospace}.clip .info span{color:var(--m);font-size:11px}
.clip .btn2{flex:none;padding:9px 13px}
#espera_cam{position:absolute;inset:0;display:grid;place-items:center;text-align:center;color:var(--m);font-size:13px;pointer-events:none}
#espera_cam b{display:block;color:var(--t);font-size:15px;margin:8px 0 4px}
.ops{display:flex;justify-content:space-between;align-items:center;margin:2px 2px 12px}
.ops-t{font:700 12px ui-monospace,Consolas,monospace;letter-spacing:.18em;color:var(--t)}.ops-s{color:var(--m);font:500 11px ui-monospace,Consolas,monospace;margin-top:3px}
.pill{display:flex;align-items:center;gap:7px;border:1px solid rgba(61,255,110,.35);background:rgba(61,255,110,.08);color:var(--vivo);
border-radius:4px;padding:5px 10px;font:700 10px ui-monospace,Consolas,monospace;letter-spacing:.08em}
.pill i{width:7px;height:7px;border-radius:50%;background:var(--vivo);box-shadow:0 0 8px var(--vivo);animation:pl 1.6s infinite}
.ent{display:grid;grid-template-columns:54px 1fr 40px;gap:10px;align-items:center;margin:9px 0;font:600 12px ui-monospace,Consolas,monospace}
.ent .bar{height:8px;border-radius:5px;background:rgba(148,170,200,.12);overflow:hidden}.ent .bar i{display:block;height:100%;border-radius:5px}
.ent b{text-align:right;font-variant-numeric:tabular-nums}
.tl{padding:6px 12px}.tl .ev{display:grid;grid-template-columns:46px 12px 1fr auto;gap:8px;align-items:center;padding:8px 0;border-bottom:1px solid var(--l);
font:500 12px ui-monospace,Consolas,monospace}.tl .ev:last-child{border:0}.tl .ev .d{width:8px;height:8px;border-radius:50%}
.tl .ev .h{color:var(--m)}.tl .ev .e{color:var(--m);font-size:11px}
.caras-row{display:flex;gap:10px;overflow-x:auto;padding:2px 2px 8px}.caras-row div{flex:none;width:72px;text-align:center;font:600 10px ui-monospace,Consolas,monospace;color:var(--m)}
.caras-row img{width:64px;height:64px;border-radius:4px;object-fit:cover;border:1px solid var(--l);display:block;margin:0 auto 5px}
#entrada{position:fixed;inset:0;z-index:999;background:#0e1114;display:grid;place-items:center;
 background-image:linear-gradient(rgba(47,52,60,.35) 1px,transparent 1px),linear-gradient(90deg,rgba(47,52,60,.35) 1px,transparent 1px);
 background-size:40px 40px;animation:entF .6s ease 3.4s forwards}
#entrada .mono{position:relative;width:120px;height:120px;margin:0 auto;display:grid;place-items:center;font:700 44px "Segoe UI",system-ui;color:#f6f7f9;
 opacity:0;animation:entA .6s ease .5s forwards}
#entrada .esq{position:absolute;width:26px;height:26px;border:2px solid #c5cbd3;animation:entC .8s cubic-bezier(.2,.8,.2,1) .2s both}
#entrada .e1{left:0;top:0;border-right:0;border-bottom:0;--x:-30px;--y:-30px}#entrada .e2{right:0;top:0;border-left:0;border-bottom:0;--x:30px;--y:-30px}
#entrada .e3{left:0;bottom:0;border-right:0;border-top:0;--x:-30px;--y:30px}#entrada .e4{right:0;bottom:0;border-left:0;border-top:0;--x:30px;--y:30px}
#entrada .esc{position:absolute;left:-20px;right:-20px;height:1px;background:#dce0e5;box-shadow:0 -10px 18px rgba(197,203,211,.35);
 top:-10px;opacity:0;animation:entS 1s ease 1s forwards}
#entrada .nom{margin:34px auto 0;font:600 19px "Segoe UI",system-ui;color:#e5e8eb;white-space:nowrap;overflow:hidden;width:0;letter-spacing:.3em;
 animation:entT 1s steps(15) 1.1s forwards,entL 1.4s ease 1.1s forwards}
#entrada .sub{margin-top:10px;font:10px ui-monospace,Consolas,monospace;letter-spacing:.3em;color:#8f99a8;opacity:0;animation:entA .6s ease 1.8s forwards;text-align:center}
#entrada .bar{width:220px;height:2px;background:#252a31;margin:46px auto 0;position:relative;overflow:hidden}
#entrada .bar i{position:absolute;inset:0;width:0;background:#e8343c;animation:entB 1.8s cubic-bezier(.65,0,.35,1) 1.2s forwards}
#entrada{background:radial-gradient(ellipse at 50% 40%,#353a40,#14171b 75%) !important}
#entrada .ojo{position:relative;width:min(72vw,330px);margin:0 auto;animation:entO 1.2s cubic-bezier(.22,1,.36,1) .15s both}
#entrada .ojo img{width:100%;display:block}
#entrada .ojo .brillo{position:absolute;left:50%;top:50%;width:46%;aspect-ratio:1;transform:translate(-50%,-50%);border-radius:50%;
 background:radial-gradient(circle,rgba(232,52,60,.45),rgba(232,52,60,0) 70%);opacity:0;animation:entA 1s ease 1s forwards,late 2.6s ease-in-out 2s infinite}
#entrada .ojo .esc{position:absolute;top:0;bottom:0;width:1px;left:0;background:#ff7b80;box-shadow:-14px 0 22px rgba(232,52,60,.45);opacity:0;animation:entX 1.3s cubic-bezier(.65,0,.35,1) 1.2s}
#entrada .nom{width:auto !important;overflow:visible !important;opacity:0;animation:entN 1.1s cubic-bezier(.22,1,.36,1) 1.5s forwards !important}
@keyframes entO{from{clip-path:inset(50% 0 50% 0);opacity:.2;transform:scale(.94)}to{clip-path:inset(0 0 0 0);opacity:1;transform:none}}
@keyframes entX{0%{left:0;opacity:1}100%{left:100%;opacity:0}}
@keyframes entN{from{opacity:0;letter-spacing:.14em;transform:translateY(8px)}to{opacity:1;letter-spacing:.3em;transform:none}}
@keyframes late{0%,100%{filter:brightness(1)}50%{filter:brightness(1.35)}}
@keyframes entA{to{opacity:1}}@keyframes entF{to{opacity:0;visibility:hidden}}
@keyframes entC{from{transform:translate(var(--x),var(--y));opacity:0}to{transform:none;opacity:1}}
@keyframes entS{0%{top:-10px;opacity:1}100%{top:130px;opacity:0}}@keyframes entT{to{width:13.2em}}
@keyframes entL{from{letter-spacing:.12em}to{letter-spacing:.3em}}@keyframes entB{to{width:100%}}
</style></head><body>
<div id="entrada"><div><div class="ojo"><img src="/logo-ojo.png" alt=""><span class="brillo"></span><span class="esc"></span></div>
<div class="nom">MR TECHNOLOGIES</div><div class="sub">ARTIFICIAL INTELLIGENCE</div><div class="bar"><i></i></div></div></div>
<script>(function(){var q=function(){var e=document.getElementById('entrada');if(e)e.remove()};try{if(sessionStorage.getItem('mr_ent')){q();return}
sessionStorage.setItem('mr_ent','1')}catch(e){}setTimeout(q,4100)})()</script>
<header><div class="logo" style="width:46px;background:none;border:0"><img src="/logo-ojo.png" alt="MR" style="width:46px;display:block"></div>
<div class="tt"><b>MR TECHNOLOGIES</b><small style="font-family:ui-monospace,Consolas,monospace;letter-spacing:.24em;font-size:9px">INTELLIGENCE PLATFORM</small></div><span id="estado">conectado</span></header>
<nav>
<button class="on" data-s="s0"><svg viewBox="0 0 24 24"><path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/></svg>Inicio</button>
<button data-s="s2"><svg viewBox="0 0 24 24"><rect x="2" y="6" width="14" height="12" rx="3"/><path d="M16 10l6-3v10l-6-3"/></svg>Cámara</button>
<button data-s="s7"><svg viewBox="0 0 24 24"><path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>Ver</button>
<button data-s="s4"><svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M10 9l5 3-5 3z"/></svg>Archivo</button>
<button data-s="s8"><svg viewBox="0 0 24 24"><circle cx="5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="19" cy="12" r="1.6"/></svg>Más</button>
</nav>

<section id="s0" class="on">
  <div class="ops"><div><div class="ops-t">CENTRO DE OPERACIONES</div><div class="ops-s" id="ops_fecha">—</div></div>
    <div class="pill"><i></i><span id="ops_estado">SISTEMA EN LÍNEA</span></div></div>
  <div class="caja" id="instalar" hidden style="display:flex;gap:12px;align-items:center;border-color:rgba(88,166,255,.35)">
    <img src="/icono-192.png" style="width:44px;height:44px;border-radius:11px"><div style="flex:1"><b>Instala MR Technologies</b>
    <div class="mut">Ponla en tu pantalla de inicio como una app</div></div>
    <button class="btn" id="b_instalar" style="width:auto;padding:10px 14px">Añadir</button></div>
  <div class="grid"><div class="kpi"><b id="k_fuentes">–</b><span>Fuentes en vivo</span></div><div class="kpi"><b id="k_eventos">–</b><span>Eventos hoy</span></div>
  <div class="kpi"><b id="k_caras">–</b><span>Caras registradas</span></div><div class="kpi"><b id="k_grabs">–</b><span>Grabaciones</span></div></div>
  <h3>ENTIDADES DETECTADAS HOY</h3><div class="caja" id="ops_ent"><div class="mut">Cargando…</div></div>
  <h3>EN VIVO</h3><div id="inicio_fuentes"></div>
  <h3>LÍNEA DE TIEMPO</h3><div class="caja tl" id="inicio_eventos"></div>
  <h3>CARAS RECIENTES</h3><div class="caras-row" id="ops_caras"></div>
  <div class="fila"><button class="btn" data-ir="s2">📷 Usar este celular como cámara</button></div>
</section>

<section id="s7"><h2>Ver cámaras</h2><div class="mut">Todo lo conectado a MR Intelligence, en vivo, con la IA.</div><div id="ver_fuentes"></div><div id="listacams"></div></section>

<section id="s8"><h2>Más</h2><div class="caja menu">
  <button data-ir="s1"><span class="ic" style="background:#13301a">⬆️</span>Analizar un video</button>
  <button data-ir="s5"><span class="ic" style="background:#2a2213">🙂</span>Caras</button>
  <button data-ir="s3"><span class="ic" style="background:#13252e">📋</span>Eventos y resumen de la IA</button>
  <button id="b_instalar2"><span class="ic" style="background:#2b1630">📲</span>Añadir a la pantalla de inicio</button>
  <button data-ir="s9"><span class="ic" style="background:#1b2530">🔐</span>Certificado y ayuda de instalación</button></div>
  <div class="mut" style="text-align:center;margin-top:18px">MR Intelligence · v5 · todo se procesa en tu PC</div>
</section>

<section id="s9"><h2>Instalar la app</h2>
  <div class="caja" id="guia_inst" style="border-color:rgba(60,255,80,.35)"></div>
  <div class="caja"><b>iPhone (Safari)</b><ol class="mut" style="padding-left:18px;line-height:1.7">
  <li>Toca <b>Instalar certificado</b> (abajo) → Permitir → Ajustes → <b>Perfil descargado</b> → Instalar.</li>
  <li>Ajustes → General → Información → <b>Confianza de certificados</b> → activa "MR Technology".</li>
  <li>Abre esta página en <b>Safari</b> → botón <b>Compartir</b> → <b>Agregar a inicio</b>.</li></ol>
  <a class="btn" style="display:block;text-align:center;text-decoration:none" href="/certificado.crt">Instalar certificado</a></div>
  <div class="caja" style="border-color:rgba(60,255,80,.35)"><b>Android: app propia (recomendado)</b>
  <div class="mut" style="margin:6px 0 10px">Se instala como cualquier app y se abre sin Chrome. Si pregunta, permite "instalar apps de esta fuente".</div>
  <a class="btn" style="display:block;text-align:center;text-decoration:none" href="/descargar/MR-Intelligence.apk">⬇ Descargar app para Android (APK)</a></div>
  <div class="caja"><b>Android (Chrome)</b><ol class="mut" style="padding-left:18px;line-height:1.7">
  <li>Menú ⋮ → <b>Agregar a la pantalla principal</b> (o <b>Instalar app</b>).</li>
  <li>Para que quede como app completa: toca <b>Instalar certificado</b> → Ajustes → Seguridad → Más ajustes →
  <b>Instalar desde almacenamiento</b> → <b>Certificado de CA</b> → elige "MR-Technology". Luego recarga y sale <b>Instalar app</b>.</li></ol>
  <a class="btn2" style="display:block;text-align:center;text-decoration:none" href="/certificado.crt">Instalar certificado</a></div>
</section>

<section id="s1"><h2>Analizar un video</h2>
  <div class="caja"><div class="mut">Graba o elige un video. La PC lo analiza: recuadros, ACTIVO/INACTIVO, especie, medidas y lock con cuadro verde.</div>
  <input type="file" id="archivo" accept="video/*">
  <label class="chk"><input type="checkbox" id="auto1" checked> Lock automático al objetivo más activo</label>
  <button class="btn" id="enviar">Analizar video</button></div>
  <div class="caja" id="prog" hidden><div id="ptxt" class="mut">Subiendo…</div><div class="barra"><i id="pbar"></i></div></div>
  <div id="res" hidden><video id="vid" controls playsinline></video>
  <div class="fila"><button class="btn2" id="vidcompleta">⛶ Ver en pantalla completa</button></div><div class="caja" id="resumen"></div>
  <a id="bajar" class="btn" style="display:block;text-align:center;text-decoration:none" download>Guardar video</a></div>
</section>

<section id="s2"><h2>Cámara en vivo</h2>
  <div id="pantalla" style="position:relative;background:#000;border-radius:12px;overflow:hidden;touch-action:manipulation">
    <video id="fuente" playsinline muted autoplay style="width:100%;display:block;max-height:78vh;object-fit:contain"></video>
    <canvas id="vista" hidden style="width:100%;display:block;max-height:78vh;aspect-ratio:16/9;background:#000"></canvas>
    <canvas id="hud" style="position:absolute;inset:0;width:100%;height:100%"></canvas>
    <div id="espera_cam"><div><div style="font-size:34px">📷</div><b>Cámara apagada</b>Toca <b style="display:inline;color:var(--a)">Encender cámara</b> abajo</div></div>
    <button id="salirc">✕ Salir</button>
    <span id="rec" hidden style="position:absolute;top:10px;right:10px;background:#d01c1c;color:#fff;font:700 12px system-ui;padding:3px 8px;border-radius:6px">● REC</span></div>
  <div class="mut" style="margin:8px 0">Toca un objetivo para fijarlo. Deja el celular fijo para usarlo como cámara de seguridad: la pantalla no se apagará.</div>
  <div class="fila" id="fila_lock"><button class="btn2" data-a="siguiente">Siguiente</button><button class="btn2" data-a="centro">Centro</button><button class="btn2" data-a="soltar">Soltar</button></div>
  <div class="fila"><button class="btn2" id="completa">⛶ Pantalla completa</button><button class="btn2" id="iaver">🧠 ¿Qué ves? (IA local)</button></div>
  <div class="caja mut" id="iatexto" hidden></div>
  <div class="caja" style="padding:2px 14px">
  <label class="chk"><input type="checkbox" id="usarlock"> Usar lock (cuadro grande con datos al tocar un objetivo)</label>
  <label class="chk"><input type="checkbox" id="auto2" checked> Lock automático al objetivo más activo</label>
  <label class="chk"><input type="checkbox" id="grabar" checked> Grabar automáticamente en la PC</label>
  <label class="chk"><input type="checkbox" id="autoinicio"> Encender la cámara en cuanto abra la app</label></div>
  <div class="fila"><button class="btn" id="cam">Encender cámara</button><button class="btn2" id="girar" style="flex:0 0 30%">Cambiar cámara</button></div>
  <div class="fila"><button class="btn2" id="rotar">↻ Girar imagen 90°</button></div>
  <div class="fila"><label class="mut" style="flex:1">Calidad de envío
    <select id="calidad" class="btn2" style="width:100%;margin-top:4px"><option value="480">Rápida (480 px)</option><option value="640">Normal (640 px)</option><option value="960">Alta (960 px)</option><option value="0" selected>Automática (se ajusta a tu Wi-Fi)</option></select></label></div>
  <canvas id="lienzo" hidden></canvas>
</section>

<section id="s4"><h2>Grabaciones</h2><button class="btn2" id="recargar2" style="width:100%">Actualizar</button><div id="grabs"></div>
  <video id="vgrab" controls playsinline hidden style="margin-top:12px"></video></section>

<section id="s5"><h2>Caras</h2><div class="mut" style="margin-bottom:8px">Caras que vio la cámara. Se guardan solo en tu PC. Ponle nombre a las de tu familia para reconocerlas.</div>
  <div class="fila"><button class="btn2" id="recargar3">Actualizar</button><button class="btn2" id="borrartodo" style="color:#ff6b6b">Borrar todas</button></div><div id="listacaras"></div></section>

<button class="btn2" id="recargar4" hidden></button>

<section id="s3"><h2>Eventos</h2><div class="fila"><button class="btn2" id="recargar">Actualizar</button><button class="btn2" id="iaresumen">🧠 Resumen del día (IA local)</button></div>
  <div class="caja" id="iaresumentxt" hidden style="white-space:pre-wrap"></div><table id="tabla"></table></section>

<script>
const $=s=>document.querySelector(s);
function ir(id){
  document.querySelectorAll('section').forEach(x=>x.classList.toggle('on',x.id===id));
  document.querySelectorAll('nav button').forEach(x=>x.classList.toggle('on',x.dataset.s===id||(id==='s1'||id==='s5'||id==='s3'||id==='s9')&&x.dataset.s==='s8'));
  if(id!=='s0')$('#inicio_fuentes').innerHTML='';if(id!=='s7')$('#ver_fuentes').innerHTML='';
  if(id==='s0')cargarInicio();if(id==='s7')cargarVer();if(id==='s3')cargarEventos();if(id==='s4')cargarGrabs();if(id==='s5')cargarCaras();
  window.scrollTo(0,0);}
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>ir(b.dataset.s));
document.querySelectorAll('[data-ir]').forEach(b=>b.onclick=()=>ir(b.dataset.ir));
function tarjetas(l,cont){ // fuentes en vivo como tarjetas con video
  cont.innerHTML=l.length?l.map(f=>`<div class="fuente" data-f="${esc(f.id)}"><img src="/monitor.mjpg?fuente=${encodeURIComponent(f.id)}" loading="lazy"><div class="et">${esc(f.nombre)} · ${f.objetivos} obj · ${f.fps.toFixed(0)} fps</div></div>`).join('')
   :'<div class="vacio">No hay cámaras en vivo.<br>Toca <b>Cámara</b> en otro celular para agregar uno.</div>';
  cont.querySelectorAll('.fuente').forEach(d=>d.onclick=()=>{const im=d.querySelector('img');(im.requestFullscreen||im.webkitRequestFullscreen||(()=>{})).call(im);});}
const FAM_DE={persona:'PER',coche:'VEH',camion:'VEH',moto:'VEH',bicicleta:'VEH',perro:'ANI',gato:'ANI',animal:'ANI',ave:'AIR',avion:'AIR'};
const NOM_FAM={PER:'Personas',VEH:'Vehículos',ANI:'Animales',AIR:'Aéreos',OBJ:'Otros'};
function colFam(f,a){const C=COLFAM[f]||COLFAM.OBJ;return `rgba(${C[0]},${C[1]},${C[2]},${a===undefined?1:a})`;}
function contar(el,valor){ // el número sube animado hasta su valor
  const fin=parseInt(valor,10);if(isNaN(fin)){el.textContent=valor;return;}const ini=parseInt(el.textContent,10)||0,t0=performance.now(),dur=700;
  const paso=t=>{const k=Math.min(1,(t-t0)/dur),e=1-Math.pow(1-k,3);el.textContent=Math.round(ini+(fin-ini)*e)+(String(valor).endsWith('+')&&k===1?'+':'');if(k<1)requestAnimationFrame(paso);};requestAnimationFrame(paso);}
function cargarInicio(){
  if(!$('#ops_ent').dataset.ok){$('#ops_ent').innerHTML='<div class="cargando"></div><div class="cargando" style="width:70%"></div>';$('#ops_ent').dataset.ok=1;}
  $('#ops_fecha').textContent=new Date().toLocaleDateString('es-MX',{weekday:'long',day:'numeric',month:'long'}).toUpperCase();
  fetch('/monitor/estado').then(r=>r.json()).then(l=>{contar($('#k_fuentes'),l.length);tarjetas(l.slice(0,2),$('#inicio_fuentes'));
    $('#ops_estado').textContent=l.length?`${l.length} FUENTE${l.length>1?'S':''} EN VIVO`:'SISTEMA EN LÍNEA';}).catch(()=>{$('#ops_estado').textContent='SIN CONEXIÓN';});
  fetch('/caras').then(r=>r.json()).then(l=>{contar($('#k_caras'),l.length);
    $('#ops_caras').innerHTML=l.slice(0,10).map(c=>`<div><img src="/cara/${c.id}.jpg" loading="lazy">${esc(c.nombre||c.id.replace('CARA-','#'))}</div>`).join('')||'<span class="mut">Todavía no hay caras.</span>';}).catch(()=>{});
  fetch('/grabaciones').then(r=>r.json()).then(l=>contar($('#k_grabs'),l.length)).catch(()=>{});
  fetch('/eventos').then(r=>r.json()).then(f=>{contar($('#k_eventos'),f.length>=150?'150+':f.length);
    const cuenta={};f.filter(e=>e.evento==='aparece').forEach(e=>{const k=FAM_DE[e.clase]||'OBJ';cuenta[k]=(cuenta[k]||0)+1;});
    const mx=Math.max(1,...Object.values(cuenta));
    $('#ops_ent').innerHTML=['PER','VEH','ANI','AIR','OBJ'].filter(k=>cuenta[k]).map(k=>`<div class="ent"><span style="color:${colFam(k)}">${k}</span>
      <div class="bar"><i style="width:${100*cuenta[k]/mx}%;background:${colFam(k)}"></i></div><b>${cuenta[k]}</b></div>`).join('')||'<div class="mut">Sin entidades nuevas hoy.</div>';
    $('#inicio_eventos').innerHTML=f.slice(0,8).map(e=>{const k=FAM_DE[e.clase]||'OBJ';return `<div class="ev"><span class="h">${e.hora.slice(11,16)}</span>
      <span class="d" style="background:${colFam(k)};box-shadow:0 0 6px ${colFam(k,.6)}"></span><span>${k} #${esc(e.id)} · ${esc(e.clase)}${e.especie?' · '+esc(e.especie):''}</span>
      <span class="e">${esc(e.evento)}</span></div>`;}).join('')||'<div class="mut" style="padding:10px 0">Sin eventos hoy.</div>';}).catch(()=>{});}
function cargarVer(){fetch('/monitor/estado').then(r=>r.json()).then(l=>tarjetas(l,$('#ver_fuentes'))).catch(()=>{});}
setInterval(()=>{if($('#s0').classList.contains('on')){fetch('/monitor/estado').then(r=>r.json()).then(l=>$('#k_fuentes').textContent=l.length).catch(()=>{});}},5000);


// ---- subir video ----
$('#enviar').onclick=()=>{
  const f=$('#archivo').files[0];if(!f){alert('Elige un video');return;}
  const fd=new FormData();fd.append('video',f);fd.append('auto_lock',$('#auto1').checked?'1':'0');
  $('#prog').hidden=false;$('#res').hidden=true;$('#enviar').disabled=true;
  const x=new XMLHttpRequest();x.open('POST','/subir');
  x.upload.onprogress=e=>{if(e.lengthComputable){$('#pbar').style.width=(100*e.loaded/e.total)+'%';$('#ptxt').textContent='Subiendo… '+Math.round(100*e.loaded/e.total)+'%';}};
  x.onload=()=>{const r=JSON.parse(x.responseText||'{}');if(x.status!==200){$('#ptxt').textContent=r.error||'Error al subir';$('#enviar').disabled=false;return;}seguir(r.id);};
  x.onerror=()=>{$('#ptxt').textContent='Se perdió la conexión con la PC';$('#enviar').disabled=false;};
  x.send(fd);};
function seguir(id){
  fetch('/trabajo/'+id).then(r=>r.json()).then(t=>{
    const txt={'en cola':'En cola…','procesando':'La IA está analizando…','convirtiendo':'Preparando el video…'}[t.estado];
    if(t.estado==='listo'){mostrar(id,t);return;}
    if(t.estado==='error'){$('#ptxt').textContent='Error: '+t.error;$('#enviar').disabled=false;return;}
    $('#ptxt').textContent=txt+(t.progreso!=null?' '+t.progreso+'%':'');$('#pbar').style.width=(t.progreso||0)+'%';
    setTimeout(()=>seguir(id),1000);}).catch(()=>setTimeout(()=>seguir(id),2000));}
function mostrar(id,t){
  $('#prog').hidden=true;$('#res').hidden=false;$('#enviar').disabled=false;
  $('#vid').src='/resultado/'+id+'.mp4';$('#bajar').href='/resultado/'+id+'.mp4';
  const c=t.resumen.conteo;let h='<b>'+t.resumen.objetivos_distintos+'</b> objetivos distintos en '+t.resumen.cuadros+' cuadros<br>';
  for(const k in c)h+='<div>'+c[k]+' × '+k+'</div>';$('#resumen').innerHTML=h;}

// ---- cámara en vivo ----
// El video se ve DIRECTO de la cámara del celular (30-60 fps). La PC solo recibe cuadros
// chicos, devuelve las cajas y los datos, y el HUD se dibuja aquí encima, suavizado.
let corriendo=false,frontal=false,stream=null,pend={},wake=null,ocupadas=[];
// gama baja: menos memoria/núcleos, o la pantalla no alcanza 40 fps -> modo ligero (sin brillos, cámara a 30 fps)
let ligero=(navigator.deviceMemory||4)<=3||(navigator.hardwareConcurrency||8)<=4,fpsPant=60,ultPant=0;
const LADOS=[640,800,960];let ladoAuto=800,latMed=80,nAjuste=0,costoCap=10,ultEnvio=0;   // nunca menos de 640: de noche y de lejos se pierde todo
async function despierto(){try{if('wakeLock' in navigator&&corriendo)wake=await navigator.wakeLock.request('screen');}catch(e){}}
document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible'){despierto();
  // al volver de bloquear la pantalla o cambiar de app, iPhone y Android apagan la cámara: reencenderla sola
  const tr=stream&&stream.getVideoTracks()[0];if(corriendo&&(!tr||tr.readyState==='ended'||tr.muted))encender();}});
for(const id of ['auto2','usarlock','grabar','autoinicio','calidad']){const el=$('#'+id),g=localStorage.getItem('rt_'+id);
  if(g!==null){if(el.type==='checkbox')el.checked=g==='1';else el.value=g;}
  el.onchange=()=>localStorage.setItem('rt_'+id,el.type==='checkbox'?(el.checked?'1':'0'):el.value);}
async function encender(){
  try{if(stream)stream.getTracks().forEach(t=>t.stop());
    stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:frontal?'user':'environment',width:{ideal:1280},height:{ideal:720},frameRate:{ideal:ligero?30:60,min:15}},audio:false});
    $('#fuente').srcObject=stream;await $('#fuente').play();corriendo=true;
    stream.getVideoTracks().forEach(t=>t.onended=()=>{if(corriendo)setTimeout(encender,800);});$('#cam').textContent='Apagar cámara';despierto();
    $('#espera_cam').hidden=true;
    for(let i=0;i<3;i++)enviar();   // tres cuadros en camino a la vez: la PC nunca espera
  }catch(e){const m=e&&e.name==='NotAllowedError'?'Permite el acceso a la cámara en los ajustes del navegador o de la app.':
    e&&e.name==='NotFoundError'?'Este dispositivo no tiene cámara disponible.':(location.protocol!=='https:'?'La cámara necesita HTTPS.':'No pude abrir la cámara: '+(e&&e.message));
    $('#estado').textContent='cámara no disponible';alert(m);}}
$('#cam').onclick=()=>{if(corriendo){corriendo=false;$('#espera_cam').hidden=false;stream&&stream.getTracks().forEach(t=>t.stop());$('#cam').textContent='Encender cámara';$('#rec').hidden=true;datos=null;if(wake){wake.release();wake=null;}}else encender();};
$('#girar').onclick=()=>{frontal=!frontal;if(corriendo)encender();};
document.querySelectorAll('[data-a]').forEach(b=>b.onclick=()=>pend.accion=b.dataset.a);

let datos=null,seqEnv=0,seqRec=0,tRec=0,iaHz=0,ultRec=0,camFps=0,ultCam=0,cajas={};
// rotación de la imagen: algunos teléfonos (la app de Android) entregan la cámara de lado
let giro=+(localStorage.getItem('rt_giro2')||-1);   // clave nueva: ignora giros mal guardados por la versión anterior
function dimsRot(v){const g=giro<0?0:giro;return g%180?[v.videoHeight||9,v.videoWidth||16]:[v.videoWidth||16,v.videoHeight||9];}
function autoGiro(v){ // primera vez: si la imagen sale vertical con el teléfono acostado (o al revés), girarla
  if(giro>=0||!v.videoWidth)return;const vidH=v.videoWidth>v.videoHeight,pantH=innerWidth>innerHeight;
  // solo la app APK (WebView, "; wv)") entrega la cámara de lado; Chrome normal nunca se gira solo
  giro=(vidH!==pantH&&/; wv\)/i.test(navigator.userAgent))?((screen.orientation&&screen.orientation.angle===270)?90:270):0;
  localStorage.setItem('rt_giro2',giro);}
function verFilaLock(){$('#fila_lock').hidden=!$('#usarlock').checked;$('#auto2').closest('label').hidden=!$('#usarlock').checked;}
$('#usarlock').addEventListener('change',verFilaLock);setTimeout(verFilaLock,0);
$('#rotar').onclick=()=>{giro=((giro<0?0:giro)+90)%360;localStorage.setItem('rt_giro2',giro);};
function pintarVista(){
  const v=$('#fuente'),cv=$('#vista');if(!v.videoWidth)return;autoGiro(v);
  const g=giro<0?0:giro;   // sin giro: el video se ve directo (lo dibuja la GPU, casi gratis para celulares viejos)
  if(!g){if(!cv.hidden){cv.hidden=true;v.style.cssText='width:100%;display:block;max-height:78vh;object-fit:contain';}return;}
  if(cv.hidden){cv.hidden=false;v.style.cssText='position:absolute;left:0;top:0;width:2px;height:2px;opacity:0;pointer-events:none';}
  const [vw,vh]=dimsRot(v);cv.style.aspectRatio=vw+'/'+vh;
  const dpr=Math.min(2,window.devicePixelRatio||1),W=cv.clientWidth,H=cv.clientHeight;
  if(cv.width!==Math.round(W*dpr)||cv.height!==Math.round(H*dpr)){cv.width=Math.round(W*dpr);cv.height=Math.round(H*dpr);}
  const x=cv.getContext('2d'),e=Math.min(W/vw,H/vh)*dpr;
  x.setTransform(1,0,0,1,0,0);x.fillStyle='#000';x.fillRect(0,0,cv.width,cv.height);
  x.translate(cv.width/2,cv.height/2);x.rotate((giro<0?0:giro)*Math.PI/180);
  x.drawImage(v,-v.videoWidth*e/2,-v.videoHeight*e/2,v.videoWidth*e,v.videoHeight*e);}
function rectVideo(){ // dónde cae la imagen (ya girada si hace falta) dentro de lo que se ve
  const v=$('#fuente'),cv=$('#vista'),el=cv.hidden?v:cv,W=el.clientWidth,H=el.clientHeight,[vw,vh]=dimsRot(v);
  const s=Math.min(W/vw,H/vh);return {x:(W-vw*s)/2,y:(H-vh*s)/2,w:vw*s,h:vh*s};}
$('#hud').onclick=e=>{const r=e.target.getBoundingClientRect(),rv=rectVideo();
  pend.cx=Math.min(1,Math.max(0,(e.clientX-r.left-rv.x)/rv.w));pend.cy=Math.min(1,Math.max(0,(e.clientY-r.top-rv.y)/rv.h));};
async function enviar(){
  if(!corriendo)return;
  const v=$('#fuente'),c=$('#lienzo');
  if(!v.videoWidth){setTimeout(enviar,100);return;}
  if(ligero){const esp=50-(performance.now()-ultEnvio);if(esp>0){await new Promise(r=>setTimeout(r,esp));}ultEnvio=performance.now();}
  // (gama baja: máx. ~20 cuadros/s a la PC para que al celular le sobre fuerza para mostrar el video fluido)
  const lado=+$('#calidad').value||ladoAuto,s=Math.min(1,lado/Math.max(v.videoWidth,v.videoHeight));
  const g=giro<0?0:giro,w0=Math.round(v.videoWidth*s),h0=Math.round(v.videoHeight*s);
  c.width=g%180?h0:w0;c.height=g%180?w0:h0;
  const cx=c.getContext('2d');cx.setTransform(1,0,0,1,0,0);cx.translate(c.width/2,c.height/2);cx.rotate(g*Math.PI/180);
  cx.drawImage(v,-w0/2,-h0/2,w0,h0);
  const tc=performance.now();
  const blob=await new Promise(r=>c.toBlob(r,'image/jpeg',ligero?0.6:0.7));
  costoCap=.9*costoCap+.1*(performance.now()-tc);
  if(costoCap>45&&ladoAuto>640){ladoAuto=640;}   // el celular tarda en comprimir: mandar más chico
  const fd=new FormData(),mi=++seqEnv;fd.append('img',blob);fd.append('modo','json');
  fd.append('auto_lock',$('#auto2').checked?'1':'0');fd.append('grabar',$('#grabar').checked?'1':'0');
  fd.append('usar_lock',$('#usarlock').checked?'1':'0');
  for(const k in pend)fd.append(k,pend[k]);pend={};
  const t0=performance.now();
  try{const r=await fetch('/cuadro',{method:'POST',body:fd});
    const ms=performance.now()-t0;latMed=0.9*latMed+0.1*ms;   // calidad automática: baja si el Wi-Fi va lento, sube si va sobrado
    if(++nAjuste%30===0){const i=LADOS.indexOf(ladoAuto);if(latMed>170&&i>0)ladoAuto=LADOS[i-1];else if(latMed<90&&i<LADOS.length-1)ladoAuto=LADOS[i+1];}
    if(r.ok){const d=await r.json();if(mi>seqRec){seqRec=mi;recibir(d);}}
    else await new Promise(r=>setTimeout(r,300));
  }catch(e){$('#estado').textContent='sin conexión, reintentando…';await new Promise(r=>setTimeout(r,1000));}
  enviar();}
function recibir(d){
  const ahora=performance.now();
  if(ultRec)iaHz=0.85*iaHz+0.15*(1000/Math.max(1,ahora-ultRec));ultRec=ahora;
  const vivos={};
  for(const o of d.objetivos){const n=o.caja.map((x,i)=>x/d.tam[i%2]);const a=cajas[o.id];
    if(a){const dt=Math.max(16,ahora-a.t),v0=a.vel||[0,0,0,0];   // alfa-beta: la velocidad solo corrige la sorpresa (sin temblor por la red)
      a.vel=dt>250?[0,0,0,0]:n.map((x,i)=>v0[i]+0.3*(x-(a.obj[i]+v0[i]*dt))/dt);a.obj=n;a.t=ahora;}
    else cajas[o.id]={obj:n,vis:n.slice(),vel:[0,0,0,0],t:ahora};vivos[o.id]=1;}
  for(const k in cajas)if(!vivos[k])delete cajas[k];
  if(d.lock_hud){const g=d.lock_hud.gate.map((x,i)=>x/d.tam[i%2]);const a=cajas['L'];
    if(a&&a.lock===d.lock){const dt=Math.max(16,ahora-a.t);a.vel=dt>250?[0,0,0,0]:g.map((x,i)=>a.vel[i]+0.3*(x-(a.obj[i]+a.vel[i]*dt))/dt);a.obj=g;a.t=ahora;}
    else cajas['L']={obj:g,vis:g.slice(),vel:[0,0,0,0],t:ahora,lock:d.lock};}
  else delete cajas['L'];
  datos=d;$('#rec').hidden=!d.rec;
  $('#estado').textContent=d.objetivos.length+' objetivos'+(d.lock!=null?' · LOCK #'+d.lock:'')+(d.rec?' · grabando':'');}
function paso(c){ // posición mostrada: la última + su velocidad (máx 80 ms) solo si de verdad se mueve, suavizada
  const ahora=performance.now(),e=Math.min(120,ahora-c.t);
  const rapido=Math.abs(c.vel[0])+Math.abs(c.vel[2])>0.00025;   // quieto: sin adivinar movimiento (evita temblor)
  for(let i=0;i<4;i++){const p=c.obj[i]+(rapido?c.vel[i]*e:0);const d=p-c.vis[i];
    if(Math.abs(d)>0.0015)c.vis[i]+=d*(rapido?1.0:0.25);}   // rápido: caja básica, justo donde va (19 dic noche); quieto: sin temblor
  return c.vis;}
const VL='#3cff50',F='600 %dpx ui-monospace,Consolas,monospace';
function fuente(px){return F.replace('%d',px);}
function texto(x,y,s,col,px,ctx){ctx.font=fuente(px);ctx.lineWidth=3;ctx.strokeStyle='rgba(0,0,0,.85)';ctx.strokeText(s,x,y);ctx.fillStyle=col;ctx.fillText(s,x,y);}
// ---- retícula MR (diseño de la marca) ----
const COLFAM={PER:[76,144,240],VEH:[240,183,38],ANI:[50,164,103],AIR:[214,159,214],OBJ:[170,170,170]};  // azul, dorado, verde, violeta
const CODIGO={persona:'PER',perro:'K9',gato:'CAT',ave:'AVE',animal:'ANI',coche:'VEH',moto:'MOT',bicicleta:'BIC',camion:'TRK',avion:'AIR'};
function rrect(ctx,x,y,w,h,r){ctx.beginPath();ctx.moveTo(x+r,y);ctx.arcTo(x+w,y,x+w,y+h,r);ctx.arcTo(x+w,y+h,x,y+h,r);ctx.arcTo(x,y+h,x,y,r);ctx.arcTo(x,y,x+w,y,r);ctx.closePath();}
function cabeza(ctx,x,y,ancho){   // punto rojo MR pegado a la cabeza (relativo al cuadro suave)
  const r=Math.max(2.2,Math.min(5,ancho*.035));ctx.save();ctx.fillStyle='rgba(232,52,60,.28)';ctx.beginPath();ctx.arc(x,y,r*2.1,0,6.3);ctx.fill();
  ctx.fillStyle='#e8343c';ctx.strokeStyle='rgba(235,238,242,.9)';ctx.lineWidth=Math.max(1,r*.35);ctx.beginPath();ctx.arc(x,y,r,0,6.3);ctx.fill();ctx.stroke();ctx.restore();}
function reticula(ctx,x1,y1,x2,y2,o,edad,g,W,H,pocos,muchos){
  if(datos&&datos.objetivos.length>30&&o.id!==datos.lock){   // modo multitud: cuadro fino del color de su familia, sin ficha
    const CF=COLFAM[o.familia]||COLFAM.OBJ;ctx.save();ctx.lineWidth=datos.objetivos.length>60?1:1.2;
    ctx.strokeStyle=`rgba(${CF[0]},${CF[1]},${CF[2]},${o.activo?.8:.55})`;ctx.strokeRect(x1,y1,x2-x1,y2-y1);ctx.restore();return;}
  // entrada: las esquinas llegan desde afuera y se encienden en 280 ms
  const k=Math.min(1,edad/280),e=1-Math.pow(1-k,3),ex=(1-e)*Math.min(26,(x2-x1)*.25);
  x1-=ex;y1-=ex;x2+=ex;y2+=ex;const w=x2-x1,h=y2-y1,L=Math.max(8,Math.min(28,Math.min(w,h)*.16));
  const CF=COLFAM[o.familia]||COLFAM.OBJ,C=[211,216,222],cs=(a)=>`rgba(${C[0]},${C[1]},${C[2]},${a})`,cf=`rgb(${CF[0]},${CF[1]},${CF[2]})`;
  ctx.save();ctx.globalAlpha=.35+.65*e;ctx.lineCap='round';ctx.lineJoin='miter';
  // sin uniones ni relleno: solo esquinas (se ve el ambiente)
  ctx.beginPath();for(const [px,py,dx,dy] of [[x1,y1,1,1],[x2,y1,-1,1],[x1,y2,1,-1],[x2,y2,-1,-1]]){ctx.moveTo(px+dx*L,py);ctx.lineTo(px,py);ctx.lineTo(px,py+dy*L);}
  ctx.lineWidth=g+1.4;ctx.strokeStyle='rgba(0,0,0,.4)';ctx.stroke();                         // contorno para fondos claros

  ctx.lineWidth=g;ctx.strokeStyle=cs(.97);ctx.stroke();ctx.shadowBlur=0;
  if(false){ctx.lineWidth=1;ctx.strokeStyle=cs(.6);ctx.beginPath();                 // marcas a mitad de cada lado
    const t=4,cx=(x1+x2)/2,cy=(y1+y2)/2;ctx.moveTo(cx,y1);ctx.lineTo(cx,y1+t);ctx.moveTo(cx,y2);ctx.lineTo(cx,y2-t);ctx.moveTo(x1,cy);ctx.lineTo(x1+t,cy);ctx.moveTo(x2,cy);ctx.lineTo(x2-t,cy);ctx.stroke();}
  // ficha mínima: ● VEH 012  (poca info: se ve el entorno)
  const txt=(CODIGO[o.clase]||'OBJ')+' '+String(o.id).padStart(3,'0');ctx.font='600 9px ui-monospace,Consolas,monospace';
  const wt=ctx.measureText(txt).width+17,hT=13;let tx=Math.min(Math.max(2,x1),W-wt-2);
  const choca=yy=>ocupadas.reduce((a,r)=>a+Math.max(0,Math.min(tx+wt,r[2])-Math.max(tx,r[0]))*Math.max(0,Math.min(yy+hT,r[3])-Math.max(yy,r[1])),0);
  let ops=[y1-hT-2,y1+2,y2+2].filter(yy=>yy>=0&&yy+hT<=H);if(!ops.length)ops=[Math.max(0,y1)];
  let ty=ops[0],mejor=1e18;ops.forEach((yy,i)=>{const c=choca(yy)*10+i;if(c<mejor){mejor=c;ty=yy;}});ocupadas.push([tx,ty,tx+wt,ty+hT]);
  ctx.textBaseline='middle';ctx.fillStyle='rgba(12,15,19,.55)';rrect(ctx,tx,ty,wt,hT,6.5);ctx.fill();
  ctx.fillStyle=cf;ctx.beginPath();ctx.arc(tx+7,ty+hT/2,2.3,0,6.3);ctx.fill();
  ctx.fillStyle=o.activo?'#d3d8de':'#969ea8';ctx.fillText(txt,tx+12,ty+hT/2+.5);
  ctx.textBaseline='top';ctx.restore();}
function esquinas(ctx,x1,y1,x2,y2,col,g,dash){
  const L=Math.max(10,Math.min(x2-x1,y2-y1)*0.2);ctx.lineWidth=g;ctx.strokeStyle=col;ctx.setLineDash(dash?[6,5]:[]);
  ctx.beginPath();for(const [px,py,dx,dy] of [[x1,y1,1,1],[x2,y1,-1,1],[x1,y2,1,-1],[x2,y2,-1,-1]]){ctx.moveTo(px+dx*L,py);ctx.lineTo(px,py);ctx.lineTo(px,py+dy*L);}
  ctx.shadowColor='rgba(0,0,0,.8)';ctx.shadowBlur=3;ctx.stroke();ctx.shadowBlur=0;ctx.setLineDash([]);}
function dibujar(t){
  if(ultPant){fpsPant=.95*fpsPant+.05*1000/Math.max(1,t-ultPant);if(corriendo&&!ligero&&fpsPant<38&&t>8000){ligero=true;}}ultPant=t;
  if(corriendo)pintarVista();
  const cv=$('#hud'),ctx=cv.getContext('2d'),dpr=window.devicePixelRatio||1;
  const W=cv.clientWidth,H=cv.clientHeight;
  if(cv.width!==Math.round(W*dpr)||cv.height!==Math.round(H*dpr)){cv.width=Math.round(W*dpr);cv.height=Math.round(H*dpr);}
  ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,W,H);
  if(corriendo&&datos){
    const r=rectVideo(),X=x=>r.x+x*r.w,Y=y=>r.y+y*r.h,muchos=datos.objetivos.length>6,pocos=datos.objetivos.length<=6;ocupadas=[[0,0,230,80]];
    ctx.textBaseline='top';
    for(const o of datos.objetivos){if(o.id===datos.lock&&cajas['L'])continue;const c=cajas[o.id];if(!c)continue;
      const b=paso(c);let x1=X(b[0]),y1=Y(b[1]),x2=X(b[2]),y2=Y(b[3]);
      if(o.clase==='persona'){const px=(x2-x1)*0.02,py=(y2-y1)*0.01;x1-=px;x2+=px;y1-=py;y2+=py;}  // cuadro del tamaño del objeto
      if(!c.t0)c.t0=performance.now();
      reticula(ctx,x1,y1,x2,y2,o,performance.now()-c.t0,Math.max(.85,Math.min(1.4,Math.min(x2-x1,y2-y1)/100)),W,H,pocos,muchos);   // más fino si está lejos
      if(o.cabeza){const bx1=X(b[0]),by1=Y(b[1]),bw=X(b[2])-bx1,bh=Y(b[3])-by1;cabeza(ctx,bx1+o.cabeza[0]*bw,by1+o.cabeza[1]*bh,bw);}}
    const L=datos.lock_hud,c=cajas['L'];
    if(L&&c){const b=paso(c);let x1=X(b[0]),y1=Y(b[1]),x2=X(b[2]),y2=Y(b[3]);const m=4;
      x1=Math.max(m,x1);y1=Math.max(m,y1);x2=Math.min(W-m,x2);y2=Math.min(H-m,y2);
      const buscando=L.modo==='buscando';if(!buscando||Math.floor(t/200)%2===0){esquinas(ctx,x1,y1,x2,y2,'#f5f5f5',buscando?1:2.2,buscando);
        if(!buscando)esquinas(ctx,x1-6,y1-6,x2+6,y2+6,'rgba(120,200,245,.85)',1,false);}
      // panel pegado al cuadro
      const px=11,lh=15,pad=6;ctx.font=fuente(px);
      const col=Math.max(...L.filas.map(f=>ctx.measureText(f[0]).width))+10;
      const pw=Math.max(150,ctx.measureText(L.titulo).width+2*pad,Math.max(...L.filas.map(f=>col+ctx.measureText(f[1]).width))+2*pad);
      const ph=lh+pad+L.filas.length*lh+pad;
      let qx=x2+5,qy=y1;if(qx+pw>W-4){qx=x1-5-pw;}if(qx<4){qx=Math.min(W-pw-4,Math.max(4,x1));qy=y2+5;if(qy+ph>H-4)qy=y1-5-ph;}
      qy=Math.min(H-ph-4,Math.max(4,qy));
      ctx.fillStyle='rgba(12,17,24,.82)';ctx.fillRect(qx,qy,pw,ph);ctx.fillStyle='rgba(47,129,247,.92)';ctx.fillRect(qx,qy,pw,lh+pad/2);
      ctx.font='700 '+fuente(px).slice(4);ctx.fillStyle='#ffffff';ctx.fillText(L.titulo,qx+pad,qy+3);
      ctx.lineWidth=1;ctx.strokeStyle='rgba(88,166,255,.6)';ctx.strokeRect(qx+.5,qy+.5,pw-1,ph-1);
      L.filas.forEach((f,i)=>{const yy=qy+lh+pad+i*lh;texto(qx+pad,yy,f[0],'#a5aaaa',px,ctx);texto(qx+pad+col,yy,f[1],f[2]||'#eef2f2',px,ctx);});}
    // barra de inteligencia (arriba a la izquierda): en vivo, conteo por tipo, ritmo y hora
    const cont={};for(const o of datos.objetivos)cont[o.familia||'OBJ']=(cont[o.familia||'OBJ']||0)+1;
    const fams=['PER','VEH','ANI','AIR','OBJ'].filter(f=>cont[f]);ctx.textBaseline='middle';
    let bx=10,by=10;const anchoFam=fams.reduce((a,f)=>{ctx.font='700 10px ui-monospace,Consolas,monospace';return a+ctx.measureText(f+' '+cont[f]).width+22;},0);
    const bw=Math.max(178,anchoFam+16),bh=fams.length?62:46;
    ctx.fillStyle='rgba(8,12,18,.72)';rrect(ctx,bx,by,bw,bh,10);ctx.fill();ctx.strokeStyle='rgba(88,166,255,.35)';ctx.lineWidth=1;rrect(ctx,bx+.5,by+.5,bw-1,bh-1,10);ctx.stroke();
    ctx.fillStyle='#58a6ff';ctx.fillRect(bx+10,by+9,3,11);
    ctx.font='700 11px ui-monospace,Consolas,monospace';ctx.fillStyle='#e8eef6';ctx.fillText('MR INTELLIGENCE',bx+19,by+15);
    const vivo=Math.floor(t/600)%2===0;ctx.fillStyle=vivo?'#3dff6e':'rgba(61,255,110,.4)';ctx.beginPath();ctx.arc(bx+bw-14,by+15,3.5,0,6.3);ctx.fill();
    let cx=bx+10;const fy=by+(fams.length?34:0);
    for(const f of fams){const C=COLFAM[f],tx=f+' '+cont[f];ctx.font='700 10px ui-monospace,Consolas,monospace';const w=ctx.measureText(tx).width+16;
      ctx.fillStyle=`rgba(${C[0]},${C[1]},${C[2]},.18)`;rrect(ctx,cx,fy-8,w,16,8);ctx.fill();ctx.fillStyle=`rgb(${C[0]},${C[1]},${C[2]})`;ctx.fillText(tx,cx+8,fy+.5);cx+=w+6;}
    const hora=new Date().toLocaleTimeString('es-MX',{hour12:false});
    ctx.font='600 10px ui-monospace,Consolas,monospace';ctx.fillStyle='#8b9bb0';ctx.fillText(`IA ${iaHz.toFixed(0)} Hz · CAM ${camFps.toFixed(0)} fps · ${hora}`,bx+10,by+bh-12);
    ctx.textBaseline='top';}
  requestAnimationFrame(dibujar);}
requestAnimationFrame(dibujar);
(function contarCam(){const v=$('#fuente');
  if('requestVideoFrameCallback' in HTMLVideoElement.prototype){const f=(n,m)=>{const a=performance.now();if(ultCam)camFps=0.9*camFps+0.1*1000/Math.max(1,a-ultCam);ultCam=a;v.requestVideoFrameCallback(f);};v.requestVideoFrameCallback(f);}
  else camFps=30;})();
if($('#autoinicio').checked){ir('s2');encender();}else cargarInicio();

// ---- instalar como app (pantalla de inicio) ----
let promptInst=null;const esIOS=/iphone|ipad|ipod/i.test(navigator.userAgent)||(/macintosh/i.test(navigator.userAgent)&&navigator.maxTouchPoints>1),esChromeIOS=/crios/i.test(navigator.userAgent);
const instalada=matchMedia('(display-mode: standalone)').matches||navigator.standalone;
if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(()=>{});
addEventListener('beforeinstallprompt',e=>{e.preventDefault();promptInst=e;if(!instalada)$('#instalar').hidden=false;});
if(!instalada&&(esIOS||/android/i.test(navigator.userAgent)))$('#instalar').hidden=false;
function guia(){ // pasos exactos según el teléfono y el navegador
  if(esIOS&&esChromeIOS)return '<b>En Chrome del iPhone</b><ol class="mut" style="padding-left:18px;line-height:1.8"><li>Toca el botón <b>Compartir</b> (cuadro con flecha ⬆️) en la barra de direcciones.</li><li>Elige <b>Agregar a pantalla de inicio</b>.</li><li>Toca <b>Agregar</b>.</li></ol>';
  if(esIOS)return '<b>En Safari del iPhone</b><ol class="mut" style="padding-left:18px;line-height:1.8"><li>Toca <b>Compartir</b> ⬆️ abajo.</li><li>Desliza y elige <b>Agregar a inicio</b>.</li><li>Toca <b>Agregar</b>.</li></ol>';
  return '<b>En Android</b><p class="mut">Lo mejor: descarga la <b>app propia</b> (abajo): se abre sin Chrome.</p><a class="btn" style="display:block;text-align:center;text-decoration:none;margin-bottom:10px" href="/descargar/MR-Intelligence.apk">⬇ Descargar app para Android</a><div class="mut">O en Chrome: menú <b>⋮</b> → <b>Agregar a la pantalla principal</b>.</div>';}
async function instalar(){
  if(promptInst){promptInst.prompt();const r=await promptInst.userChoice;if(r.outcome==='accepted')$('#instalar').hidden=true;promptInst=null;return;}
  $('#guia_inst').innerHTML=guia();ir('s9');}
$('#b_instalar').onclick=instalar;$('#b_instalar2').onclick=instalar;
addEventListener('appinstalled',()=>$('#instalar').hidden=true);

// ---- pantalla completa ----
function completa(on){const p=$('#pantalla');p.classList.toggle('completa',on);
  try{if(on){(p.requestFullscreen||p.webkitRequestFullscreen||(()=>{})).call(p);screen.orientation&&screen.orientation.lock&&screen.orientation.lock('landscape').catch(()=>{});}
  else if(document.fullscreenElement){document.exitFullscreen();}}catch(e){}}
$('#completa').onclick=()=>completa(true);
$('#salirc').onclick=e=>{e.stopPropagation();completa(false);};
document.addEventListener('fullscreenchange',()=>{if(!document.fullscreenElement)$('#pantalla').classList.remove('completa');});
$('#vidcompleta').onclick=()=>{const v=$('#vid');(v.requestFullscreen||v.webkitEnterFullscreen||v.webkitRequestFullscreen).call(v);};

// ---- grabaciones ----
$('#recargar2').onclick=cargarGrabs;
function cargarGrabs(){fetch('/grabaciones').then(r=>r.json()).then(l=>{
  const dur=d=>d?(d>=60?Math.floor(d/60)+' min '+(d%60)+' s':d+' s'):'—';
  $('#grabs').innerHTML=l.length?l.map(g=>`<div class="clip"><div class="ico">▶</div><div class="info"><b>${g.fecha.slice(11)}</b><span>${g.fecha.slice(0,10)} · ${dur(g.dur)} · ${g.mb} MB</span></div>
    <button class="btn2" data-ver="${g.nombre}">Ver</button><a class="btn2" style="text-decoration:none;text-align:center;flex:none" href="/grabacion/${g.nombre}" download>⤓</a></div>`).join(''):'<div class="vacio">Todavía no hay grabaciones.<br>Se guardan solas cuando la cámara ve movimiento.</div>';
  document.querySelectorAll('[data-ver]').forEach(b=>b.onclick=()=>{const v=$('#vgrab');v.hidden=false;v.src='/grabacion/'+b.dataset.ver;v.play();});});}

// ---- cámaras Wi-Fi ----
$('#recargar4').onclick=cargarCams;
function cargarCams(){fetch('/camaras').then(r=>r.json()).then(l=>{
  $('#listacams').innerHTML=l.length?l.map(c=>`<div class="caja"><b>${esc(c.nombre)}</b> <span class="mut">${esc(c.estado)} · ${c.objetivos} objetivos</span>
    <img src="/camara/${encodeURIComponent(c.nombre)}.mjpg" style="width:100%;border-radius:10px;margin-top:8px;background:#000"></div>`).join('')
    :'<div class="caja mut">No hay cámaras Wi-Fi conectadas. En la PC corre <b>agregar_camara.py</b> para agregar una.</div>';});}

// ---- caras ----
$('#recargar3').onclick=cargarCaras;
$('#borrartodo').onclick=()=>{if(confirm('¿Borrar TODAS las caras guardadas?'))fetch('/caras/borrar_todo',{method:'POST'}).then(cargarCaras);};
function esc(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function cargarCaras(){fetch('/caras').then(r=>r.json()).then(l=>{
  $('#listacaras').innerHTML=l.length?l.map(c=>`<div class="caja" style="display:flex;gap:10px;align-items:center"><img src="/cara/${c.id}.jpg" style="width:64px;height:64px;border-radius:8px;object-fit:cover">
    <div style="flex:1"><b>${esc(c.nombre||c.id)}</b><div class="mut">${c.nombre?c.id+' · ':''}visto ${c.veces} veces<br>primera ${c.primera.slice(5,16)} · última ${c.ultima.slice(5,16)}</div></div>
    <div style="display:flex;flex-direction:column;gap:6px"><button class="btn2" data-nom="${c.id}">Nombre</button><button class="btn2" data-del="${c.id}">Borrar</button></div></div>`).join(''):'<div class="caja mut">Todavía no hay caras. Aparecen cuando la cámara ve a alguien de cerca.</div>';
  document.querySelectorAll('[data-nom]').forEach(b=>b.onclick=()=>{const n=prompt('Nombre para '+b.dataset.nom+':');if(n===null)return;const fd=new FormData();fd.append('nombre',n);fetch('/cara/'+b.dataset.nom+'/nombre',{method:'POST',body:fd}).then(cargarCaras);});
  document.querySelectorAll('[data-del]').forEach(b=>b.onclick=()=>{fetch('/cara/'+b.dataset.del+'/borrar',{method:'POST'}).then(cargarCaras);});});}

// ---- IA local ----
function preguntarIA(ruta,el,btn){el.hidden=false;el.textContent='La IA local está pensando… (puede tardar unos segundos)';btn.disabled=true;
  fetch(ruta,{method:'POST'}).then(r=>r.json()).then(d=>el.textContent=d.texto).catch(()=>el.textContent='No hubo respuesta de la PC.').finally(()=>btn.disabled=false);}
$('#iaver').onclick=()=>preguntarIA('/ia/describir',$('#iatexto'),$('#iaver'));
$('#iaresumen').onclick=()=>preguntarIA('/ia/resumen',$('#iaresumentxt'),$('#iaresumen'));

// ---- eventos ----
$('#recargar').onclick=cargarEventos;
function cargarEventos(){fetch('/eventos').then(r=>r.json()).then(f=>{
  $('#tabla').innerHTML=f.length?f.map(e=>`<tr><td>${e.hora.slice(11)}</td><td>#${e.id} ${e.clase}${e.especie?' ('+e.especie+')':''}</td><td class="${e.evento==='inactivo'?'ina':'act'}">${e.evento}</td><td>${e.distancia_m?'~'+e.distancia_m+' m':''}</td></tr>`).join(''):'<tr><td class="mut">Sin eventos hoy.</td></tr>';});}
</script></body></html>"""


@app.get("/")
def inicio():
    r = make_response(PAGINA)
    r.headers["Content-Type"] = "text/html; charset=utf-8"
    r.headers["Cache-Control"] = "no-store"   # que el celular nunca use una versión vieja de la página
    if request.args.get("k"):
        r.set_cookie("clave", CLAVE, httponly=True, secure=True, samesite="Strict", max_age=30 * 24 * 3600)
    if not request.cookies.get("sesion"):
        r.set_cookie("sesion", uuid.uuid4().hex, httponly=True, secure=True, samesite="Strict")
    return r


def sincronizar_boveda():
    """Cada minuto pasa los eventos, caras y grabaciones nuevas a la bóveda de Obsidian 'MR intelligence'.
    A las 23:55 pide a la IA local el resumen del día."""
    import boveda
    resumen_hecho = None
    while True:
        try:
            boveda.sincronizar()
            ahora = dt.datetime.now()
            if ahora.hour == 23 and ahora.minute >= 55 and resumen_hecho != ahora.date():
                boveda.resumen_del_dia(ahora.date())
                resumen_hecho = ahora.date()
        except Exception as e:
            print("(bóveda:", e, ")")
        time.sleep(60)


@app.post("/ia/resumen_boveda")
def ia_resumen_boveda():
    import boveda
    return jsonify(texto=boveda.resumen_del_dia())


def _registro_fallas():
    """Anota en app_datos/servidor.log cualquier error y cada arranque/cierre (para saber por qué se cerró)."""
    import atexit
    import faulthandler
    import traceback
    log = open(os.path.join(DATOS, "servidor.log"), "a", encoding="utf-8", buffering=1)
    log.write(f"\n[{dt.datetime.now():%Y-%m-%d %H:%M:%S}] arranca la app (puerto {PUERTO})\n")
    faulthandler.enable(log)

    def gancho(t, v, tb):
        log.write(f"[{dt.datetime.now():%H:%M:%S}] ERROR\n")
        traceback.print_exception(t, v, tb, file=log)
        sys.__excepthook__(t, v, tb)
    sys.excepthook = gancho
    threading.excepthook = lambda a: gancho(a.exc_type, a.exc_value, a.exc_traceback)
    atexit.register(lambda: log.write(f"[{dt.datetime.now():%H:%M:%S}] la app se cerró normalmente\n"))

    @app.errorhandler(Exception)
    def _error(e):
        from werkzeug.exceptions import HTTPException
        if isinstance(e, HTTPException):
            return e
        log.write(f"[{dt.datetime.now():%H:%M:%S}] error en {request.path}\n")
        traceback.print_exc(file=log)
        return jsonify(error="error interno"), 500


def main():
    _registro_fallas()
    import qrcode
    ip = ip_local()
    crt, key = certificado(ip)
    url = f"https://{ip}:{PUERTO}/?k={CLAVE}"
    qr = os.path.join(DATOS, "qr_celular.png" if PUERTO == 8443 else f"qr_prueba_{PUERTO}.png")
    qrcode.make(url).save(qr)
    print("\n  MR TECHNOLOGY - app para el celular")
    print("  1) Conecta el celular al mismo Wi-Fi que esta PC.")
    print(f"  2) Escanea el QR (se abrió en la PC) o abre: {url}")
    print("  3) Si dice 'no es seguro', toca Avanzado > Continuar (es tu propia PC).\n")
    try:
        if os.environ.get("MR_SIN_QR") != "1":
            os.startfile(qr)
    except (AttributeError, OSError):
        pass
    threading.Thread(target=trabajador, daemon=True).start()
    threading.Thread(target=vigilante, daemon=True).start()
    HILO_IA.submit(precalentar)       # la IA queda cargada antes de que abras la cámara
    arrancar_camaras()                # cámaras Wi-Fi de app_datos/camaras.json
    threading.Thread(target=sincronizar_boveda, daemon=True).start()
    threading.Thread(target=vigilar_disco, daemon=True).start()
    # HTTP/1.1 = la conexión con el celular se queda abierta: no repite el saludo HTTPS en cada cuadro
    from werkzeug.serving import WSGIRequestHandler
    WSGIRequestHandler.protocol_version = "HTTP/1.1"
    app.run(host="0.0.0.0", port=PUERTO, ssl_context=(crt, key), threaded=True)


if __name__ == "__main__":
    main()
