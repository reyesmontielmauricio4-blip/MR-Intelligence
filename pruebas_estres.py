"""Pruebas de estrés del rastreador.

A) 1,000,000 de pasos de seguimiento simulados (cajas normales, raras, NaN, infinitas, al revés, gigantes).
B) 50,000 dibujos del HUD con objetivos en posiciones extremas.
C) El motor completo (YOLO real) con cuadros sintéticos: tamaños raros, negro, ruido, clics y teclas al azar.
D) (--videos) El motor en todos los videos de videos/ con clics y teclas al azar.

Uso: py -3 pruebas_estres.py [--pasos 1000000] [--videos]
"""
import argparse
import glob
import math
import os
import random
import time
import traceback

import cv2
import numpy as np

import rastreador as R
from clases import CLASES

AQUI = os.path.dirname(os.path.abspath(__file__))


def caja_al_azar(rnd, w, h):
    tipo = rnd.random()
    if tipo < 0.80:   # normal, moviéndose
        x, y = rnd.uniform(0, w), rnd.uniform(0, h)
        bw, bh = rnd.uniform(5, w / 2), rnd.uniform(5, h / 2)
        return (x, y, x + bw, y + bh)
    if tipo < 0.85:
        return (float("nan"), 1, 2, 3)
    if tipo < 0.88:
        return (0, 0, float("inf"), 10)
    if tipo < 0.92:   # al revés
        return (100, 100, 10, 10)
    if tipo < 0.96:   # de tamaño cero
        return (50, 50, 50, 50)
    return (-1e7, -1e7, 1e7, 1e7)   # gigante


def prueba_a(pasos, rnd):
    t0 = time.time()
    pistas = [R.Pista(i, rnd.choice(CLASES)) for i in range(50)]
    t, offset, fallas = 0.0, [0.0, 0.0], 0
    for n in range(pasos):
        p = pistas[n % 50]
        t += rnd.choice([1 / 30, 1 / 30, 1 / 30, 0, 1e-9, 0.5, 3.0])    # incluye tiempos repetidos y saltos
        offset[0] += rnd.uniform(-20, 20)
        offset[1] += rnd.uniform(-20, 20)
        try:
            if n % 3 == 0:                                       # v1.8: cámara que gira, hace zoom y brinca al azar
                p.mover_camara(cv2.getRotationMatrix2D((960, 540), rnd.uniform(-20, 20), rnd.choice([0.8, 0.99, 1.0, 1.01, 1.25])))
                p.votar_clase(rnd.choice(CLASES), rnd.random())
                offset = p.off
            p.actualizar(t, caja_al_azar(rnd, 1920, 1080), offset,
                         rnd.choice([None, rnd.uniform(0, 50), float("nan")]),
                         None)
            if p.caja is not None:
                p.estimar_medidas(rnd.uniform(100, 3000), rnd.choice([None, t]))
                assert p.kmh is None or (math.isfinite(p.kmh) and p.kmh >= 0), p.kmh
                assert math.isfinite(p.esc) and all(math.isfinite(v) for v in p.off)
                assert isinstance(p.activo, bool)
                assert all(math.isfinite(v) for v in p.velocidad), p.velocidad
                assert p.distancia is None or math.isfinite(p.distancia)
            if n % 997 == 0:
                p.votos = {rnd.randrange(1000): rnd.random() for _ in range(rnd.randrange(0, 5))}
                p.n_votos = rnd.randrange(0, 5)
                p.especie({i: f"clase_{i}" for i in range(1000)})
        except Exception:
            fallas += 1
            if fallas <= 3:
                traceback.print_exc()
    return fallas, time.time() - t0


