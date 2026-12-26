// El software de MR dentro de la página: detector, seguidor y cajas, corriendo en este mismo aparato. Lo usan el globo, los videos y las cámaras propias.
// Hay una sola IA para toda la página: quien sale de su vista deja de llamarla.
import { reticula } from './reticula.js';
const iOS = /iP(hone|ad|od)/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
export const CLASE = { 0: ['persona', 'personas'], 1: ['bici', 'bicis'], 2: ['coche', 'coches'], 3: ['moto', 'motos'], 4: ['avión', 'aviones'], 5: ['autobús', 'autobuses'], 6: ['tren', 'trenes'], 7: ['camión', 'camiones'], 8: ['barco', 'barcos'], 14: ['ave', 'aves'], 15: ['gato', 'gatos'], 16: ['perro', 'perros'], 17: ['caballo', 'caballos'], 18: ['oveja', 'ovejas'], 19: ['vaca', 'vacas'], 21: ['oso', 'osos'] };
export const AZUL = '#5cc4ff', AMARILLO = '#ffc53d';      // los de movil/app/mr.js: azul personas y animales, amarillo vehículos
export const IA = { w: null, lista: null, turno: 0, alLlegar: null, nace: new Map() };

function apaga() { IA.lista = null; IA.equipo = ''; IA.w?.terminate(); IA.alLlegar?.(null); IA.alLlegar = null; }
export function prendeIA() {
  return IA.lista ??= new Promise((si, no) => {
    const w = IA.w = new Worker('../app/ia.js', { type: 'module' }), falla = () => no(new Error('La IA no abrió en este navegador')); w.onerror = falla;
    // si se cae ya abierta se apaga, y la próxima vez se abre otra
    w.onmessage = ({ data: m }) => { if (m.t === 'lista') { IA.equipo = m.equipo; si(); } else if (m.t === 'falla') { falla(); if (IA.w === w && IA.equipo) apaga(); } else if (m.t === 'cajas' || m.t === 'libre') { if (m.id !== IA.turno) return; const f = IA.alLlegar; IA.alLlegar = null; f?.(m.t === 'cajas' ? m : null); } };
    w.postMessage({ t: 'inicio', modelo: 'rapido', forzar: iOS || new URLSearchParams(location.search).has('cpu') ? 'cpu' : null });
  }).catch(e => { apaga(); throw e; });
}
// Un cuadro -> { W, H, o, ms } o null. `o` trae 10 números por objeto: x1 y1 x2 y2 id conf clase idx vx vy. El turno descarta lo que llegue tarde de otra cámara.
// foto: imagen suelta, sin nada antes; se olvidan las pistas y se mira también por pedazos para hallar lo chico.
export function mira(bmp, foto) {
  if (!IA.lista) { bmp.close(); return Promise.resolve(null); }
  return new Promise(r => { IA.alLlegar?.(null); IA.alLlegar = r; if (foto) reinicia(); IA.w.postMessage({ t: 'cuadro', bmp, id: ++IA.turno, lejos: foto && !iOS }, [bmp]); });
}
export function reinicia() { IA.w?.postMessage({ t: 'reiniciar' }); IA.nace.clear(); }      // los números de pista vuelven a empezar en 1
// Dibuja las cajas de un resultado. x, y: esquina de la imagen y e: su escala, en píxeles de la página; k: píxeles del lienzo por cada uno de la página. Devuelve { clase: cuántos }.
export function cajas(g, { o }, { x = 0, y = 0, e = 1, k = 1, foto = false } = {}) {
  const n = {}, t = performance.now(); if (IA.nace.size > 900) IA.nace.clear();
  for (let i = 0; i < o.length; i += 10) { const c = o[i + 6], id = o[i + 4]; if (!CLASE[c]) continue; n[c] = (n[c] || 0) + 1; if (!IA.nace.has(id)) IA.nace.set(id, t);
    reticula(g, (x + o[i] * e) * k, (y + o[i + 1] * e) * k, (o[i + 2] - o[i]) * e * k, (o[i + 3] - o[i + 1]) * e * k, k, { color: c === 0 || c >= 14 ? AZUL : AMARILLO, num: null, edad: foto ? 999 : t - IA.nace.get(id) }); }
  return n;
}
export const frase = n => Object.entries(n).sort((a, b) => b[1] - a[1]).map(([c, x]) => `${x} ${CLASE[c][x === 1 ? 0 : 1]}`).join(', ') || 'Nadie a la vista';
