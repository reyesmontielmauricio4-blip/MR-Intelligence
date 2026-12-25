"""Mundos 3D de MR v1.9: ciudades con tráfico y gente, vistas desde un dron, una cámara de vigilancia o la calle.
Todo es procedural (mallas propias) con texturas y cielos CC0 de Poly Haven. La respuesta sale exacta: una segunda imagen
pinta cada objeto de un color plano y de ahí se saca su caja VISIBLE, así que no hay errores de etiquetado.

  blender -b --factory-startup --python mundo.py -- fotos  SEMILLA N_ESCENAS FOTOS_POR_ESCENA CARPETA
  blender -b --factory-startup --python mundo.py -- video  SEMILLA dron|vigilancia|multitud CUADROS CARPETA
Salida: images/*.jpg + labels/*.txt (YOLO, clases de COCO) y, en video, gt.csv: cuadro,id,x1,y1,x2,y2,clase,visible"""
import glob, math, os, random, sys, time
import bpy, numpy as np
from mathutils import Matrix, Vector
AQUI = os.path.dirname(os.path.abspath(__file__)); TEX = os.path.join(AQUI, "tex")
W, H = 1280, 720
R = random.Random(0)
S = bpy.context.scene
OBJ = []            # cosas con etiqueta: dict(clase, partes, mover)
MAT = {}


# ---------- materiales (se hacen una vez y se reutilizan; el color cambia por objeto) ----------
def nodos(n):
    m = bpy.data.materials.new(n); m.use_nodes = True; t = m.node_tree; b = t.nodes["Principled BSDF"]
    return m, t, b


def textura(archivo, escala):
    k = ("t", archivo, escala)
    if k not in MAT:
        m, t, b = nodos(os.path.basename(archivo)); i = t.nodes.new("ShaderNodeTexImage"); i.image = bpy.data.images.load(archivo, check_existing=True)
        i.projection = "BOX"; i.projection_blend = 0.1
        c, p = t.nodes.new("ShaderNodeTexCoord"), t.nodes.new("ShaderNodeMapping"); p.inputs["Scale"].default_value = (1 / escala,) * 3
        t.links.new(c.outputs["Object"], p.inputs["Vector"]); t.links.new(p.outputs["Vector"], i.inputs["Vector"])
        a, x = t.nodes.new("ShaderNodeAttribute"), t.nodes.new("ShaderNodeMix"); a.attribute_type, a.attribute_name = "OBJECT", "tinte"
        x.data_type, x.blend_type = "RGBA", "MULTIPLY"; x.inputs["Factor"].default_value = 1
        t.links.new(i.outputs["Color"], x.inputs[6]); t.links.new(a.outputs["Color"], x.inputs[7]); t.links.new(x.outputs[2], b.inputs["Base Color"])
        b.inputs["Roughness"].default_value = 0.85; MAT[k] = m
    return MAT[k]


def liso(nombre, color=None, metal=0.0, rug=0.6, luz=0.0, barniz=0.0):
    """color None = lo pone cada objeto en su propiedad 'tinte'."""
    if nombre not in MAT:
        m, t, b = nodos(nombre)
        if color is None:
            a = t.nodes.new("ShaderNodeAttribute"); a.attribute_type, a.attribute_name = "OBJECT", "tinte"; t.links.new(a.outputs["Color"], b.inputs["Base Color"])
        else: b.inputs["Base Color"].default_value = (*color, 1)
        b.inputs["Metallic"].default_value, b.inputs["Roughness"].default_value = metal, rug
        b.inputs["Coat Weight"].default_value = barniz
        if luz: b.inputs["Emission Color"].default_value = (*color, 1); b.inputs["Emission Strength"].default_value = luz
        MAT[nombre] = m
    return MAT[nombre]


# ---------- mallas ----------
MALLA = {}
def malla(clave, hacer):
    if clave not in MALLA:
        v, f, mi, mats = hacer(); m = bpy.data.meshes.new(str(clave)); m.from_pydata(v, [], f)
        for x in mats: m.materials.append(x)
        m.polygons.foreach_set("material_index", mi)
        if any(p in str(clave) for p in ("copa", "cuerpo", "pierna", "brazo", "tronco")): m.polygons.foreach_set("use_smooth", [True] * len(f))
        m.update(); MALLA[clave] = m
    return MALLA[clave]


def caja(x0, x1, y0, y1, z0, z1):
    v = [(x, y, z) for z in (z0, z1) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    return v, [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]


class Hacer:
    def __init__(s): s.v, s.f, s.m, s.mats = [], [], [], []
    def mas(s, v, f, mat):
        if mat not in s.mats: s.mats.append(mat)
        n = len(s.v); s.v += v; s.f += [tuple(i + n for i in q) for q in f]; s.m += [s.mats.index(mat)] * len(f); return s
    def caja(s, *a, mat): return s.mas(*caja(*a), mat)
    def anillos(s, an, mat, tapas=True):
        """Une anillos de puntos (secciones) en una superficie: sirve para carrocerías, cuerpos y brazos."""
        n = len(an[0]); v = [p for a in an for p in a]; f = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(len(an) - 1) for j in range(n)]
        if tapas: f += [tuple(range(n))[::-1], tuple(range((len(an) - 1) * n, len(an) * n))]
        return s.mas(v, f, mat)
    def tubo(s, pts, mat, n=10):
        """pts = [(x, y, z, rx, ry)]: secciones ovaladas a lo alto."""
        return s.anillos([[(x + rx * math.cos(a), y + ry * math.sin(a), z) for a in (2 * math.pi * k / n for k in range(n))] for x, y, z, rx, ry in pts], mat)
    def rueda(s, x, y, r, an, mat, rin, n=16):
        c = lambda yy, rr: [(x + rr * math.cos(2 * math.pi * k / n), yy, r + rr * math.sin(2 * math.pi * k / n)) for k in range(n)]
        s.anillos([c(y - an / 2, r), c(y + an / 2, r)], mat); s.anillos([c(y - an / 2 - .01, r * .62), c(y + an / 2 + .01, r * .62)], rin); return s
    def sale(s): return s.v, s.f, s.m, s.mats


