# Cambios

## 1.9.6 (25 de diciembre de 2026)

**Cajas**
- Un solo diseño en la PC, los videos y el celular: esquinas finas, sin flecha, marco ni número. Antes cambiaba según cuánta gente hubiera. En el celular, el número se puede encender en Ajustes.

**Celular**
- Las cajas van pegadas a quien se mueve. La app enseña cada imagen junto con sus propias cajas, cerca de una décima de segundo después. En las pruebas, la coincidencia con la persona subió de 77 % a 95 %.
- Encuentra más gente: si el teléfono va sobrado, sube solo la resolución de la IA de 640 a 960 y 1280 px, y la baja si se alenta. En multitudes pasó de encontrar 25 % de las personas a 48 % con la resolución más alta.

## 1.9.5 (25 de diciembre de 2026)

**Modelo nuevo en la PC**
- D-FINE-X reemplaza a YOLO26l. Gana en multitudes, dron, noche y fotos en general, y empata en cámaras de tráfico. Tarda 15 ms por cuadro en una RTX 5060.
- La caja de una persona abarca el cuerpo completo aunque algo la tape.
- Se entrenó 6.6 horas con COCO, VisDrone, CrowdHuman, UA-DETRAC y 2,400 fotos de ciudades 3D.
- La caja se ajusta un poco menos que antes en personas (0.766 contra 0.799) y en dron cambia más de número (42 contra 34).

## 1.9.4 (25 de diciembre de 2026)

**Privacidad**
- La app conectada a la PC ya no crea ninguna carpeta en OneDrive ni guarda fotos de la cámara por su cuenta. Las dos cosas vienen apagadas; el README explica cómo encenderlas.

**Celular**
- En iPhone y iPad la IA usa el procesador de fábrica. En Ajustes hay un botón para probar la gráfica, que es más rápida.
- La cámara regresa sola al volver de otra app, la grabación no se deforma al girar el teléfono y no se pierde si cancelas Compartir.
- Si la IA deja de contestar, la app lo dice en lugar de dejar cajas congeladas.
- Las actualizaciones ya no borran la IA guardada: sigue abriendo sin internet.

**PC**
- Quien vuelve a aparecer después de taparse ya no desaparece cuando su confianza baja un poco.
- El objetivo fijado ya no salta a otra persona por un cuadro fallado.
- El asistente contesta bien después de medianoche, con cámaras remotas y cuando se corta la señal.

**Instalación**
- Funciona en tarjetas NVIDIA GTX 900 y 10xx, revisa la versión de Python y avisa con claridad qué falta.

## 1.9 (diciembre de 2026)

**Celular**
- App propia para iPhone y Android: la IA corre en el teléfono y funciona sin internet. Antes necesitaba la PC prendida.
- Modo Lejos para objetos pequeños, grabación con las marcas, aviso cuando llega una persona y registro para compartir.

**Cajas**
- Retícula nueva: esquinas con corte, número con barra de certeza y una punta que indica hacia dónde va. Todo va por fuera de la persona.
- Se aligera sola: con más de 24 objetos solo quedan dos esquinas finas por cada uno, para que se vea la escena.

**Motor**
- El seguidor ahora es C++ (`nucleo/seguidor.cpp`). Dio las mismas respuestas que el de Python en 98,257 cajas y es 40 veces más rápido. El mismo código corre en el celular.
- `detector_mr.py` permite usar D-FINE, un detector con licencia Apache 2.0, además de YOLO.

**Asistente**
- IA de lenguaje integrada en la app de PC (Qwen3.5-2B con llama.cpp). Contesta qué ve la cámara y qué pasó en el día, sin internet y sin instalar Ollama.

**Instalación en Windows**
- Las tarjetas GTX 9xx y 10xx reciben una versión de PyTorch que sí las admite (CUDA 12.6). Antes se instalaba una que no funciona en ellas.
- Si se corta la descarga de PyTorch, el instalador se detiene y lo dice. Antes ponía la versión de procesador y ya no salía de ahí. Al repetir `instalar.cmd` se corrige sola.
- Solo acepta Python 3.12, 3.13 o 3.14 de 64 bits, rehace un entorno que no sirve y avisa si falta Microsoft Visual C++.
- Si un modelo no se puede convertir para la gráfica, se usa sin convertir y la instalación sigue.
- El modelo de especies se baja al instalar, para que el primer video no necesite internet.

**Privacidad**
- Copiar eventos a una carpeta de notas y guardar fotos de la cámara para entrenar vienen apagados. Se prenden con `MR_BOVEDA` y `MR_GUARDAR_CUADROS`.

**Modelo**
- Esta entrega usa el modelo de la 1.8. El nuevo, D-FINE-X, se está entrenando con fotos reales y ciudades 3D (`v19/mundo/`) y se publicará cuando gane en las pruebas.

## 1.8 (24 de diciembre de 2026)
- Modelo nuevo sobre YOLO26l y 13 errores corregidos. El más grave: una segunda IA escondía más de la mitad de los objetos en tomas de dron. Detalles en [v18/RESULTADOS.md](v18/RESULTADOS.md).
