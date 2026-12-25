"""Catálogo de repos de GitHub útiles para MR (detección, seguimiento, dron, móvil, IA local). Solo lee datos públicos.
Sale en v19/repos.json: nombre, estrellas, lenguaje, licencia, última actualización, tamaño y descripción."""
import json, time, urllib.parse, urllib.request
Q = ["yolo in:name,topics stars:>40", "object-detection in:topics stars:>120", "multi-object-tracking in:topics stars:>5", "object-tracking in:topics stars:>40",
     "yolo26", "yolo onnx stars:>15", "yolo tensorrt stars:>20", "visdrone", "drone detection stars:>8", "crowd counting stars:>20", "rt-detr OR d-fine OR deim OR rf-detr stars:>5",
     "yolo ios OR coreml stars:>8", "yolo webgpu OR onnxruntime-web stars:>3", "small object detection stars:>20", "person re-identification stars:>40", "synthetic data drone OR aerial stars:>5"]
r = {}
for q in Q:
    for p in range(1, 11):
        u = "https://api.github.com/search/repositories?" + urllib.parse.urlencode({"q": q, "sort": "stars", "per_page": 100, "page": p})
        for intento in range(4):
            try:
                d = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "repo-catalog", "Accept": "application/vnd.github+json"}), timeout=40).read()); break
            except urllib.error.HTTPError as e:
                if e.code == 422: d = {"items": []}; break
                time.sleep(35); d = None
            except OSError:
                time.sleep(10); d = None
        if not d or not d["items"]: break
        for x in d["items"]:
            r[x["full_name"]] = dict(n=x["full_name"], s=x["stargazers_count"], l=x["language"], lic=(x["license"] or {}).get("spdx_id"), act=x["pushed_at"][:10], mb=round(x["size"] / 1024), d=(x["description"] or "")[:170], q=q)
        time.sleep(6.5)
        if len(d["items"]) < 100: break
    print(len(r), q, flush=True)
    json.dump(sorted(r.values(), key=lambda x: -x["s"]), open("repos.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
print("LISTO", len(r))
