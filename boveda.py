"""MR Technology -> bóveda de Obsidian "MR intelligence" como base de datos.

Escribe notas Markdown (con propiedades para buscar y filtrar) a partir de lo que registra el rastreador:
  Inicio.md                     hub con resumen y enlaces
  Eventos/AAAA-MM-DD.md         eventos importantes del día (aparece, lock, caras, activo), en tabla
  Caras/CARA-0001.md            una nota por cara: nombre, primera/última vez, veces vista
  Grabaciones/AAAA-MM-DD.md     grabaciones en vivo del día con enlace al archivo
  Camaras/<nombre>.md           cámaras conectadas
  Resumenes/AAAA-MM-DD.md       reporte del día escrito por la IA local (cuando se pide)

Solo agrega lo nuevo (recuerda hasta dónde leyó). La app lo corre sola cada minuto.
  py -3 boveda.py               # sincronizar ahora
  py -3 boveda.py --resumen     # además escribir el resumen del día con la IA local
Fotos de caras: NO se copian a la bóveda (está en OneDrive = nube) salvo con MR_BOVEDA_FOTOS=1.
"""
import csv
import json
import os
import shutil
import sys
from collections import Counter, defaultdict
from datetime import date, datetime

AQUI = os.path.dirname(os.path.abspath(__file__))
BOVEDA = os.environ.get("MR_BOVEDA") or os.path.join(os.path.expanduser("~"), "OneDrive", "Documentos",
                                                       "MR intelligence", "Mr intelligence")
ESTADO = os.path.join(AQUI, "app_datos", "boveda_estado.json")
BD = "80 Base de datos"          # carpeta de la bóveda donde escribe el rastreador
FOTOS = os.environ.get("MR_BOVEDA_FOTOS") == "1"
IMPORTANTES = ("aparece", "lock", "reenganche", "perdido", "cara_nueva", "cara_conocida")


