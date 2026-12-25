"""Arma la carpeta que se sube a GitHub: SOLO lo de esta lista, y se niega si encuentra algo privado.
Uso: py -3 v19/publicar.py [carpeta]      (por defecto ~/Documents/MR-Intelligence)"""
import glob, os, re, shutil, sys
A = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser('~/Documents/MR-Intelligence'))
LISTA = ['README.md', 'CAMBIOS.md', 'LICENSE', 'requirements.txt', 'requirements-nvidia.txt', 'instalar.cmd', 'iniciar.cmd', 'iniciar_celular.cmd', 'instalar_modelos.py', 'modelos_mr.py',
         'rastreador.py', 'reticula.py', 'detector_mr.py', 'exportar.py', 'seguidor_rapido.py', 'hud.py', 'clases.py', 'reid.py', 'noche.py', 'caras.py', 'camaras_red.py', 'agregar_camara.py',
         'app_celular.py', 'mr_desktop.py', 'mr_intelligence.py', 'mr_splash.py', 'ia_local.py', 'boveda.py', 'crear_apk.py', 'pruebas_app.py', 'pruebas_estres.py',
         'nucleo/__init__.py', 'nucleo/seguidor.cpp', 'nucleo/compilar.py', 'nucleo/mr_seguidor.dll',
         'trackers/bytetrack_lock.yaml', 'trackers/botsort_mr.yaml', 'trackers/botsort_mr_reid.yaml',
         'app_datos/icono_mr.png', 'app_datos/icono_mr.ico', 'app_datos/logo_ojo.png', 'app_datos/logo_completo.png', 'app_datos/estilo_hud.json',
         *('pruebas/' + x for x in ('unitarias.py', 'banco_v18.py', 'banco_dibujo.py', 'banco_corredores.py', 'detrac.py', 'mot16.py', 'cruces.py')),
         *('v19/' + x for x in ('entrenar_dfine.py', 'entrenar_noche.cmd', 'dfine_mr.py', 'juez.py', 'errores.py', 'iguala.py', 'publicar.py', 'exportar_movil.py', 'catalogo_repos.py', 'mundo/mundo.py', 'mundo/bajar.py', 'movil/prueba.mjs')),
         'v18/RESULTADOS.md', 'v19/RESULTADOS.md', 'v19/calibrar.py', 'docs/resultados.png', 'docs/mundos.jpg', 'movil/index.html', 'movil/crear_apk.py']
LISTA += [os.path.relpath(f, A).replace('\\', '/') for d in ('dfine', 'movil/app', 'movil/img') for f in glob.glob(f'{A}/{d}/**/*', recursive=True) if os.path.isfile(f) and '__pycache__' not in f]
V19 = sorted(glob.glob(A + '/modelos/mr_v19.pth.*'))
LISTA += [os.path.relpath(f, A).replace('\\', '/') for f in V19] + ['modelos/mr_v18.pt']      # la v1.8 se queda para equipos sin TensorRT
IGNORA = """# datos privados, grabaciones y claves: nunca se suben
app_datos/*
!app_datos/icono_mr.png
!app_datos/icono_mr.ico
!app_datos/logo_ojo.png
!app_datos/logo_completo.png
!app_datos/estilo_hud.json
certs/
registros/
datos*/
videos/
runs/
entrenamientos/
*.pem
*.key
*.keystore
.env
# modelos convertidos para cada equipo y descargas
*.engine
*.onnx
*.pt
!modelos/mr_v18.pt
*.pth
!movil/app/modelos/*.onnx
modelos/ia/
ia_motor/
v19/entreno/
v19/pesos/
modelos/activo.json
v18/cache/
.venv/
__pycache__/
"""
# correos, IP de la casa, rutas con el nombre de usuario o a su OneDrive, llaves y tokens
MAL = re.compile(r"192\.168\.\d+\.\d+|C:[\\/]+Users[\\/]+\w+|/c/Users/\w+|OneDrive\W+Documentos|[\w.]+@(?!v\d)[\w-]+\.(?:com|mx|edu)\b|gh[pousr]_\w{20,}|AKIA\w{16}|sk-\w{20,}|BEGIN (?:RSA |EC )?PRIVATE", re.I)
def main():
    falta = [f for f in LISTA if not os.path.exists(os.path.join(A, f))]
    mal = []
    for f in LISTA:
        if f not in falta and f.endswith(('.py', '.md', '.txt', '.cmd', '.yaml', '.json', '.js', '.mjs', '.html', '.css', '.cpp', '.webmanifest')) and '/ort/' not in f and f != 'v19/publicar.py':
            for i, l in enumerate(open(os.path.join(A, f), encoding='utf-8'), 1):
                if MAL.search(l): mal.append(f'{f}:{i}: {l.strip()[:120]}')
    print('FALTAN:', falta or 'nada'); print('PRIVADO:', '\n  '.join([''] + mal) if mal else 'nada')
    if mal or (falta and '--parcial' not in sys.argv): sys.exit(1)
    for f in LISTA:
        if f in falta: continue
        d = os.path.join(B, f); os.makedirs(os.path.dirname(d), exist_ok=True); shutil.copy2(os.path.join(A, f), d)
    open(os.path.join(B, '.gitignore'), 'w', encoding='utf-8', newline='\n').write(IGNORA)
    quedan = {os.path.normcase(os.path.abspath(os.path.join(B, f))) for f in LISTA} | {os.path.normcase(os.path.join(B, x)) for x in ('.gitignore', '.gitattributes')}
    for r, ds, fs in os.walk(B):                      # lo que ya no está en la lista se quita: el repo es exactamente esta versión
        if '.git' in ds: ds.remove('.git')
        for f in fs:
            if os.path.normcase(os.path.join(r, f)) not in quedan: os.remove(os.path.join(r, f)); print('  se quita', os.path.relpath(os.path.join(r, f), B))
    n = [f for f in glob.glob(B + '/**/*', recursive=True) if os.path.isfile(f)]
    print('LISTO', B, len(n), 'archivos,', round(sum(map(os.path.getsize, n)) / 1e6, 1), 'MB')
if __name__ == '__main__': main()
