"""Mide modelos y mezclas con el juez de MR v1.8. Uso: py -3 v18/medir.py salida.txt busca|todo RECETA [RECETA ...]
RECETA = modelo.pt   o una mezcla de pesos sobre el modelo base:  a.pt@0.3+b.pt@0.2   (el resto, 0.5, es la base: MR_BASE)
  busca = 1,250 fotos de COCO val a 640 + la mitad de VisDrone val a 1280 (para elegir)
  todo  = COCO val completo a 640 y 1280 + VisDrone val completo (para reportar)
  resto = COCO val SIN las 1,250 de la búsqueda + la otra mitad de VisDrone (comprobación limpia: nadie eligió con ellas)"""
import glob, os, sys
from ultralytics import YOLO
D = os.environ.get('MR_DATOS', os.path.expanduser('~/Documents/datasets_mr').replace(chr(92), '/'))
def cargar(s, base=os.environ.get('MR_BASE', 'yolo11m.pt')):
    if '@' not in s: return YOLO(s)
    partes = [(r, float(a)) for r, a in (x.split('@') for x in s.split('+'))]
    m = YOLO(partes[0][0]); sb = YOLO(base).model.float().state_dict(); m.model.float()
    q = 1 - sum(a for _, a in partes); out = {k: v.clone() * q if v.is_floating_point() else v.clone() for k, v in sb.items()}
    for r, a in partes:
        for k, v in YOLO(r).model.float().state_dict().items():
            if v.is_floating_point(): out[k] += a * v
    m.model.load_state_dict(out)
    return m
def listas():
    nom = open('v15/coco_val.yaml', encoding='utf-8').read().split('names:')[1]
    co = [l.strip() for l in open(D + '/coco_val/todas.txt') if l.strip()]
    vi = sorted(f.replace('\\', '/') for f in glob.glob(D + '/VisDrone/VisDrone2019-DET-val/images/*.jpg'))
    for n, l in (('coco_busca', co[::4]), ('coco_resto', [x for i, x in enumerate(co) if i % 4]), ('coco_todo', co),
                 ('vis_busca', vi[::2]), ('vis_resto', vi[1::2]), ('vis_todo', vi)):
        open(f'v18/{n}.txt', 'w').write('\n'.join(l)); p = os.path.abspath(f'v18/{n}.txt').replace('\\', '/')
        open(f'v18/{n}.yaml', 'w', encoding='utf-8').write(f'train: {p}\nval: {p}\nnames:{nom}')
if __name__ == '__main__':
    sal, tam = sys.argv[1:3]; k = dict(verbose=False, plots=False, workers=2)
    if not os.path.exists('v18/vis_todo.yaml'): listas()
    for s in sys.argv[3:]:
        g = cargar(s).val(data=f'v18/coco_{tam}.yaml', imgsz=640, batch=8, **k).box      # se carga cada vez: val() fusiona
        h = cargar(s).val(data=f'v18/coco_{tam}.yaml', imgsz=1280, batch=4, rect=True, **k).box if tam == 'todo' else None
        r = cargar(s).val(data=f'v18/vis_{tam}.yaml', imgsz=1280, batch=4, classes=[0, 1, 2, 3, 5, 7], **k).box
        per = {int(i): m for i, m in zip(g.ap_class_index, g.maps[g.ap_class_index])}
        v5 = dict(zip([int(i) for i in r.ap_class_index], r.ap50))
        t = (f">> {s} [{tam}] | general {g.map:.3f} · persona {per[0]:.3f} · carro {per[2]:.3f}" + (f" · general1280 {h.map:.3f}" if h else '')
             + f" · DRON mAP50 {r.map50:.3f} (persona {v5.get(0, 0):.3f}, carro {v5.get(2, 0):.3f})")
        print(t, flush=True); open(sal, 'a', encoding='utf-8').write(t + '\n')
