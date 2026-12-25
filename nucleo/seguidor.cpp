// Seguidor de MR Intelligence v1.9, en C++. Un solo código para la PC (.dll/.so/.dylib) y para iPhone y Android (.wasm).
//
// Une las detecciones de cada cuadro con los objetos que ya se venían siguiendo. Parte de ByteTrack (Zhang et al. 2022) con
// el IoU ampliado de C-BIoU (Yang et al. 2023) y agrega, cada una con su perilla para poder medirla:
//   hm      IoU ajustado por la altura (Hybrid-SORT): dos personas encimadas casi nunca miden lo mismo
//   conf    castiga cambios bruscos de confianza (Hybrid-SORT / TrackTrack)
//   ang     compara hacia dónde se movieron las 4 esquinas (TrackTrack, CVPR 2025)
//   nace    un objeto nuevo no puede nacer encima de uno que ya se sigue (TrackTrack)
//   fam     una persona nunca se vuelve coche
// Escrito desde cero; de esos trabajos se usan las ideas, no el código.
#include <algorithm>
#include <cmath>
#include <cstring>
#include <vector>

#if defined(_WIN32)
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C" __attribute__((visibility("default"), used))
#endif

namespace {
enum Param { ALTA, BAJA, NUEVA, MEMORIA, UMBRAL, UMBRAL2, UMBRAL3, AMPLIAR, HM, CONF, ANG, NACE, FAM, FRENO, KPOS, KVEL, N_PARAM };
const float POR_DEFECTO[N_PARAM] = {0.35f, 0.10f, 0.40f, 60, 0.85f, 0.5f, 0.7f, 0.6f, 0, 0, 0, 1.01f, 0, 1.0f, 1.f / 20, 1.f / 160};

struct Caja { float x1, y1, x2, y2; };
inline float area(const Caja& c) { return std::max(0.f, c.x2 - c.x1) * std::max(0.f, c.y2 - c.y1); }
inline float iou(const Caja& a, const Caja& b) {
    float w = std::min(a.x2, b.x2) - std::max(a.x1, b.x1), h = std::min(a.y2, b.y2) - std::max(a.y1, b.y1);
    if (w <= 0 || h <= 0) return 0;
    float i = w * h;
    return i / std::max(1e-6f, area(a) + area(b) - i);
}
inline Caja ampliar(const Caja& c, float f) {
    float w = (c.x2 - c.x1) * f, h = (c.y2 - c.y1) * f;
    return {c.x1 - w, c.y1 - h, c.x2 + w, c.y2 + h};
}
inline float iou_alto(const Caja& a, const Caja& b) {
    float i = std::min(a.y2, b.y2) - std::max(a.y1, b.y1), u = std::max(a.y2, b.y2) - std::min(a.y1, b.y1);
    return i <= 0 ? 0 : i / std::max(1e-6f, u);
}

struct Det { Caja c; float s; int cls, idx, fam; };

// Kalman de velocidad constante. Con ruidos diagonales, centro x, centro y, proporción y altura son 4 filtros separados de 2x2.
struct Eje { float x = 0, v = 0, a = 0, b = 0, d = 0; };      // estado y covarianza [[a, b], [b, d]]
struct Pista {
    int id, cls, idx, fam, cuadro, nacio, largo; bool activa, perdida;
    float s, s_ant; Eje e[4]; Caja medida, previa; float mov[8]; bool con_mov;
    Caja caja() const {
        float h = e[3].x, w = e[2].x * h;
        return {e[0].x - w / 2, e[1].x - h / 2, e[0].x + w / 2, e[1].x + h / 2};
    }
};

int familia(int c) {                    // clases de COCO: 0 persona, 1-8 vehículos, 14-23 animales
    if (c == 0) return 0;
    if (c >= 1 && c <= 8) return 1;
    if (c >= 14 && c <= 23) return 2;
    return 3;
}

// Asignación óptima (húngaro). c = costo - umbral recortado a <= 0; lo que queda en 0 no se une.
void hungaro(const std::vector<float>& c, int n, int m, std::vector<int>& de_fila) {
    std::vector<float> u(n + 1), v(m + 1), mn(m + 1); std::vector<int> p(m + 1), ant(m + 1); std::vector<char> us(m + 1);
    for (int i = 1; i <= n; i++) {
        p[0] = i; int j0 = 0; std::fill(mn.begin(), mn.end(), 1e18f); std::fill(us.begin(), us.end(), 0);
        do {
            us[j0] = 1; int i0 = p[j0], j1 = 0; float dl = 1e18f;
            for (int j = 1; j <= m; j++) if (!us[j]) {
                float q = c[(i0 - 1) * m + j - 1] - u[i0] - v[j];
                if (q < mn[j]) { mn[j] = q; ant[j] = j0; }
                if (mn[j] < dl) { dl = mn[j]; j1 = j; }
            }
            for (int j = 0; j <= m; j++) if (us[j]) { u[p[j]] += dl; v[j] -= dl; } else mn[j] -= dl;
            j0 = j1;
        } while (p[j0]);
        do { int j1 = ant[j0]; p[j0] = p[j1]; j0 = j1; } while (j0);
    }
    de_fila.assign(n, -1);
    for (int j = 1; j <= m; j++) if (p[j]) de_fila[p[j] - 1] = j - 1;
}

// Une filas con columnas de costo < umbral. Se resuelve por grupos que se tocan: en multitudes son muchos grupos chicos.
void unir(const std::vector<float>& costo, int n, int m, float umbral, std::vector<int>& f2c) {
    f2c.assign(n, -1);
    std::vector<int> gc(m, -1); std::vector<char> visto(n, 0);
    for (int i = 0; i < n; i++) if (!visto[i]) {
        std::vector<int> F{i}, C; visto[i] = 1;
        for (size_t k = 0; k < F.size(); k++) for (int j = 0; j < m; j++) if (gc[j] < 0 && costo[F[k] * m + j] < umbral) {
            gc[j] = i; C.push_back(j);
            for (int q = 0; q < n; q++) if (!visto[q] && costo[q * m + j] < umbral) { visto[q] = 1; F.push_back(q); }
        }
        if (C.empty()) continue;
        bool gira = F.size() > C.size(); int a = (int)(gira ? C.size() : F.size()), b = (int)(gira ? F.size() : C.size());
        std::vector<float> c(a * b); std::vector<int> r;
        for (int x = 0; x < a; x++) for (int y = 0; y < b; y++)
            c[x * b + y] = std::min(0.f, costo[(gira ? F[y] : F[x]) * m + (gira ? C[x] : C[y])] - umbral);
        hungaro(c, a, b, r);
        for (int x = 0; x < a; x++) if (r[x] >= 0 && c[x * b + r[x]] < 0) { if (gira) f2c[F[r[x]]] = C[x]; else f2c[F[x]] = C[r[x]]; }
    }
}

struct Seguidor {
    float p[N_PARAM]; std::vector<Pista> pistas; int cuadro = 0, sig = 1;
    Seguidor() { std::memcpy(p, POR_DEFECTO, sizeof p); }

