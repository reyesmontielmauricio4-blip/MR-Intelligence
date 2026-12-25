"""Texturas, cielos (HDRI) y modelos CC0 de Poly Haven para los mundos 3D de dron."""
import json, os, sys, urllib.request, random
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tex")
g = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "mr-mundos"}), timeout=60).read()
A = json.loads(g("https://api.polyhaven.com/assets?type=all")); print(len(A), "recursos")
def lista(t, cat, n):
    r = [(k, v) for k, v in A.items() if v["type"] == t and all(c in v["categories"] + v.get("tags", []) for c in cat)]
    return [k for k, v in sorted(r, key=lambda x: -x[1].get("download_count", 0))[:n]]
hd = lista(0, ["outdoor", "midday"], 4) + lista(0, ["outdoor", "sunrise-sunset"], 3) + lista(0, ["outdoor", "night"], 3) + lista(0, ["outdoor", "overcast"], 3)
tx = {"asfalto": lista(1, ["asphalt"], 5), "pasto": lista(1, ["terrain", "grass"], 4), "banqueta": lista(1, ["floor", "concrete"], 4) + lista(1, ["cobblestone"], 2), "techo": lista(1, ["roofing"], 5), "muro": lista(1, ["wall", "brick"], 4) + lista(1, ["wall", "plaster-concrete"], 4), "tierra": lista(1, ["terrain", "dirt"], 3)}
print(hd, tx)
def baja(u, r):
    if not os.path.exists(r): open(r, "wb").write(g(u))
for k in dict.fromkeys(hd):
    f = json.loads(g(f"https://api.polyhaven.com/files/{k}")); baja(f["hdri"]["1k"]["hdr"]["url"], f"{D}/cielo_{k}.hdr")
for n, l in tx.items():
    for k in l:
        f = json.loads(g(f"https://api.polyhaven.com/files/{k}")); c = f.get("Diffuse") or f.get("diffuse") or f.get("Color")
        if c: baja(c["1k"]["jpg"]["url"], f"{D}/{n}_{k}.jpg")
print([k for k, v in A.items() if v["type"] == 2 and any(w in " ".join(v["categories"] + v.get("tags", []) + [k]).lower() for w in ("car", "vehicle", "tree", "truck"))][:60])
print(len(os.listdir(D)), "archivos")
