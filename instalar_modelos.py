"""Prepara los modelos de MR Intelligence en este equipo: baja MR v1.8 y, si hay tarjeta NVIDIA, lo convierte a TensorRT.

  python instalar_modelos.py            # baja lo que falte y convierte
  python instalar_modelos.py --rehacer  # vuelve a convertir (hazlo si actualizas ultralytics, TensorRT o el driver)

Los .engine no se publican: TensorRT los genera para la tarjeta exacta de cada equipo."""
import hashlib
import os
import sys
import urllib.request

import modelos_mr as M

REPO = "reyesmontielmauricio4-blip/MR-Intelligence"
URL = f"https://github.com/{REPO}/releases/download/v1.8/"
SHA256 = {"mr_v18.pt": "d3efd22bab69117f47117b58f877165787219f2dbda98c1231553574ce972f6c"}               # lo llena publicar.py; vacío = no se comprueba


def bajar(nombre):
    ruta = os.path.join(M.CARPETA, nombre)
    if os.path.exists(ruta):
        return ruta
    os.makedirs(M.CARPETA, exist_ok=True)
    print(f"Bajando {nombre}…", flush=True)
    try:
        urllib.request.urlretrieve(URL + nombre, ruta + ".tmp")
    except OSError as e:
        raise SystemExit(f"No se pudo bajar {nombre}: {e}\nBájalo a mano de https://github.com/{REPO}/releases y ponlo en la carpeta 'modelos'.")
    with open(ruta + ".tmp", "rb") as f:
        h = hashlib.sha256(f.read()).hexdigest()
    if SHA256.get(nombre) and h != SHA256[nombre]:
        os.remove(ruta + ".tmp")
        raise SystemExit(f"{nombre} llegó dañado (no coincide su huella). Vuelve a intentarlo.")
    os.replace(ruta + ".tmp", ruta)
    return ruta


def convertir(pt, tam, destino, rehacer):
    from ultralytics import YOLO
    destino = os.path.join(M.CARPETA, destino)
    if os.path.exists(destino) and not rehacer:
        return
    print(f"Convirtiendo {os.path.basename(pt)} a TensorRT {tam} px (1 a 3 minutos)…", flush=True)
    sale = YOLO(pt).export(format="engine", imgsz=tam, half=True, workspace=4)
    os.replace(sale, destino)
    for ext in (".onnx", ".fp16.onnx"):              # sobras de la conversión
        s = os.path.splitext(pt)[0] + ext
        if os.path.exists(s):
            os.remove(s)


def main():
    rehacer = "--rehacer" in sys.argv
    pt = bajar("mr_v18.pt")
    if not M.hay_nvidia():
        print("Sin tarjeta NVIDIA: se usará mr_v18.pt con el procesador (más lento).")
        return
    try:
        import tensorrt  # noqa: F401
    except ImportError:
        print("Falta TensorRT: se usará mr_v18.pt en la tarjeta. Para ir más rápido: pip install -r requirements-nvidia.txt")
        return
    for t in (640, 1280):
        convertir(pt, t, f"mr_v18_{t}.engine", rehacer)
    convertir("yolo11x.pt", 640, "yolo11x_640.engine", rehacer)      # la segunda opinión antes de mostrar un objeto nuevo (se baja solo)
    print("Modelos listos:", ", ".join(os.path.basename(M.modelo(n)[0]) for n in M.TAM))


if __name__ == "__main__":
    main()