def seccion(x, w, z0, z1, r):
    """Sección de carrocería en x: rectángulo de ancho 2w con esquinas de arriba redondeadas."""
    return [(x, -w, z0), (x, w, z0), (x, w, z1 - r), (x, w - r * .3, z1 - r * .3), (x, w - r, z1), (x, -w + r, z1), (x, -w + r * .3, z1 - r * .3), (x, -w, z1 - r)]


AUTOS = {  # largo, ancho/2, alto; cabina: inicio parabrisas, inicio techo, fin techo, fin medallón (fracción del largo desde el frente), alto del cofre
    "sedan": (4.6, .90, 1.45, (.27, .42, .70, .88), .92), "compacto": (3.9, .86, 1.50, (.24, .40, .84, .98), .95), "suv": (4.7, .96, 1.75, (.25, .37, .88, .99), 1.08),
    "pickup": (5.4, .98, 1.82, (.27, .38, .58, .62), 1.10), "van": (5.2, 1.0, 2.05, (.12, .26, .97, .995), 1.15)}


def m_auto(t):
    L, w, h, (a, b, c, d), hc = AUTOS[t]; q = Hacer(); P, V, N, G = liso("pintura", None, .3, .3, barniz=1.0), liso("vidrio", (.015, .02, .025), 0, .08), liso("negro", (.02,) * 3, 0, .8), liso("rin", (.45,) * 3, .9, .35)
    x = lambda f: L / 2 - f * L
    q.anillos([seccion(x(f), w * k, .28 if 0 < f < 1 else .38, z, .12) for f, k, z in ((0, .84, hc * .72), (.03, .94, hc * .84), (a, 1, hc), (.5, 1, hc + .02), (d, 1, hc), (.97, .95, hc * .96), (1, .86, hc * .85))], P)
    z = hc - .03; q.anillos([seccion(x(a), w * .88, z, z + .05, .02), seccion(x(b), w * .80, z, h - .05, .10), seccion(x(c), w * .80, z, h - .05, .10), seccion(x(d), w * .86, z, z + .05, .02)], V)
    q.anillos([seccion(x(b + .01), w * .74, h - .06, h, .05), seccion(x((b + c) / 2), w * .76, h - .06, h + .015, .05), seccion(x(c - .01), w * .74, h - .06, h, .05)], P)
    for f in (b + .01, (b + c) / 2, c - .02):
        for s in (-1, 1): q.caja(x(f) - .04, x(f) + .04, s * w * .82 - .02, s * w * .82 + .02, z, h - .05, mat=P)
    if t == "pickup": q.caja(x(.97), x(.64), -w * .8, w * .8, hc - .02, hc + .025, mat=N)
    r = .33 if t in ("sedan", "compacto") else .39
    for f in (.19, .80):
        for s in (-1, 1): q.rueda(x(f), s * (w - .10), r, .24, N, G)
    for s in (-1, 1):
        q.caja(x(.0) - .02, x(.0) + .02, s * w * .62 - .17, s * w * .62 + .17, hc * .56, hc * .70, mat=liso("faro", (1, .95, .8), 0, .3, 3)); q.caja(x(1) - .02, x(1) + .02, s * w * .66 - .14, s * w * .66 + .14, hc * .62, hc * .80, mat=liso("cala", (.8, .02, .02), 0, .3, 1.5))
        q.caja(x(a + .06) - .07, x(a + .06) + .07, s * (w + .10) - .08, s * (w + .10) + .08, hc + .02, hc + .16, mat=P)
    return q.sale()


def m_bus():
    q = Hacer(); L, w, h = 11.5, 1.27, 3.1; P, V, N, G = liso("pintura", None, .3, .3, barniz=1.0), liso("vidrio", (.015, .02, .025), 0, .08), liso("negro", (.02,) * 3, 0, .8), liso("rin", (.45,) * 3, .9, .35)
    q.anillos([seccion(x, w * k, .35, z, .22) for x, k, z in ((L / 2, .95, h - .1), (L / 2 - .15, 1, h), (-L / 2 + .1, 1, h), (-L / 2, .96, h - .1))], P)
    for s in (-1, 1): q.caja(-L / 2 + .5, L / 2 - .6, s * (w + .005) - .01, s * (w + .005) + .01, 1.35, 2.45, mat=V)
    q.caja(L / 2 - .01, L / 2 + .02, -w * .88, w * .88, 1.15, 2.65, mat=V); q.caja(-L / 2 - .02, -L / 2 + .01, -w * .75, w * .75, 1.6, 2.5, mat=V)
    q.caja(-1.5, 1.5, -.7, .7, h, h + .22, mat=liso("gris", (.55,) * 3, 0, .6)); q.caja(-4.4, -3.2, -.6, .6, h, h + .18, mat=liso("gris", (.55,) * 3, 0, .6))
    for x in (3.6, -3.0):
        for s in (-1, 1): q.rueda(x, s * (w - .16), .5, .3, N, G)
    return q.sale()


def m_camion():
    q = Hacer(); P, V, N, G, B = liso("pintura", None, .3, .3, barniz=1.0), liso("vidrio", (.015, .02, .025), 0, .08), liso("negro", (.02,) * 3, 0, .8), liso("rin", (.45,) * 3, .9, .35), liso("cajon", None, 0, .55)
    q.anillos([seccion(x, 1.08 * k, .5, z, .15) for x, k, z in ((3.7, .95, 1.7), (3.55, 1, 2.0), (3.1, 1, 2.5), (2.0, 1, 2.55))], P); q.caja(3.2, 3.62, -.95, .95, 1.6, 2.3, mat=V)
    q.caja(-3.7, 1.85, -1.2, 1.2, .95, 3.25, mat=B); q.caja(-3.7, 3.3, -.5, .5, .5, .95, mat=N)
    for x in (2.8, -2.2, -3.0):
        for s in (-1, 1): q.rueda(x, s * .98, .48, .28, N, G)
    return q.sale()


