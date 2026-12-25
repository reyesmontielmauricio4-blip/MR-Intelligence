"""La caja que de verdad VE el usuario en la app de PC (no la del motor): la IA va atrasada unos cuadros y la app proyecta y
suaviza. Mide cuánto se despega del objeto y cuánto tiembla, con distintos ajustes, sin GPU ni ventana.
Uso: py -3 pruebas/banco_dibujo.py cache            (usa las detecciones guardadas por banco_v18.py grabar)
Lo que da el motor se guarda en {cache}_motor.pkl y se rehace solo si cambió algo: el código, el núcleo, las variables MR_* o las detecciones.
Cada línea termina con la huella del motor, sin contar las detecciones: dos modelos solo se comparan si la tienen igual.
Salida por ajuste: hitbox = IoU medio de lo dibujado; floja = % con IoU < 0.6; despegue p90 = % del tamaño; temblor p90 en px."""
import os, pickle, sys
CACHE_N = os.environ.setdefault('MR_CACHE_DIBUJO', sys.argv[1]); sys.argv = ['x', 'medir']
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
import numpy as np
import banco_v18 as B

CADA, RETRASO = 2, 2                    # la IA analiza 1 de cada 2 cuadros y su resultado llega 2 cuadros después


def motor_seq(a):
    conj, f, s = a
    import cv2, torch, banco_corredores as C
    cv2.setNumThreads(1); torch.set_num_threads(1)
    fps, n, cuadro, gt, fams = getattr(B, f)(s); z = np.load(f'{B.CACHE}/{CACHE_N}_{conj}.npz')
    import mr_desktop as D
    m = C.motor(fps, None, {i: z[f'{s}/{i}'] for i in range(n)}); r, cam = {}, []
    o = type('T', (), {'motor': m})(); o._res = None
    for i in range(n):
        im = cuadro(i)
        if i - RETRASO in r: o._res = (i - RETRASO, r[i - RETRASO])
        cam.append(D.Trabajador._medir_camara(o, im, i))
        if i % CADA == 0: m.modelo.clave = i; r[i] = m.procesar(im, i / fps, dibujar=False)[1]
    return conj, fams, n, r, [gt(i)[:3] for i in range(n)], cam


def del_motor(p, tareas):
    """(resultados del motor para estas detecciones, huella del motor). Los guardados solo valen si son del mismo motor y las mismas detecciones:
    si no, se compararían dos seguidores y no dos modelos."""
    codigo = ('mr_desktop.py', 'pruebas/banco_dibujo.py'); con = B.huella(*codigo, *(f'{B.CACHE}/{CACHE_N}_{c}.npz' for c in sorted({t[0] for t in tareas}))); d = None
    if os.path.exists(p):
        with open(p, 'rb') as a: d = pickle.load(a)
    if not isinstance(d, dict) or d['con'] != con:            # los de antes eran una lista, sin huella
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(int(os.environ.get('MR_PROC', '3'))) as e: d = dict(con=con, sec=list(e.map(motor_seq, tareas)))
        with open(p + '.tmp', 'wb') as a: pickle.dump(d, a)
        os.replace(p + '.tmp', p)
    return d['sec'], B.huella(*codigo)


def probar(sec, D, **k):
    for a, v in k.items(): setattr(D, a, v)
    ius, des, tem = [], [], []
    for _, fams, n, r, g, cam in sec:
        o = type('T', (), {})(); o._res = None; prev = {}
        for i in range(n):
            if i - RETRASO in r: o._res = (i - RETRASO, r[i - RETRASO])
            if D.CAMARA_APP: D.Trabajador._mover_camara(o, i, cam[i])
            info = D.Trabajador._proyectar(o, i)
            if info is None: continue
            h = np.array([x['caja'] for x in info['objetivos'] if x['familia'] in fams]).reshape(-1, 4); c = np.asarray(g[i][1]).reshape(-1, 4)
            if not len(h) or not len(c): continue
            u = B.iou(c, h)
            for j, q in enumerate(u.argmax(1)):
                if u[j, q] < 0.3: continue
                e = h[q] - c[j]; lado = max(c[j][2:] - c[j][:2]); ius.append(u[j, q]); des.append(np.abs(e).max() / lado * 100)
                a = [v for v in prev.get(g[i][0][j], []) if v[0] >= i - 2] + [(i, e)]
                if len(a) == 3: tem.append(np.abs(a[2][1] - 2 * a[1][1] + a[0][1]).max())
                prev[g[i][0][j]] = a
    ius = np.array(ius)
    return f'hitbox {ius.mean():.3f} · floja {100 * (ius < .6).mean():.1f} % · despegue p90 {np.percentile(des, 90):.1f} % · temblor p90 {np.percentile(tem, 90):.2f} px'


if __name__ == '__main__':
    t = [(c, f.__name__, s) for c in ('camaras', 'personas', 'dron') for f, s in B.secuencias(c)]; p = f'{B.CACHE}/{CACHE_N}_motor.pkl'
    sec, con = del_motor(p, t)
    import mr_desktop as D
    antes = dict(CAMARA_APP=False, INERCIA_CAJA=True, ACEL_CAJA=0.45, SEGUIR_CAJA=0.12, DESPEGUE_CAJA=0.015, ALFA_CAJA=0.5, BETA_CAJA=0.2)
    ahora = {k: getattr(D, k) for k in antes}
    for nom, k in (('app antes de la 1.8', antes), ('app 1.8', ahora)):
        for c in ('camaras', 'personas', 'dron'):
            t = f'>> {CACHE_N} {c:8s} {nom:20s} ' + probar([x for x in sec if x[0] == c], D, **k) + f' · motor {con}'; print(t, flush=True)
            open(os.path.join(B.AQUI, 'v18', 'banco.txt'), 'a', encoding='utf-8').write(t + chr(10))
