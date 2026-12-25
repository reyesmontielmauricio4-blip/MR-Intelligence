#!/bin/bash
# Evalúa MR v1.8 al terminar de entrenar: elige la mezcla con unas fotos y la reporta con OTRAS. No instala nada.
cd "$(dirname "$0")/.."; export PYTHONIOENCODING=utf-8 MR_BASE=modelos/nuevos/yolo26l.pt; W=runs/detect/entrenamientos/mr_v18/weights; R=v18/resultados.txt
g(){ grep -aE ">>|cuadros,|ELEGIDO|Error"; }
echo "== $(date +%H:%M) elegir" | tee -a $R
py -3 v18/medir.py v18/busca.txt busca $W/last.pt $W/last.pt@0.75 $W/last.pt@0.5 2>&1 | g
py -3 - <<'P' | tee -a $R
import os, re, sys
sys.path.insert(0, 'v18')
from medir import cargar
m = {}
for l in open('v18/busca.txt', encoding='utf-8'):
    x = re.search(r'>> (\S*mr_v18/weights\S*) \[busca\].*general ([\d.]+).*DRON mAP50 ([\d.]+)', l)
    if x: m[x[1]] = float(x[2]) + 0.5 * float(x[3])
b = max(m, key=m.get); k = cargar(b); k.save('modelos/mr_v18.pt'); print('ELEGIDO', b, m)
P
py -3 -c "
import torch
from ultralytics.utils.torch_utils import strip_optimizer
strip_optimizer('modelos/mr_v18.pt')"
ls -la modelos/mr_v18.pt | awk '{print $5}'
echo "== $(date +%H:%M) fotos que nadie uso para elegir" >> $R
MR_BASE=yolo11m.pt py -3 v18/medir.py $R resto yolo11m.pt modelos/mr_v17.pt modelos/mr_v18.pt 2>&1 | g