def prueba_b(n, rnd):
    global MOTOR_DIBUJO
    MOTOR_DIBUJO = R.Motor(especies=False, registro=False)
    t0 = time.time()
    fallas = 0
    for i in range(n):
        w, h = rnd.choice([(64, 48), (640, 480), (1280, 720), (1440, 2560)])
        img = np.zeros((h, w, 3), np.uint8)
        capa = img.copy()
        pin = R.H.Pincel(max(1.0, w / 1280, h / 900))
        p = R.Pista(i, rnd.choice(CLASES))
        try:
            for k in range(rnd.randrange(1, 15)):
                c = caja_al_azar(rnd, w, h)
                if not all(math.isfinite(v) for v in c) or abs(c[0]) > 1e6:
                    c = (rnd.uniform(-w, 2 * w), rnd.uniform(-h, 2 * h), rnd.uniform(-w, 2 * w), rnd.uniform(-h, 2 * h))
                sil = None
                if rnd.random() < 0.5:
                    sil = np.array([[rnd.uniform(-w, 2 * w), rnd.uniform(-h, 2 * h)] for _ in range(rnd.randrange(1, 80))],
                                   np.float32)
                p.actualizar(k / 30, c, (rnd.uniform(-500, 500), rnd.uniform(-500, 500)), rnd.uniform(0, 30), sil)
            p.distancia = rnd.choice([None, rnd.uniform(0.1, 500)])
            p.kmh = rnd.uniform(0, 300)
            H = R.H
            pin.silueta(img, capa, p.silueta, R.VERDE, rnd.choice([1, 2]), True, rnd.random() < 0.5)
            pts = [(tp, x, y) for tp, x, y, _ in p.puntos]
            pin.rastro(img, pts, R.AMBAR, rnd.uniform(0.5, 3), rnd.random() < 0.5)
            pin.compuerta(img, p.caja, R.ROJO, 2, rnd.random() < 0.3)
            pin.mira(img, rnd.uniform(-w, 2 * w), rnd.uniform(-h, 2 * h), R.AMBAR)
            pin.texto(img, "#1 perro (Siberian husky) ACTIVO ≈ ° · " * rnd.randrange(1, 4),
                      rnd.uniform(-w, 2 * w), rnd.uniform(-h, 2 * h), R.VERDE, rnd.choice([11, 13, 14]))
            pin.panel(img, rnd.uniform(-w, 2 * w), rnd.uniform(-h, 2 * h), "LOCK  TGT-001",
                      [("CLASE", "PERRO", None), ("TIPO", "timber wolf", R.GRIS)] * rnd.randrange(0, 8), R.AMBAR)
            H.punto_de_mira(p.silueta, p.caja)
            H.caja_de_silueta(p.silueta)
            H.firma_color(img, p.silueta, p.caja)
            # lo que dibuja el motor alrededor del lock
            M = MOTOR_DIBUJO
            M.pistas = {p.id: p}
            M.lock, M.t_lock = p.id, rnd.uniform(-5, 5)
            M.perdido_desde = rnd.uniform(-5, 5)
            p.mira = (rnd.uniform(-w, 2 * w), rnd.uniform(-h, 2 * h)) if rnd.random() < 0.9 else None
            p.gate = caja_al_azar(rnd, w, h) if rnd.random() < 0.9 else None
            if p.gate is not None and not all(math.isfinite(v) for v in p.gate):
                p.gate = p.caja
            p.conf = rnd.random()
            tl = rnd.uniform(0, 100)
            datos = M._datos_lock(p, tl, rnd.random() < 0.3, (rnd.uniform(-1e5, 1e5), rnd.uniform(-1e5, 1e5)))
            M._dibujar_lock(img, pin, p, tl, datos)
            pin.cuadro_lock(img, caja_al_azar(rnd, w, h), R.VLOCK, rnd.uniform(0.5, 3), rnd.random() < 0.3)
            pin.caja_simple(img, p.caja, R.CIAN, rnd.choice([1, 2]))
            M._etiqueta(img, pin, p, R.VERDE, rnd.random() < 0.3, rnd.random() < 0.5)
            M._dibujar_estado(img, pin, [p], rnd.uniform(0, 1e4))
        except Exception:
            fallas += 1
            if fallas <= 3:
                traceback.print_exc()
    return fallas, time.time() - t0