    void medir_ruido(const Pista& t, float* pos, float* vel) const {
        float h = std::max(1.f, t.e[3].x);
        for (int k = 0; k < 4; k++) { pos[k] = p[KPOS] * h; vel[k] = p[KVEL] * h; }
        pos[2] = 1e-2f; vel[2] = 1e-5f;
    }
    void iniciar(Pista& t, const Caja& c) {
        float w = c.x2 - c.x1, h = c.y2 - c.y1, z[4] = {(c.x1 + c.x2) / 2, (c.y1 + c.y2) / 2, w / h, h}, r[4], q[4];
        for (int k = 0; k < 4; k++) t.e[k] = {z[k], 0, 0, 0, 0};
        medir_ruido(t, r, q);
        for (int k = 0; k < 4; k++) { float a = k == 2 ? 1e-2f : 2 * r[k], d = k == 2 ? 1e-5f : 10 * q[k]; t.e[k].a = a * a; t.e[k].d = d * d; }
    }
    void predecir(Pista& t) {
        float r[4], q[4]; medir_ruido(t, r, q);
        if (t.perdida) { t.e[3].v = 0; t.e[0].v *= p[FRENO]; t.e[1].v *= p[FRENO]; }
        for (int k = 0; k < 4; k++) {
            Eje& e = t.e[k]; e.x += e.v;
            e.a += 2 * e.b + e.d + r[k] * r[k]; e.b += e.d; e.d += q[k] * q[k];
        }
    }
    void corregir(Pista& t, const Caja& c) {
        float w = c.x2 - c.x1, h = c.y2 - c.y1, z[4] = {(c.x1 + c.x2) / 2, (c.y1 + c.y2) / 2, w / h, h}, r[4], q[4];
        medir_ruido(t, r, q); r[2] = 1e-1f;
        for (int k = 0; k < 4; k++) {
            Eje& e = t.e[k]; float s = e.a + r[k] * r[k], g1 = e.a / s, g2 = e.b / s, y = z[k] - e.x;
            e.x += g1 * y; e.v += g2 * y; float a = e.a, b = e.b;
            e.a = a - g1 * a; e.b = b - g1 * b; e.d -= g2 * b;
        }
    }
    void mover_camara(Pista& t, const float* A) {
        float x = t.e[0].x, y = t.e[1].x, vx = t.e[0].v, vy = t.e[1].v, z = std::sqrt(std::fabs(A[0] * A[4] - A[1] * A[3]));
        t.e[0].x = A[0] * x + A[1] * y + A[2]; t.e[1].x = A[3] * x + A[4] * y + A[5];
        t.e[0].v = A[0] * vx + A[1] * vy; t.e[1].v = A[3] * vx + A[4] * vy;
        if (z > 0) t.e[3].x *= z;
        Caja& m = t.medida; float cx = (m.x1 + m.x2) / 2, cy = (m.y1 + m.y2) / 2, w = (m.x2 - m.x1) * z / 2, h = (m.y2 - m.y1) * z / 2;
        float nx = A[0] * cx + A[1] * cy + A[2], ny = A[3] * cx + A[4] * cy + A[5];
        m = {nx - w, ny - h, nx + w, ny + h};
    }
    void actualizar(Pista& t, const Det& d) {
        const float *a = &t.medida.x1, *b = &d.c.x1;                       // cuánto se movió cada esquina (ya sin la cámara)
        const int X[4] = {0, 2, 0, 2}, Y[4] = {1, 1, 3, 3}; float h = std::max(1.f, d.c.y2 - d.c.y1);
        for (int k = 0; k < 4; k++) {
            float dx = (b[X[k]] - a[X[k]]) / h, dy = (b[Y[k]] - a[Y[k]]) / h;
            t.mov[2 * k] = t.con_mov ? 0.7f * t.mov[2 * k] + 0.3f * dx : dx; t.mov[2 * k + 1] = t.con_mov ? 0.7f * t.mov[2 * k + 1] + 0.3f * dy : dy;
        }
        t.con_mov = true; corregir(t, d.c);
        t.largo = t.perdida ? 0 : t.largo + 1; t.perdida = false; t.activa = true; t.cuadro = cuadro;
        t.s_ant = t.s; t.s = d.s; t.cls = d.cls; t.fam = d.fam; t.idx = d.idx; t.medida = d.c;
    }
    float angulo(const Pista& t, const Det& d) const {                      // 0 = misma dirección, 1 = opuesta
        if (!t.con_mov) return 0;
        const float *a = &t.medida.x1, *b = &d.c.x1; const int X[4] = {0, 2, 0, 2}, Y[4] = {1, 1, 3, 3}; float s = 0; int n = 0;
        float h = std::max(1.f, t.medida.y2 - t.medida.y1);
        for (int k = 0; k < 4; k++) {
            float ux = t.mov[2 * k], uy = t.mov[2 * k + 1], vx = (b[X[k]] - a[X[k]]) / h, vy = (b[Y[k]] - a[Y[k]]) / h;
            float nu = std::hypot(ux, uy), nv = std::hypot(vx, vy);
            if (nu < 0.01f || nv < 0.01f) continue;                          // casi quieto: la dirección no dice nada
            s += std::acos(std::max(-1.f, std::min(1.f, (ux * vx + uy * vy) / (nu * nv)))) / 3.14159265f; n++;
        }
        return n ? s / 4 : 0;
    }

