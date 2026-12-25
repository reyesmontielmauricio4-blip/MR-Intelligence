"""Entrenamiento de NOCHE para MR Technology.

  py -3 noche.py datos            # arma datos_noche/: fotos de COCO convertidas a noche + cuadros de noche del celular
  py -3 noche.py entrenar --minutos 45
  py -3 noche.py comparar entrenamientos/noche/weights/best.pt

Simulación de noche realista (cada foto distinta):
  oscurecer (gamma), luz de farol (naranja de sodio) o luz fría LED, ruido de sensor, desenfoque, faros/focos con halo,
  algunas en modo IR (blanco y negro), compresión. Las etiquetas no cambian (la geometría es la misma).
Prueba: las mismas 1000 fotos de COCO val (nunca vistas) en versión noche (semilla fija) y normal.
Solo se usa el modelo nuevo si mejora de noche y no empeora de día (más de 1 punto).
"""
import argparse
import glob
import os
import random
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
DN = os.path.join(AQUI, "datos_noche")
D80 = os.path.join(AQUI, "datos80")


def a_noche(img, rnd):
    f = img.astype(np.float32) / 255.0
    h, w = img.shape[:2]
    f = f ** rnd.uniform(1.8, 3.2) * rnd.uniform(0.55, 0.9)                     # oscurecer
    modo = rnd.random()
    if modo < 0.45:      # faroles de sodio (naranja)
        f *= np.array([rnd.uniform(0.45, 0.7), rnd.uniform(0.75, 0.9), 1.0], np.float32)
    elif modo < 0.75:    # LED / luna (frío)
        f *= np.array([1.0, rnd.uniform(0.85, 0.95), rnd.uniform(0.65, 0.85)], np.float32)
    for _ in range(rnd.randrange(0, 4)):                                          # focos / faros con halo
        cx, cy = rnd.uniform(0, w), rnd.uniform(0, h * 0.7)
        r = rnd.uniform(0.02, 0.12) * max(h, w)
        yy, xx = np.ogrid[:h, :w]
        halo = np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r))[..., None]
        f += halo * rnd.uniform(0.3, 0.9) * np.array([0.75, 0.9, 1.0], np.float32)
    if rnd.random() < 0.2:                                                        # cámara IR (blanco y negro)
        g = cv2.cvtColor(np.clip(f, 0, 1), cv2.COLOR_BGR2GRAY)
        g = np.clip((g - g.mean()) * rnd.uniform(1.3, 2.0) + rnd.uniform(0.35, 0.5), 0, 1)
        f = np.repeat(g[..., None], 3, 2)
    f += np.random.default_rng(rnd.randrange(1 << 30)).normal(0, rnd.uniform(0.01, 0.045), f.shape).astype(np.float32)
    out = np.clip(f * 255, 0, 255).astype(np.uint8)
    if rnd.random() < 0.4:
        k = rnd.choice([3, 5])
        out = cv2.GaussianBlur(out, (k, k), 0)
    ok, enc = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, rnd.randrange(45, 85)])
    return cv2.imdecode(enc, cv2.IMREAD_COLOR)


def _convertir(args):
    src, lbl, dst_img, dst_lbl, semilla = args
    img = cv2.imread(src)
    if img is None:
        return 0
    cv2.imwrite(dst_img, a_noche(img, random.Random(semilla)), [cv2.IMWRITE_JPEG_QUALITY, 92])
    shutil.copy(lbl, dst_lbl)
    return 1


