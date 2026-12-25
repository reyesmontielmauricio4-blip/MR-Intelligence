"""Pruebas de la app del celular sin celular: usa el cliente de pruebas de Flask.

  py -3 pruebas_app.py --cuadros 10000

- seguridad: sin clave -> 403, rutas con trucos de carpeta -> 404
- EN VIVO: N cuadros reales de todos los videos (como los manda el celular: JPEG de 960 px),
  con varias sesiones a la vez, toques al azar, botones, cámara girada, grabación prendida y
  apagada, y basura (JPEG roto, campos raros)
- grabaciones: que se cierren solas, se conviertan a H.264 y se puedan bajar
- subir video: videos reales cortos y archivos que no son video
"""
import os as _os
_os.environ["MR_SIN_CARAS"] = "1"   # no llenar la base de caras de Mau con las pruebas
import argparse
import glob
import io
import os
import random
import sys
import time
import traceback

import cv2
import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import app_celular as A  # noqa: E402


def jpg(img, q=75):
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, q])[1].tobytes()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cuadros", type=int, default=10000)
    args = ap.parse_args()
    rnd = random.Random(7)
    fallas = []

    def revisar(cond, que):
        if not cond:
            fallas.append(que)
            print("  FALLA:", que, flush=True)

    c = A.app.test_client()
    viejas = set(glob.glob(os.path.join(A.GRABACIONES, "*_crudo.mp4")))      # restos de cierres bruscos: no son de esta prueba
    # ---- seguridad ----
    revisar(c.get("/").status_code == 403, "sin clave debe dar 403")
    revisar(c.post("/cuadro").status_code == 403, "cuadro sin clave debe dar 403")
    revisar(c.get("/?k=mala").status_code == 403, "clave mala debe dar 403")
    r = c.get("/?k=" + A.CLAVE)
    revisar(r.status_code == 200 and b"MR INTELLIGENCE" in r.data, "con clave debe abrir la página")
    for ruta in ("/grabacion/..%5C..%5Capp_celular.py", "/grabacion/../app_celular.py", "/grabacion/x.txt",
                 "/resultado/../../x.mp4", "/trabajo/noexiste"):
        revisar(c.get(ruta).status_code in (404, 400), f"ruta tramposa {ruta} debe dar 404")

    # ---- cuadros reales de todos los videos ----
    videos = sorted(glob.glob(os.path.join(AQUI, "videos", "*.mp4")))
    caps = [cv2.VideoCapture(v) for v in videos]

    def cuadro_real():
        i = rnd.randrange(len(caps))
        ok, f = caps[i].read()
        if not ok:
            caps[i].set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, f = caps[i].read()
        s = 960 / max(f.shape[:2])
        f = cv2.resize(f, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        if rnd.random() < 0.15:                        # el celular girado
            f = cv2.rotate(f, cv2.ROTATE_90_CLOCKWISE)
        return f

    clientes = []
    for _ in range(3):                                  # 3 celulares a la vez
        cc = A.app.test_client()
        cc.get("/?k=" + A.CLAVE)
        clientes.append(cc)
    t0 = time.time()
    ok_n = 0
    sesiones_grab = set()
    for n in range(1, args.cuadros + 1):
        k = rnd.randrange(len(clientes))
        cc = clientes[k]
        datos = {"auto_lock": rnd.choice(["1", "1", "0"]), "grabar": "1" if rnd.random() < 0.97 else "0"}
        modo_json = rnd.random() < 0.7                  # la app nueva (HUD dibujado en el celular)
        if modo_json:
            datos["modo"] = "json"
        if rnd.random() < 0.08:
            datos["cx"], datos["cy"] = str(rnd.uniform(-0.2, 1.2)), str(rnd.uniform(-0.2, 1.2))
        if rnd.random() < 0.01:
            datos["cx"] = "nan" if rnd.random() < 0.5 else "abc"
            datos["cy"] = "inf"
        if rnd.random() < 0.05:
            datos["accion"] = rnd.choice(["siguiente", "centro", "soltar", "borrar_todo", ""])
        basura = rnd.random() < 0.01
        if basura:
            datos["img"] = (io.BytesIO(os.urandom(rnd.randrange(1, 3000))), "x.jpg")
        elif rnd.random() < 0.002:
            datos.pop("auto_lock")                      # sin imagen
        else:
            f = cuadro_real()
            if modo_json:
                e = (0.5, 0.667, 1.0)[k]   # cada celular manda siempre el mismo tamaño
                f = cv2.resize(f, None, fx=e, fy=e, interpolation=cv2.INTER_AREA)
            datos["img"] = (io.BytesIO(jpg(f, rnd.choice([40, 70, 90]))), "c.jpg")
        try:
            r = cc.post("/cuadro", data=datos, content_type="multipart/form-data")
            if basura or "img" not in datos:
                revisar(r.status_code == 400, f"cuadro {n}: basura debe dar 400 y dio {r.status_code}")
            elif modo_json:
                d = r.get_json(silent=True)
                revisar(r.status_code == 200 and isinstance(d, dict), f"cuadro {n}: json {r.status_code}")
                if isinstance(d, dict):
                    revisar(all(k in d for k in ("objetivos", "lock", "lock_hud", "tam", "rec", "ms")),
                            f"cuadro {n}: faltan campos {list(d)}")
                    for o in d.get("objetivos", []):
                        revisar(len(o["caja"]) == 4 and o["color"].startswith("#"), f"cuadro {n}: objetivo raro {o}")
                    lh = d.get("lock_hud")
                    if lh is not None:
                        revisar(len(lh["gate"]) == 4 and lh["filas"] and lh["modo"] in ("fijo", "adquiriendo", "buscando"),
                                f"cuadro {n}: lock_hud raro {lh}")
                    if d.get("rec"):
                        sesiones_grab.add(k)
                ok_n += 1
            else:
                im = cv2.imdecode(np.frombuffer(r.data, np.uint8), cv2.IMREAD_COLOR)
                revisar(r.status_code == 200 and im is not None, f"cuadro {n}: respuesta {r.status_code}")
                info = r.headers.get("X-Info", "")
                revisar(info.count("|") == 2, f"cuadro {n}: X-Info raro {info!r}")
                if info.endswith("|rec"):
                    sesiones_grab.add(k)
                ok_n += 1
        except Exception:
            fallas.append(f"cuadro {n}: excepción\n{traceback.format_exc()}")
            print(fallas[-1], flush=True)
        if n % 1000 == 0:
            print(f"  {n}/{args.cuadros} cuadros  {n / (time.time() - t0):.1f}/s  fallas={len(fallas)}", flush=True)
    revisar(len(sesiones_grab) == len(clientes), "todas las sesiones debieron grabar")

    # ---- grabaciones: cerrar, convertir, listar, bajar ----
    with A.VIVOS_LOCK:
        for v in A.vivos.values():
            A.cerrar_sesion(v)
    time.sleep(1)
    limite = time.time() + 300
    while time.time() < limite and set(glob.glob(os.path.join(A.GRABACIONES, "*_crudo.mp4"))) - viejas:
        time.sleep(2)
    lista = c.get("/grabaciones").get_json()
    revisar(isinstance(lista, list) and len(lista) >= 1, "debe haber grabaciones")
    if lista:
        r = c.get("/grabacion/" + lista[0]["nombre"])
        revisar(r.status_code == 200 and len(r.data) > 10000, "bajar grabación")
        tmp = os.path.join(AQUI, "pruebas", "_grab_prueba.mp4")
        open(tmp, "wb").write(r.data)
        cap = cv2.VideoCapture(tmp)
        revisar(cap.isOpened() and cap.read()[0], "la grabación debe poder leerse")
        print(f"  grabación {lista[0]['nombre']}: {lista[0]['mb']} MB, "
              f"{int(cap.get(cv2.CAP_PROP_FRAME_COUNT))} cuadros", flush=True)
        cap.release()
        os.remove(tmp)

    # ---- subir videos ----
    import threading
    threading.Thread(target=A.trabajador, daemon=True).start()
    corto = os.path.join(AQUI, "pruebas", "_corto.mp4")
    cap = cv2.VideoCapture(videos[0])
    w = None
    for _ in range(45):
        ok, f = cap.read()
        if not ok:
            break
        f = cv2.resize(f, (640, int(640 * f.shape[0] / f.shape[1])) )
        if w is None:
            w = cv2.VideoWriter(corto, cv2.VideoWriter_fourcc(*"mp4v"), 30, (f.shape[1], f.shape[0]))
        w.write(f)
    w.release()
    cap.release()
    r = c.post("/subir", data={"video": (open(corto, "rb"), "corto.mp4"), "auto_lock": "1"},
               content_type="multipart/form-data")
    revisar(r.status_code == 200, "subir video corto")
    tid = (r.get_json() or {}).get("id")
    limite = time.time() + 300
    estado = None
    while tid and time.time() < limite:
        estado = c.get(f"/trabajo/{tid}").get_json()
        if estado["estado"] in ("listo", "error"):
            break
        time.sleep(1)
    revisar(estado and estado["estado"] == "listo", f"el video subido debe quedar listo: {estado}")
    if estado and estado["estado"] == "listo":
        revisar(c.get(f"/resultado/{tid}.mp4").status_code == 200, "bajar resultado")
    r = c.post("/subir", data={"video": (io.BytesIO(b"esto no es un video"), "falso.mp4")},
               content_type="multipart/form-data")
    revisar(r.status_code == 400, "un archivo falso debe dar 400")
    revisar(c.post("/subir", data={}, content_type="multipart/form-data").status_code == 400, "subir sin archivo")
    os.remove(corto)
    revisar(c.get("/eventos").status_code == 200, "eventos")

    total = args.cuadros + 20
    print(f"\nPRUEBAS: {total} ({ok_n} cuadros procesados con éxito)  FALLAS: {len(fallas)}")
    print("TODO BIEN" if not fallas else "HAY FALLAS")
    return 1 if fallas else 0


if __name__ == "__main__":
    sys.exit(main())
