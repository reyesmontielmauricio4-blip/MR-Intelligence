"""Arma la carpeta que se sube a GitHub: SOLO lo de esta lista, y se niega si encuentra algo privado.
Uso: py -3 v18/publicar.py [carpeta]      (por defecto ~/Documents/MR-Intelligence)"""
import glob, hashlib, os, re, shutil, sys
A = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser('~/Documents/MR-Intelligence'))
LISTA = ['README.md', 'LICENSE', 'requirements.txt', 'requirements-nvidia.txt', 'instalar.cmd', 'iniciar.cmd', 'iniciar_celular.cmd', 'instalar_modelos.py', 'modelos_mr.py',
         'rastreador.py', 'seguidor_rapido.py', 'hud.py', 'clases.py', 'reid.py', 'noche.py', 'caras.py', 'camaras_red.py', 'agregar_camara.py',
         'app_celular.py', 'mr_desktop.py', 'mr_intelligence.py', 'mr_splash.py', 'ia_local.py', 'boveda.py', 'crear_apk.py', 'pruebas_app.py', 'pruebas_estres.py',
         'trackers/bytetrack_lock.yaml', 'trackers/botsort_mr.yaml', 'trackers/botsort_mr_reid.yaml',
         'app_datos/icono_mr.png', 'app_datos/icono_mr.ico', 'app_datos/logo_ojo.png', 'app_datos/logo_completo.png', 'app_datos/estilo_hud.json',
         *('pruebas/' + x for x in ('unitarias.py', 'banco_v18.py', 'banco_dibujo.py', 'banco_corredores.py', 'detrac.py', 'mot16.py', 'cruces.py')),
         *('v18/' + x for x in ('entrenar.py', 'medir.py', 'recortes_dron.py', 'etiquetar_resto.py', 'ver_errores.py', 'noche.py', 'mosaico.py', 'grafica.py', 'limpiar_modelo.py', 'publicar.py', 'v18_todo.cmd', 'evaluar.sh', 'evaluar2.sh', 'RESULTADOS.md')),
         'docs/resultados.png', 'modelos/mr_v18.pt']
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
modelos/activo.json
v18/cache/
.venv/
__pycache__/
"""
# correos, IP de la casa, rutas con el nombre de usuario, llaves y tokens
MAL = re.compile(r"192\.168\.\d+\.\d+|C:[\\/]+Users[\\/]+\w+|/c/Users/\w+|[\w.]+@(?!v\d)[\w-]+\.(?:com|mx|edu)\b|gh[pousr]_\w{20,}|AKIA\w{16}|sk-\w{20,}|BEGIN (?:RSA |EC )?PRIVATE", re.I)
def main():
    falta = [f for f in LISTA if not os.path.exists(os.path.join(A, f))]
    mal = []
    for f in LISTA:
        if f not in falta and f.endswith(('.py', '.md', '.txt', '.cmd', '.yaml', '.json')) and f != 'v18/publicar.py':
            for i, l in enumerate(open(os.path.join(A, f), encoding='utf-8'), 1):
                if MAL.search(l): mal.append(f'{f}:{i}: {l.strip()[:120]}')
    print('FALTAN:', falta or 'nada'); print('PRIVADO:', '\n  '.join([''] + mal) if mal else 'nada')
    if mal or (falta and '--parcial' not in sys.argv): sys.exit(1)
    for f in LISTA:
        if f in falta: continue
        d = os.path.join(B, f); os.makedirs(os.path.dirname(d), exist_ok=True); shutil.copy2(os.path.join(A, f), d)
    open(os.path.join(B, '.gitignore'), 'w', encoding='utf-8', newline='\n').write(IGNORA)
    m = os.path.join(B, 'modelos', 'mr_v18.pt')
    if os.path.exists(m):
        h = hashlib.sha256(open(m, 'rb').read()).hexdigest(); p = os.path.join(B, 'instalar_modelos.py'); s = open(p, encoding='utf-8').read()
        open(p, 'w', encoding='utf-8').write(re.sub(r'"mr_v18.pt": "\w*"', f'"mr_v18.pt": "{h}"', s))
    n = [f for f in glob.glob(B + '/**/*', recursive=True) if os.path.isfile(f)]
    print('LISTO', B, len(n), 'archivos,', round(sum(map(os.path.getsize, n)) / 1e6, 1), 'MB')
if __name__ == '__main__': main()
