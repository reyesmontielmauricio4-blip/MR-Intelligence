"""Las fotos de dron y de tráfico solo traen etiquetas de personas y vehículos: un semáforo o una sombrilla sin etiqueta le
enseñaba al modelo que "eso es fondo". YOLO26x etiqueta las otras 74 clases (confianza > 0.4) y no toca las 6 humanas."""
import os, shutil, sys
from ultralytics import YOLO
D = os.environ.get('MR_DATOS', os.path.expanduser('~/Documents/datasets_mr').replace(chr(92), '/')); SEIS = {0, 1, 2, 3, 5, 7}
if __name__ == '__main__':
    fs = [l.strip() for l in open('v18/train.txt')]; os.makedirs(D + '/v18/detrac/images', exist_ok=True); os.makedirs(D + '/v18/detrac/labels', exist_ok=True)
    out, trab = [], []
    for f in fs:
        if '/v17/detrac/' in f:                       # copia: no se tocan los datos de la v1.7
            n = f.replace('/v17/', '/v18/'); shutil.copy(f, n); shutil.copy(f.replace('/images/', '/labels/')[:-4] + '.txt', n.replace('/images/', '/labels/')[:-4] + '.txt'); f = n
        out.append(f)
        if '/v18/' in f: trab.append(f)
    m = YOLO('modelos/nuevos/yolo26x.pt'); nuevas = 0; cl = [c for c in range(80) if c not in SEIS]
    for i in range(0, len(trab), 16):
        for f, r in zip(trab[i:i + 16], m.predict(trab[i:i + 16], imgsz=832, conf=0.4, classes=cl, verbose=False, quantize=16)):
            if not len(r.boxes): continue
            p = f.replace('/images/', '/labels/')[:-4] + '.txt'; v = [l for l in open(p).read().split('\n') if l.strip() and int(l.split()[0]) in SEIS]
            e = [f"{int(c)} {x:.6f} {y:.6f} {w:.6f} {h:.6f}" for c, (x, y, w, h) in zip(r.boxes.cls.tolist(), r.boxes.xywhn.tolist())]
            open(p, 'w').write('\n'.join(v + e)); nuevas += len(e)
        if i % 4000 == 0: print(i, nuevas, flush=True)
    open('v18/train.txt', 'w').write('\n'.join(out)); print('LISTO', len(trab), 'fotos,', nuevas, 'etiquetas nuevas', flush=True)
