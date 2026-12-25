"""Detector de MR Intelligence v1.9: D-FINE (Apache 2.0) afinado para gente, multitudes, tráfico, dron y noche.

Se usa igual que un modelo de Ultralytics en lo que el motor necesita: .names, .predict(imagen, conf=, classes=) -> [resultado con .boxes].
Con gráfica NVIDIA corre en TensorRT (.engine); en cualquier otro equipo, con ONNX Runtime (.onnx: DirectML, CUDA o procesador).
A diferencia de YOLO no necesita quitar cajas repetidas (NMS): cada consulta del modelo busca un objeto distinto. Solo se unen las que se
enciman casi por completo, como el mismo coche visto como coche y como camión (ver juntar)."""
import os
import re
import threading

import cv2
import numpy as np

import nucleo

AQUI = os.path.dirname(os.path.abspath(__file__))
NOMBRES = ("person bicycle car motorcycle airplane bus train truck boat traffic_light fire_hydrant stop_sign parking_meter bench bird cat dog horse sheep cow elephant bear zebra "
           "giraffe backpack umbrella handbag tie suitcase frisbee skis snowboard sports_ball kite baseball_bat baseball_glove skateboard surfboard tennis_racket bottle wine_glass cup fork "
           "knife spoon bowl banana apple sandwich orange broccoli carrot hot_dog pizza donut cake chair couch potted_plant bed dining_table toilet tv laptop mouse remote keyboard "
           "cell_phone microwave oven toaster sink refrigerator book clock vase scissors teddy_bear hair_drier toothbrush").split()
ES_DFINE = re.compile(r"^mr_v(19|2\d)")
# perillas para decidir en el banco con el modelo final; de fábrica todo queda como estaba
UNO_A_UNO = os.environ.get("MR_UNO_A_UNO", "0") == "1"      # cada cuerpo completo reemplaza a UNA sola caja visible (la más parecida), no a todas las que se le parecen
JUNTAR = 0.7                                                # dos cajas que se enciman más que esto son el mismo objeto
JUNTAR_PER = float(os.environ.get("MR_JUNTAR_PER", JUNTAR))  # lo mismo entre dos personas: en multitud los cuerpos completos sí se enciman (probar 0.85 a 0.9)


def es_mio(ruta):
    """¿Este archivo es un D-FINE de MR (y no un modelo de Ultralytics)?"""
    return bool(ES_DFINE.match(os.path.basename(ruta or ""))) and not str(ruta).endswith(".pt")


def abrir(ruta, **k):
    if es_mio(ruta):
        return DetectorMR(ruta)
    from ultralytics import YOLO
    return YOLO(ruta, **k)


def medidas(ruta):
    """(alto, ancho) de entrada escritos en el nombre: mr_v19_1280x736.engine -> (736, 1280)."""
    m = re.search(r"_(\d{3,4})x(\d{3,4})\.", os.path.basename(ruta))
    return (int(m[2]), int(m[1])) if m else (640, 640)


def cuerpos(r, cerca=0.45, dentro=0.8):
    """Cambia la caja visible de cada persona (clase 0) por la del cuerpo completo (clase 80). r: centro-tamaño, confianza, clase.
    Una persona que solo salió como visible se conserva; si ya está dentro de un cuerpo completo parecido, sobra."""
    c = r[r[:, 5] == 80].copy()
    v = r[r[:, 5] == 0]
    otros = r[(r[:, 5] != 80) & (r[:, 5] != 0)]
    c[:, 5] = 0
    if len(c) and len(v):
        e = lambda x: np.c_[x[:, :2] - x[:, 2:4] / 2, x[:, :2] + x[:, 2:4] / 2]
        a, b = e(v), e(c)
        i = np.clip(np.minimum(a[:, None, 2:], b[None, :, 2:]) - np.maximum(a[:, None, :2], b[None, :, :2]), 0, None).prod(2)
        av, ac = v[:, 2] * v[:, 3], c[:, 2] * c[:, 3]
        iou = i / np.maximum(av[:, None] + ac[None] - i, 1e-9)
        # mismo dueño: se parecen mucho, o la visible queda dentro, con ancho parecido y la cabeza a la misma altura
        alto = np.abs(a[:, None, 1] - b[None, :, 1]) < 0.12 * c[None, :, 3]
        ancho = v[:, None, 2] > 0.5 * c[None, :, 2]
        suyo = np.where((iou > cerca) | ((i > dentro * av[:, None]) & alto & ancho), iou, 0)
        if UNO_A_UNO:                                        # de la pareja más parecida a la menos
            solo = np.zeros_like(suyo)
            while suyo.max() > 0:
                x, y = np.unravel_index(suyo.argmax(), suyo.shape)
                solo[x, y], suyo[x], suyo[:, y] = suyo[x, y], 0, 0
            suyo = solo
        # el cuerpo se queda con la confianza más alta de las dos: con la floja del cuerpo, una persona bien vista no llegaba a aparecer
        con = suyo.any(1)
        np.maximum.at(c[:, 4], suyo[con].argmax(1), v[con, 4])
        v = v[~con]
    r = np.concatenate([c, v, otros])
    return r[(-r[:, 4]).argsort()]