    int paso(const float* dets, int n, const float* A, float* sal, int max_sal) {
        cuadro++;
        std::vector<Det> altas, bajas;
        for (int i = 0; i < n; i++) {
            const float* q = dets + 6 * i; Det d{{q[0], q[1], q[2], q[3]}, q[4], (int)q[5], i, familia((int)q[5])};
            if (!(d.c.x2 > d.c.x1 && d.c.y2 > d.c.y1) || !std::isfinite(d.s + d.c.x1 + d.c.x2 + d.c.y1 + d.c.y2)) continue;
            if (d.s >= p[ALTA]) altas.push_back(d); else if (d.s > p[BAJA]) bajas.push_back(d);
        }
        std::vector<int> bolsa, nuevas;                                      // índices: ya confirmadas (vivas y perdidas) y vistas una vez
        for (int i = 0; i < (int)pistas.size(); i++) if (pistas[i].activa && !pistas[i].perdida) bolsa.push_back(i);
        for (int i = 0; i < (int)pistas.size(); i++) if (pistas[i].perdida) bolsa.push_back(i);
        for (int i = 0; i < (int)pistas.size(); i++) if (!pistas[i].activa) nuevas.push_back(i);
        for (int i : bolsa) predecir(pistas[i]);
        if (A) for (auto& t : pistas) mover_camara(t, A);

        // 1) detecciones seguras con todas las pistas
        int N = (int)bolsa.size(), M = (int)altas.size(); std::vector<float> c; std::vector<int> f2c; std::vector<char> usada(M, 0);
        costos(bolsa, altas, c, true); unir(c, N, M, p[UMBRAL], f2c);
        std::vector<int> quedan;
        for (int i = 0; i < N; i++) if (f2c[i] >= 0) { actualizar(pistas[bolsa[i]], altas[f2c[i]]); usada[f2c[i]] = 1; }
            else if (!pistas[bolsa[i]].perdida) quedan.push_back(bolsa[i]);
        // 2) las que quedaron, con las detecciones dudosas
        int B = (int)bajas.size(); c.assign(quedan.size() * B, 1.f);
        for (size_t i = 0; i < quedan.size(); i++) { Caja a = pistas[quedan[i]].caja(); for (int j = 0; j < B; j++) c[i * B + j] = compat(pistas[quedan[i]], bajas[j]) ? 1 - iou(a, bajas[j].c) : 1.f; }
        unir(c, (int)quedan.size(), B, p[UMBRAL2], f2c);
        for (size_t i = 0; i < quedan.size(); i++) if (f2c[i] >= 0) actualizar(pistas[quedan[i]], bajas[f2c[i]]); else pistas[quedan[i]].perdida = true;
        // 3) las vistas una sola vez, con las seguras que sobran
        std::vector<Det> sobran; for (int j = 0; j < M; j++) if (!usada[j]) sobran.push_back(altas[j]);
        std::vector<char> borrar(pistas.size(), 0), usada2(sobran.size(), 0);
        costos(nuevas, sobran, c, false); unir(c, (int)nuevas.size(), (int)sobran.size(), p[UMBRAL3], f2c);
        for (size_t i = 0; i < nuevas.size(); i++) if (f2c[i] >= 0) { actualizar(pistas[nuevas[i]], sobran[f2c[i]]); usada2[f2c[i]] = 1; } else borrar[nuevas[i]] = 1;
        // 4) nacen las que no tienen dueño
        size_t viejas = pistas.size();
        for (size_t j = 0; j < sobran.size(); j++) if (!usada2[j] && sobran[j].s >= p[NUEVA]) {
            bool encima = false;
            if (p[NACE] < 1) for (size_t i = 0; i < viejas && !encima; i++) encima = !borrar[i] && !pistas[i].perdida && pistas[i].cuadro == cuadro && pistas[i].fam == sobran[j].fam && iou(pistas[i].medida, sobran[j].c) > p[NACE];
            if (encima) continue;
            Pista t{}; t.id = sig++; t.cls = sobran[j].cls; t.fam = sobran[j].fam; t.idx = sobran[j].idx; t.s = t.s_ant = sobran[j].s; t.cuadro = t.nacio = cuadro; t.activa = cuadro == 1; t.medida = sobran[j].c;
            iniciar(t, sobran[j].c); pistas.push_back(t); borrar.push_back(0);
        }
        // 5) se olvidan las perdidas hace mucho y las repetidas
        for (size_t i = 0; i < pistas.size(); i++) if (pistas[i].perdida && cuadro - pistas[i].cuadro > p[MEMORIA]) borrar[i] = 1;
        for (size_t i = 0; i < pistas.size(); i++) if (!borrar[i] && !pistas[i].perdida) for (size_t j = 0; j < pistas.size(); j++) if (!borrar[j] && pistas[j].perdida && iou(pistas[i].caja(), pistas[j].caja()) > 0.85f) {
            if (pistas[i].cuadro - pistas[i].nacio > pistas[j].cuadro - pistas[j].nacio) borrar[j] = 1; else { borrar[i] = 1; break; }
        }
        size_t k = 0; for (size_t i = 0; i < pistas.size(); i++) if (!borrar[i]) { if (k != i) pistas[k] = pistas[i]; k++; }
        pistas.resize(k);
        int o = 0;
        for (auto& t : pistas) if (t.activa && !t.perdida && t.cuadro == cuadro && o < max_sal) {
            float* q = sal + 10 * o++; q[0] = t.medida.x1; q[1] = t.medida.y1; q[2] = t.medida.x2; q[3] = t.medida.y2;
            q[4] = (float)t.id; q[5] = t.s; q[6] = (float)t.cls; q[7] = (float)t.idx; q[8] = t.e[0].v; q[9] = t.e[1].v;
        }
        return o;
    }
    bool compat(const Pista& t, const Det& d) const { return p[FAM] <= 0 || t.fam == d.fam; }
    void costos(const std::vector<int>& f, const std::vector<Det>& d, std::vector<float>& c, bool perillas) {
        int n = (int)f.size(), m = (int)d.size(); c.assign(n * m, 1.f); std::vector<float> s(m);
        for (int i = 0; i < n; i++) {
            const Pista& t = pistas[f[i]]; Caja a = t.caja(), aa = ampliar(a, p[AMPLIAR]); float mx = 0;
            for (int j = 0; j < m; j++) { s[j] = iou(a, d[j].c); mx = std::max(mx, s[j]); }
            for (int j = 0; j < m; j++) {
                if (!compat(t, d[j])) { c[i * m + j] = 1.f; continue; }
                float x = s[j];
                if (mx < 0.05f) x = std::max(x, 0.85f * iou(aa, ampliar(d[j].c, p[AMPLIAR])));       // objeto rápido: se brincó su propia caja
                else if (p[HM] > 0) x *= std::pow(iou_alto(a, d[j].c), p[HM]);
                float k = 1 - x * d[j].s;                                                            // como ByteTrack: IoU por confianza
                if (perillas && x > 0) {
                    if (p[CONF] > 0) k += p[CONF] * std::fabs(std::max(0.1f, std::min(1.f, 2 * t.s - t.s_ant)) - d[j].s);
                    if (p[ANG] > 0 && !t.perdida) k += p[ANG] * angulo(t, d[j]);
                }
                c[i * m + j] = k;
            }
        }
    }
};
}  // namespace

