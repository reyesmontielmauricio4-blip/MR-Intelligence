"""Agrega una cámara Wi-Fi (RTSP/ONVIF) a MR Technology. La contraseña la escribes TÚ aquí; se guarda solo en
esta PC (app_datos/camaras.json), nunca en notas ni en internet.

  py -3 agregar_camara.py            # te pregunta todo y prueba las rutas típicas (Steren/Tuya, Tapo, Ezviz...)
  py -3 agregar_camara.py --lista    # ver las cámaras guardadas (sin contraseñas)
  py -3 agregar_camara.py --quitar NOMBRE

Antes: en la app de la cámara (Steren Home) activa "ONVIF" o "RTSP" y ponle usuario/contraseña.
Después: cierra y vuelve a abrir "MR Technology (celular)" para que la app la conecte.
"""
import argparse
import getpass
import os
import socket
import sys
from urllib.parse import quote

os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp|stimeout;4000000")
import cv2  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import camaras_red as C  # noqa: E402

RUTAS = ["/onvif1", "/onvif2", "/stream1", "/stream0", "/live/ch00_0", "/live/ch0", "/ch0_0.264", "/11", "/12",
         "/h264_stream", "/Streaming/Channels/101", "/cam/realmonitor?channel=1&subtype=0", "/live", "/media/video1", "/"]


def buscar_camaras():
    """IPs de la red con el puerto de video (RTSP 554/8554) abierto."""
    mi_ip = socket.gethostbyname(socket.gethostname())
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        mi_ip = s.getsockname()[0]
        s.close()
    except OSError:
        pass
    base = ".".join(mi_ip.split(".")[:3])
    from concurrent.futures import ThreadPoolExecutor

    def abre(ip):
        for p in (554, 8554):
            s = socket.socket()
            s.settimeout(0.3)
            try:
                if s.connect_ex((ip, p)) == 0:
                    return ip, p
            finally:
                s.close()
        return None
    with ThreadPoolExecutor(128) as ex:
        return [r for r in ex.map(abre, [f"{base}.{i}" for i in range(1, 255)]) if r]


def probar(url):
    cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
    ok = cap.isOpened() and cap.read()[0]
    cap.release()
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lista", action="store_true")
    ap.add_argument("--quitar")
    a = ap.parse_args()
    lista = C.leer_lista()
    if a.lista:
        for c in lista:
            print(f"- {c['nombre']}: {C.sin_clave(c['url'])}")
        return
    if a.quitar:
        C.guardar_lista([c for c in lista if c["nombre"] != a.quitar])
        print("Quitada.")
        return
    print("Buscando cámaras con video en vivo (RTSP) en tu red...")
    halladas = buscar_camaras()
    for ip, p in halladas:
        print(f"  encontrada: {ip} (puerto {p})")
    if not halladas:
        print("  No encontré ninguna. ¿Ya activaste ONVIF/RTSP en la app de la cámara?")
    nombre = input("Nombre para la cámara (ej. Steren patio): ").strip() or "Camara"
    ip = input(f"IP de la cámara [{halladas[0][0] if halladas else ''}]: ").strip() or (halladas[0][0] if halladas else "")
    if not ip:
        print("Sin IP no puedo seguir.")
        return
    if ip.startswith("rtsp://"):
        candidatos = [ip]
    else:
        puerto = halladas[0][1] if halladas and halladas[0][0] == ip else 554
        usuario = input("Usuario de la cámara [admin]: ").strip() or "admin"
        clave = getpass.getpass("Contraseña de la cámara (no se ve al escribir): ")
        cred = f"{quote(usuario, safe='')}:{quote(clave, safe='')}@" if clave or usuario else ""
        candidatos = [f"rtsp://{cred}{ip}:{puerto}{r}" for r in RUTAS]
    for url in candidatos:
        print(f"  probando {C.sin_clave(url)} ...", end=" ", flush=True)
        if probar(url):
            print("¡FUNCIONA!")
            lista = [c for c in lista if c["nombre"] != nombre] + [{"nombre": nombre, "url": url}]
            C.guardar_lista(lista)
            print(f"Guardada '{nombre}'. Cierra y abre 'MR Technology (celular)' para verla en la app y el monitor.")
            return
        print("no")
    print("Ninguna ruta funcionó. Revisa usuario/contraseña y que ONVIF/RTSP esté activado en la app de la cámara.")


if __name__ == "__main__":
    main()