def juntar(r, iou=JUNTAR):
    """Quita cajas repetidas: entre dos personas con JUNTAR_PER y entre todo lo demás con iou. r: x1 y1 x2 y2, confianza, clase.
    La usan el programa y el banco de pruebas, para que midan lo mismo."""
    if JUNTAR_PER == iou:
        return nucleo.juntar(r, iou)
    r = np.array(r, np.float32).reshape(-1, 6)
    r = r[(-r[:, 4]).argsort(kind="stable")]
    i = np.clip(np.minimum(r[:, None, 2:4], r[None, :, 2:4]) - np.maximum(r[:, None, :2], r[None, :, :2]), 0, None).prod(2)
    a, per = np.clip(r[:, 2:4] - r[:, :2], 0, None).prod(1), r[:, 5] == 0
    repetida = i / np.maximum(a[:, None] + a - i, 1e-6) > np.where(per[:, None] & per, JUNTAR_PER, iou)
    queda = np.ones(len(r), bool)
    for k in range(len(r)):
        if queda[k]:
            queda[k + 1:] &= ~repetida[k, k + 1:]
    return r[queda]


class _Datos:
    def __init__(self, a):
        self.data = self
        self._a = a

    def cpu(self):
        return self

    def numpy(self):
        return self._a

    def __len__(self):
        return len(self._a)


class _Resultado:
    masks = None

    def __init__(self, a):
        self.boxes = _Datos(a)


