#!/bin/bash
# Segunda parte: convierte a TensorRT, noche y seguimiento (personas, cámaras, dron).
cd "$(dirname "$0")/.."; export PYTHONIOENCODING=utf-8; R=v18/resultados.txt
g(){ grep -aE ">>|cuadros,|Error|Convirt|listos"; }
py -3 instalar_modelos.py 2>&1 | tee v18/export.log | g
py -3 v18/noche.py yolo11m.pt modelos/mr_v17.pt modelos/mr_v18.pt 2>&1 | g
py -3 pruebas/banco_v18.py grabar modelos/mr_v18_1280.engine v18 2>&1 | g
MR_PROC=4 py -3 pruebas/banco_v18.py medir v18 "V1.8 completa" 2>&1 | g | tee -a $R
py -3 pruebas/banco_dibujo.py v18 2>&1 | g | tee -a $R
