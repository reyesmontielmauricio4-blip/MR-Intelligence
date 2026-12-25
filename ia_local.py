"""IA local de MR Intelligence v1.9: viene integrada, no hay que instalar Ollama ni nada aparte.

  Qwen3.5-2B (Apache 2.0, lee español y ve imágenes) corriendo con llama.cpp (MIT) dentro de esta misma carpeta:
    ia_motor/llama-server.exe   +   modelos/ia/Qwen3.5-2B-Q4_K_M.gguf   +   modelos/ia/mmproj-F16.gguf

- describir(cuadro)            qué hay en la imagen
- resumir_eventos()            reporte del día, como el de un guardia
- preguntar(texto, info, ...)  contesta preguntas con lo que la cámara está viendo y lo que pasó hoy

YOLO y D-FINE detectan en cada cuadro; esta IA piensa y explica, solo cuando se le pide. Se prende sola con la primera pregunta,
se apaga sola a los 4 minutos sin uso (para dejarle la gráfica a la detección) y nada sale de la PC: solo escucha en 127.0.0.1,
en un puerto al azar y con una contraseña nueva cada vez. Si faltan sus archivos, usa Ollama si está abierto."""
import atexit
import base64
import csv
import glob
import http.client
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import date

import cv2

AQUI = os.path.dirname(os.path.abspath(__file__))
OLLAMA = "http://127.0.0.1:11434"
PREFERIDOS = ["mimo-v2.6:9b", "qwen3:8b", "qwen2.5vl:7b", "llava:7b"]
APAGAR_SEG = 240
MINIMO_GPU_MB = 2600          # memoria de video libre para usar la gráfica; con menos, usa el procesador
REGLAS = ("Eres MR, el asistente de un sistema de cámaras de seguridad que corre en la computadora del dueño. Contestas en español de "
          "México, corto y claro, con frases simples. Usas solo los datos o la imagen que te dan: si algo no viene ahí, dices que no lo "
          "sabes. No inventas nombres, no adivinas quién es una persona ni sus intenciones.")


class IAFallo(RuntimeError):
    """La IA local no pudo contestar. El texto ya viene listo para mostrarse; nunca se guarda como si fuera una respuesta."""


def _archivos():
    ex = next((x for x in (os.path.join(AQUI, "ia_motor", "llama-server" + (".exe" if os.name == "nt" else "")),) if os.path.exists(x)), None)
    g = [f for f in sorted(glob.glob(os.path.join(AQUI, "modelos", "ia", "*.gguf"))) if "mmproj" not in f]
    v = glob.glob(os.path.join(AQUI, "modelos", "ia", "mmproj*.gguf"))
    return (ex, g[0], v[0] if v else None) if ex and g else None


def _gpu_libre():
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return int(r.stdout.split()[0])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return 0


def _amarrar(p):
    """Windows: si la app se cierra (aunque truene), la IA se cierra con ella. Sin esto quedaría viva ocupando la gráfica."""
    if os.name != "nt":
        return None
    import ctypes as C
    from ctypes import wintypes as T

    class Basico(C.Structure):
        _fields_ = [("a", C.c_int64), ("b", C.c_int64), ("banderas", T.DWORD), ("c", C.c_size_t), ("d", C.c_size_t), ("e", T.DWORD), ("f", C.c_size_t), ("g", T.DWORD), ("h", T.DWORD)]

    class Completo(C.Structure):
        _fields_ = [("basico", Basico), ("io", C.c_uint64 * 6), ("m", C.c_size_t * 4)]
    k = C.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = T.HANDLE
    k.CreateJobObjectW.argtypes = [C.c_void_p, T.LPCWSTR]
    k.SetInformationJobObject.argtypes = [T.HANDLE, C.c_int, C.c_void_p, T.DWORD]
    k.AssignProcessToJobObject.argtypes = [T.HANDLE, T.HANDLE]
    j, x = k.CreateJobObjectW(None, None), Completo()
    x.basico.banderas = 0x2000                        # KILL_ON_JOB_CLOSE
    k.SetInformationJobObject(j, 9, C.byref(x), C.sizeof(x))
    k.AssignProcessToJobObject(j, int(p._handle))
    return j