API void* mr_crear() { return new Seguidor(); }
API void mr_borrar(void* s) { delete (Seguidor*)s; }
API void mr_ajustar(void* s, int k, float v) { if (k >= 0 && k < N_PARAM) ((Seguidor*)s)->p[k] = v; }
API void mr_reiniciar(void* s) { auto* q = (Seguidor*)s; q->pistas.clear(); q->cuadro = 0; q->sig = 1; }
// dets: n filas x1 y1 x2 y2 confianza clase. camara: 6 números (matriz 2x3 del cuadro anterior a este) o nulo.
// sal: filas x1 y1 x2 y2 id confianza clase indice vx vy. Devuelve cuántas.
API int mr_paso(void* s, const float* dets, int n, const float* camara, float* sal, int max_sal) { return ((Seguidor*)s)->paso(dets, n, camara, sal, max_sal); }

// ---------- lo que en la PC hacen Ultralytics y OpenCV, y en el celular se hace aquí ----------
// Lee la salida cruda de YOLO (4 + nc filas por na columnas), se queda con las clases permitidas y quita cajas repetidas.
API int mr_leer(const float* r, int nc, int na, float conf, float iou_max, const unsigned char* permitidas, float ex, float ey, float dx, float dy, float* sal, int max_sal) {
    std::vector<Det> d;
    for (int i = 0; i < na; i++) {
        float m = conf; int c = -1;
        for (int k = 0; k < nc; k++) if (permitidas[k] && r[(4 + k) * na + i] > m) { m = r[(4 + k) * na + i]; c = k; }
        if (c < 0) continue;
        float x = r[i], y = r[na + i], w = r[2 * na + i] / 2, h = r[3 * na + i] / 2;
        d.push_back({{(x - w) * ex + dx, (y - h) * ey + dy, (x + w) * ex + dx, (y + h) * ey + dy}, m, c, i, 0});
    }
    std::sort(d.begin(), d.end(), [](const Det& a, const Det& b) { return a.s > b.s; });
    if (d.size() > 1200) d.resize(1200);
    int n = 0; std::vector<char> fuera(d.size(), 0);
    for (size_t i = 0; i < d.size() && n < max_sal; i++) if (!fuera[i]) {
        for (size_t j = i + 1; j < d.size(); j++) if (!fuera[j] && iou(d[i].c, d[j].c) > iou_max) fuera[j] = 1;
        float* q = sal + 6 * n++; q[0] = d[i].c.x1; q[1] = d[i].c.y1; q[2] = d[i].c.x2; q[3] = d[i].c.y2; q[4] = d[i].s; q[5] = (float)d[i].cls;
    }
    return n;
}