def m_moto(bici=False):
    q = Hacer(); N, P, G = liso("negro", (.02,) * 3, 0, .8), liso("pintura", None, .3, .3, barniz=1.0), liso("rin", (.45,) * 3, .9, .35); r, a = (.34, .05) if bici else (.31, .13)
    for x in (.62 if not bici else .52, -.62 if not bici else -.52): q.rueda(x, 0, r, a, N, G)
    if bici: q.caja(-.45, .4, -.02, .02, .5, .58, mat=P); q.caja(.36, .42, -.02, .02, .35, 1.0, mat=P); q.caja(.30, .42, -.28, .28, .98, 1.02, mat=N); q.caja(-.35, -.1, -.08, .08, .88, .94, mat=N); q.caja(-.25, -.20, -.02, .02, .35, .9, mat=P)
    else: q.anillos([seccion(x, w, z0, z1, .05) for x, w, z0, z1 in ((.45, .10, .55, .85), (.15, .17, .30, .98), (-.15, .15, .30, .82), (-.75, .11, .60, .84))], P); q.caja(.36, .48, -.36, .36, 1.0, 1.05, mat=N); q.caja(.52, .62, -.05, .05, .3, 1.0, mat=G)
    return q.sale()


def m_cuerpo(t):
    """Persona sin brazos ni piernas (se mueven aparte). t = (falda, pelo largo, gorra, mochila)."""
    q = Hacer(); ropa, piel, pelo = liso("ropa", None, 0, .9), liso("piel_%d" % t[4], ((.72, .47, .34), (.42, .25, .16), (.86, .64, .52), (.20, .11, .07))[t[4]], 0, .6), liso("pelo_%d" % t[5], ((.02, .015, .01), (.12, .06, .03), (.35, .22, .10), (.3, .3, .3))[t[5]], 0, .9)
    q.tubo([(0, 0, .84, .11, .15), (0, 0, .95, .13, .175), (0, 0, 1.10, .12, .155), (0, 0, 1.32, .135, .20), (0, 0, 1.44, .10, .19), (0, 0, 1.50, .06, .08)], ropa, 12)
    if t[0]: q.tubo([(0, 0, .52, .20, .24), (0, 0, .96, .12, .17)], ropa, 12)
    q.tubo([(0, 0, 1.47, .055, .055), (.01, 0, 1.56, .055, .055)], piel, 8); q.tubo([(.01, 0, 1.54, .05, .045), (.015, 0, 1.59, .085, .07), (.01, 0, 1.67, .10, .08), (0, 0, 1.74, .08, .065), (0, 0, 1.77, .03, .03)], piel, 10)
    q.tubo([(-.03, 0, 1.40 if t[1] else 1.62, .07, .08), (-.025, 0, 1.66, .095, .088), (-.01, 0, 1.75, .09, .078), (0, 0, 1.79, .04, .04)], pelo, 10)
    if t[2]: q.tubo([(0, 0, 1.71, .11, .09), (0, 0, 1.80, .07, .06)], ropa, 10); q.caja(.08, .20, -.06, .06, 1.71, 1.725, mat=ropa)
    if t[3]: q.caja(-.30, -.12, -.15, .15, 1.0, 1.45, mat=liso("mochila", (.05, .06, .10), 0, .8))
    return q.sale()


def m_pierna(): return Hacer().tubo([(.03, 0, -.86, .11, .045), (.02, 0, -.80, .10, .045), (0, 0, -.77, .05, .05), (0, 0, -.42, .065, .06), (0, 0, 0, .09, .085)], liso("pantalon", None, 0, .9), 8).sale()
def m_brazo(p): return Hacer().tubo([(.02, 0, -.58, .035, .03), (0, 0, -.50, .035, .035), (0, 0, -.28, .045, .042)], liso("piel_%d" % p, (.7, .5, .4), 0, .6), 7).tubo([(0, 0, -.30, .05, .048), (0, 0, .03, .06, .055)], liso("ropa", None, 0, .9), 7).sale()


def poner(m, sitio=(0, 0, 0), giro=0, tinte=(1, 1, 1), padre=None, esc=1):
    o = bpy.data.objects.new(m.name, m); S.collection.objects.link(o); o["tinte"] = [float(c) for c in tinte]
    o.location, o.rotation_euler, o.scale = sitio, (0, 0, giro), (esc,) * 3 if not hasattr(esc, "__len__") else esc; o.parent = padre; o.color = (0, 0, 0, 1)
    return o


COL_AUTO = [(.75, .75, .75), (.9, .9, .9), (.02, .02, .025), (.10, .11, .12), (.35, .36, .38), (.45, .02, .02), (.03, .07, .25), (.12, .2, .32), (.05, .14, .07), (.5, .42, .3), (.6, .3, .02), (.7, .55, .03)]
def ropa_al_azar(): h = R.random(); return tuple(R.uniform(.01, .10) for _ in "abc") if h < .35 else tuple([R.uniform(.4, .85)] * 3) if h < .55 else tuple(R.uniform(.02, .6) ** 1.4 for _ in "abc")