class _Servidor:
    def __init__(self):
        self.p, self.url, self.clave, self.trabajo, self.candado, self.uso, self.en_gpu = None, "", "", None, threading.RLock(), 0.0, False
        self.cerrando = False                                 # la app se está cerrando: no volver a abrir la IA

    def vivo(self):
        return self.p is not None and self.p.poll() is None

    def prender(self):
        with self.candado:
            self.uso = time.time()
            if self.vivo():
                return True
            a = _archivos()
            if not a:
                return False
            for gpu in ((True, False) if _gpu_libre() >= MINIMO_GPU_MB else (False,)):
                if self.cerrando:
                    return False
                if self._abrir(a, gpu):
                    threading.Thread(target=self._vigilar, daemon=True).start()
                    return True
            return False

    def _abrir(self, a, gpu):
        ex, modelo_, vista = a
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            puerto = s.getsockname()[1]
        self.clave, self.url, self.en_gpu = secrets.token_urlsafe(24), f"http://127.0.0.1:{puerto}", gpu
        orden = [ex, "-m", modelo_, "--host", "127.0.0.1", "--port", str(puerto), "-c", "4096", "-np", "1", "-ngl", "99" if gpu else "0",
                 "-t", str(max(2, (os.cpu_count() or 4) // 2)), "--reasoning-budget", "0", "--no-webui"]
        if vista:
            orden += ["--mmproj", vista] + ([] if gpu else ["--no-mmproj-offload"])
        # la contraseña va por el entorno, no en la línea de órdenes (cualquier programa puede leer las líneas de órdenes)
        env = dict(os.environ, LLAMA_API_KEY=self.clave)
        env.pop("CUDA_VISIBLE_DEVICES", None)
        os.makedirs(os.path.join(AQUI, "app_datos"), exist_ok=True)
        if self.cerrando:
            return False
        with open(os.path.join(AQUI, "app_datos", "ia_local.log"), "wb") as reg:
            self.p = subprocess.Popen(orden, stdout=reg, stderr=reg, stdin=subprocess.DEVNULL, env=env, cwd=os.path.dirname(ex), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.trabajo = _amarrar(self.p)
        fin = time.time() + 90
        while time.time() < fin and self.vivo():
            try:
                with urllib.request.urlopen(self.url + "/health", timeout=2) as r:
                    if r.status == 200:
                        return True
            except OSError:
                time.sleep(0.25)
        self.apagar()
        return False

    def _vigilar(self):
        while self.vivo():
            time.sleep(5)
            with self.candado:
                if time.time() - self.uso > APAGAR_SEG:
                    self.apagar()

    def apagar(self):
        with self.candado:
            if self.vivo():
                self.p.terminate()
                try:
                    self.p.wait(8)
                except subprocess.TimeoutExpired:
                    self.p.kill()
            self.p = None

    def hablar(self, mensajes, largo):
        if not self.prender():
            return None
        with self.candado:                                    # una pregunta a la vez
            self.uso = time.time()
            q = urllib.request.Request(self.url + "/v1/chat/completions", json.dumps({
                "messages": mensajes, "max_tokens": largo, "temperature": 0.2, "top_p": 0.9, "repeat_penalty": 1.08,
                "chat_template_kwargs": {"enable_thinking": False}}).encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + self.clave})
            with urllib.request.urlopen(q, timeout=240) as r:
                t = json.loads(r.read())["choices"][0]["message"].get("content") or ""
            self.uso = time.time()
        return t


_S = _Servidor()


def _salir():
    """Al cerrar la app no se espera el candado: hablar() lo tiene tomado mientras la IA piensa (hasta 4 minutos) y el
    proceso se quedaba vivo, sin ventana y con la gráfica ocupada."""
    _S.cerrando = True
    p = _S.p
    if p is not None and p.poll() is None:
        p.kill()


atexit.register(_salir)


def _ollama():
    try:
        nombres = [m["name"] for m in json.loads(urllib.request.urlopen(OLLAMA + "/api/tags", timeout=3).read())["models"]]
    except (OSError, ValueError, KeyError):
        return None
    return next((p for p in PREFERIDOS if p in nombres), nombres[0] if nombres else None)


def modelo():
    """Nombre de la IA que se va a usar, o None si no hay ninguna."""
    a = _archivos()
    return os.path.splitext(os.path.basename(a[1]))[0] if a else _ollama()


def _generar(prompt, imagen=None, largo=260):
    """Texto de la IA local. Si no pudo, lanza IAFallo con un mensaje simple (el error original va en __cause__)."""
    if _archivos():
        partes = prompt if imagen is None else [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + imagen}}, {"type": "text", "text": prompt}]
        try:
            t = _S.hablar([{"role": "system", "content": REGLAS}, {"role": "user", "content": partes}], largo)
        except (OSError, ValueError, LookupError, http.client.HTTPException) as e:
            raise IAFallo("La IA local no respondió. Vuelve a intentarlo.") from e
        if t is None:
            raise IAFallo("La IA local no pudo abrir. El motivo está en app_datos/ia_local.log.")
        return _limpio(t)
    m = _ollama()
    if m is None:
        raise IAFallo("Falta la IA local. Ejecuta instalar.cmd para bajarla.")
    datos = {"model": m, "system": REGLAS, "prompt": prompt, "stream": False, "think": False, "keep_alive": 0, "options": {"temperature": 0.3, "num_predict": largo}}
    if imagen is not None:
        datos["images"] = [imagen]
    try:
        with urllib.request.urlopen(urllib.request.Request(OLLAMA + "/api/generate", json.dumps(datos).encode(), {"Content-Type": "application/json"}), timeout=180) as r:
            t = json.loads(r.read()).get("response") or ""
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise IAFallo("La IA local no respondió. Vuelve a intentarlo.") from e
    return _limpio(t)


def _limpio(t):
    t = t.split("</think>")[-1].strip()
    if not t:
        raise IAFallo("La IA local no dijo nada. Vuelve a intentarlo.")
    return t


def _jpg(frame, lado=768):
    s = min(1.0, lado / max(frame.shape[:2]))
    if s < 1:
        frame = cv2.resize(frame, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    return base64.b64encode(cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()).decode()


def datos_del_dia(dia=None):
    """Lo que pasó en el día, contado por el programa (la IA no cuenta: solo lo explica). None si no hay nada."""
    dia = f"{(dia or date.today()):%Y-%m-%d}"
    ruta = os.path.join(AQUI, "registros", f"eventos_{dia}.csv")
    if not os.path.exists(ruta):
        return None
    with open(ruta, encoding="utf-8") as f:
        filas = [r for r in csv.DictReader(f) if (r.get("hora") or "")[:10] == dia]   # hay archivos viejos con dos días mezclados
    if not filas:
        return None
    aparecen = [r for r in filas if r["evento"] == "aparece"]
    horas = Counter(r["hora"][11:13] for r in aparecen)
    conocidas = Counter(r["evento"].split(" ", 1)[1] for r in filas if r["evento"].startswith("cara_conocida"))
    return {"primer registro": filas[0]["hora"][11:16], "último registro": filas[-1]["hora"][11:16],
            "cuántas veces apareció cada cosa": dict(Counter(r["clase"] for r in aparecen).most_common()),
            "horas con más movimiento": {f"{h}:00 a {h}:59": n for h, n in horas.most_common(3)},
            "caras nuevas": sum(r["evento"].startswith("cara_nueva") for r in filas), "caras conocidas": dict(conocidas.most_common(8)) or "ninguna"}


def resumir_eventos(dia=None):
    d = datos_del_dia(dia)
    if d is None:
        return "Hoy todavía no hay eventos registrados."
    return _generar("Escribe el reporte de guardia del día en 4 a 6 frases: qué se vio, a qué horas hubo más movimiento y si hubo caras nuevas o "
                    "conocidas. Una misma persona o vehículo puede haber aparecido varias veces, así que di \"apariciones\", no \"personas distintas\"."
                    "\n\nDATOS: " + json.dumps(d, ensure_ascii=False))


def describir(frame):
    return _generar("Describe en 2 o 3 frases qué hay en esta imagen de la cámara: personas y qué hacen, vehículos o animales, y el lugar. "
                    "Ignora las cajas, líneas y letras dibujadas encima.", _jpg(frame), 200)


def en_pantalla(info):
    """Lo que el rastreador ve ahora, ya contado y en palabras: una IA chica se equivoca si tiene que cruzar números."""
    objs = (info or {}).get("objetivos") or []
    if not objs:
        return "no se ve ninguna persona, vehículo ni animal"
    t = Counter(o.get("clase", "objeto") for o in objs)
    m = Counter(o.get("clase", "objeto") for o in objs if o.get("activo"))
    return "; ".join(f"{c}: {n} en total, {m[c] or 'ninguno'} moviéndose y {n - m[c] or 'ninguno'} sin moverse" for c, n in t.most_common())


# preguntas sobre la imagen. Siempre desde el principio de la palabra: buscando pedazos, «breve», «nueve», «aves», «jueves» y «aparecen» lo parecían
VER = re.compile(r"\b(?:(?:ves|ve|a?d[oó]nde|haciendo|hacen)\b|imagen|color|describ|descríb|ropa|vestid|lleva|parece|lugar|mira|foto|hay en\b)")


def preguntar(texto, info=None, frame=None):
    """Pregunta libre. Los números salen del rastreador y del registro; la imagen solo se manda si la pregunta es sobre cómo se ve algo
    o si hay video pero el rastreador no lo está contando (un celular o cámara del servidor, o los primeros segundos de una cámara)."""
    texto = " ".join(str(texto).split())[:400]
    if not texto:
        return "Escribe una pregunta."
    sin_conteo = frame is not None and not info
    ver = sin_conteo or (frame is not None and bool(VER.search(texto.lower())))
    d = {"ahora mismo en la cámara": en_pantalla(info) if info else "hay video en pantalla, sin conteo disponible" if sin_conteo else "no hay ninguna cámara ni video abierto",
         "en todo el día de hoy": datos_del_dia() or "sin eventos", "hora actual": time.strftime("%H:%M")}
    como = (" Lo que se ve ahora míralo en la imagen; si te piden una cantidad de ahora, cuéntala ahí y di que es aproximada." if sin_conteo else
            " Para cantidades usa los DATOS; para cómo se ven las cosas usa la imagen." if ver else "")
    return _generar(f"DATOS (exactos, contados por el sistema): {json.dumps(d, ensure_ascii=False)}\n\nPREGUNTA: {texto}\n\nContesta en 1 a 3 frases." + como,
                    _jpg(frame) if ver else None, 180)


if __name__ == "__main__":
    print("Modelo local:", modelo())
    try:
        print(preguntar(" ".join(sys.argv[1:])) if sys.argv[1:] else resumir_eventos())
    except IAFallo as e:
        print(e)
