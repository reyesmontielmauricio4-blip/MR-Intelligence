"""IA local de MR Technology (Ollama, en esta PC): explica con palabras lo que vio la cámara.

- resumir_eventos(): lee los eventos del día (apariciones, lock, activo/inactivo, caras) y le pide a la IA
  local un resumen corto en español, como un reporte de guardia.
- describir(frame): le manda un cuadro a la IA local (si el modelo ve imágenes) y le pide qué hay en la escena.

YOLO detecta y sigue (rápido, cada cuadro); la IA local piensa y explica (lento, solo cuando se le pide).
Nada sale de la PC. Si Ollama no está abierto, lo dice y no pasa nada más.
"""
import base64
import csv
import json
import os
import urllib.request
from collections import Counter
from datetime import date

import cv2

AQUI = os.path.dirname(os.path.abspath(__file__))
OLLAMA = "http://127.0.0.1:11434"
PREFERIDOS = ["mimo-v2.6:9b", "qwen3:8b", "qwen2.5vl:7b", "llava:7b"]


def _pedir(ruta, datos, espera=180):
    req = urllib.request.Request(OLLAMA + ruta, data=json.dumps(datos).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=espera) as r:
        return json.loads(r.read())


def modelo():
    try:
        nombres = [m["name"] for m in json.loads(urllib.request.urlopen(OLLAMA + "/api/tags", timeout=5).read())["models"]]
    except Exception:
        return None
    for p in PREFERIDOS:
        if p in nombres:
            return p
    return nombres[0] if nombres else None


def _generar(prompt, imagen=None):
    m = modelo()
    if m is None:
        return "La IA local (Ollama) no está abierta. Ábrela y vuelve a intentar."
    datos = {"model": m, "prompt": prompt, "stream": False, "think": False, "keep_alive": 0,
             "options": {"temperature": 0.3, "num_predict": 400}}
    if imagen is not None:
        datos["images"] = [imagen]
    try:
        r = _pedir("/api/generate", datos)
    except Exception as e:
        if imagen is not None:
            return f"Este modelo local no pudo ver la imagen ({e})."
        return f"La IA local no respondió: {e}"
    texto = (r.get("response") or "").strip()
    if "</think>" in texto:
        texto = texto.split("</think>", 1)[1].strip()
    return texto or "(la IA local no dijo nada)"


def resumir_eventos(dia=None):
    ruta = os.path.join(AQUI, "registros", f"eventos_{(dia or date.today()):%Y-%m-%d}.csv")
    if not os.path.exists(ruta):
        return "Hoy todavía no hay eventos registrados."
    with open(ruta, encoding="utf-8") as f:
        filas = [r for r in csv.DictReader(f)]
    if not filas:
        return "Hoy todavía no hay eventos registrados."
    aparecen = Counter(r["clase"] for r in filas if r["evento"] == "aparece")
    especies = Counter(f"{r['clase']} ({r['especie']})" for r in filas if r["especie"] and r["evento"] == "aparece")
    locks = [r for r in filas if r["evento"] == "lock"]
    caras_n = [r for r in filas if r["evento"].startswith("cara_nueva")]
    caras_c = Counter(r["evento"].split(" ", 1)[1] for r in filas if r["evento"].startswith("cara_conocida"))
    horas = Counter(r["hora"][11:13] for r in filas if r["evento"] == "aparece")
    datos = {
        "desde": filas[0]["hora"][11:19], "hasta": filas[-1]["hora"][11:19],
        "apariciones_por_clase": dict(aparecen.most_common()),
        "especies_vistas": dict(especies.most_common(8)),
        "horas_con_mas_movimiento": dict(horas.most_common(4)),
        "locks": len(locks), "ultimo_lock": (locks[-1]["hora"][11:19] + " " + locks[-1]["clase"]) if locks else None,
        "caras_nuevas": len(caras_n), "caras_conocidas_vistas": dict(caras_c.most_common(8)),
    }
    prompt = ("Eres el asistente de seguridad de una casa (sistema MR Technology). Con estos datos del día escribe un "
              "reporte corto en español (5 a 8 líneas, frases simples), como un guardia que informa al dueño: qué se vio, "
              "a qué horas hubo más movimiento, si hubo caras nuevas o conocidas y si algo merece atención. No inventes "
              "nada que no esté en los datos: si caras_nuevas es 0 y caras_conocidas_vistas está vacío, di que no se "
              "registraron caras (no digas que eran conocidas).\n\nDATOS: " + json.dumps(datos, ensure_ascii=False))
    return _generar(prompt)


def describir(frame):
    s = min(1.0, 768 / max(frame.shape[:2]))
    if s < 1:
        frame = cv2.resize(frame, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    img = base64.b64encode(cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()).decode()
    prompt = ("Eres una cámara de seguridad inteligente. Describe en español, en 3 o 4 frases cortas, qué hay en esta "
              "imagen: cuántas personas, qué hacen, vehículos o animales, y si algo parece fuera de lo normal. "
              "No adivines quién es nadie.")
    return _generar(prompt, img)


if __name__ == "__main__":
    print("Modelo local:", modelo())
    print(resumir_eventos())