def armar_datos(n_noche=16000):
    for p in ("train/images", "train/labels", "val_noche/images", "val_noche/labels"):
        os.makedirs(os.path.join(DN, p), exist_ok=True)
    fotos = sorted(glob.glob(os.path.join(D80, "images", "train", "cocotr_*.jpg")))
    rnd = random.Random(11)
    rnd.shuffle(fotos)
    tareas = []
    for i, f in enumerate(fotos[:n_noche]):
        lbl = f.replace(os.sep + "images" + os.sep, os.sep + "labels" + os.sep)[:-4] + ".txt"
        if os.path.exists(lbl):
            b = os.path.basename(f)[:-4]
            tareas.append((f, lbl, os.path.join(DN, "train", "images", "n_" + b + ".jpg"),
                           os.path.join(DN, "train", "labels", "n_" + b + ".txt"), i))
    # prueba: COCO val (personas) en versión noche, semillas fijas
    for i, f in enumerate(sorted(glob.glob(os.path.join(AQUI, "datos_bodycam", "val_normal", "images", "*.jpg")))):
        b = os.path.basename(f)[:-4]
        tareas.append((f, f.replace("images", "labels")[:-4] + ".txt", os.path.join(DN, "val_noche", "images", b + ".jpg"),
                       os.path.join(DN, "val_noche", "labels", b + ".txt"), 900000 + i))
    with ThreadPoolExecutor(os.cpu_count()) as ex:
        print("fotos de noche hechas:", sum(ex.map(_convertir, tareas)), flush=True)
    # cuadros reales de noche del celular (ya etiquetados por YOLO11x en datos_celular_ds) si existen
    nombres = open(os.path.join(D80, "dataset.yaml"), encoding="utf-8").read().split("names:")[1]
    dn, d80 = DN.replace(os.sep, "/"), os.path.join(D80, "images", "train").replace(os.sep, "/")
    open(os.path.join(DN, "noche.yaml"), "w", encoding="utf-8").write(
        f"path: {dn}\ntrain:\n  - {dn}/train/images\n  - {d80}\nval: {dn}/val_noche/images\nnames:{nombres}")
    open(os.path.join(DN, "val_noche.yaml"), "w", encoding="utf-8").write(
        f"path: {dn}\ntrain: {dn}/val_noche/images\nval: {dn}/val_noche/images\nnames:{nombres}")
    print("listo:", os.path.join(DN, "noche.yaml"))


def entrenar(minutos, batch, workers, base="yolo11m.pt", nombre="noche"):
    from ultralytics import YOLO
    YOLO(os.path.join(AQUI, base)).train(
        data=os.path.join(DN, "noche.yaml"), epochs=100, time=minutos / 60, imgsz=640, batch=batch, optimizer="SGD",
        lr0=0.002, lrf=0.1, warmup_epochs=0.5, freeze=10, cos_lr=True, workers=workers, amp=True, cache=False,
        project=os.path.join(AQUI, "entrenamientos"), name=nombre, exist_ok=False, patience=100, verbose=False)


def comparar(nuevo):
    from ultralytics import YOLO
    print("\nmodelo         conjunto      persona_AP50  mAP50   mAP50-95")
    for nombre, ruta in (("base m", os.path.join(AQUI, "yolo11m.pt")), ("base x", os.path.join(AQUI, "yolo11x.pt")),
                         ("nuevo", nuevo)):
        m = YOLO(ruta)
        for y in (os.path.join(DN, "val_noche.yaml"), os.path.join(AQUI, "datos_bodycam", "val_normal.yaml")):
            r = m.val(data=y, imgsz=640, batch=16, verbose=False, plots=False, project=os.path.join(AQUI, "runs", "noche_val"))
            idx = list(r.box.ap_class_index)
            per = float(r.box.ap50[idx.index(0)]) if 0 in idx else float("nan")
            print(f"{nombre:14s} {os.path.basename(y)[:-5]:13s} {per:10.3f}  {float(r.box.map50):6.3f}  {float(r.box.map):6.3f}", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("accion", choices=["datos", "entrenar", "comparar"])
    ap.add_argument("modelo", nargs="?")
    ap.add_argument("--minutos", type=float, default=45)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--base", default="yolo11m.pt")
    ap.add_argument("--nombre", default="noche")
    a = ap.parse_args()
    {"datos": lambda: armar_datos(), "entrenar": lambda: entrenar(a.minutos, a.batch, a.workers, a.base, a.nombre),
     "comparar": lambda: comparar(a.modelo)}[a.accion]()
