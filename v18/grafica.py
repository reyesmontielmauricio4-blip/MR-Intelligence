"""Gráfica del README: precisión de los tres modelos con las fotos que nadie usó para elegir (v18/resultados.txt, [resto])."""
import re
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
M = [('yolo11m.pt', 'YOLO11m (de fábrica)', '#257de0'), ('modelos/mr_v17.pt', 'MR v1.7', '#f47230'), ('modelos/mr_v18.pt', 'MR v1.8', '#00b894')]
v = {}
for l in open('v18/resultados.txt', encoding='utf-8'):
    x = re.search(r'>> (\S+) \[resto\] \| general ([\d.]+) · persona ([\d.]+) .*DRON mAP50 ([\d.]+)', l)
    if x: v[x[1]] = [float(x[i]) for i in (2, 3, 4)]
plt.rcParams['font.family'] = ['Segoe UI', 'DejaVu Sans']
fig, ax = plt.subplots(figsize=(8.8, 4.2), dpi=160); an = 0.24
for j, (k, nom, col) in enumerate(M):
    for i, y in enumerate(v[k]):
        x = i + (j - 1) * (an + 0.02) - an / 2
        ax.add_patch(FancyBboxPatch((x, -0.03), an, y + 0.03, boxstyle='round,pad=0,rounding_size=0.014', mutation_aspect=0.55, lw=0, fc=col, zorder=2))
        ax.text(x + an / 2, y + 0.012, f'{y:.3f}', ha='center', va='bottom', fontsize=10, color='#191919', fontweight='bold' if j == 2 else 'normal')
    ax.plot([], [], 's', ms=9, color=col, label=nom)
ax.set_xlim(-0.55, 2.55); ax.set_ylim(0, 0.76); ax.set_xticks(range(3), ['General\n(80 tipos de objeto)', 'Personas', 'Tomas de dron'], fontsize=11, color='#191919')
ax.set_yticks([0, .2, .4, .6]); ax.tick_params(length=0, axis='both'); ax.tick_params(axis='y', labelcolor='#666666', labelsize=9)
ax.grid(axis='y', color='#e6e6e6', lw=0.8, zorder=0); ax.set_axisbelow(True)
for s in ax.spines.values(): s.set_visible(False)
ax.legend(loc='upper left', ncol=3, frameon=False, fontsize=10, borderaxespad=0, handletextpad=0.3, labelcolor='#191919')
fig.text(0.012, 0.96, 'Precisión de detección (más alto es mejor)', fontsize=13, fontweight='bold', color='#191919', va='top')
fig.text(0.012, 0.015, 'General y Personas: mAP50-95 en COCO val a 640 px. Dron: mAP50 en VisDrone val a 1280 px. Fotos no usadas para entrenar ni para elegir la v1.8.', fontsize=8, color='#666666')
fig.subplots_adjust(left=0.055, right=0.99, top=0.87, bottom=0.2); fig.savefig('docs/resultados.png', facecolor='white')