def _leer_estado():
    try:
        return json.load(open(ESTADO, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _escribir(ruta, texto):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(texto)
    os.replace(tmp, ruta)


def _eventos_nuevos(estado):
    """Lee los CSV de eventos desde donde se quedó la última vez."""
    nuevos = defaultdict(list)
    carpeta = os.path.join(AQUI, "registros")
    for nombre in sorted(os.listdir(carpeta)) if os.path.isdir(carpeta) else []:
        if not (nombre.startswith("eventos_") and nombre.endswith(".csv")) or "viejo" in nombre:
            continue
        ruta = os.path.join(carpeta, nombre)
        desde = estado.get("csv", {}).get(nombre, 0)
        tam = os.path.getsize(ruta)
        if tam <= desde:
            continue
        with open(ruta, encoding="utf-8", newline="") as f:
            cabecera = f.readline()
            if desde:
                f.seek(desde)
            texto = f.read()
            fin = f.tell()
        filas = list(csv.DictReader([cabecera] + texto.splitlines(True)))
        for r in filas:
            if r.get("hora") and any(r.get("evento", "").startswith(e) for e in IMPORTANTES):
                nuevos[r["hora"][:10]].append(r)
        estado.setdefault("csv", {})[nombre] = fin
    return nuevos


def _nota_eventos(dia, filas):
    ruta = os.path.join(BOVEDA, BD, "Eventos", f"{dia}.md")
    if not os.path.exists(ruta):
        cab = (f"---\ntipo: eventos\nfecha: {dia}\n---\n# Eventos del {dia}\n\nVolver a [[Panel de vigilancia]] · "
               f"Grabaciones: [[80 Base de datos/Grabaciones/{dia}]] · Resumen: [[80 Base de datos/Resumenes/{dia}]]\n\n"
               "| Hora | Objetivo | Clase | Tipo | Evento | Distancia |\n|---|---|---|---|---|---|\n")
        _escribir(ruta, cab)
    lineas = []
    for r in filas:
        ev = r["evento"]
        if ev.startswith("cara_"):
            cid = ev.split(" ")[1] if " " in ev else ""
            ev = ev.replace(cid, f"[[80 Base de datos/Caras/{cid}|{cid}]]") if cid else ev
        d = f"{r['distancia_m']} m" if r.get("distancia_m") else ""
        lineas.append(f"| {r['hora'][11:19]} | #{r['id']} | {r['clase']} | {r.get('especie', '')} | {ev} | {d} |\n")
    with open(ruta, "a", encoding="utf-8") as f:
        f.writelines(lineas)


def _notas_caras():
    ruta = os.path.join(AQUI, "app_datos", "caras", "caras.json")
    try:
        caras = json.load(open(ruta, encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    for cid, c in caras.items():
        foto = ""
        if FOTOS:
            src = os.path.join(AQUI, "app_datos", "caras", cid + ".jpg")
            if os.path.exists(src):
                os.makedirs(os.path.join(BOVEDA, BD, "Caras", "fotos"), exist_ok=True)
                shutil.copy(src, os.path.join(BOVEDA, BD, "Caras", "fotos", cid + ".jpg"))
                foto = f"\n![[80 Base de datos/Caras/fotos/{cid}.jpg|160]]\n"
        nombre = c.get("nombre") or ""
        _escribir(os.path.join(BOVEDA, BD, "Caras", f"{cid}.md"),
                  f"---\ntipo: cara\nid: {cid}\nnombre: \"{nombre}\"\nprimera: {c.get('primera', '')}\n"
                  f"ultima: {c.get('ultima', '')}\nveces: {c.get('veces', 0)}\n---\n# {nombre or cid}\n{foto}\n"
                  f"- Primera vez: {c.get('primera', '')}\n- Última vez: {c.get('ultima', '')}\n- Veces vista: {c.get('veces', 0)}\n"
                  f"- Ponle nombre desde la pestaña **Caras** de la app.\n\nVolver a [[Panel de vigilancia]]\n")
    # quitar notas de caras borradas en la app
    carpeta = os.path.join(BOVEDA, BD, "Caras")
    for n in os.listdir(carpeta) if os.path.isdir(carpeta) else []:
        if n.startswith("CARA-") and n.endswith(".md") and n[:-3] not in caras:
            os.remove(os.path.join(carpeta, n))
    return len(caras)


def _notas_grabaciones():
    carpeta = os.path.join(AQUI, "app_datos", "grabaciones")
    por_dia = defaultdict(list)
    for n in sorted(os.listdir(carpeta)) if os.path.isdir(carpeta) else []:
        if n.endswith(".mp4") and not n.endswith("_crudo.mp4") and n.startswith("vivo_"):
            dia = f"{n[5:9]}-{n[9:11]}-{n[11:13]}"
            por_dia[dia].append(n)
    for dia, lista in por_dia.items():
        filas = []
        for n in lista:
            ruta = os.path.join(carpeta, n)
            url = "file:///" + ruta.replace("\\", "/").replace(" ", "%20")
            filas.append(f"| {n[14:16]}:{n[16:18]}:{n[18:20]} | {os.path.getsize(ruta) / 1e6:.1f} MB | [abrir]({url}) |\n")
        _escribir(os.path.join(BOVEDA, BD, "Grabaciones", f"{dia}.md"),
                  f"---\ntipo: grabaciones\nfecha: {dia}\ncantidad: {len(lista)}\n---\n# Grabaciones del {dia}\n\n"
                  f"Volver a [[Panel de vigilancia]] · Eventos: [[80 Base de datos/Eventos/{dia}]]\n\n| Hora | Tamaño | Video |\n|---|---|---|\n" + "".join(filas))
    return sum(len(v) for v in por_dia.values())


def _notas_camaras():
    try:
        sys.path.insert(0, AQUI)
        import camaras_red
        lista = camaras_red.leer_lista()
    except Exception:
        lista = []
    for c in lista:
        _escribir(os.path.join(BOVEDA, BD, "Camaras", f"{c['nombre']}.md"),
                  f"---\ntipo: camara\nnombre: \"{c['nombre']}\"\nlock: {bool(c.get('lock', False))}\n---\n# {c['nombre']}\n\n"
                  f"- Dirección: `{camaras_red.sin_clave(c['url'])}` (la contraseña NO se guarda aquí)\n"
                  f"- Lock: {'encendido' if c.get('lock') else 'apagado'}\n\nVolver a [[Panel de vigilancia]]\n")
    return len(lista)


def _inicio(estado):
    eventos = sorted(os.listdir(os.path.join(BOVEDA, BD, "Eventos")))[-7:] if os.path.isdir(os.path.join(BOVEDA, BD, "Eventos")) else []
    _escribir(os.path.join(BOVEDA, BD, "Panel de vigilancia.md"),
              "---\ntipo: hub\n---\n# Panel de vigilancia\n\nParte de [[00 Sede MR Technology]]. Base de datos de **MR Technology**: todo lo que ven las cámaras y "
              "celulares conectados, escrito solo por el rastreador.\n\n"
              f"Última sincronización: {datetime.now():%Y-%m-%d %H:%M}\n\n## Últimos días\n"
              + "".join(f"- [[80 Base de datos/Eventos/{e[:-3]}|{e[:-3]}]] · [[80 Base de datos/Grabaciones/{e[:-3]}|grabaciones]] · [[80 Base de datos/Resumenes/{e[:-3]}|resumen]]\n"
                        for e in reversed(eventos))
              + f"\n## Totales\n- Caras guardadas: {estado.get('n_caras', 0)} (carpeta `Caras`)\n"
              f"- Grabaciones: {estado.get('n_grab', 0)} (carpeta `Grabaciones`)\n- Cámaras Wi-Fi: {estado.get('n_cam', 0)} (carpeta `Camaras`)\n"
              "\n## Buscar\n- Eventos de un día: carpeta `Eventos`\n- Una persona: carpeta `Caras` (o busca su nombre)\n")


def resumen_del_dia(dia=None):
    import ia_local
    dia = dia or date.today()
    texto = ia_local.resumir_eventos(dia)
    _escribir(os.path.join(BOVEDA, BD, "Resumenes", f"{dia:%Y-%m-%d}.md"),
              f"---\ntipo: resumen\nfecha: {dia:%Y-%m-%d}\n---\n# Resumen del {dia:%Y-%m-%d}\n\n{texto}\n\n"
              f"Escrito por la IA local · Eventos: [[80 Base de datos/Eventos/{dia:%Y-%m-%d}]] · Volver a [[Panel de vigilancia]]\n")
    return texto


def sincronizar():
    if not os.path.isdir(BOVEDA):
        return f"No encuentro la bóveda en {BOVEDA}"
    estado = _leer_estado()
    if "csv" not in estado:   # primera vez: empezar desde ahora (lo de antes eran sobre todo pruebas automáticas)
        carpeta = os.path.join(AQUI, "registros")
        estado["csv"] = {n: os.path.getsize(os.path.join(carpeta, n)) for n in os.listdir(carpeta)
                         if n.startswith("eventos_") and n.endswith(".csv")} if os.path.isdir(carpeta) else {}
    nuevos = _eventos_nuevos(estado)
    for dia, filas in nuevos.items():
        _nota_eventos(dia, filas)
    estado["n_caras"] = _notas_caras()
    estado["n_grab"] = _notas_grabaciones()
    estado["n_cam"] = _notas_camaras()
    _inicio(estado)
    os.makedirs(os.path.dirname(ESTADO), exist_ok=True)
    json.dump(estado, open(ESTADO, "w", encoding="utf-8"))
    return f"{sum(len(v) for v in nuevos.values())} eventos nuevos, {estado['n_caras']} caras, {estado['n_grab']} grabaciones"


if __name__ == "__main__":
    print(sincronizar())
    if "--resumen" in sys.argv:
        print(resumen_del_dia())
