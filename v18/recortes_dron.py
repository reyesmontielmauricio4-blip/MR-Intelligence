"""VisDrone en recortes de 832 px a la escala con la que se usa (lado largo 1536).
Por qué: v1.7 y v1.7b achicaban la foto entera a ~832 px; un peatón de 12 px quedaba en 6 px con su etiqueta puesta y el
modelo aprendía a marcar manchas. En recortes el objeto conserva su tamaño real. Escribe datasets_mr/v18/visdrone."""
import glob, os
from concurrent.futures import ProcessPoolExecutor
import cv2, numpy as np
D = os.environ.get('MR_DATOS', os.path.expanduser('~/Documents/datasets_mr').replace(chr(92), '/')); O = D + '/v18/visdrone'; T = 832
def cortes(n):
    if n <= T * 1.08: return [0]
    k = int(np.ceil((n - T) / (T * 0.88))) + 1
    return [round(i * (n - T) / (k - 1)) for i in range(k)]
def una(f):
    cv2.setNumThreads(1)
    im = cv2.imread(f); H, W = im.shape[:2]; s = min(1.25, 1536 / max(H, W))
    im = cv2.resize(im, (round(W * s), round(H * s)), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR); H, W = im.shape[:2]
    nom = os.path.basename(f)[:-4]; l = open(f.replace('/images/', '/labels/')[:-4] + '.txt').read().split('\n')
    a = np.array([[float(v) for v in x.split()] for x in l if x.strip()]).reshape(-1, 5); n = 0
    c = np.c_[(a[:, 1] - a[:, 3] / 2) * W, (a[:, 2] - a[:, 4] / 2) * H, (a[:, 1] + a[:, 3] / 2) * W, (a[:, 2] + a[:, 4] / 2) * H]
    for y in cortes(H):
        for x in cortes(W):
            r = im[y:y + T if len(cortes(H)) > 1 else H, x:x + T if len(cortes(W)) > 1 else W]; h, w = r.shape[:2]
            b = np.c_[np.clip(c[:, 0::2] - x, 0, w), np.clip(c[:, 1::2] - y, 0, h)][:, [0, 2, 1, 3]]
            t = b[:, 2:] - b[:, :2]; vis = t.prod(1) / np.maximum((c[:, 2:] - c[:, :2]).prod(1), 1e-6)
            ok = (vis >= 0.4) & (t.min(1) >= 3) & (t.max(1) >= 7); mal = ~ok & (vis > 0.05)
            r = r.copy(); m = np.zeros((h, w), bool)
            for q in b[mal].astype(int):                 # lo que ya no se distingue se tapa: ni objeto ni fondo
                if (q[2] - q[0]) * (q[3] - q[1]) < 0.02 * w * h: m[q[1]:q[3] + 1, q[0]:q[2] + 1] = True
            for q in b[ok].astype(int): m[q[1]:q[3] + 1, q[0]:q[2] + 1] = False      # sin tapar a los que sí cuentan
            r[m] = 114
            if ok.sum() < 2: continue
            cv2.imwrite(f'{O}/images/{nom}_{x}_{y}.jpg', r, [cv2.IMWRITE_JPEG_QUALITY, 92])
            open(f'{O}/labels/{nom}_{x}_{y}.txt', 'w').write('\n'.join(
                f'{int(k)} {(q[0] + q[2]) / 2 / w:.6f} {(q[1] + q[3]) / 2 / h:.6f} {(q[2] - q[0]) / w:.6f} {(q[3] - q[1]) / h:.6f}' for k, q in zip(a[ok, 0], b[ok])))
            n += 1
    return n
if __name__ == '__main__':
    os.makedirs(O + '/images', exist_ok=True); os.makedirs(O + '/labels', exist_ok=True)
    fs = [f.replace('\\', '/') for f in sorted(glob.glob(D + '/v17/visdrone/images/*.jpg'))]
    with ProcessPoolExecutor(3) as e: print(len(fs), 'fotos ->', sum(e.map(una, fs, chunksize=40)), 'recortes')