// Junta las cajas de varios pedazos de la misma foto: une las que se enciman mucho o quedan casi dentro de otra.
API int mr_juntar(float* c, int n, float iou_max, float dentro) {
    std::vector<int> o(n); for (int i = 0; i < n; i++) o[i] = i;
    std::sort(o.begin(), o.end(), [&](int a, int b) { return c[6 * a + 4] > c[6 * b + 4]; });
    std::vector<float> s; 
    for (int i : o) {
        Caja a{c[6 * i], c[6 * i + 1], c[6 * i + 2], c[6 * i + 3]}; bool rep = false;
        for (size_t k = 0; k < s.size() && !rep; k += 6) {
            Caja b{s[k], s[k + 1], s[k + 2], s[k + 3]}; float w = std::min(a.x2, b.x2) - std::max(a.x1, b.x1), h = std::min(a.y2, b.y2) - std::max(a.y1, b.y1);
            rep = iou(a, b) > iou_max || (w > 0 && h > 0 && familia((int)s[k + 5]) == familia((int)c[6 * i + 5]) && w * h > dentro * std::min(area(a), area(b)));
        }
        if (!rep) s.insert(s.end(), c + 6 * i, c + 6 * i + 6);
    }
    std::memcpy(c, s.data(), s.size() * sizeof(float));
    return (int)s.size() / 6;
}