def persona(x, y, giro, vel, sentado=False, base=None, z=0):
    k = (R.random() < .12 and not sentado, R.random() < .4, R.random() < .12, R.random() < .2, R.choices(range(4), (5, 2, 3, 2))[0], R.choices(range(4), (6, 3, 1, 1))[0])
    e = R.uniform(.88, 1.08) if R.random() > .08 else R.uniform(.55, .75); c, p = ropa_al_azar(), ropa_al_azar()
    b = base or bpy.data.objects.new("persona", None)
    if base is None: S.collection.objects.link(b); b.location, b.rotation_euler, b.scale = (x, y, z), (0, 0, giro), (e, e, e)
    t = poner(malla(("cuerpo", k), lambda: m_cuerpo(k)), tinte=c, padre=b); L = []
    for s in (-1, 1):
        L.append(poner(malla("pierna", m_pierna), (0, s * .09, .88), tinte=p, padre=b)); L.append(poner(malla(("brazo", k[4]), lambda: m_brazo(k[4])), (0, s * .235, 1.42), tinte=c, padre=b))
    if sentado:
        t.location = (-.18, 0, -.02); t.rotation_euler = (0, .25, 0)
        for i, q in enumerate(L): q.location.x -= .12 if i % 2 == 0 else -.05; q.rotation_euler = (0, -1.25 if i % 2 == 0 else -.95, 0)
    f0 = R.uniform(0, 6.28); amp = min(.6, .42 * abs(vel) / 1.3)

    def mover(tm):
        if sentado or not vel: return
        b.location = (x + math.cos(giro) * vel * tm, y + math.sin(giro) * vel * tm, z + .015 * abs(math.sin(f0 + tm * 5.2)))
        for i, q in enumerate(L): q.rotation_euler = (0, amp * math.sin(f0 + tm * 5.2 * max(.7, abs(vel) / 1.3)) * (1 if i in (0, 3) else -1), 0)
    OBJ.append(dict(clase=0, partes=[t] + L, mover=mover, pos=lambda: b.matrix_world.translation, vel=vel))


def vehiculo(tipo, x, y, giro, vel):
    if tipo in ("moto", "bici"):
        b = bpy.data.objects.new("dos", None); S.collection.objects.link(b); m = poner(malla(tipo, lambda: m_moto(tipo == "bici")), tinte=R.choice(COL_AUTO), padre=b); b.location, b.rotation_euler = (x, y, 0), (0, 0, giro); cl = 3 if tipo == "moto" else 1
        if vel or R.random() < .1:
            r = bpy.data.objects.new("jinete", None); S.collection.objects.link(r); r.parent = b; r.location = (-.05, 0, -.02 if tipo == "moto" else .06); persona(0, 0, 0, vel, True, r)
        o = b; partes = [m]
    else:
        f = {"bus": m_bus, "camion": m_camion}.get(tipo, lambda: m_auto(tipo)); cl = {"bus": 5, "camion": 7, "pickup": 2, "van": 2}.get(tipo, 2)
        c = R.choice(COL_AUTO); o = poner(malla(tipo, f), (x, y, 0), giro, c if tipo != "bus" else R.choice([(.6, .05, .04), (.05, .25, .5), (.7, .7, .7), (.1, .4, .15), (.75, .5, .05)]), esc=R.uniform(.95, 1.06)); partes = [o]
    if vel:
        def mover(tm): o.location = (x + math.cos(giro) * vel * tm, y + math.sin(giro) * vel * tm, 0)
    else: mover = lambda tm: None
    OBJ.append(dict(clase=cl, partes=partes, mover=mover, pos=lambda: o.matrix_world.translation, vel=vel))


def arbol(x, y):
    h = R.uniform(2.2, 4.5); t = Hacer().tubo([(0, 0, 0, .16, .16), (0, 0, h, .09, .09)], liso("tronco", (.12, .08, .05), 0, .95), 7)
    m = malla(("tronco", round(h)), lambda: t.sale()); poner(m, (x, y, 0))
    def copa():
        import bmesh
        b = bmesh.new(); bmesh.ops.create_icosphere(b, subdivisions=4, radius=1); r = random.Random(k)
        for v in b.verts: v.co *= 1 + r.uniform(-.10, .10) + .15 * math.sin(5 * v.co.x + k) * math.cos(4 * v.co.y) + .08 * math.sin(11 * v.co.z + k) * math.sin(9 * v.co.x)
        v = [tuple(q.co) for q in b.verts]; f = [tuple(q.index for q in p.verts) for p in b.faces]; b.free(); return v, f, [0] * len(f), [liso("hoja", None, 0, .9)]
    for _ in range(R.randint(2, 5)):
        k = R.randint(0, 7); s = R.uniform(.9, 2.0); g = R.uniform(.05, .16); poner(malla(("copa", k), copa), (x + R.uniform(-.9, .9), y + R.uniform(-.9, .9), h + R.uniform(0, 1.6)), R.uniform(0, 6), (g * R.uniform(.4, 1.0), g, g * .3), esc=(s, s, s * R.uniform(.7, 1)))


def suelo(x0, x1, y0, y1, z, mat, tinte=(1, 1, 1), alto=0):
    q = Hacer().caja(x0, x1, y0, y1, z - .02 - alto, z, mat=mat); v, f, mi, ms = q.sale(); m = bpy.data.meshes.new("suelo"); m.from_pydata(v, [], f); [m.materials.append(a) for a in ms]; m.update(); return poner(m, tinte=tinte)


def edificio(x0, x1, y0, y1, casa):
    h = R.uniform(3.2, 7) if casa else R.choice([R.uniform(8, 16), R.uniform(12, 38)]); g = R.uniform(.45, 1); t = (g, g * R.uniform(.85, 1), g * R.uniform(.7, 1)); o = suelo(x0, x1, y0, y1, h, textura(R.choice(T["muro"]), R.uniform(2.5, 4)), t, h)
    suelo(x0 + .25, x1 - .25, y0 + .25, y1 - .25, h + .04, textura(R.choice(T["techo"]), 4), (g, g, g)); q = Hacer(); v = liso("ventana_l", (1, .75, .4), 0, .3, 2.5) if NOCHE else liso("vidrio", (.015, .02, .025), 0, .08); vn = liso("vidrio", (.015, .02, .025), 0, .08); p = 3.1; n = max(1, int(h / p))
    for i in range(n):
        z = i * p + 1.0
        for a, b, c, eje in ((x0, x1, y0 - .02, 0), (x0, x1, y1 + .02, 0), (y0, y1, x0 - .02, 1), (y0, y1, x1 + .02, 1)):
            k = a + 1
            while k < b - 1.6:
                mt = v if R.random() < .35 else vn
                if eje == 0: q.caja(k, k + 1.4, c - .03, c + .03, z, z + 1.5, mat=mt)
                else: q.caja(c - .03, c + .03, k, k + 1.4, z, z + 1.5, mat=mt)
                k += 2.7
    vv, f, mi, ms = q.sale()
    if vv: m = bpy.data.meshes.new("ventanas"); m.from_pydata(vv, [], f); [m.materials.append(a) for a in ms]; m.polygons.foreach_set("material_index", mi); m.update(); poner(m)
    if not casa and R.random() < .8:
        for _ in range(R.randint(1, 4)): a, b = R.uniform(x0 + 1, x1 - 3), R.uniform(y0 + 1, y1 - 3); suelo(a, a + R.uniform(1, 2.2), b, b + R.uniform(1, 2.2), h + R.uniform(.8, 1.8), liso("gris", (.55,) * 3, 0, .6), alto=1.5)