def prueba_c(n, rnd):
    t0 = time.time()
    motor = R.Motor(fps=30, registro=False)
    fallas = 0
    fondo = cv2.imread(sorted(glob.glob(os.path.join(AQUI, "revision", "*.jpg")))[0]) if glob.glob(
        os.path.join(AQUI, "revision", "*.jpg")) else None
    for i in range(n):
        w, h = rnd.choice([(32, 32), (97, 61), (640, 480), (1280, 720), (720, 1280), (3840, 2160)])
        tipo = rnd.random()
        if tipo < 0.2:
            img = np.zeros((h, w, 3), np.uint8)
        elif tipo < 0.4:
            img = np.random.randint(0, 255, (h, w, 3), np.uint8)
        elif fondo is not None:
            img = cv2.resize(fondo, (w, h))
        else:
            img = np.full((h, w, 3), 128, np.uint8)
        clic = (rnd.uniform(-100, w + 100), rnd.uniform(-100, h + 100)) if rnd.random() < 0.2 else None
        accion = rnd.choice([None] * 6 + ["siguiente", "centro", "soltar"])
        try:
            vista, info = motor.procesar(img, i / 30, clic, accion)
            e = min(1.0, R.MAX_LADO / max(img.shape[:2]))
            assert vista.shape == (int(img.shape[0] * e), int(img.shape[1] * e), 3) if e < 1 else img.shape
        except Exception:
            fallas += 1
            if fallas <= 3:
                traceback.print_exc()
    return fallas, time.time() - t0


def prueba_d(rnd):
    t0 = time.time()
    fallas, cuadros = 0, 0
    for v in sorted(glob.glob(os.path.join(AQUI, "videos", "*"))):
        cap = cv2.VideoCapture(v)
        fps = cap.get(cv2.CAP_PROP_FPS) or 30
        motor = R.Motor(fps=fps, registro=False, auto_lock=rnd.random() < 0.5)
        n = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            n += 1
            h, w = frame.shape[:2]
            clic = (rnd.uniform(0, w), rnd.uniform(0, h)) if rnd.random() < 0.05 else None
            accion = rnd.choice([None] * 20 + ["siguiente", "centro", "soltar"])
            try:
                motor.procesar(frame, n / fps, clic, accion)
            except Exception:
                fallas += 1
                if fallas <= 3:
                    traceback.print_exc()
        cuadros += n
        print(f"    {os.path.basename(v)}: {n} cuadros")
    return fallas, cuadros, time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pasos", type=int, default=1_000_000)
    ap.add_argument("--dibujos", type=int, default=50_000)
    ap.add_argument("--cuadros", type=int, default=2_000)
    ap.add_argument("--videos", action="store_true")
    args = ap.parse_args()
    rnd = random.Random(42)
    np.random.seed(42)
    total = 0
    f, s = prueba_a(args.pasos, rnd)
    print(f"A) {args.pasos:,} pasos de seguimiento: {f} fallas ({s:.0f}s)")
    total += f
    f, s = prueba_b(args.dibujos, rnd)
    print(f"B) {args.dibujos:,} dibujos del HUD: {f} fallas ({s:.0f}s)")
    total += f
    f, s = prueba_c(args.cuadros, rnd)
    print(f"C) {args.cuadros:,} cuadros sintéticos con el motor real: {f} fallas ({s:.0f}s)")
    total += f
    if args.videos:
        f, n, s = prueba_d(rnd)
        print(f"D) {n:,} cuadros reales de todos los videos con clics/teclas al azar: {f} fallas ({s:.0f}s)")
        total += f
    print("RESULTADO:", "TODO BIEN" if total == 0 else f"{total} FALLAS")
    raise SystemExit(1 if total else 0)


if __name__ == "__main__":
    main()
