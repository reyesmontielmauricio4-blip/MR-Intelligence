# Cambios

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

**Modelo**
- Esta entrega usa el modelo de la 1.8. El nuevo, D-FINE-X, se está entrenando con fotos reales y ciudades 3D (`v19/mundo/`) y se publicará cuando gane en las pruebas.

## 1.8 (24 de diciembre de 2026)
- Modelo nuevo sobre YOLO26l y 13 errores corregidos. El más grave: una segunda IA escondía más de la mitad de los objetos en tomas de dron. Detalles en [v18/RESULTADOS.md](v18/RESULTADOS.md).
