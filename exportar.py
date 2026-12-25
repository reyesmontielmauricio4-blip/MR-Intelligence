"""D-FINE entrenado -> ONNX -> TensorRT.  py -3 exportar.py PESOS NOMBRE ANCHOxALTO [ANCHOxALTO ...] [--sin-engine]
ONNX en 16 bits (mitad de peso). Salidas: logits (1, 300, clases) y cajas (1, 300, 4) en centro-tamaño de 0 a 1.
Antes de medir, convertir o publicar unos pesos recién entrenados:  py -3 exportar.py reparar ENTRENADO PARTIDA SALIDA"""
import os, sys
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, AQUI)
import torch, onnx
import dfine


def leer(pesos):
    e = torch.load(pesos, map_location="cpu", weights_only=True)
    return e["ema"]["module"] if "ema" in e else e.get("model", e)


def rotos(e):
    """Pesos con infinitos o NaN (las anclas llevan infinitos a propósito)."""
    return [k for k, v in e.items() if v.is_floating_point() and "anchors" not in k and not v.isfinite().all()]


def reparar(entrenados, partida, salida):
    """Regresa a unos pesos entrenados las estadísticas de normalización ("running_") del modelo de partida, en 32 bits.
    Al entrenar están congeladas, así que son las mismas; pero guardadas en 16 bits las que pasan de 65,504 se vuelven infinito y ese canal muere.
    Las de decoder.input_proj no se congelan (entrenar_dfine.py solo congela la red base y el codificador): si cambiaron se quedan las entrenadas,
    porque con las de partida lo que entra al decodificador saldría en otra escala."""
    e, b = leer(entrenados), {k: v.float() for k, v in leer(partida).items() if "running_" in k}
    assert b and b.keys() == {k for k in e if "running_" in k}, "el modelo de partida no es el mismo tipo de red"
    for k, v in b.items():
        a = e[k].float(); s = a.isfinite(); assert a.shape == v.shape, k
        if torch.allclose(a[s], v[s], rtol=2e-3, atol=1e-6): e[k] = v
        else: assert k.startswith("decoder.input_proj"), f"{k} cambió al entrenar: ese no es su modelo de partida"
    assert not rotos(e), f"siguen dañados: {rotos(e)[:5]}"
    torch.save(dict(ema=dict(module=e)), salida + ".tmp"); os.replace(salida + ".tmp", salida); return salida


def cargar(m, pesos):
    """Carga pesos. Si son de 80 clases y la red es de 81, "persona completa" arranca como copia de "persona"."""
    e, p = leer(pesos), m.state_dict()
    for k in [k for k in p if "score_head" in k or "denoising_class_embed" in k]:
        if k in e and e[k].shape[0] + 1 == p[k].shape[0]:
            fin = e[k][-1:] if "denoising" in k else e[k][:0]            # en esa tabla la última fila es "nada"
            e[k] = torch.cat([e[k][:80], e[k][:1], fin])
    e = {k: v for k, v in e.items() if k in p and v.shape == p[k].shape}; falta = [k for k in p if k not in e and not any(x in k for x in ("anchors", "valid_mask", "pos_embed"))]
    assert not falta, falta[:5]                                      # las anclas dependen del tamaño y se calculan solas
    assert not rotos(e), f"{pesos} trae infinitos o NaN en {rotos(e)[:3]}: pásalo antes por exportar.reparar()"
    m.load_state_dict(e, strict=False); return m


def desde(pesos, alto=None, ancho=None, letra="x"):
    """Arma la red con el número de clases que traen los pesos."""
    e = leer(pesos)
    return cargar(dfine.crear(letra, alto, ancho, e["decoder.enc_score_head.weight"].shape[0]), pesos)


def fundir(red):
    """Deja la red lista para 16 bits. Une la convolución y la normalización de cada entrada (input_proj) en una sola convolución; va en 32 bits y ANTES:
    hay varianzas de más de 65,504, el máximo de 16 bits, y deploy() no toca estas capas."""
    for q in (red.encoder.input_proj, red.decoder.input_proj):
        for i, p in enumerate(q):
            if isinstance(p, torch.nn.Sequential): q[i] = torch.nn.utils.fusion.fuse_conv_bn_eval(p.conv, p.norm)
    # en el modelo grande reg_scale viene como entero: en 16 bits la cuenta de las cajas se subía a 32 y la red se detenía por mezclar tipos
    red.decoder.reg_scale = torch.nn.Parameter(red.decoder.reg_scale.detach().float(), requires_grad=False)
    return red


class Salida(torch.nn.Module):
    def __init__(s, m): super().__init__(); s.m = m
    def forward(s, x): o = s.m(x); return o["pred_logits"], o["pred_boxes"]


def a_onnx(pesos, ruta, w, h, medio=True, letra="x"):
    """Devuelve la entrada de prueba y lo que la red contesta en 32 bits, para comparar con lo convertido."""
    m = desde(pesos, h, w, letra); d = "cuda" if medio and torch.cuda.is_available() else "cpu"; m = Salida(fundir(m.deploy())).to(d).eval(); x = torch.rand(1, 3, h, w, device=d)
    with torch.no_grad(): ref = [a.float().cpu() for a in m(x)]
    if medio:
        m, x = m.half(), x.half(); assert not rotos(m.state_dict()), f"no caben en 16 bits: {rotos(m.state_dict())[:5]}"
        for q in m.modules():                                     # las anclas y posiciones no son parámetros: también a 16 bits
            for k, v in list(vars(q).items()):
                if torch.is_tensor(v) and v.is_floating_point(): setattr(q, k, v.to(d).half())
    torch.onnx.export(m, x, ruta, input_names=["images"], output_names=["logits", "cajas"], opset_version=17, do_constant_folding=True, dynamo=False)
    import onnxslim
    g = onnxslim.slim(onnx.load(ruta)); onnx.save(g, ruta); return x.cpu(), ref


def a_engine(ruta, sale):
    import tensorrt as trt
    log = trt.Logger(trt.Logger.ERROR); b = trt.Builder(log); c = b.create_builder_config(); c.set_memory_pool_limit(trt.MemoryPoolType.WORKSPACE, 4 << 30); r = b.create_network(0); p = trt.OnnxParser(r, log)
    if not p.parse(open(ruta, "rb").read()): raise SystemExit("\n".join(str(p.get_error(i)) for i in range(p.num_errors)))
    e = b.build_serialized_network(r, c); assert e is not None, "TensorRT no pudo convertirlo"; open(sale + ".tmp", "wb").write(e); os.replace(sale + ".tmp", sale)


if __name__ == "__main__":
    if sys.argv[1] == "reparar": print("LISTO", reparar(*sys.argv[2:5])); sys.exit()
    A = [a for a in sys.argv[1:] if not a.startswith("--")]; pesos, nombre = A[:2]
    for t in A[2:]:
        w, h = map(int, t.split("x")); o = f"modelos/{nombre}_{w}x{h}.onnx"; a_onnx(pesos, o, w, h); print(o, os.path.getsize(o) >> 20, "MB", flush=True)
        if "--sin-engine" not in sys.argv: a_engine(o, o[:-5] + ".engine"); print(o[:-5] + ".engine", os.path.getsize(o[:-5] + ".engine") >> 20, "MB", flush=True)
