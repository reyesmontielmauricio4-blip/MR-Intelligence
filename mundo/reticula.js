// Retícula MR: la marca de cada objeto. Dos esquinas finas en diagonal, siempre igual haya una persona o cien (pedido de Mau, 25 dic 2026).
// Si está muy cerca lleva las cuatro, para que se entienda el cuadro. No lleva flecha, marco ni número. El objeto fijado va en rojo. Por dentro de la caja no se dibuja nada.
// c: canvas 2D · x, y, w, h en píxeles · k: escala de pantalla · o: { color, num (null = sin número), fijo, edad (ms), atras }
// Es el mismo diseño de reticula.py: se cambian juntos.
export function reticula(c, x, y, w, h, k, o) {
  const m = Math.min(w, h), ent = Math.min(1, (o.edad ?? 999) / 260), e = 1 - (1 - ent) ** 3, ab = (1 - e) * Math.min(18 * k, m * .3);
  x -= ab; y -= ab; w += 2 * ab; h += 2 * ab;                                                         // al aparecer, las esquinas cierran sobre el objeto
  const q = Math.max(2 * k, Math.min(9 * k, m * .09)), L = Math.max(4 * k, Math.min(24 * k, m * .19)), M = L * .62, g = (o.fijo ? 2.2 : m < 26 * k ? 1.3 : 1.5) * k, R = x + w, B = y + h, col = o.fijo ? "#ff4a52" : o.color, A = (.3 + .7 * e) * (o.atras ? .5 : 1) * c.globalAlpha;
  c.save(); c.lineJoin = "miter"; c.lineCap = "butt";
  c.beginPath(); c.moveTo(x, y + q + L); c.lineTo(x, y + q); c.lineTo(x + q, y); c.lineTo(x + q + L, y); c.moveTo(R, B - q - L); c.lineTo(R, B - q); c.lineTo(R - q, B); c.lineTo(R - q - L, B);
  if (o.fijo || m > 120 * k) { c.moveTo(R - M, y); c.lineTo(R, y); c.lineTo(R, y + M); c.moveTo(x + M, B); c.lineTo(x, B); c.lineTo(x, B - M); }
  c.strokeStyle = "#0a0d10"; c.globalAlpha = A * .45; c.lineWidth = g + 1.5 * k; c.stroke(); c.globalAlpha = A; c.strokeStyle = col; c.lineWidth = g; c.stroke();
  if (o.num != null && !o.atras && w > 30 * k) {                                                        // número, solo si se pide en Ajustes
    const f = 10.5 * k, t = String(o.num).padStart(3, "0"); c.font = `600 ${f}px Saira, system-ui, sans-serif`; const W = c.measureText(t).width + 11 * k, H = 15 * k, X = x + q + k, Y = y - H - 3 * k > 0 ? y - H - 3 * k : B + 4 * k, z = 4 * k;
    c.fillStyle = "#0f1419"; c.globalAlpha = A * .76; c.beginPath(); c.moveTo(X + z, Y); c.lineTo(X + W, Y); c.lineTo(X + W, Y + H); c.lineTo(X, Y + H); c.lineTo(X, Y + z); c.closePath(); c.fill(); c.globalAlpha = A;
    c.fillStyle = "#f2f5f7"; c.textBaseline = "middle"; c.fillText(t, X + 6 * k, Y + H / 2); c.textBaseline = "alphabetic";
  }
  c.restore();
}
// ¿a cuáles los tapa alguien que está más cerca? (más abajo en la imagen = más cerca). b: [{ x1, y1, x2, y2 }] -> [bool]
export function atras(b) {
  return b.map((a, i) => b.some((z, j) => { if (i === j || z.y2 <= a.y2) return false; const w = Math.min(a.x2, z.x2) - Math.max(a.x1, z.x1), h = Math.min(a.y2, z.y2) - Math.max(a.y1, z.y1); return w > 0 && h > 0 && w * h > .45 * (a.x2 - a.x1) * (a.y2 - a.y1); }));
}