class _TensorRT:
    def __init__(self, ruta):
        import tensorrt as trt
        import torch
        self.torch = torch
        with open(ruta, "rb") as f:
            self.motor = trt.Runtime(trt.Logger(trt.Logger.ERROR)).deserialize_engine(f.read())
        if self.motor is None:
            raise RuntimeError(f"{os.path.basename(ruta)} no sirve en esta gráfica: vuelve a correr instalar_modelos.py --rehacer")
        self.ctx = self.motor.create_execution_context()
        tipo = {trt.float16: torch.float16, trt.float32: torch.float32}
        self.t = {}
        for i in range(self.motor.num_io_tensors):
            n = self.motor.get_tensor_name(i)
            self.t[n] = torch.empty(tuple(self.motor.get_tensor_shape(n)), dtype=tipo[self.motor.get_tensor_dtype(n)], device="cuda")
            self.ctx.set_tensor_address(n, self.t[n].data_ptr())
        self.ent = next(n for n in self.t if n == "images")
        self.candado = threading.Lock()
        self.cola = torch.cuda.Stream()

    def __call__(self, bgr):
        T = self.torch
        with self.candado, T.inference_mode(), T.cuda.stream(self.cola):
            x = T.from_numpy(bgr).pin_memory().to("cuda", non_blocking=True)
            e = self.t[self.ent]
            e.copy_(x.permute(2, 0, 1).flip(0)[None].to(e.dtype).div_(255))
            self.ctx.execute_async_v3(self.cola.cuda_stream_ptr)
            nc = self.t["logits"].shape[-1]
            s, i = self.t["logits"][0].float().sigmoid().flatten().topk(400)
            r = T.cat([self.t["cajas"][0].float()[i // nc], s[:, None], (i % nc).float()[:, None]], 1).cpu()
        return r.numpy()


class _Onnx:
    def __init__(self, ruta):
        import onnxruntime as ort
        hay = ort.get_available_providers()
        o = ort.SessionOptions()
        o.intra_op_num_threads = max(2, (os.cpu_count() or 4) // 2)
        self.s = ort.InferenceSession(ruta, o, providers=[p for p in ("CUDAExecutionProvider", "DmlExecutionProvider", "CoreMLExecutionProvider", "CPUExecutionProvider") if p in hay])
        self.medio = "float16" in self.s.get_inputs()[0].type

    def __call__(self, bgr):
        x = (bgr[..., ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255)
        r = dict(zip([o.name for o in self.s.get_outputs()], self.s.run(None, {"images": np.ascontiguousarray(x, np.float16 if self.medio else np.float32)})))
        nc = r["logits"].shape[-1]
        p = (1 / (1 + np.exp(-r["logits"][0].astype(np.float32)))).ravel()
        i = np.argpartition(-p, 400)[:400]
        i = i[(-p[i]).argsort()]
        return np.c_[r["cajas"][0].astype(np.float32)[i // nc], p[i], i % nc]


class DetectorMR:
    names = {i: n.replace("_", " ") for i, n in enumerate(NOMBRES)}
    predictor = None
    cuerpo = os.environ.get("MR_CUERPO", "1") == "1"        # la caja de una persona abarca el cuerpo entero aunque algo la tape

    def __init__(self, ruta):
        self.ruta = ruta
        self.h, self.w = medidas(ruta)
        self.red = _TensorRT(ruta) if ruta.endswith(".engine") else _Onnx(ruta)
        self._parado = None                    # el mismo modelo para imagen vertical (celular), si existe

    def _preparar(self, im):
        """Franja: se conserva la forma de la imagen y lo que sobra va en gris, como se entrenó."""
        h, w = im.shape[:2]
        if self.h == self.w and self.h <= 640:                   # el rápido se entrenó estirando a cuadrado
            return cv2.resize(im, (self.w, self.h), interpolation=cv2.INTER_AREA if max(h, w) > 2 * self.w else cv2.INTER_LINEAR), w / self.w, h / self.h
        e = min(self.w / w, self.h / h)
        nw, nh = max(1, round(w * e)), max(1, round(h * e))
        q = cv2.resize(im, (nw, nh), interpolation=cv2.INTER_AREA if e < 0.6 else cv2.INTER_LINEAR) if (nw, nh) != (w, h) else im
        r = np.full((self.h, self.w, 3), 114, np.uint8)
        r[:nh, :nw] = q
        return r, 1 / e, 1 / e

    def _vertical(self):
        if self._parado is None:
            r = self.ruta.replace(f"_{self.w}x{self.h}.", f"_{self.h}x{self.w}.")
            self._parado = DetectorMR(r) if r != self.ruta and os.path.exists(r) else False
        return self._parado

    def predict(self, im, conf=0.25, classes=None, **_):
        h, w = im.shape[:2]
        if h > w and self.w > self.h and self._vertical():
            return self._parado.predict(im, conf, classes)
        x, ex, ey = self._preparar(im)
        r = self.red(np.ascontiguousarray(x))
        r = r[r[:, 4] >= conf]
        if self.cuerpo:
            r = cuerpos(r)
        if classes is not None:
            r = r[np.isin(r[:, 5], classes)]
        c = r[:, :4].copy() * [self.w, self.h, self.w, self.h] * [ex, ey, ex, ey]
        r[:, 0], r[:, 1], r[:, 2], r[:, 3] = c[:, 0] - c[:, 2] / 2, c[:, 1] - c[:, 3] / 2, c[:, 0] + c[:, 2] / 2, c[:, 1] + c[:, 3] / 2
        r[:, [0, 2]] = r[:, [0, 2]].clip(0, w)
        r[:, [1, 3]] = r[:, [1, 3]].clip(0, h)
        r = r[(r[:, 2] - r[:, 0] > 1) & (r[:, 3] - r[:, 1] > 1)]
        return [_Resultado(juntar(r))]

    __call__ = predict