T = {k: sorted(glob.glob(f"{TEX}/{k}_*.jpg")) for k in ("asfalto", "pasto", "banqueta", "techo", "muro", "tierra")}
CIELOS = sorted(glob.glob(f"{TEX}/cielo_*.hdr")); DE_NOCHE = ("moonless", "dikhololo", "satara"); NOCHE = False


def limpiar():
    OBJ.clear()
    for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)
    for m in list(bpy.data.meshes):
        if m.users == 0 and m not in MALLA.values(): bpy.data.meshes.remove(m)
    for l in list(bpy.data.lights): bpy.data.lights.remove(l)


def luz(hora):
    global NOCHE
    NOCHE = hora == "noche"; w = S.world or bpy.data.worlds.new("w"); S.world = w; w.use_nodes = True; t = w.node_tree; t.nodes.clear()
    e, b, o, m, c = (t.nodes.new("ShaderNode" + n) for n in ("TexEnvironment", "Background", "OutputWorld", "Mapping", "TexCoord")); l = [x for x in CIELOS if any(n in x for n in DE_NOCHE) == NOCHE]
    e.image = bpy.data.images.load(R.choice(l), check_existing=True); m.inputs["Rotation"].default_value = (0, 0, R.uniform(0, 6.28))
    for a, z in ((c.outputs["Generated"], m.inputs["Vector"]), (m.outputs[0], e.inputs[0]), (e.outputs[0], b.inputs[0]), (b.outputs[0], o.inputs[0])): t.links.new(a, z)
    b.inputs[1].default_value = R.uniform(.3, .9) if NOCHE else R.uniform(.8, 1.4)
    s = bpy.data.objects.new("sol", bpy.data.lights.new("sol", "SUN")); S.collection.objects.link(s); s.data.angle = .01 if R.random() < .7 else .15
    s.data.energy = R.uniform(.02, .08) if NOCHE else {"dia": R.uniform(3, 6), "tarde": R.uniform(2, 4), "nublado": R.uniform(.2, .8)}[hora]; s.data.color = (1, .72, .45) if hora == "tarde" else (.6, .7, 1) if NOCHE else (1, .96, .9)
    s.rotation_euler = (math.radians(R.uniform(65, 80) if hora == "tarde" else R.uniform(10, 50)), 0, R.uniform(0, 6.28)); S.view_settings.exposure = R.uniform(1.3, 2.6) if NOCHE else R.uniform(.3, 1.3)


