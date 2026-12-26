// La IA local de MR Technologies: entiende preguntas en español y contesta con los datos que ya están en la página.
// No usa internet ni un modelo pesado, así que corre en cualquier celular. Cada cifra sale de los datos; si no entiende, lo dice.
const limpio = s => (s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[¿?¡!.,;:"'()]/g, ' ').replace(/\s+/g, ' ').trim();
const num = n => Number(n).toLocaleString('es-MX'), km = (a, b, c, d) => { const r = Math.PI / 180, h = Math.sin((c - a) * r / 2) ** 2 + Math.cos(a * r) * Math.cos(c * r) * Math.sin((d - b) * r / 2) ** 2; return 12742 * Math.asin(Math.sqrt(h)); };
const APODO = { eeuu: 'US', 'ee uu': 'US', usa: 'US', 'estados unidos': 'US', gringos: 'US', inglaterra: 'GB', escocia: 'GB', 'gran bretana': 'GB', holanda: 'NL', 'polo sur': 'AQ', antartica: 'AQ', corea: 'KR' };
const VACIAS = new Set('de del la el los las un una unas unos en a al y o que cual cuales cuanto cuanta cuantos cuantas hay tiene tienen estan esta donde como me dime ensename muestrame abre abreme ver ve veo quiero llevame llevar vuela ir pon busca buscar por para con mas cerca camara camaras vuelo vuelos avion aviones barco barcos bote botes militar militares gobierno vivo video ahora hoy mapa mundo todo todos todas cosa cosas'.split(' '));
const dice = (t, r) => r.test(t), uno = (n, a, b) => `${num(n)} ${n === 1 ? a : b}`;

export function crea(G, haz) {
  let lugares = null;
  const paisDe = t => { let m = null; for (const [n, i] of [...Object.entries(APODO), ...Object.entries(G.nom).map(([i, n]) => [limpio(n), i])]) if ((` ${t} `).includes(` ${n} `) && (!m || n.length > m[0].length)) m = [n, i]; return m; };
  async function lugarDe(t) {      // ciudad: la frase más larga que coincida; si hay varias con ese nombre, la más grande
    lugares ??= (await (await fetch('geo/lugares.json')).json()).map(l => [limpio(l[0]), l[1] ? limpio(l[1]) : '', l]); const p = t.split(' ').filter(x => x);
    for (let n = Math.min(4, p.length); n; n--) for (let i = 0; i + n <= p.length; i++) { const f = p.slice(i, i + n).join(' '); if (f.length < 3 || p.slice(i, i + n).every(x => VACIAS.has(x))) continue; const l = lugares.find(x => x[0] === f || x[1] === f); if (l) return l[2]; }
    return null;
  }
  const buenas = () => G.cam.filter(c => c[6] !== 2), junto = (la, lo, L = buenas()) => L.map(c => [km(la, lo, c[3], c[4]), c]).sort((a, b) => a[0] - b[0]);
  const aqui = () => new Promise((s, n) => navigator.geolocation ? navigator.geolocation.getCurrentPosition(p => s([p.coords.latitude, p.coords.longitude]), () => n(new Error('Necesito permiso de ubicación para saber qué te queda cerca.')), { timeout: 12000 }) : n(new Error('Este aparato no da su ubicación.')));

  return async function responde(texto) {
    const t = limpio(texto), P = paisDe(t), n = P?.[1], enP = P ? ` en ${G.nom[n] || P[0]}` : '', cam = dice(t, /\bcamaras?\b/), vue = dice(t, /\b(vuelos?|avion(es)?|helicopteros?)\b/), bar = dice(t, /\b(barcos?|botes?|buques?|naves?)\b/), vivo = dice(t, /\b(vivo|video)\b/), cuantos = dice(t, /\bcuant[oa]s?\b/);
    const V = [...G.vue.values()].filter(v => !n || v.pais === n), mil = dice(t, /\b(militar(es)?|guerra|ejercito|marina|guardacostas)\b/), B = (G.bar || []).filter(b => (!n || b[2] === n) && (!mil || /militar|polic/.test(b[7])));
    if (dice(t, /\b(ayuda|que puedes|que sabes|como funcionas)\b/)) return 'Pregúntame, por ejemplo: cuántas cámaras hay en Finlandia, abre una cámara en vivo en Los Ángeles, qué ves, barcos militares, el avión más rápido, o cámaras cerca de mí.';
    if (dice(t, /\b(que|quien|quienes) (ves|hay aqui|se ve|estan)\b|\bcuant[oa]s? (coches|carros|personas|gente|camiones|motos)\b/)) { const c = document.querySelector('.cuenta')?.textContent; return G.sel?.cam && c ? `En esta cámara: ${c[0].toLowerCase() + c.slice(1)}.` : 'Abre una cámara y te digo qué hay en ella.'; }
    if (dice(t, /\b(azar|sorprendeme|cualquiera|aleatoria)\b/)) { const L = buenas().filter(c => (!n || c[2] === n) && (!vivo || c[7])); if (!L.length) return `No tengo cámaras${vivo ? ' en vivo' : ''}${enP}.`; const c = L[Math.random() * L.length | 0]; haz.camara(c[0]); return `${c[1]}, ${G.nom[c[2]] || 'mar abierto'}.`; }
    if (dice(t, /\b(que|cual) pais\b.*\bmas\b|\bmas camaras\b/) && !n) { const k = {}; for (const c of buenas()) k[c[2]] = (k[c[2]] || 0) + 1; const L = Object.entries(k).filter(x => G.nom[x[0]]).sort((a, b) => b[1] - a[1]).slice(0, 3); return `${G.nom[L[0][0]]}, con ${num(L[0][1])} cámaras. Le siguen ${L.slice(1).map(x => `${G.nom[x[0]]} (${num(x[1])})`).join(' y ')}.`; }
    if (vue) {
      if (!G.vue.size) return document.documentElement.dataset.ligera != null ? 'Los vuelos solo están en la versión de la PC.' : 'Todavía no llegan los vuelos.';
      const s = dice(t, /\b(rapido|veloz)\b/) ? ['nudos', x => `va a ${num(Math.round(x.nudos * 1.852))} km/h`] : dice(t, /\b(alto|altura)\b/) ? ['pies', x => `vuela a ${num(Math.round(x.pies * .3048))} m`] : null;
      if (s) { const x = V.filter(v => v[s[0]] != null).sort((a, b) => b[s[0]] - a[s[0]])[0]; if (!x) return `No veo vuelos militares${enP}.`; haz.vuelo(x); return `${x.vuelo || x.mat || x.hex}${x.pais ? `, de ${G.nom[x.pais]}` : ''}: ${s[1](x)}.`; }
      if (n) haz.pais(n); return V.length ? `Ahora hay ${uno(V.length, 'vuelo militar', 'vuelos militares')}${n ? ` de ${G.nom[n]}` : ''} con señal pública.` : `No veo vuelos militares${n ? ` de ${G.nom[n]}` : ''} en este momento.`;
    }
    if (bar) { if (!G.bar) return 'Todavía no llegan los barcos.'; if (mil && B.length) haz.barco(B[0]); else if (n) haz.pais(n); return B.length ? `${uno(B.length, 'barco', 'barcos')}${mil ? (B.length === 1 ? ' militar o de guardacostas' : ' militares o de guardacostas') : ''}${n ? ` con bandera de ${G.nom[n]}` : ''} en el Báltico. Los del resto del mundo todavía no están.` : `No veo barcos${mil ? ' militares' : ''}${n ? ` con bandera de ${G.nom[n]}` : ''} ahora. Solo tengo los del Báltico.`; }
    if (dice(t, /\b(cerca de mi|cercanas?|aqui cerca|donde estoy|mas cerca)\b/) && !P) { const l = await lugarDe(t); if (!l) { const [la, lo] = await aqui(), c = junto(la, lo)[0]; if (!c) return 'No tengo cámaras todavía.'; haz.camara(c[1][0]); return `La más cercana es ${c[1][1]}, a ${num(Math.round(c[0]))} km.`; } }
    const tema = dice(t, /\bvolcan(es)?\b/) ? [/volcan/, 'de volcanes'] : dice(t, /\bboyas?\b|\boceano\b|\bmar\b/) ? [/^boya /, 'en boyas del océano'] : null;
    if (tema) { const L = buenas().filter(c => tema[0].test(limpio(c[1])) && (!n || c[2] === n)); if (!L.length) return `No tengo cámaras ${tema[1]}${enP}.`; if (!cuantos) haz.camara(L[Math.random() * L.length | 0][0]); return `Tengo ${uno(L.length, 'cámara', 'cámaras')} ${tema[1]}${enP}.`; }
    const l = P ? null : await lugarDe(t), abre = dice(t, /\b(abre|abreme|ensename|muestrame|ver|pon)\b/) || vivo;
    if (P) {
      const L = buenas().filter(c => c[2] === n && (!vivo || c[7])); if (abre && L.length && (cam || vivo) && !dice(t, /\bcamaras\b/)) { const c = L[Math.random() * L.length | 0]; haz.camara(c[0]); return `${c[1]}. Es una de ${num(L.length)}${vivo ? ' en vivo' : ''}${enP}.`; }
      haz.pais(n); return L.length ? `${uno(L.length, 'cámara', 'cámaras')}${vivo ? ' en vivo' : ''}${enP}.` : `Todavía no tengo cámaras${vivo ? ' en vivo' : ''}${enP}.`;
    }
    if (l) {
      const [nom, , iso, la, lo] = l, J = junto(la, lo, vivo ? buenas().filter(c => c[7]) : undefined), cerca = J.filter(x => x[0] < 40); if (cuantos || (cam && !abre)) { haz.lugar(la, lo); return cerca.length ? `${uno(cerca.length, 'cámara', 'cámaras')} a menos de 40 km de ${nom}.` : `No tengo cámaras cerca de ${nom}. La más próxima está a ${num(Math.round(J[0]?.[0] ?? 0))} km.`; }
      if ((cam || vivo) && cerca.length) { haz.camara(cerca[0][1][0]); return `${cerca[0][1][1]}, a ${cerca[0][0].toFixed(1)} km del centro de ${nom}.`; }
      haz.lugar(la, lo); return `${nom}${G.nom[iso] ? `, ${G.nom[iso]}` : ''}. ${cerca.length ? `Hay ${uno(cerca.length, 'cámara', 'cámaras')} cerca.` : vivo ? 'No tengo cámaras en vivo cerca de ahí.' : 'Todavía no tengo cámaras cerca de ahí.'}`;
    }
    if (cam && cuantos) return `${num(buenas().length)} cámaras públicas${vivo ? `, ${num(buenas().filter(c => c[7]).length)} de ellas en vivo` : ''}.`;
    return null;
  };
}
// ¿parece pregunta u orden, o es solo un nombre para buscar?
export const esPregunta = s => /[?¿]/.test(s) || /^(que|cual|cuant|donde|quien|como|abre|ensen|muestr|llev|vuela|ve a|ir a|dime|hay|sorprend|ayuda|una |barcos? mil|cerca|camaras? (en|de|cerca|al)|vuelos? (de|en|mil)|el avion|avion)/.test(limpio(s));
