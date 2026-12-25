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

En Windows de 64 bits instala antes estas dos cosas:

1. **[Python 3.12](https://www.python.org/downloads/release/python-31210/)**: en esa página baja "Windows installer (64-bit)" y marca "Add python.exe to PATH". También sirven 3.13 y 3.14. Con otras versiones no hay paquetes y el instalador te avisa.
2. **[Microsoft Visual C++](https://aka.ms/vs/17/release/vc_redist.x64.exe)**: muchas PC ya lo tienen. Sin él, PyTorch no abre.

Qué tan rápido va depende de la tarjeta:

| Tarjeta | Qué se instala |
|---|---|
| NVIDIA GTX 16xx, RTX 20xx o más nueva | CUDA 12.8 y TensorRT, lo más rápido. Ocupa cerca de 12 GB |
| NVIDIA GTX 9xx o 10xx | CUDA 12.6, sin TensorRT: más lento. No se probó en una tarjeta de éstas |
| Otra, o ninguna | Usa el procesador: funciona, pero mucho más lento |

Si algo falla a la mitad, vuelve a abrir `instalar.cmd`: sigue con lo que falta.

## Qué cambió en la 1.9

- **App propia para el celular.** Ya no depende de la PC: la IA corre en el teléfono.
- **Cajas nuevas.** Esquinas finas y nada más, para que se vea la escena aunque haya mucha gente. Son iguales en la PC, los videos y el celular.
- **IA de lenguaje integrada.** Pregúntale a la app de PC qué ve la cámara o qué pasó hoy. No necesita internet ni instalar nada aparte.
- **Seguidor en C++.** Da las mismas respuestas que el de Python y es 40 veces más rápido. El mismo código corre en el celular.
- **Detector nuevo.** D-FINE-X, un transformer, reemplaza a YOLO en la PC. Se entrenó con fotos reales y ciudades 3D de dron, tráfico y multitudes. En equipos sin tarjeta NVIDIA compatible con TensorRT se usa el de la 1.8, que es más ligero.
- **Cuerpo completo.** Si algo tapa a una persona, la caja abarca todo su cuerpo.

| Medido con el programa completo | 1.8 | 1.9 |
|---|---|---|
| Multitudes (MOTA, MOT16) | 52.5 | **60.0** |
| Personas que encuentra | 66 % | **72 %** |
| Dron, vuelo simulado (MOTA) | 56.9 | **61.1** |
| Cámaras de tráfico (MOTA) | 88.9 | 89.0 |
| Fotos de noche (mAP) | 0.291 | **0.379** |
| Fotos en general (mAP) | 0.523 | **0.568** |

La lista completa está en [CAMBIOS.md](CAMBIOS.md) y las mediciones, con cómo repetirlas, en [v19/RESULTADOS.md](v19/RESULTADOS.md).

## Usar en la PC

| Quiero… | Cómo |
|---|---|
| Ver un video, la webcam o una cámara Wi-Fi | Elígelo en la columna Fuentes |
| Analizar varios videos | Pestaña Analizar videos; guarda copias con las marcas en `app_datos/analizados` |
| Preguntar algo | Panel Asistente, abajo a la derecha |
| Usar el celular como cámara de la PC | `iniciar_celular.cmd` y escanea el QR (misma red Wi-Fi) |

## Qué falla todavía

- **Multitudes:** se le escapa más de una cuarta parte de las personas, sobre todo las muy tapadas, y a veces le cambia el número a alguien que se tapó.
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
| `MR_BOVEDA` | Carpeta de notas (por ejemplo de Obsidian) donde `iniciar_celular.cmd` copia cada minuto los eventos, los nombres de caras, las grabaciones y las cámaras. Tiene que existir. Si está en OneDrive u otra nube, se sube | apagada |
| `MR_GUARDAR_CUADROS` | `1` guarda en `datos_celular/` fotos sin marcas de lo que ve la cámara, para entrenar con ellas: hasta una cada 2 segundos y 40,000 en total | 0 |

## Pruebas

```powershell
.venv\Scripts\python pruebas\unitarias.py
```

Las de `pruebas/banco_v18.py` necesitan MOT16, UA-DETRAC y VisDrone, que se descargan de sus sitios. Di dónde están con la variable `MR_DATOS`.

## Privacidad

Todo se procesa en tu equipo. La app del celular no hace ninguna conexión después de cargarse. El asistente de la PC solo escucha dentro de la misma computadora. El reconocimiento de caras viene apagado y sus modelos no se incluyen.

- **Apagado de fábrica:** copiar datos a una carpeta de notas (`MR_BOVEDA`) y guardar fotos de la cámara para entrenar (`MR_GUARDAR_CUADROS`). Solo se prenden si tú los pides.
- **Encendido:** con una cámara en vivo, la PC guarda en `registros/` la hora y el tipo de cada objeto, y un recorte de imagen de los que se mueven. No sale de tu equipo y puedes borrar esa carpeta cuando quieras.

Úsalo en tus propias cámaras y avisa a las personas que graba. No sigas a nadie sin su permiso.

## Licencia y créditos

**AGPL-3.0** (ver [LICENSE](LICENSE)). Partes de otros proyectos:

- [D-FINE](https://github.com/Peterande/D-FINE) (Apache 2.0): red del detector nuevo, en `dfine/`.
- [Ultralytics YOLO](https://github.com/ultralytics/ultralytics) (AGPL-3.0): modelo de la PC y modelos del celular.
- [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT) y [Qwen3.5-2B](https://huggingface.co/Qwen/Qwen3.5-2B) (Apache 2.0): asistente. Se bajan al instalar.
- [ONNX Runtime](https://github.com/microsoft/onnxruntime) (MIT), [Saira](https://github.com/Omnibus-Type/Saira) (OFL), y texturas y cielos de [Poly Haven](https://polyhaven.com) (CC0).
- Ideas de ByteTrack, C-BIoU, [TrackTrack](https://github.com/kamkyu94/TrackTrack), [OC-SORT](https://github.com/noahcao/OC_SORT) y BoT-SORT.

El modelo se entrenó con COCO, VisDrone, UA-DETRAC y CrowdHuman, y se midió con MOT16. Cada dataset tiene su propia licencia, varias solo para uso no comercial o de investigación: revísalas antes de usar el modelo en algo comercial.