def ciudad(tipo, hora):
    """3x3 manzanas. Calles cada B metros en x y en y; el origen queda al centro de una calle."""
    limpiar(); luz(hora); B, C, K = R.choice([52, 64, 78]), R.choice([4.2, 7.0, 7.4]), R.choice([2.5, 3.5, 4.5]); lim = 1.5 * B; asf, ban = textura(R.choice(T["asfalto"]), 5), textura(R.choice(T["banqueta"]), 2.5); g = R.uniform(.8, 1.9)
    suelo(-lim - 300, lim + 300, -lim - 300, lim + 300, -.05, textura(R.choice(T["pasto"] + T["tierra"]), 7), (.8, .8, .8)); suelo(-lim - C, lim + C, -lim - C, lim + C, 0, asf, (g, g, g)); bl = liso("raya", (.8, .8, .78), 0, .7); am = liso("raya_a", (.75, .5, .05), 0, .7); q = Hacer()
    ejes = [(-1.5 + i) * B for i in range(4)]
    for e in ejes:
        k = -lim
        while k < lim:
            if min(abs(k + 1.5 - a) for a in ejes) > C + 1:
                q.caja(k, k + 3, e - .07, e + .07, .0, .012, mat=am); q.caja(e - .07, e + .07, k, k + 3, .0, .012, mat=am)
                if C > 5:
                    for s in (-1, 1): q.caja(k, k + 2, e + s * C / 2 - .06, e + s * C / 2 + .06, .0, .012, mat=bl); q.caja(e + s * C / 2 - .06, e + s * C / 2 + .06, k, k + 2, .0, .012, mat=bl)
            k += 6
        for f in ejes:
            for s in (-1, 1):
                for j in range(int(-C / .9), int(C / .9)): q.caja(e + s * (C + 1.2) - 1, e + s * (C + 1.2) + 1, f + j * .9, f + j * .9 + .45, 0, .013, mat=bl)
    v, f, mi, ms = q.sale(); m = bpy.data.meshes.new("rayas"); m.from_pydata(v, [], f); [m.materials.append(a) for a in ms]; m.polygons.foreach_set("material_index", mi); m.update(); poner(m)
    plazas = []
    for i in range(3):
        for j in range(3):
            x0, x1, y0, y1 = ejes[i] + C, ejes[i + 1] - C, ejes[j] + C, ejes[j + 1] - C; suelo(x0, x1, y0, y1, .14, ban, (.9, .9, .9), .14); a, b, c, d = x0 + K, x1 - K, y0 + K, y1 - K; u = R.random()
            if u < (.75 if tipo == "multitud" else .2) or (i == j == 1 and tipo == "multitud"): plazas.append((x0, x1, y0, y1)); [arbol(R.uniform(a, b), R.uniform(c, d)) for _ in range(R.randint(2, 7))]
            elif u < .35: suelo(a, b, c, d, .16, textura(R.choice(T["pasto"]), 5), (.6, .9, .5)); [arbol(R.uniform(a, b), R.uniform(c, d)) for _ in range(R.randint(6, 16))]
            elif u < .48:                                  # estacionamiento
                suelo(a, b, c, d, .15, asf, (g * .9,) * 3)
                for fila in np.arange(c + 3, d - 3, 8.5):
                    for col in np.arange(a + 1.5, b - 1.5, 2.75):
                        if R.random() < .6: vehiculo(R.choices(["sedan", "compacto", "suv", "pickup", "van"], (5, 4, 4, 2, 1))[0], col, fila, R.choice([1, -1]) * math.pi / 2 + R.gauss(0, .03), 0)
            else:
                casa = R.random() < .4; n = R.randint(3, 5) if casa else R.randint(1, 3); an, la = (b - a) / n, (d - c)
                for k in range(n):
                    for y in ((c, c + la * .42), (c + la * .56, d)) if casa or R.random() < .5 else ((c, d),): z = R.uniform(.3, 2) if casa else 0; edificio(a + k * an + z, a + (k + 1) * an - z, y[0] + z, y[1] - z, casa)
            for _ in range(R.randint(0, 6)): s = R.choice([(R.uniform(x0, x1), y0 + 1), (R.uniform(x0, x1), y1 - 1), (x0 + 1, R.uniform(y0, y1)), (x1 - 1, R.uniform(y0, y1))]); arbol(*s)
            if NOCHE:
                for x, y in ((x0 + .6, y0 + .6), (x1 - .6, y1 - .6), ((x0 + x1) / 2, y0 + .6)):
                    poner(malla("poste", lambda: Hacer().tubo([(0, 0, 0, .09, .09), (0, 0, 6.5, .05, .05)], liso("gris", (.55,) * 3, 0, .6), 6).tubo([(0, 0, 6.4, .3, .3), (0, 0, 6.55, .25, .25)], liso("foco", (1, .8, .5), 0, .3, 30), 8).sale()), (x, y, .1)); l = bpy.data.objects.new("l", bpy.data.lights.new("l", "SPOT")); S.collection.objects.link(l); l.location = (x, y, 6.3); l.data.energy, l.data.color, l.data.spot_size, l.data.spot_blend = R.uniform(900, 2200), (1, .78, .5), 2.5, .5
    dens = {"dron": R.uniform(.25, 1), "vigilancia": R.uniform(.4, 1), "multitud": R.uniform(.05, .3)}[tipo]; carriles = [.5] if C < 5 else [.25, .75]
    for e in ejes:
        for sentido in (1, -1):
            for eje in (0, 1):
                parado = R.random() < .3
                for ca in carriles:
                    s = -lim - 15; v = 0 if parado and ca > .3 else R.uniform(4, 13)
                    while s < lim + 15:
                        t = R.choices(["sedan", "compacto", "suv", "pickup", "van", "bus", "camion", "moto", "bici"], (22, 16, 18, 7, 6, 4, 5, 13, 5))[0]; lar = {"bus": 12, "camion": 8, "moto": 2.2, "bici": 2}.get(t, 5); s += lar / 2 + (1.2 if not v else 2.5) + R.expovariate(1 / (3 if not v else 14)) / dens
                        lat = -sentido * C * ca + R.gauss(0, .15); x, y, gi = (s * sentido, e + lat, 0 if sentido > 0 else math.pi) if eje == 0 else (e - lat, s * sentido, math.pi / 2 * sentido)
                        cruza = min(abs((x if eje == 0 else y) - a) for a in ejes)
                        if v or cruza > C + lar / 2: vehiculo(t, x, y, gi + R.gauss(0, .015), v if t != "bici" else min(v, 5))
                        s += lar / 2
    def libre(n, zona, vmax):
        for _ in range(n):
            x0, x1, y0, y1 = zona; gi = R.uniform(0, 6.28); persona(R.uniform(x0, x1), R.uniform(y0, y1), gi, 0 if R.random() < .25 else R.uniform(.7, vmax), z=.14)
    for i in range(3):
        for j in range(3):
            x0, x1, y0, y1 = ejes[i] + C, ejes[i + 1] - C, ejes[j] + C, ejes[j + 1] - C; n = {"dron": R.randint(3, 14), "vigilancia": R.randint(5, 16), "multitud": R.randint(15, 30)}[tipo]
            for _ in range(n):                              # por la banqueta, en grupos
                la = R.randint(0, 3); u = R.uniform(0, 1); o = R.uniform(.5, K - .4); gi = R.choice([0, math.pi]); p = [(x0 + u * (x1 - x0), y0 + o, 0), (x0 + u * (x1 - x0), y1 - o, 0), (x0 + o, y0 + u * (y1 - y0), math.pi / 2), (x1 - o, y0 + u * (y1 - y0), math.pi / 2)][la]; v = R.uniform(.8, 1.7) if R.random() > .15 else 0
                for h in range(R.choices([1, 2, 3], (6, 3, 1))[0]): persona(p[0] + h * R.uniform(-.7, .7), p[1] + h * R.uniform(.4, .7), p[2] + gi, v, z=.14)
    for z in plazas: libre(R.randint(25, 70) if tipo == "multitud" else R.randint(4, 14), z, 1.8)
    for e in ejes:
        for _ in range(R.randint(1, 5)): f = R.choice(ejes); persona(e + C + 1.2 + R.uniform(-.8, .8), f + R.uniform(-C, C), R.choice([1, -1]) * math.pi / 2, R.uniform(.9, 1.6))
    return ejes, C, plazas


# ---------- cámara ----------
def camara(fov):
    c = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); S.collection.objects.link(c); S.camera = c; c.data.sensor_width = 36; c.data.angle = math.radians(fov); c.data.clip_end = 900; return c


def mirar(c, p, q, giro=0):
    d = Vector(q) - Vector(p); c.matrix_world = Matrix.Translation(p) @ d.to_track_quat("-Z", "Y").to_matrix().to_4x4() @ Matrix.Rotation(giro, 4, "Z")


