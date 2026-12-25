# Resultados de MR v1.8

Medido el 24 de diciembre de 2026 en una RTX 5060 de 8 GB. Todo se puede repetir con los programas de `pruebas/` y `v18/`.

## Detección

Fotos que no se usaron para entrenar. Las de General, Personas y Dron tampoco se usaron para elegir la v1.8; en Noche, una parte sí pudo coincidir con las de elegir.

| Modelo | General | Personas | Dron | Noche | Tiempo por cuadro a 1280 px |
|---|---|---|---|---|---|
| YOLO11m (de fábrica) | 0.511 | 0.617 | 0.393 | 0.281 | no medido |
| MR v1.7 | 0.436 | 0.565 | 0.545 | 0.223 | 12.4 ms |
| **MR v1.8** | **0.531** | **0.621** | **0.555** | **0.301** | 15 ms (medido en YOLO26l, la misma red) |

- **General y Personas:** mAP50-95 en 3,750 fotos de COCO val a 640 px.
- **Dron:** mAP50 en 274 fotos de VisDrone val a 1280 px.
- **Noche:** mAP50-95 en 1,000 fotos de COCO val oscurecidas por computadora. No son videos reales de noche.

## Seguimiento, tal como se usa la app

| Escenario | Medida | v1.7 | v1.8 |
|---|---|---|---|
| Personas (MOT16) | MOTA | 48.0 | **52.3** |
| | encuentra | 55.3 % | **66.0 %** |
| | precisión | **88.7 %** | 83.2 % |
| | cambios de número | **159** | 241 |
| Cámaras de tráfico (UA-DETRAC) | MOTA | **82.0** | 76.0 |
| | encuentra | 88.6 % | **96.1 %** |
| | precisión | **93.1 %** | 82.7 % |
| Dron (vuelo simulado) | MOTA | 25.1 | **55.4** |
| | encuentra | 26.1 % | **59.8 %** |
| | objetos quietos marcados ACTIVO | 59.8 % | **2.6 %** |

- **Cámaras de tráfico baja en MOTA.** En los 6 cuadros revisados a ojo, casi todo lo que cuenta como error son coches reales y lejanos que el dataset no etiquetó. No se contó uno por uno.
- **El dron es simulado:** la cámara avanza, gira, hace zoom y vibra sobre 12 fotos reales de VisDrone. Falta probarlo con video real de un dron.
- **MOT16** se mide con los primeros 450 cuadros de cada video y sin contar maniquíes, reflejos ni gente en vehículos, como pide su juez oficial. No es comparable con las tablas públicas.

## La caja que se ve en la app de PC

La IA va unos cuadros atrasada y la app adelanta la caja. *Coincide* = IoU medio con el objeto real.

| Escenario | Coincide, v1.7 → v1.8 | Temblor p90, v1.7 → v1.8 |
|---|---|---|
| Cámaras fijas | 0.818 → 0.819 | 1.2 → 1.4 px |
| Personas | 0.675 → **0.699** | 5.1 → 6.2 px |
| Dron | 0.526 → **0.747** | 21.4 → **0.9 px** |

## Qué se probó y no quedó
- **MR v1.7b:** 2 de 6 vueltas; quedó en 0.432 en general, peor que la mezcla de la que partió (0.497).
- **Analizar la foto en pedazos:** de 1280 px empeora (0.555 → 0.524); de 960 px casi no gana (0.564) y tarda el doble. Queda apagado (`MR_MOSAICO`).
- **Otros ajustes del seguidor** (banda de cabeza, dirección en cruces, memoria, umbrales): ninguno gana en los tres escenarios.

## Cómo se entrenó
1. Base YOLO26l, con las capas de normalización congeladas y aprendizaje lento.
2. 53,050 fotos, 2 vueltas a unos 800 px (78 minutos): COCO, VisDrone en recortes a tamaño real, CrowdHuman y UA-DETRAC. YOLO26x etiquetó en dron y tráfico los objetos que esos datasets no marcan.
3. Mezcla final: 75 % de lo entrenado y 25 % de la base, elegida con otras 1,250 fotos de COCO y 274 de VisDrone.

```powershell
py -3 v18/recortes_dron.py
py -3 v18/entrenar.py yolo26l.pt mr_v18 imgsz=800 multi_scale=0.12
```

`entrenar.py` espera las listas de fotos que se armaron para la v1.7b en este equipo; en otro hay que rehacerlas con tus copias de los datasets.
