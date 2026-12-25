"""D-FINE entrenado -> ONNX -> TensorRT.  py -3 exportar.py PESOS NOMBRE ANCHOxALTO [ANCHOxALTO ...] [--sin-engine]
ONNX en 16 bits (mitad de peso). Salidas: logits (1, 300, 80) y cajas (1, 300, 4) en centro-tamaño de 0 a 1."""
import os, sys
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, AQUI)
import torch, onnx
import dfine


def leer(pesos):
    e = torch.load(pesos, map_location="cpu", weights_only=True)
    return e["ema"]["module"] if "ema" in e else e.get("model", e)


def cargar(m, pesos):
    """Carga pesos. Si son de 80 clases y la red es de 81, "persona completa" arranca como copia de "persona"."""
    e, p = leer(pesos), m.state_dict()
    for k in [k for k in p if "score_head" in k or "denoising_class_embed" in k]:
        if k in e and e[k].shape[0] + 1 == p[k].shape[0]:
            fin = e[k][-1:] if "denoising" in k else e[k][:0]            # en esa tabla la última fila es "nada"
            e[k] = torch.cat([e[k][:80], e[k][:1], fin])
    e = {k: v for k, v in e.items() if k in p and v.shape == p[k].shape}; falta = [k for k in p if k not in e and not any(x in k for x in ("anchors", "valid_mask", "pos_embed"))]
    assert not falta, falta[:5]                                      # las anclas dependen del tamaño y se calculan solas
    m.load_state_dict(e, strict=False); return m


def desde(pesos, alto=None, ancho=None, letra="x"):
    """Arma la red con el número de clases que traen los pesos."""
    e = leer(pesos)
    return cargar(dfine.crear(letra, alto, ancho, e["decoder.enc_score_head.weight"].shape[0]), pesos)


class Salida(torch.nn.Module):
    def __init__(s, m): super().__init__(); s.m = m
    def forward(s, x): o = s.m(x); return o["pred_logits"], o["pred_boxes"]


def a_onnx(pesos, ruta, w, h, medio=True, letra="x"):
    m = desde(pesos, h, w, letra); d = "cuda" if medio else "cpu"; m = Salida(m.deploy()).to(d).eval(); x = torch.rand(1, 3, h, w, device=d)
    if medio: m, x = m.half(), x.half()
    if medio:
        for q in m.modules():                                     # las anclas y posiciones no son parámetros: también a 16 bits
            for k, v in list(vars(q).items()):
                if torch.is_tensor(v) and v.is_floating_point(): setattr(q, k, v.to(d).half())
    with torch.no_grad(): ref = [a.float().cpu() for a in m(x)]
    torch.onnx.export(m, x, ruta, input_names=["images"], output_names=["logits", "cajas"], opset_version=17, do_constant_folding=True, dynamo=False)
    import onnxslim
    g = onnxslim.slim(onnx.load(ruta)); onnx.save(g, ruta); return x.cpu(), ref


def a_engine(ruta, sale):
    import tensorrt as trt
    log = trt.Logger(trt.Logger.ERROR); b = trt.Builder(log); c = b.create_builder_config(); c.set_memory_pool_limit(trt.MemoryPoolType.WORKSPACE, 4 << 30); r = b.create_network(0); p = trt.OnnxParser(r, log)
    if not p.parse(open(ruta, "rb").read()): raise SystemExit("\n".join(str(p.get_error(i)) for i in range(p.num_errors)))
    e = b.build_serialized_network(r, c); assert e is not None, "TensorRT no pudo convertirlo"; open(sale + ".tmp", "wb").write(e); os.replace(sale + ".tmp", sale)


if __name__ == "__main__":
    A = [a for a in sys.argv[1:] if not a.startswith("--")]; pesos, nombre = A[:2]
    for t in A[2:]:
        w, h = map(int, t.split("x")); o = f"modelos/{nombre}_{w}x{h}.onnx"; a_onnx(pesos, o, w, h); print(o, os.path.getsize(o) >> 20, "MB", flush=True)
        if "--sin-engine" not in sys.argv: a_engine(o, o[:-5] + ".engine"); print(o[:-5] + ".engine", os.path.getsize(o[:-5] + ".engine") >> 20, "MB", flush=True)
