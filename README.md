# MR Intelligence

**Reconoce y sigue personas, vehículos y animales con cualquier cámara, en tu propio equipo.** Funciona en iPhone, Android y Windows. Las imágenes no salen de tu equipo.

![Ejemplo de las cajas nuevas sobre una de las ciudades 3D](docs/mundos.jpg)

## Descargar

| Equipo | Cómo |
|---|---|
| **iPhone y iPad** | Abre **[la app](https://reyesmontielmauricio4-blip.github.io/MR-Intelligence/)** en Safari, toca Compartir y luego Agregar a inicio |
| **Android** | [Descarga el APK](https://reyesmontielmauricio4-blip.github.io/MR-Intelligence/descargas/MR-Intelligence.apk), o usa la [versión web](https://reyesmontielmauricio4-blip.github.io/MR-Intelligence/) en Chrome |
| **Windows** | [Descarga el ZIP](https://github.com/reyesmontielmauricio4-blip/MR-Intelligence/archive/refs/heads/main.zip), descomprímelo, ejecuta `instalar.cmd` y luego `iniciar.cmd` |

En iPhone no está en la App Store porque Apple pide una cuenta de desarrollador de paga. Instalada desde Safari tiene su ícono, abre a pantalla completa y sirve sin internet. Necesita iOS 16.4 o Android 10.

En Windows hace falta [Python 3.12](https://www.python.org/downloads/) (marca "Add python.exe to PATH"). La instalación ocupa cerca de 12 GB con tarjeta NVIDIA. Sin ella también funciona, pero mucho más lento.

## Qué cambió en la 1.9

- **App propia para el celular.** Ya no depende de la PC: la IA corre en el teléfono.
- **Cajas nuevas.** Más informativas y siempre por fuera de la persona. Con mucha gente se aligeran solas para que se vea la escena.
- **IA de lenguaje integrada.** Pregúntale a la app de PC qué ve la cámara o qué pasó hoy. No necesita internet ni instalar nada aparte.
- **Seguidor en C++.** Da las mismas respuestas que el de Python y es 40 veces más rápido. El mismo código corre en el celular.
- **Detector nuevo en camino.** D-FINE-X, un transformer, se está entrenando con fotos reales y ciudades 3D. Mientras tanto la PC usa el modelo de la 1.8.

La lista completa está en [CAMBIOS.md](CAMBIOS.md) y las mediciones del modelo, con cómo repetirlas, en [v18/RESULTADOS.md](v18/RESULTADOS.md).

## Usar en la PC

| Quiero… | Cómo |
|---|---|
| Ver un video, la webcam o una cámara Wi-Fi | Elígelo en la columna Fuentes |
| Analizar varios videos | Pestaña Analizar videos; guarda copias con las marcas en `app_datos/analizados` |
| Preguntar algo | Panel Asistente, abajo a la derecha |
| Usar el celular como cámara de la PC | `iniciar_celular.cmd` y escanea el QR (misma red Wi-Fi) |

## Qué falla todavía

- **Multitudes:** se le escapa cerca de un tercio de las personas, sobre todo las tapadas, y a veces le cambia el número a alguien que se tapó.
- **Dron:** se midió con vuelos simulados sobre fotos reales, no con video de un dron. Los objetos de menos de unos 14 px casi no se ven.
- **Noche:** encuentra bastante menos que de día.
- **Distancia y velocidad son aproximadas:** se calculan con la altura típica de cada tipo de objeto.
- **El asistente es una IA pequeña:** los números se los da el programa, pero al describir una imagen puede equivocarse.
- **No se probó en teléfonos reales** antes de publicar, solo en Chrome con una cámara simulada. Si algo falla en el tuyo, abre un [issue](https://github.com/reyesmontielmauricio4-blip/MR-Intelligence/issues).

## Ajustes

Se ponen como variables de entorno antes de abrir el programa:

| Variable | Qué hace | Normal |
|---|---|---|
| `MR_CAJAS` | `esquinas` vuelve a las cajas anteriores en los videos guardados | mr |
| `MR_SEGUIR` | Qué tan pegada va la caja. Menos = más suave y con más retraso | 0.16 |
| `MR_SIN_CARAS` | `1` apaga la base de caras de la app del celular conectada a la PC | 0 |

## Pruebas

```powershell
.venv\Scripts\python pruebas\unitarias.py
```

Las de `pruebas/banco_v18.py` necesitan MOT16, UA-DETRAC y VisDrone, que se descargan de sus sitios. Di dónde están con la variable `MR_DATOS`.

## Privacidad

Todo se procesa en tu equipo. La app del celular no hace ninguna conexión después de cargarse. El asistente de la PC solo escucha dentro de la misma computadora. El reconocimiento de caras viene apagado y sus modelos no se incluyen.

Úsalo en tus propias cámaras y avisa a las personas que graba. No sigas a nadie sin su permiso.

## Licencia y créditos

**AGPL-3.0** (ver [LICENSE](LICENSE)). Partes de otros proyectos:

- [D-FINE](https://github.com/Peterande/D-FINE) (Apache 2.0): red del detector nuevo, en `dfine/`.
- [Ultralytics YOLO](https://github.com/ultralytics/ultralytics) (AGPL-3.0): modelo de la PC y modelos del celular.
- [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT) y [Qwen3.5-2B](https://huggingface.co/Qwen/Qwen3.5-2B) (Apache 2.0): asistente. Se bajan al instalar.
- [ONNX Runtime](https://github.com/microsoft/onnxruntime) (MIT), [Saira](https://github.com/Omnibus-Type/Saira) (OFL), y texturas y cielos de [Poly Haven](https://polyhaven.com) (CC0).
- Ideas de ByteTrack, C-BIoU, [TrackTrack](https://github.com/kamkyu94/TrackTrack), [OC-SORT](https://github.com/noahcao/OC_SORT) y BoT-SORT.

El modelo se entrenó con COCO, VisDrone, UA-DETRAC y CrowdHuman, y se midió con MOT16. Cada dataset tiene su propia licencia, varias solo para uso no comercial o de investigación: revísalas antes de usar el modelo en algo comercial.
