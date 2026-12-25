"""Prepara MR Intelligence en este equipo. Lo llama instalar.cmd; se puede repetir sin problema.

  python instalar_modelos.py            # junta y convierte el detector, compila el núcleo y baja el modelo de especies y la IA local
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
ESPECIES = ("https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo11m-cls.pt", "80583b974e44292d56fc5ba4d26cd0bb04e77edc8bbf4317f7ce678147156dd5")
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


def puede_tensorrt():
    """TensorRT necesita una GTX 16xx, una RTX 20xx o una más nueva (arquitectura 7.5) y su paquete instalado."""
    if not M.hay_nvidia():
        return False
    try:
        import torch
        if torch.cuda.get_device_capability(0) < (7, 5):
            print("Tu tarjeta NVIDIA es anterior a la GTX 16xx y no admite TensorRT: el detector irá más lento.")
            return False
        import tensorrt  # noqa: F401
    except ImportError:
        print("Falta TensorRT: el detector irá más lento. Para arreglarlo: pip install -r requirements-nvidia.txt")
        return False
    except Exception as e:                               # la tarjeta no responde: se sigue sin ella
        print(f"No se pudo usar la tarjeta NVIDIA ({e}): el detector irá más lento.")
        return False
    return True


def detector(rehacer):
    """El D-FINE de la 1.9: .engine si la tarjeta puede y, si no, .onnx, que sirve en cualquier equipo. Devuelve los que no se pudieron preparar."""
    import exportar
    nv, faltan = puede_tensorrt(), []
    for nombre, (w, h) in MEDIDAS.items():
        base = os.path.join(M.CARPETA, f"mr_v19_{w}x{h}")
        tmp = base + ".tmp.onnx"                         # con su nombre final solo queda lo que se terminó bien
        if os.path.exists(base + (".engine" if nv else ".onnx")) and not rehacer:
            continue
        print(f"Preparando el detector {nombre} de {w}x{h}{' para tu gráfica (1 a 3 minutos)' if nv else ''}…", flush=True)
        try:
            if nv:
                try:
                    exportar.a_onnx(PESOS, tmp, w, h, medio=True)
                    exportar.a_engine(tmp, base + ".engine")
                    continue
                except (Exception, SystemExit) as e:     # a_engine sale con SystemExit si TensorRT no entiende el modelo
                    print(f"No se pudo convertir para tu gráfica ({e}).", "Se queda el que ya había." if os.path.exists(base + ".engine") else "Se usará sin convertir, más lento.")
                if os.path.exists(base + ".engine") or os.path.exists(base + ".onnx"):
                    continue
            exportar.a_onnx(PESOS, tmp, w, h, medio=False)
            os.replace(tmp, base + ".onnx")
        except Exception as e:
            print(f"No se pudo preparar el detector {nombre} ({e}).")
            faltan.append(nombre)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
    return faltan


def detector_v18(rehacer):
    """El modelo de la 1.8 (YOLO26l afinado) y YOLO11x, que da la segunda opinión sobre los objetos dudosos."""
    pt = os.path.join(M.CARPETA, "mr_v18.pt")
    if not os.path.exists(pt) or not puede_tensorrt():
        print("Se usará el modelo sin convertir.", "" if M.hay_nvidia() else "Con una tarjeta NVIDIA iría mucho más rápido.")
        return
    from ultralytics import YOLO
    for origen, t, sale in ((pt, 640, "mr_v18_640.engine"), (pt, 1280, "mr_v18_1280.engine"), ("yolo11x.pt", 640, "yolo11x_640.engine")):
        destino = os.path.join(M.CARPETA, sale)
        if os.path.exists(destino) and not rehacer:
            continue
        print(f"Preparando {sale} para tu gráfica (1 a 3 minutos)…", flush=True)
        try:
            os.replace(YOLO(origen).export(format="engine", imgsz=t, half=True, workspace=4), destino)
        except Exception as e:                           # la app funciona igual: no se cancela lo que falta por instalar
            print(f"No se pudo convertir {sale} ({e}):", "se queda el que ya había." if os.path.exists(destino) else
                  "se usará sin convertir, más lento." if origen == pt else "no habrá segunda opinión en los objetos dudosos.")
        for ext in (".onnx", ".fp16.onnx"):
            if os.path.exists(os.path.splitext(origen)[0] + ext):
                os.remove(os.path.splitext(origen)[0] + ext)


def nucleo_cpp():
    """El seguidor en C++ ya viene compilado para Windows; en Mac y Linux se compila aquí con ziglang (requirements.txt)."""
    import nucleo
    if nucleo.disponible():
        return
    try:
        import runpy
        runpy.run_path(os.path.join(AQUI, "nucleo", "compilar.py"), run_name="__main__")
    except Exception as e:
        import detector_mr
        print(f"No se pudo compilar el núcleo ({e}).", "El detector de la 1.9 no funciona sin él." if detector_mr.es_mio(M.modelo()[0]) else "Se usará el seguidor en Python, más lento.",
              "Para arreglarlo: pip install ziglang y luego python nucleo/compilar.py")


def especies():
    """YOLO11m-cls dice la raza o el tipo de coche. El motor lo abre con el primer video: se baja aquí para que ese video ya no necesite internet."""
    try:
        bajar(ESPECIES[0], os.path.join(AQUI, os.path.basename(ESPECIES[0])), ESPECIES[1])
    except OSError as e:
        print(f"No se pudo bajar el modelo de especies ({e}). Vuelve a correr instalar.cmd con internet antes de abrir un video.")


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
    # el detector de la 1.9 es grande: solo vale la pena con TensorRT. Sin él, el de la 1.8 va varias veces más rápido
    faltan = detector(rehacer) if juntar_partes() and puede_tensorrt() else detector_v18(rehacer)
    nucleo_cpp()
    especies()
    if "--sin-ia" not in sys.argv:
        ia_local()
    if faltan:
        raise SystemExit(f"Falta preparar el detector ({', '.join(faltan)}). Cierra otros programas y vuelve a correr instalar.cmd.")
    print("Listo:", ", ".join(os.path.basename(M.modelo(n)[0]) for n in M.TAM))


if __name__ == "__main__":
    main()
