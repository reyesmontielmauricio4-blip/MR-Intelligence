# Resultados de MR v1.9

Medido el 25 de diciembre de 2026 en una RTX 5060 de 8 GB. MR v1.8 y v1.9 pasan por el mismo motor, el mismo juez y los mismos videos.

## Video, con el programa completo

| Escenario | Medida | v1.8 | v1.9 |
|---|---|---|---|
| Multitudes (MOT16) | MOTA | 52.5 | **60.0** |
| | IDF1 (conserva la identidad) | 63.3 | **68.2** |
| | encuentra | 66.3 % | **71.9 %** |
| | precisión | 83.2 % | **86.2 %** |
| | cambios de número | 239 | **222** |
| | ajuste de la caja (IoU) | **0.799** | 0.766 |
| Dron (vuelo simulado) | MOTA | 56.9 | **61.1** |
| | IDF1 | 73.5 | **76.3** |
| | encuentra | 61.5 % | **65.6 %** |
| | cambios de número | **34** | 42 |
| Cámaras de tráfico (UA-DETRAC) | MOTA | 88.9 | 89.0 |
| | ajuste de la caja (IoU) | 0.851 | 0.854 |

Cámaras se mide sin contar motos ni bicicletas: el dataset no las etiqueta y castigaba al modelo que las ve. Por eso los números de v1.8 son distintos a los de `v18/RESULTADOS.md`.

## Fotos que no se usaron para entrenar

| Conjunto | Medida | v1.8 | v1.9 |
|---|---|---|---|
| General, 3,750 de COCO val | mAP50-95 | 0.523 | **0.568** |
| Personas visibles, las mismas | mAP50-95 | **0.617** | 0.609 |
| Dron, 274 de VisDrone val | mAP50 | 0.525 | **0.564** |
| Noche, 1,000 de COCO oscurecidas | mAP50-95 | 0.291 | **0.379** |
| Personas inventadas en 1,734 fotos sin gente | cantidad | 24 | **18** |

## Lo que hay que saber
- **La escala de confianza (`ESCALA` 1.6) se eligió con estos mismos videos de prueba**, probando pocos valores. A nivel de detección, elegir con 4 videos de MOT16 y comprobar con los otros 3 también dio ganancia.
- **El dron es simulado** y la noche también: falta probar con video real.
- **El entrenamiento usa fotos oscurecidas por computadora**, parecidas a las de la prueba de noche, así que esa mejora puede ser menor en la vida real.
- **Conjunto "mundo" (ciudades 3D):** 58.4 contra 71.5, pero no cuenta para comparar, porque el modelo se entrenó con el mismo generador.
- **La meta de +25 % en todo no se alcanzó.** Solo la noche la pasa (+30 %).

## Qué se probó y no quedó
- Usar los umbrales de la v1.8 sin ajustar: marcaba de más (MOTA 32.5 en multitudes).
- Unir D-FINE con la v1.8: casi no suma y tarda el doble.
- Cambios al seguidor (altura, confianza, dirección, conservar tamaño, recuperar perdidos): ninguno mejoró todo a la vez.
- H2-DETR y ECDet, más precisos en COCO: su licencia no permite uso comercial.

## Cómo se entrenó
D-FINE-X preentrenado con Objects365 y COCO, 6.6 horas y cerca de 150,000 fotos a tamaños de 640 a 1,216 px: 30 % COCO, 34 % VisDrone, 18 % CrowdHuman, 6 % UA-DETRAC y 12 % ciudades 3D. Una clase extra enseña el cuerpo completo además de la parte visible.

```powershell
py -3 v19/entrenar_dfine.py mr_v19 horas=6.6 px=2.4 obreros=4
py -3 pruebas/banco_v18.py grabar modelos/mr_v19_1280x736.engine v19
py -3 pruebas/banco_v18.py medir v19 "mi prueba"
```
