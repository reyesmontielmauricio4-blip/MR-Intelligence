"""Qué modelo usa cada parte de MR Intelligence. Un solo lugar para la app de PC, el celular, los videos y la consola.

  modelos/activo.json = {"rapido": "mr_v19_640x640.engine", "preciso": "mr_v19_1280x736.engine"}

Si falta el archivo (o el modelo que nombra), se busca en este orden: MR v1.9 en TensorRT, MR v1.8 (más
ligero, para equipos sin TensorRT), MR v1.9 en ONNX y al final YOLO11m. Para cambiar de modelo basta con editar el JSON; para volver a lo de fábrica, borrarlo."""
import json
import os
import re

AQUI = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(AQUI, "modelos")
TAM = {"rapido": 640, "preciso": 1280}


def tam(ruta, nivel="preciso"):
    """Resolución con la que hay que llamar al modelo. Los .engine son de tamaño fijo y lo llevan en el nombre."""
    n = os.path.basename(ruta or "")
    m = re.search(r"_(\d{3,4})x(\d{3,4})\.(?:engine|onnx)$", n)
    if m:
        return max(int(m[1]), int(m[2]))
    m = re.search(r"_(\d{3,4})\.engine$", n)
    return int(m[1]) if m else TAM[nivel]


def hay_nvidia():
    try:
        import torch
        return torch.cuda.is_available()
    except Exception:
        return False


def modelo(nivel="preciso"):
    """nivel = "rapido" (en vivo, 640 px) o "preciso" (1280 px). Devuelve (ruta, tamaño)."""
    try:
        with open(os.path.join(CARPETA, "activo.json"), encoding="utf-8") as f:
            pedido = json.load(f).get(nivel)
    except (OSError, ValueError, AttributeError):
        pedido = None
    s = TAM[nivel]
    v19 = {"rapido": "mr_v19_640x640", "preciso": "mr_v19_1280x736"}[nivel]
    for n in (pedido, v19 + ".engine", f"mr_v18_{s}.engine", "mr_v18.pt", v19 + ".onnx", f"yolo11m_{s}.engine"):
        ruta = os.path.join(CARPETA, n) if n else ""
        if n and os.path.isfile(ruta) and (not n.endswith(".engine") or hay_nvidia()):
            return ruta, tam(ruta, nivel)
    return os.path.join(AQUI, "yolo11m.pt"), s             # Ultralytics lo descarga solo si no está


def ajustes(ruta):
    """Perillas del seguidor en C++ que mejor le van a cada modelo (cada detector reparte su confianza distinto)."""
    n = os.path.basename(ruta or "")
    return next((v for k, v in AJUSTES.items() if n.startswith(k)), {})


AJUSTES = {}
