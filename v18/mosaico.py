"""¿Cuánto ayuda analizar la foto en pedazos? Uso: py -3 v18/mosaico.py modelo.pt"""
import sys, time
from ultralytics import YOLO
if __name__ == '__main__':
    for nom, k in (('entera a 1280', {}), ('pedazos de 1280', dict(tile=1280)), ('pedazos de 960', dict(tile=960))):
        t = time.time(); r = YOLO(sys.argv[1]).val(data='v18/vis_resto.yaml', imgsz=1280, batch=4, workers=2, classes=[0, 1, 2, 3, 5, 7], verbose=False, plots=False, **k).box
        s = f'>> mosaico · {nom}: DRON mAP50 {r.map50:.3f} · mAP50-95 {r.map:.3f} · {time.time() - t:.0f} s'; print(s, flush=True); open('v18/resultados.txt', 'a', encoding='utf-8').write(s + '\n')
