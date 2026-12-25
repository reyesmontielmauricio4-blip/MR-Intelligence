"""Qué modelo usa cada parte de MR Intelligence. Un solo lugar para la app de PC, el celular, los videos y la consola.

  modelos/activo.json = {"rapido": "mr_v18_640.engine", "preciso": "mr_v18_1280.engine"}

Si falta el archivo (o el modelo que nombra), se busca en este orden: MR v1.8 en TensorRT, MR v1.8 (.pt, sirve en cualquier
equipo) y al final YOLO11m. Para cambiar de modelo basta con editar el JSON; para volver a lo de fábrica, borrarlo."""
import json
import os
import re

AQUI = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(AQUI, "modelos")
TAM = {"rapido": 640, "preciso": 1280}


def tam(ruta, nivel="preciso"):
    """Resolución con la que hay que llamar al modelo. Los .engine son de tamaño fijo y lo llevan en el nombre."""
    m = re.search(r"_(\d{3,4})\.engine$", os.path.basename(ruta or ""))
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
    for n in (pedido, f"mr_v18_{s}.engine", "mr_v18.pt", f"yolo11m_{s}.engine"):
        ruta = os.path.join(CARPETA, n) if n else ""
        if n and os.path.isfile(ruta) and (not n.endswith(".engine") or hay_nvidia()):
            return ruta, tam(ruta, nivel)
    return os.path.join(AQUI, "yolo11m.pt"), s             # Ultralytics lo descarga solo si no está