// Movimiento de la cámara entre dos cuadros grises chicos (ancho x alto): compara parches y ajusta giro + zoom + traslación.
// A = 6 números en píxeles de esa imagen chica. Devuelve cuántos parches estuvieron de acuerdo (0 = no se pudo).
API int mr_camara(const unsigned char* a, const unsigned char* b, int w, int h, float* A) {
    const int P = 6, B = 9; std::vector<float> X; float id[6] = {1, 0, 0, 0, 1, 0}; std::memcpy(A, id, sizeof id);
    for (int gy = 0; gy < 7; gy++) for (int gx = 0; gx < 9; gx++) {
        int x = P + B + 1 + gx * (w - 2 * (P + B + 1)) / 8, y = P + B + 1 + gy * (h - 2 * (P + B + 1)) / 6, sx = 0, sy = 0;
        for (int j = -P; j <= P; j++) for (int i = -P; i <= P; i++) { const unsigned char* p = a + (y + j) * w + x + i; sx += std::abs(p[1] - p[-1]); sy += std::abs(p[w] - p[-w]); }
        if (std::min(sx, sy) < 900) continue;                                 // parche liso: no dice nada
        int S[2 * B + 1][2 * B + 1], m = 1 << 30, mx = 0, my = 0;
        for (int v = -B; v <= B; v++) for (int u = -B; u <= B; u++) {
            int s = 0; for (int j = -P; j <= P; j++) for (int i = -P; i <= P; i++) s += std::abs(a[(y + j) * w + x + i] - b[(y + v + j) * w + x + u + i]);
            S[v + B][u + B] = s; if (s < m) { m = s; mx = u; my = v; }
        }
        if (std::abs(mx) == B || std::abs(my) == B) continue;
        auto sub = [](float l, float c, float r) { float q = l - 2 * c + r; return q > 1 ? std::max(-.5f, std::min(.5f, .5f * (l - r) / q)) : 0.f; };
        X.insert(X.end(), {(float)x, (float)y, x + mx + sub(S[my + B][mx + B - 1], m, S[my + B][mx + B + 1]), y + my + sub(S[my + B - 1][mx + B], m, S[my + B + 1][mx + B])});
    }
    int n = (int)X.size() / 4, mejor = 0; if (n < 8) return 0;
    auto cuenta = [&](const float* M, std::vector<char>* q) { int k = 0; for (int i = 0; i < n; i++) { const float* p = &X[4 * i]; float ex = M[0] * p[0] + M[1] * p[1] + M[2] - p[2], ey = M[3] * p[0] + M[4] * p[1] + M[5] - p[3]; bool si = ex * ex + ey * ey < 0.8f; k += si; if (q) (*q)[i] = si; } return k; };
    unsigned r = 12345; float M[6], G[6]; std::memcpy(G, id, sizeof id);
    for (int t = 0; t < 120; t++) {                                          // RANSAC con dos parches (giro, zoom y traslación)
        r = r * 1103515245u + 12345u; int i = (r >> 16) % n; r = r * 1103515245u + 12345u; int j = (r >> 16) % n; if (i == j) continue;
        const float *p = &X[4 * i], *q = &X[4 * j]; float ux = q[0] - p[0], uy = q[1] - p[1], vx = q[2] - p[2], vy = q[3] - p[3], d = ux * ux + uy * uy; if (d < 100) continue;
        float c = (ux * vx + uy * vy) / d, s = (ux * vy - uy * vx) / d; M[0] = c; M[1] = -s; M[2] = p[2] - c * p[0] + s * p[1]; M[3] = s; M[4] = c; M[5] = p[3] - s * p[0] - c * p[1];
        int k = cuenta(M, nullptr); if (k > mejor) { mejor = k; std::memcpy(G, M, sizeof M); }
    }
    if (mejor < std::max(6, n * 2 / 5)) return 0;
    std::vector<char> si(n); cuenta(G, &si); double mx = 0, my = 0, ox = 0, oy = 0; int k = 0;            // ajuste final con todos los de acuerdo
    for (int i = 0; i < n; i++) if (si[i]) { mx += X[4 * i]; my += X[4 * i + 1]; ox += X[4 * i + 2]; oy += X[4 * i + 3]; k++; }
    mx /= k; my /= k; ox /= k; oy /= k; double sa = 0, sb = 0, sd = 0;
    for (int i = 0; i < n; i++) if (si[i]) { double x = X[4 * i] - mx, y = X[4 * i + 1] - my, u = X[4 * i + 2] - ox, v = X[4 * i + 3] - oy; sa += x * u + y * v; sb += x * v - y * u; sd += x * x + y * y; }
    if (sd < 1) return 0;
    double c = sa / sd, s = sb / sd; A[0] = (float)c; A[1] = (float)-s; A[2] = (float)(ox - c * mx + s * my); A[3] = (float)s; A[4] = (float)c; A[5] = (float)(oy - s * mx - c * my);
    return k;
}
#if defined(__wasm__)
#include <cstdlib>
API void* mr_memoria(int n) { return std::malloc(n); }
#endif
