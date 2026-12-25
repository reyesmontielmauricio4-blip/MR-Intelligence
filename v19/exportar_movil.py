"""Exporta los modelos del celular: YOLO26n (rápido) y YOLO26s (preciso) a ONNX de tamaño libre, sin NMS (lo hace el núcleo en C++)."""
import os, sys, shutil
os.environ["CUDA_VISIBLE_DEVICES"] = ""
from ultralytics import YOLO
os.makedirs("movil/app/modelos", exist_ok=True)
for a, b in [x.split("=") for x in sys.argv[1:]] or (("modelos/nuevos/yolo26n.pt", "rapido"), ("modelos/nuevos/yolo26s.pt", "preciso")):
    m = YOLO(a); f = m.export(format="onnx", imgsz=640, dynamic=True, simplify=True, end2end=False, opset=17, device="cpu")
    shutil.move(f, f"movil/app/modelos/{b}.onnx"); print(b, os.path.getsize(f"movil/app/modelos/{b}.onnx") // 1024, "KB")
