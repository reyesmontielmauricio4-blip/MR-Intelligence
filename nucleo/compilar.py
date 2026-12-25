"""Compila el seguidor en C++ con Zig (pip install ziglang; no pide Visual Studio): biblioteca para esta PC y WebAssembly para celulares.
  py -3 nucleo/compilar.py"""
import os, subprocess, sys
AQUI = os.path.dirname(os.path.abspath(__file__))
F = os.path.join(AQUI, "seguidor.cpp")
EXT = {"win32": ".dll", "darwin": ".dylib"}.get(sys.platform, ".so")


def zig(*a):
    subprocess.run([sys.executable, "-m", "ziglang", "c++", "-O3", "-std=c++17", "-fno-exceptions", "-fno-rtti", *a], check=True)


if __name__ == "__main__":
    zig("-march=x86_64_v3" if sys.platform == "win32" else "-O3", "-shared", "-s", "-o", os.path.join(AQUI, "mr_seguidor" + EXT), F)
    zig("-target", "wasm32-wasi", "-msimd128", "-mexec-model=reactor", "-s", "-Wl,--export-dynamic", "-o", os.path.join(AQUI, "mr_seguidor.wasm"), F)
    for x in ("mr_seguidor" + EXT, "mr_seguidor.wasm"):
        print(x, os.path.getsize(os.path.join(AQUI, x)) // 1024, "KB")
