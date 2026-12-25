"""Prepara MR Intelligence en este equipo. Lo llama instalar.cmd; se puede repetir sin problema.

  python instalar_modelos.py            # junta y convierte el detector, compila el núcleo y baja la IA local
  python instalar_modelos.py --rehacer  # vuelve a convertir (hazlo si actualizas TensorRT o el driver de la gráfica)
  python instalar_modelos.py --sin-ia   # sin la IA de lenguaje (ahorra 2 GB)

Los .engine no se publican: TensorRT los genera para la gráfica exacta de cada equipo."""
import glob
import hashlib
import os
import shutil
import sys
import urllib.request
import zipfile

import modelos_mr as M

AQUI = os.path.dirname(os.path.abspath(__file__))
PESOS = os.path.join(M.CARPETA, "mr_v19.pth")            # GitHub no acepta archivos de más de 100 MB: va en partes
MEDIDAS = {"rapido": (640, 640), "preciso": (1280, 736), "vertical": (736, 1280)}
LLAMA = ("https://github.com/ggml-org/llama.cpp/releases/download/b13709/llama-b13709-bin-win-vulkan-x64.zip", "017e29f2820f69d86201befdb816bce8f1f2cc525ec213b51ead2a826cfb1918")
HF = "https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/main/"
IA = {"Qwen3.5-2B-Q4_K_M.gguf": "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223", "mmproj-F16.gguf": "7035e9cb8d7c6a9681d07eef9a364783e86ea4cd73faab2eabb4f43a101830c7"}
SIRVE = ("llama-server", "llama-common", "llama.dll", "mtmd.dll", "ggml", "libomp.dll", "LICENSE")


def huella(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        while b := f.read(1 << 22):
            h.update(b)
    return h.hexdigest()


def bajar(url, ruta, sha):
    """Baja un archivo y comprueba su huella. Si no coincide no se usa."""
    if os.path.exists(ruta):
        return ruta
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    print(f"Bajando {os.path.basename(ruta)}…", flush=True)
    urllib.request.urlretrieve(url, ruta + ".tmp")
    if huella(ruta + ".tmp") != sha:
        os.remove(ruta + ".tmp")
        raise OSError(f"{os.path.basename(ruta)} llegó dañado. Vuelve a intentarlo.")
    os.replace(ruta + ".tmp", ruta)
    return ruta


def juntar_partes():
    partes = sorted(glob.glob(PESOS + ".parte*"))
    if os.path.exists(PESOS) or not partes:
        return os.path.exists(PESOS)
    with open(PESOS + ".tmp", "wb") as f:
        for p in partes:
            with open(p, "rb") as q:
                shutil.copyfileobj(q, f)
    with open(PESOS + ".sha256", encoding="utf-8") as f:
        if huella(PESOS + ".tmp") != f.read().strip():
            os.remove(PESOS + ".tmp")
            raise SystemExit("El modelo llegó incompleto. Descarga el ZIP de nuevo.")
    os.replace(PESOS + ".tmp", PESOS)
    return True


def detector(rehacer):
    import exportar
    nv = M.hay_nvidia()
    try:
        import tensorrt  # noqa: F401
    except ImportError:
        if nv:
            print("Falta TensorRT: el detector irá más lento. Para arreglarlo: pip install -r requirements-nvidia.txt")
        nv = False
    for nombre, (w, h) in MEDIDAS.items():
        base = os.path.join(M.CARPETA, f"mr_v19_{w}x{h}")
        if os.path.exists(base + (".engine" if nv else ".onnx")) and not rehacer:
            continue
        print(f"Preparando el detector {nombre} de {w}x{h}{' para tu gráfica (1 a 3 minutos)' if nv else ''}…", flush=True)
        exportar.a_onnx(PESOS, base + ".onnx", w, h, medio=nv)
        if nv:
            exportar.a_engine(base + ".onnx", base + ".engine")
            os.remove(base + ".onnx")


def detector_v18(rehacer):
    """El modelo de la 1.8 (YOLO26l afinado) y YOLO11x, que da la segunda opinión sobre los objetos dudosos."""
    pt = os.path.join(M.CARPETA, "mr_v18.pt")
    try:
        import tensorrt  # noqa: F401
        nv = M.hay_nvidia()
    except ImportError:
        nv = False
    if not os.path.exists(pt) or not nv:
        print("Se usará el modelo sin convertir.", "" if nv else "Con una tarjeta NVIDIA iría mucho más rápido.")
        return
    from ultralytics import YOLO
    for origen, t, sale in ((pt, 640, "mr_v18_640.engine"), (pt, 1280, "mr_v18_1280.engine"), ("yolo11x.pt", 640, "yolo11x_640.engine")):
        destino = os.path.join(M.CARPETA, sale)
        if os.path.exists(destino) and not rehacer:
            continue
        print(f"Preparando {sale} para tu gráfica (1 a 3 minutos)…", flush=True)
        os.replace(YOLO(origen).export(format="engine", imgsz=t, half=True, workspace=4), destino)
        for ext in (".onnx", ".fp16.onnx"):
            if os.path.exists(os.path.splitext(origen)[0] + ext):
                os.remove(os.path.splitext(origen)[0] + ext)


def nucleo_cpp():
    """El seguidor en C++ ya viene compilado para Windows; en Mac y Linux se compila aquí (pip install ziglang)."""
    import nucleo
    if nucleo.disponible():
        return
    try:
        import runpy
        runpy.run_path(os.path.join(AQUI, "nucleo", "compilar.py"), run_name="__main__")
    except Exception as e:
        print(f"No se pudo compilar el núcleo ({e}): se usará el seguidor en Python, más lento.")


def ia_local():
    if os.name != "nt":
        print("La IA de lenguaje integrada es solo para Windows. En otros sistemas instala Ollama y MR la usa sola.")
        return
    try:
        for n, sha in IA.items():
            bajar(HF + n, os.path.join(M.CARPETA, "ia", n), sha)
        d = os.path.join(AQUI, "ia_motor")
        if not os.path.exists(os.path.join(d, "llama-server.exe")):
            z = bajar(LLAMA[0], os.path.join(d, "llama.zip"), LLAMA[1])
            with zipfile.ZipFile(z) as f:
                for i in f.infolist():
                    n = os.path.basename(i.filename)
                    if n.startswith(SIRVE) and not n.startswith("ggml-rpc"):
                        with f.open(i) as a, open(os.path.join(d, n), "wb") as b:
                            shutil.copyfileobj(a, b)
            os.remove(z)
        print("IA de lenguaje lista.")
    except OSError as e:
        print(f"No se pudo bajar la IA de lenguaje ({e}). Lo demás funciona; vuelve a correr instalar.cmd para intentarlo otra vez.")


def main():
    rehacer = "--rehacer" in sys.argv
    if juntar_partes():
        detector(rehacer)
    else:
        detector_v18(rehacer)
    nucleo_cpp()
    if "--sin-ia" not in sys.argv:
        ia_local()
    print("Listo:", ", ".join(os.path.basename(M.modelo(n)[0]) for n in M.TAM))


if __name__ == "__main__":
    main()
