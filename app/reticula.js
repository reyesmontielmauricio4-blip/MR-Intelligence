// Retícula MR: la marca de cada objeto. Todo va en el borde o por fuera; por dentro no se dibuja nada para que la escena se vea completa.
// Entre más objetos hay, menos se dibuja en cada uno:
//   nivel 2 (hasta 8)   marco finísimo, muescas de mira, punta de rumbo y placa con número y certeza
//   nivel 1 (9 a 24)    esquinas y punta; placa solo en los grandes
//   nivel 0 (25 o más)  dos esquinas finas en diagonal; se ve la multitud, no las cajas
// c: canvas 2D · x, y, w, h en píxeles · k: escala de pantalla · o: { color, num, conf, dx, dy, mueve, fijo, edad (ms), nivel, atras }
export const nivelPara = (n, antes) => { const v = n > 24 ? 0 : n > 8 ? 1 : 2; return antes == null || v < antes ? v : n > (antes === 0 ? 20 : 6) ? antes : v; };      // con margen: no parpadea entre dos estilos
export function reticula(c, x, y, w, h, k, o) {
  const N = o.fijo ? 2 : o.nivel ?? 2, m = Math.min(w, h), chico = m < 26 * k, ent = Math.min(1, (o.edad ?? 999) / 260), e = 1 - (1 - ent) ** 3, ab = (1 - e) * Math.min(18 * k, m * .3);
  x -= ab; y -= ab; w += 2 * ab; h += 2 * ab;                                                         // al aparecer, las esquinas cierran sobre el objeto
  const q = Math.max(2 * k, Math.min(9 * k, m * .09)), L = Math.max(4 * k, Math.min(24 * k, m * [.19, .18, .2][N])), M = L * .62, g = (o.fijo ? 2.2 : chico ? 1.3 : !N ? 1.5 : N === 1 ? 1.5 : 1.7) * k, R = x + w, B = y + h, col = o.fijo ? "#ff4a52" : o.color, A = (.3 + .7 * e) * (o.atras ? .5 : 1) * (N ? 1 : .95);
  c.save(); c.lineJoin = "miter"; c.lineCap = "butt";
  // arriba-izquierda y abajo-derecha llevan corte a 45°; las otras dos son rectas y más cortas
  const esq = () => { c.beginPath(); c.moveTo(x, y + q + L); c.lineTo(x, y + q); c.lineTo(x + q, y); c.lineTo(x + q + L, y); c.moveTo(R, B - q - L); c.lineTo(R, B - q); c.lineTo(R - q, B); c.lineTo(R - q - L, B); if (N) { c.moveTo(R - M, y); c.lineTo(R, y); c.lineTo(R, y + M); c.moveTo(x + M, B); c.lineTo(x, B); c.lineTo(x, B - M); } };
  if (!chico && N === 2) {                                                                              // marco finísimo que une las esquinas
    c.strokeStyle = col; c.lineWidth = Math.max(1, .8 * k); c.globalAlpha = A * .28; c.beginPath(); c.moveTo(x + q + L, y); c.lineTo(R - M, y); c.moveTo(R, y + M); c.lineTo(R, B - q - L); c.moveTo(R - q - L, B); c.lineTo(x + M, B); c.moveTo(x, B - M); c.lineTo(x, y + q + L); c.stroke();
  }
  c.strokeStyle = "#0a0d10"; c.globalAlpha = A * .45; c.lineWidth = g + 1.5 * k; esq(); c.stroke(); c.globalAlpha = A; c.strokeStyle = col; c.lineWidth = g; esq(); c.stroke();
  if (!chico && N) {
    if (N === 2) { c.lineWidth = 1.2 * k; c.beginPath(); for (const [px, s] of [[x, -1], [R, 1]]) { c.moveTo(px + s * 2 * k, y + h / 2); c.lineTo(px + s * 6 * k, y + h / 2); } c.stroke(); }      // muescas de mira, por fuera
    if (o.mueve && !o.atras) {                                                                          // punta: hacia dónde va
      const n = Math.hypot(o.dx, o.dy) || 1, ux = o.dx / n, uy = o.dy / n, t = Math.min((w / 2) / Math.max(1e-3, Math.abs(ux)), (h / 2) / Math.max(1e-3, Math.abs(uy))), a = x + w / 2 + ux * (t + 5 * k), b = y + h / 2 + uy * (t + 5 * k), l = (N === 2 ? 7 : 5.5) * k, z = l * .6;
      c.fillStyle = col; c.beginPath(); c.moveTo(a + ux * l, b + uy * l); c.lineTo(a - uy * z, b + ux * z); c.lineTo(a + uy * z, b - ux * z); c.closePath(); c.fill();
    }
    if (o.num != null && !o.atras && w > (N === 2 ? 30 : 64) * k) {                                       // placa: número y qué tan seguro está
      const f = 10.5 * k, t = String(o.num).padStart(3, "0"); c.font = `600 ${f}px Saira, system-ui, sans-serif`; const W = c.measureText(t).width + 11 * k, H = 15 * k, X = x + q + k, Y = y - H - 3 * k > 0 ? y - H - 3 * k : B + 4 * k, z = 4 * k;
      c.fillStyle = "#0f1419"; c.globalAlpha = A * .76; c.beginPath(); c.moveTo(X + z, Y); c.lineTo(X + W, Y); c.lineTo(X + W, Y + H); c.lineTo(X, Y + H); c.lineTo(X, Y + z); c.closePath(); c.fill(); c.globalAlpha = A;
      c.fillStyle = "#f2f5f7"; c.textBaseline = "middle"; c.fillText(t, X + 6 * k, Y + H / 2); c.fillStyle = col; c.fillRect(X, Y + H - 1.6 * k, W * Math.max(.12, Math.min(1, o.conf || 0)), 1.6 * k); c.textBaseline = "alphabetic";
    }
  }
  c.restore();
}
// ¿a cuáles los tapa alguien que está más cerca? (más abajo en la imagen = más cerca). b: [{ x1, y1, x2, y2 }] -> [bool]
export function atras(b) {
  return b.map((a, i) => b.some((z, j) => { if (i === j || z.y2 <= a.y2) return false; const w = Math.min(a.x2, z.x2) - Math.max(a.x1, z.x1), h = Math.min(a.y2, z.y2) - Math.max(a.y1, z.y1); return w > 0 && h > 0 && w * h > .45 * (a.x2 - a.x1) * (a.y2 - a.y1); }));
}