def preparar():
    r = S.render; r.resolution_x, r.resolution_y, r.resolution_percentage = W, H, 100; r.image_settings.file_format = "JPEG"; r.image_settings.quality = 92; r.use_persistent_data = True
    S.render.engine = os.environ.get("MOTOR", "BLENDER_EEVEE"); S.view_settings.view_transform = "AgX"; S.render.dither_intensity = 0
    if S.render.engine == "CYCLES": S.cycles.samples = 12; S.cycles.use_denoising = True; S.cycles.device = "CPU"
    else: S.eevee.taa_render_samples = 16; S.eevee.use_raytracing = False; S.eevee.shadow_ray_count = 1; S.eevee.shadow_step_count = 4


LIN = [((k / 255 + .055) / 1.055) ** 2.4 if k > 10 else k / 255 / 12.92 for k in range(256)]
def respuesta(tmp):
    """Pinta cada objeto de un color plano, sin luces ni suavizado, y mide su caja visible. -> {i: (x1, y1, x2, y2, pixeles)}"""
    r, sh, vt, ex = S.render, S.display.shading, S.view_settings.view_transform, S.view_settings.exposure; eng = r.engine
    for i, o in enumerate(OBJ):
        c = (LIN[((i + 1) % 25) * 10 + 5], LIN[((i + 1) // 25 % 25) * 10 + 5], LIN[((i + 1) // 625) * 10 + 5], 1)
        for p in o["partes"]: p.color = c
    r.engine = "BLENDER_WORKBENCH"; sh.light, sh.color_type, S.display.render_aa = "FLAT", "OBJECT", "OFF"; sh.show_object_outline = sh.show_shadows = sh.show_cavity = sh.show_specular_highlight = False; sh.background_type = "VIEWPORT"; sh.background_color = (0, 0, 0)
    S.view_settings.view_transform, S.view_settings.exposure = "Standard", 0; r.image_settings.file_format = "PNG"; r.filepath = tmp; bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(tmp); im.colorspace_settings.name = "Non-Color"; a = np.empty(W * H * 4, np.float32); im.pixels.foreach_get(a); bpy.data.images.remove(im); a = np.rint(a.reshape(H, W, 4)[::-1, :, :3] * 255).astype(int)
    r.engine, S.view_settings.view_transform, S.view_settings.exposure = eng, vt, ex; r.image_settings.file_format = "JPEG"
    val = (a.sum(2) > 0); ids = np.where(val, (a[..., 0] // 10) + 25 * (a[..., 1] // 10) + 625 * (a[..., 2] // 10) - 1, -1); sal = {}
    ys, xs = np.nonzero(ids >= 0); k = ids[ys, xs]
    if len(k):
        n = np.bincount(k); z = lambda f, q, ini: (lambda b: (f.at(b, k, q), b)[1])(np.full(len(n), ini)); x0, x1, y0, y1 = z(np.minimum, xs, 9999), z(np.maximum, xs, -1), z(np.minimum, ys, 9999), z(np.maximum, ys, -1)
        sal = {i: (x0[i], y0[i], x1[i] + 1, y1[i] + 1, n[i]) for i in np.flatnonzero(n) if i < len(OBJ)}
    return sal


VERT = {}
def proyecta(partes, M):
    p = []
    for o in partes:
        k = o.data.name
        if k not in VERT: v = np.empty(len(o.data.vertices) * 3, np.float32); o.data.vertices.foreach_get("co", v); v = np.c_[v.reshape(-1, 3), np.ones(len(v) // 3)]; VERT[k] = v[:: max(1, len(v) // 150)]
        p.append(VERT[k] @ np.array(M @ o.matrix_world).T)
    p = np.concatenate(p)
    if (p[:, 3] < .3).any(): return None
    x, y = (p[:, 0] / p[:, 3] + 1) * W / 2, (1 - p[:, 1] / p[:, 3]) * H / 2
    return max(0, x.min()), max(0, y.min()), min(W, x.max()), min(H, y.max())


def cuadro(cam, ruta, tmp):
    """Dibuja un cuadro y devuelve [(i, clase, caja, visible)]. visible = qué tanto de su caja completa se alcanza a ver."""
    bpy.context.view_layer.update(); S.render.filepath = ruta; bpy.ops.render.render(write_still=True); r = respuesta(tmp); dg = bpy.context.evaluated_depsgraph_get(); M = cam.calc_matrix_camera(dg, x=W, y=H) @ cam.matrix_world.inverted(); sal = []
    for i, (x0, y0, x1, y1, n) in r.items():
        q = proyecta(OBJ[i]["partes"], M); tot = max(1, (q[2] - q[0]) * (q[3] - q[1])) if q else (x1 - x0) * (y1 - y0); sal.append((i, OBJ[i]["clase"], (x0, y0, x1, y1), min(1.0, n / tot / (.42 if OBJ[i]["clase"] == 0 else .6)), q or (x0, y0, x1, y1)))
    return sal


def a_la_vista(cam):
    """Objetos cuyo centro cae en la imagen y que un rayo desde la cámara alcanza (no tapados por un edificio o un árbol)."""
    bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get(); M = cam.calc_matrix_camera(dg, x=W, y=H) @ cam.matrix_world.inverted(); p = cam.matrix_world.translation; n = 0
    for o in OBJ:
        q = o["pos"]() + Vector((0, 0, .9)); v = M @ q.to_4d()
        if v.w <= .5 or abs(v.x / v.w) > .95 or abs(v.y / v.w) > .95: continue
        d = q - p; ok, h, *_ = S.ray_cast(dg, p + d.normalized() * .4, d.normalized(), distance=max(.1, d.length - 2.5)); n += not ok
        if n >= 12: break
    return n


def toma(tipo, ejes, C, plazas):
    """Trayectoria de la cámara: devuelve f(t) -> (posición, a dónde mira, giro) y el ángulo de visión."""
    a = [R.uniform(0, 6.28) for _ in range(6)]; e1, e2 = R.choice(ejes[1:3]), R.choice(ejes[1:3])
    if tipo == "dron":
        h = R.choice([R.uniform(9, 20), R.uniform(18, 45), R.uniform(40, 75)]); inc = math.radians(R.choice([R.uniform(28, 50), R.uniform(45, 75), 89])); an, w, av, vib = R.uniform(0, 6.28), R.uniform(-.18, .18), R.uniform(-7, 7), R.choice([.01, .03, .10]); o = R.choice([q["pos"]() for q in OBJ if abs(q["pos"]().x) < 1.2 * 64 and abs(q["pos"]().y) < 1.2 * 64] or [Vector((e1, e2, 0))]); x0, y0 = o.x + R.uniform(-5, 5), o.y + R.uniform(-5, 5)
        def f(t):
            g = an + w * t; d = h / math.tan(inc); q = (x0 + av * t * math.cos(an), y0 + av * t * math.sin(an), 1); z = h * (1 + .15 * math.sin(.5 * t + a[0])); n = [R.gauss(0, vib) for _ in range(3)]
            return (q[0] - d * math.cos(g), q[1] - d * math.sin(g), z), (q[0] + n[0], q[1] + n[1], q[2] + n[2]), .05 * math.sin(.9 * t + a[1])
        return f, R.uniform(55, 84)
    if tipo == "vigilancia":
        h = R.uniform(4, 9); s, u = R.choice([-1, 1]), R.choice([-1, 1]); p = (e1 + s * (C + .8), e2 + u * (C + .8), h); d = R.uniform(14, 32); q = (e1 - s * d * R.uniform(.2, 1), e2 - u * d * R.uniform(.2, 1), 0); return (lambda t: (p, q, 0)), R.uniform(60, 95)
    z = R.choice(plazas) if plazas else (e1 - 10, e1 + 10, e2 - 10, e2 + 10); x, y = R.uniform(z[0] + 3, z[1] - 3), R.uniform(z[2] + 3, z[3] - 3); g, w, v, h = R.uniform(0, 6.28), R.uniform(-.15, .15), R.choice([0, R.uniform(.5, 1.6)]), R.choice([R.uniform(1.6, 2.3), R.uniform(3, 6)])
    def f(t): k = g + w * t; p = (x + v * t * math.cos(g), y + v * t * math.sin(g), h + .03 * math.sin(6 * t)); return p, (p[0] + 12 * math.cos(k), p[1] + 12 * math.sin(k), 1.2 + .03 * math.sin(5 * t + 1)), .01 * math.sin(2 * t)
    return f, R.uniform(55, 80)


def main():
    a = sys.argv[sys.argv.index("--") + 1:]; modo, sem = a[0], int(a[1]); preparar(); t0 = time.time(); hora = lambda: R.choices(["dia", "tarde", "nublado", "noche"], (4, 2, 3, 3))[0]
    if modo == "fotos":
        ne, nf, D = int(a[2]), int(a[3]), a[4]; [os.makedirs(f"{D}/{x}", exist_ok=True) for x in ("images", "labels")]; tot = 0
        for e in range(ne):
            R.seed(sem * 1000 + e); tipo = R.choices(["dron", "vigilancia", "multitud"], (6, 2, 2))[0]; ho = hora(); E = ciudad(tipo, ho); cam = camara(70); t1 = time.time()
            k = -1
            for _ in range(nf * 3):
                if k + 1 >= nf: break
                t = R.uniform(0, 4); [o["mover"](t) for o in OBJ]; bpy.context.view_layer.update(); f, fov = toma(tipo, *E); cam.data.angle = math.radians(fov); mirar(cam, *f(t))
                if a_la_vista(cam) < 4: continue
                k += 1; n = f"{tipo}_{ho}_{sem * 1000 + e:06d}_{k:02d}"; r = cuadro(cam, f"{D}/images/{n}.jpg", f"{D}/_id{sem}.png")
                L = [f"{c} {(x0 + x1) / 2 / W:.6f} {(y0 + y1) / 2 / H:.6f} {(x1 - x0) / W:.6f} {(y1 - y0) / H:.6f}" for i, c, (x0, y0, x1, y1), v, _q in r if v > .22 and x1 - x0 >= 4 and y1 - y0 >= 6]
                L += [f"80 {(a + d) / 2 / W:.6f} {(b + e) / 2 / H:.6f} {(d - a) / W:.6f} {(e - b) / H:.6f}" for i, c, _c, v, (a, b, d, e) in r if c == 0 and v > .12 and d - a >= 4 and e - b >= 6]
                open(f"{D}/labels/{n}.txt", "w").write("\n".join(L)); tot += 1
            print(f"MUNDO {e + 1}/{ne} {tipo} {ho} {len(OBJ)} objetos · {(time.time() - t1) / nf:.2f} s/foto · total {tot} en {time.time() - t0:.0f} s", flush=True)
    else:
        tipo, n, D = a[2], int(a[3]), a[4]; os.makedirs(f"{D}/img1", exist_ok=True); R.seed(sem); E = ciudad(tipo, hora() if len(a) < 6 else a[5]); cam = camara(70)
        for _ in range(12):
            f, fov = toma(tipo, *E); cam.data.angle = math.radians(fov); z = []
            for t in (0, n / 50, n / 25): [o["mover"](t) for o in OBJ]; mirar(cam, *f(t)); z.append(a_la_vista(cam))
            if min(z) >= 6: break
        g = open(f"{D}/gt.csv", "w")
        for k in range(n):
            t = k / 25; [o["mover"](t) for o in OBJ]; mirar(cam, *f(t))
            for i, c, (x0, y0, x1, y1), v, (a_, b_, c_, d_) in cuadro(cam, f"{D}/img1/{k + 1:06d}.jpg", f"{D}/_id.png"): g.write(f"{k},{i},{x0},{y0},{x1},{y1},{c},{v:.2f},{1 if OBJ[i]['vel'] else 0},{a_:.0f},{b_:.0f},{c_:.0f},{d_:.0f}\n")
        g.close(); print(f"VIDEO {tipo} {n} cuadros {len(OBJ)} objetos {time.time() - t0:.0f} s", flush=True)


main()
