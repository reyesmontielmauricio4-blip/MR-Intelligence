"""Quita del .pt lo que no hace falta publicar (rutas de esta computadora, historial del entrenamiento)."""
import sys, torch
f = sys.argv[1]; c = torch.load(f, map_location='cpu', weights_only=False)
c['train_args'] = {k: v for k, v in c['train_args'].items() if k in ('task', 'imgsz', 'epochs', 'batch', 'optimizer', 'lr0', 'lrf')}
c['train_args']['data'] = 'COCO + VisDrone + CrowdHuman + UA-DETRAC'; c['train_args']['model'] = 'yolo26l.pt'
c['git'] = None; c['train_results'] = None
m = c['model']; a = m.args if isinstance(m.args, dict) else vars(m.args)
a.update(model='mr_v18.pt', data='')
for k in ('pt_path', 'ckpt_path', 'yaml_file'):
    if hasattr(m, k): setattr(m, k, None)
torch.save(c, f)
