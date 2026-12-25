"""Prueba de noche: las mismas fotos de COCO val oscurecidas (datos_noche). Uso: py -3 v18/noche.py modelo.pt [modelo.pt ...]"""
import sys
from ultralytics import YOLO
if __name__ == '__main__':
    for n in sys.argv[1:]:
        r = YOLO(n).val(data='datos_noche/val_noche.yaml', imgsz=640, batch=8, workers=2, verbose=False, plots=False).box
        t = f'>> {n} [noche] persona AP50 {r.ap50[list(r.ap_class_index).index(0)]:.3f} · general mAP50-95 {r.map:.3f}'
        print(t, flush=True); open('v18/resultados.txt', 'a', encoding='utf-8').write(t + '\n')
