# MR Intelligence

**Detección y seguimiento en video, en tu propia computadora.** Marca personas, coches, camiones, motos, bicicletas, animales y aviones en videos, webcam, cámaras Wi-Fi, tomas aéreas o la cámara del celular. Nada sale de tu red.

Versión **1.8** · Windows 10/11 · funciona mejor con tarjeta NVIDIA

![MR Technologies](app_datos/logo_completo.png)

## Instalar

1. Instala [Python 3.12](https://www.python.org/downloads/) (marca "Add python.exe to PATH").
2. Descarga este proyecto: botón verde **Code → Download ZIP**, y descomprímelo.
3. Abre `instalar.cmd`. Instala todo en la misma carpeta y, si tienes tarjeta NVIDIA, convierte el modelo para ella.
4. Abre `iniciar.cmd`.

La instalación tarda unos minutos y ocupa cerca de 10 GB con tarjeta NVIDIA. Sin tarjeta NVIDIA también funciona, pero mucho más lento.

## Usar

| Quiero… | Cómo |
|---|---|
| Abrir la app de PC | `iniciar.cmd` |
| Analizar un video | Arrástralo a la pestaña de analizar; guarda una copia con las cajas en `app_datos/analizados` |
| Ver una cámara Wi-Fi | Botón de cámara y su dirección `rtsp://…` |
| Usar el celular como cámara | `iniciar_celular.cmd` y escanea el QR (misma red Wi-Fi) |

## Qué mejora la 1.8

![Precisión de la v1.8 contra la v1.7 y YOLO11m](docs/resultados.png)

| Tal como se usa la app | v1.7 | v1.8 |
|---|---|---|
| Personas que encuentra | 55 % | **66 %** |
| Vehículos que encuentra (cámaras de tráfico) | 89 % | **96 %** |
| Objetos que encuentra desde un dron (simulado) | 26 % | **60 %** |
| Objetos quietos marcados como activos (dron) | 60 % | **3 %** |

- **La caja ya no se despega cuando la cámara se mueve.** Antes, en un dron o con el celular en la mano, todas las cajas se corregían con el movimiento de la esquina de la imagen. Ahora cada una sigue el movimiento de su propio lugar, también con giro y zoom.
- **Los coches estacionados ya no salen como activos** ni marcan velocidad cuando la que se mueve es la cámara.
- **Ya no esconde objetos chicos.** Una segunda IA revisaba cada objeto nuevo y, en tomas aéreas, descartaba más de la mitad de los que sí existían. Ahora solo revisa los grandes y dudosos.
- **El tipo de objeto se corrige solo**: un coche que de lejos parecía camión cambia a coche al acercarse.
- **Modelo nuevo**, entrenado sobre YOLO26l con tomas de dron, tráfico y multitudes sin olvidar lo general.

Los números completos y cómo repetirlos están en [v18/RESULTADOS.md](v18/RESULTADOS.md).

## Qué falla todavía

- **Multitudes:** se le escapa cerca de un tercio de las personas, sobre todo las tapadas o muy lejanas, y a veces le cambia el número a alguien que se tapó.
- **Marca un poco más de lo que no es:** en personas, la precisión bajó de 89 % a 83 %.
- **Dron:** se midió con vuelos simulados sobre fotos reales, no con video de un dron. Los objetos de menos de unos 14 px casi no se ven.
- **Distancia y velocidad son aproximadas:** se calculan con la altura típica de cada tipo de objeto.
- **Noche:** mejor que la v1.7, pero encuentra bastante menos que de día.

## Cambiar ajustes

Se ponen como variables de entorno antes de abrir el programa:

| Variable | Qué hace | Normal |
|---|---|---|
| `MR_SEGUIR` | Qué tan pegada va la caja en la app de PC. Menos = más suave y con más retraso | 0.16 |
| `MR_SIN_CARAS` | `1` apaga la base de caras de la app del celular | 0 |

Para usar otro modelo, crea `modelos/activo.json`:

```json
{"rapido": "otro_640.engine", "preciso": "otro_1280.engine"}
```

## Pruebas

```powershell
.venv\Scripts\python pruebas\unitarias.py
```

Las de `pruebas/banco_v18.py` necesitan MOT16, UA-DETRAC y VisDrone, que se descargan de sus sitios. Di dónde están con la variable `MR_DATOS`.

## Privacidad

Todo se procesa en tu equipo. La app del celular solo acepta conexiones con la clave del QR y crea su propio certificado HTTPS. El reconocimiento de caras viene apagado: sus modelos no se incluyen. Úsalo en tus propias cámaras y avisa a las personas que graba; no sigas a nadie sin su permiso.

## Licencia y créditos

**AGPL-3.0** (ver [LICENSE](LICENSE)), porque el modelo y el detector parten de [Ultralytics YOLO](https://github.com/ultralytics/ultralytics).

Ideas de ByteTrack, C-BIoU, [OC-SORT](https://github.com/noahcao/OC_SORT) (MIT), BoT-SORT y [SAHI](https://github.com/obss/sahi) (MIT). El modelo se entrenó con COCO, VisDrone, UA-DETRAC y CrowdHuman, y se midió con MOT16. Cada dataset tiene su propia licencia, varias solo para uso no comercial o de investigación: revísalas antes de usar el modelo en algo comercial.
