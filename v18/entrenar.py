"""MR v1.8: afina YOLO26 para dron, personas y cámaras SIN olvidar lo general. Uso: py -3 v18/entrenar.py base.pt nombre [k=v ...]
Lo que cambia contra v1.7 / v1.7b (que perdieron de 0.519 a 0.43 en general):
  1. Base YOLO26 (general 0.533 m / 0.553 l) en lugar de YOLO11m (0.519).
  2. BatchNorm congelada: con lotes de 4 fotos sus promedios se ensuciaban y el modelo se dañaba.
  3. Tasa de aprendizaje baja (0.001 -> 0.00005) desde un modelo ya convergido, y vueltas cortas.
  4. Fotos de dron en recortes a tamaño real (recortes_dron.py), no achicadas.
  5. Al final se mezcla con la base (medir.py) y se elige con fotos que no se usan para reportar."""
import os, random, sys
import torch.nn as nn
from ultralytics import YOLO
from ultralytics.models.yolo.detect import DetectionTrainer
from ultralytics.utils import loss
D = os.environ.get('MR_DATOS', os.path.expanduser('~/Documents/datasets_mr').replace(chr(92), '/'))

class Entrenador(DetectionTrainer):
    def _model_train(self):
        super()._model_train()
        for m in self.model.modules():
            if isinstance(m, nn.BatchNorm2d): m.eval()

# la base ya terminó de aprender con 0.1 / 0.9 entre sus dos cabezas: no volver a empezar en 0.8
_ini = loss.E2ELoss.__init__
def _nuevo(self, *a, **k):
    _ini(self, *a, **k); self.o2m, self.o2o = 0.1, 0.9
loss.E2ELoss.__init__ = _nuevo; loss.E2ELoss.decay = lambda self, x: 0.1

def datos():
    r = random.Random(18); L = [l.strip() for l in open(D + '/coco_full/train_v17b.txt') if l.strip()]
    g = lambda s, n: r.sample(sorted({l for l in L if s in l}), n)
    v = [f'{D}/v18/visdrone/images/{f}' for f in sorted(os.listdir(D + '/v18/visdrone/images'))]
    t = g('/coco_full/', 26000) + g('/crowdhuman/', 5000) + g('/detrac/', 3000) + v
    val = {os.path.basename(l.strip()) for l in open(D + '/coco_val/todas.txt')} | set(os.listdir(D + '/VisDrone/VisDrone2019-DET-val/images'))
    assert not any(os.path.basename(f) in val for f in t), 'fuga con la validación'
    r.shuffle(t); open('v18/train.txt', 'w').write('\n'.join(t)); p = os.path.abspath('v18/train.txt').replace('\\', '/')
    nom = open('v15/coco_val.yaml', encoding='utf-8').read().split('names:')[1]
    open('v18/mr_v18.yaml', 'w', encoding='utf-8').write(f'train: {p}\nval: {D}/coco_val/mini.txt\nnames:{nom}')
    print('TOTAL', len(t), flush=True)

if __name__ == '__main__':
    base, nombre = sys.argv[1:3]
    k = dict(data='v18/mr_v18.yaml', imgsz=832, multi_scale=0.15, batch=4, workers=2, epochs=2, optimizer='SGD', lr0=0.001, lrf=0.05,
             momentum=0.9, weight_decay=0.0005, warmup_epochs=0.05, warmup_bias_lr=0.0, cos_lr=True, mosaic=0.6, close_mosaic=0,
             hsv_v=0.5, plots=False, amp=True, cache=False, val=False, save_period=1, project='entrenamientos', name=nombre, exist_ok=True)
    for a in sys.argv[3:]:
        c, v = a.split('='); k[c] = type(k[c])(v) if c in k and not isinstance(k[c], bool) else (v == 'True' if v in ('True', 'False') else float(v) if '.' in v else int(v))
    if not os.path.exists('v18/train.txt'): datos()
    last = f'runs/detect/entrenamientos/{nombre}/weights/last.pt'
    if os.path.exists(last): YOLO(last).train(trainer=Entrenador, resume=True)
    else: YOLO(base).train(trainer=Entrenador, **k)
