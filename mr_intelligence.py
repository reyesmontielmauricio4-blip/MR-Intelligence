"""MR Intelligence v2 — app de escritorio de MR TECHNOLOGIES (rehecha desde cero la interfaz, 19 dic).

Gris tipo Palantir, animación de entrada "MR TECHNOLOGIES" (mr_splash.py), barra de mando superior con indicadores en
vivo, columna de fuentes, visor central y panel de inteligencia. El motor y las piezas probadas (Trabajador con el
seguimiento suave, Lienzo con los instrumentos, multipantalla, analizador) se reutilizan de la v1 (mr_desktop.py), que
sigue intacta. Uso: py -3 mr_intelligence.py [--youtube <enlace>] [--sin-entrada]"""
import os
import sys
import threading
import time

from PySide6.QtCore import QEasingCurve, QParallelAnimationGroup, QPoint, QPropertyAnimation, QSequentialAnimationGroup, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QIcon, QKeySequence, QPixmap
from PySide6.QtWidgets import (QApplication, QComboBox, QFrame, QGraphicsOpacityEffect, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QListWidget, QMainWindow, QPushButton, QStackedWidget, QTableWidget, QTextEdit, QVBoxLayout, QWidget)

import mr_desktop as v1

v1.FONDO = "#1F2327"   # fondo del visor con el gris del logo

AQUI = os.path.dirname(os.path.abspath(__file__))

# paleta sacada del logo de MR Technologies: el gris del fondo del logo (#3C4147), el plata del ojo y el rojo del iris
G0, G1, G2, G3, G4 = "#1F2327", "#2A2E33", "#33383E", "#3C4147", "#4B5159"
T0, T1, T2 = "#F2F4F6", "#D6DBE1", "#9AA3AE"
ROJO = "#E8343C"   # rojo del iris del logo: solo para lo activo (pestaña, carga, grabar)

ESTILO = f"""
* {{ font-family: 'Segoe UI Variable', 'Segoe UI'; color: {T0}; }}
QMainWindow, QWidget#raiz {{ background: {G0}; }}
QFrame#mando {{ background: {G1}; border-bottom: 1px solid {G4}; }}
QFrame#lateral, QFrame#derecha {{ background: {G1}; border: none; }}
QFrame#lateral {{ border-right: 1px solid {G3}; }} QFrame#derecha {{ border-left: 1px solid {G3}; }}
QFrame#barra {{ background: {G1}; border-top: 1px solid {G3}; }}
QFrame#tarjeta {{ background: {G2}; border: 1px solid {G3}; border-radius: 3px; }}
QFrame#tarjeta:hover {{ border-color: {T2}; background: {G3}; }}
QLabel#marca {{ font-size: 13px; font-weight: 700; letter-spacing: 4px; }}
QLabel#submarca {{ color: {T2}; font: 9px Consolas; letter-spacing: 3px; }}
QLabel#seccion {{ color: {T1}; font: 700 10px Consolas; letter-spacing: 3px; padding: 2px 2px 2px 8px; margin: 14px 0 6px;
                   border-left: 2px solid {ROJO}; }}
QLabel#chip {{ background: {G2}; border: 1px solid {G4}; border-radius: 2px; padding: 4px 9px; color: {T1}; font: 11px Consolas; }}
QLabel#reloj {{ color: {T1}; font: 12px Consolas; letter-spacing: 1px; padding: 0 6px; }}
QLabel#num {{ font: 700 24px Consolas; color: {T0}; }}
QLabel#numsub {{ color: {T2}; font: 9px Consolas; letter-spacing: 2px; }}
QLabel#estado {{ color: {T2}; font: 11px Consolas; }}
QPushButton {{ background: transparent; border: 1px solid transparent; border-radius: 3px; padding: 9px 10px; font-size: 13px;
               text-align: left; color: {T1}; }}
QPushButton:hover {{ background: {G3}; border-color: {G4}; color: {T0}; }}
QPushButton:pressed {{ background: {G4}; }}
QPushButton:checked {{ background: rgba(197,203,211,0.13); border-color: {T1}; color: {T0}; }}
QPushButton#accion {{ background: {G2}; border-color: {G4}; text-align: center; padding: 7px 13px; font-size: 12px; }}
QPushButton#accion:hover {{ background: {G3}; }}
QPushButton#pestana {{ text-align: center; padding: 6px 16px; font: 600 11px 'Segoe UI Variable'; letter-spacing: 2px;
                       color: {T2}; border-radius: 0; border: none; border-bottom: 2px solid transparent; }}
QPushButton#pestana:checked {{ color: {T0}; background: transparent; border-bottom: 2px solid {ROJO}; }}
QPushButton#pestana:hover {{ color: {T0}; background: transparent; }}
QPushButton#rec:checked {{ background: rgba(255,77,77,0.13); border-color: #ff4d4d; color: #ff7b7b; }}
QListWidget, QTableWidget {{ background: transparent; border: none; font-size: 12px; }}
QListWidget::item {{ padding: 7px 6px; border-radius: 2px; color: {T1}; }}
QListWidget::item:hover {{ background: {G3}; }}
QListWidget::item:selected {{ background: rgba(197,203,211,0.12); color: {T0}; }}
QHeaderView {{ background: transparent; }} QTableCornerButton::section {{ background: transparent; border: none; }}
QHeaderView::section {{ background: transparent; color: {T2}; border: none; border-bottom: 1px solid {G4};
                        font: 700 9px Consolas; letter-spacing: 2px; padding: 5px 3px; }}
QTableWidget::item {{ padding: 3px; border-bottom: 1px solid {G2}; font-family: Consolas; }}
QComboBox {{ background: {G2}; border: 1px solid {G4}; border-radius: 3px; padding: 7px 10px; color: {T1}; }}
QComboBox QAbstractItemView {{ background: {G2}; selection-background-color: {G4}; }}
QLineEdit {{ background: {G2}; border: 1px solid {G4}; border-radius: 3px; padding: 8px 10px; color: {T0}; font-size: 13px; }}
QLineEdit:focus {{ border-color: {T1}; }}
QTextEdit#respuesta {{ background: {G2}; border: 1px solid {G3}; border-radius: 3px; padding: 6px; color: {T0}; font-size: 13px; }}
QProgressBar {{ background: {G3}; border: none; border-radius: 1px; height: 6px; color: transparent; }}
QProgressBar::chunk {{ background: {ROJO}; border-radius: 1px; }}
QFrame#soltar {{ border: 1px dashed {G4}; border-radius: 3px; background: {G1}; }}
QFrame#soltar:hover {{ border-color: {T2}; }}
QFrame#trabajo {{ background: {G2}; border: 1px solid {G4}; border-radius: 3px; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 8px; }} QScrollBar::handle:vertical {{ background: {G4}; border-radius: 3px; }}
"""


class CentroMando(v1.Ventana):
    """Misma lógica que la v1 (fuentes, seguimiento, grabar, multipantalla, analizador); interfaz nueva."""

    respondio = Signal(str, bool)     # texto de la IA local y si contestó bien

    def __init__(self):
        QMainWindow.__init__(self)
        self.setWindowTitle("MR Technologies · Intelligence Platform")
        icono = os.path.join(AQUI, "app_datos", "icono_mr.png")
        if os.path.exists(icono):
            self.setWindowIcon(QIcon(icono))
        self.resize(1560, 900)
        self.setAcceptDrops(True)
        self.motor, self.trab, self.escritor, self.ult_info = None, None, None, None
        raiz = QWidget(objectName="raiz")
        self.setCentralWidget(raiz)
        col = QVBoxLayout(raiz)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)

        # ===== barra de mando =====
        mando = QFrame(objectName="mando")
        mando.setFixedHeight(54)
        mh = QHBoxLayout(mando)
        mh.setContentsMargins(16, 0, 14, 0)
        logo = QLabel()
        ojo = QPixmap(os.path.join(AQUI, "app_datos", "logo_ojo.png"))
        logo.setPixmap(ojo.scaledToHeight(34, Qt.SmoothTransformation) if not ojo.isNull() else self._logo(30))
        mh.addWidget(logo)
        mt = QVBoxLayout()
        mt.setSpacing(0)
        mt.addStretch()
        mt.addWidget(QLabel("MR TECHNOLOGIES", objectName="marca"))
        mt.addWidget(QLabel("INTELLIGENCE PLATFORM", objectName="submarca"))
        mt.addStretch()
        mh.addLayout(mt)
        mh.addSpacing(34)
        self.pestanas = {}
        for nombre, fn in (("OPERACIONES", self.ver_vivo), ("MULTIPANTALLA", lambda: self.b_multi.click()),
                           ("ANALIZAR VIDEOS", self.ver_analizador)):
            b = QPushButton(nombre, objectName="pestana")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, n=nombre, f=fn: (self._marcar_pestana(n), f()))
            mh.addWidget(b)
            self.pestanas[nombre] = b
        self.pestanas["OPERACIONES"].setChecked(True)
        mh.addStretch()
        self.chip_ia = QLabel("IA —", objectName="chip")
        self.chip_obj = QLabel("OBJ 0", objectName="chip")
        self.chip_gpu = QLabel("GPU —", objectName="chip")
        self.chip_vivo = QLabel("● EN LÍNEA", objectName="chip")
        for c in (self.chip_ia, self.chip_obj, self.chip_gpu, self.chip_vivo):
            c.setFixedHeight(26)
            mh.addWidget(c, 0, Qt.AlignVCenter)
        self.reloj = QLabel("", objectName="reloj")
        mh.addWidget(self.reloj)
        col.addWidget(mando)

        fila = QHBoxLayout()
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(0)
        col.addLayout(fila, 1)

        # ===== izquierda: fuentes =====
        lat = QFrame(objectName="lateral")
        lat.setFixedWidth(248)
        lv = QVBoxLayout(lat)
        lv.setContentsMargins(12, 4, 12, 12)
        lv.setSpacing(2)
        lv.addWidget(QLabel("01  FUENTES", objectName="seccion"))
        for txt, fn in (("▸  Abrir video", self.abrir_video), ("◉  Webcam", self.abrir_webcam),
                        ("⌁  Cámara Wi-Fi (RTSP)", self.abrir_rtsp), ("▣  Analizar videos", self.ver_analizador),
                        ("◫  Ver en vivo", self.ver_vivo)):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            lv.addWidget(b)
        lv.addWidget(QLabel("02  HERRAMIENTAS", objectName="seccion"))
        self.b_linea = QPushButton("⟋  Línea de conteo")
        self.b_linea.setCheckable(True)
        self.b_linea.clicked.connect(self._modo_linea)
        lv.addWidget(self.b_linea)
        self._puntos_linea = None
        lv.addWidget(QLabel("03  CONECTADOS", objectName="seccion"))
        self.lista = QListWidget()
        self.lista.itemClicked.connect(self.ver_remoto)
        lv.addWidget(self.lista, 1)
        lv.addWidget(QLabel("04  MODELO", objectName="seccion"))
        self.modelo = QComboBox()
        self.modelo.addItems(["Rápido · 640 px", "Preciso · 1280 px"])
        self.modelo.setCurrentIndex(1)
        lv.addWidget(self.modelo)
        fila.addWidget(lat)

        # ===== centro: visor =====
        centro = QVBoxLayout()
        centro.setSpacing(0)
        self.lienzo = v1.Lienzo()
        self.lienzo.clic.connect(self.clic_lienzo)
        self.pila = QStackedWidget()
        self.pila.addWidget(self.lienzo)
        self.mosaico = v1.Mosaico()
        self.mosaico.elegir.connect(self.ver_desde_mosaico)
        self.pila.addWidget(self.mosaico)
        self.analizador = v1.PaginaAnalizador()
        self.pila.addWidget(self.analizador)
        centro.addWidget(self.pila, 1)
        barra = QFrame(objectName="barra")
        bh = QHBoxLayout(barra)
        bh.setContentsMargins(12, 7, 12, 7)
        bh.setSpacing(6)
        self.b_pausa = self._boton("⏯  Pausa", self.pausar, checable=True)
        self.b_lock = self._boton("◎  Lock", self.cambiar_lock, checable=True)
        self.b_rec = self._boton("●  Grabar", self.grabar, checable=True, nombre="rec")
        self.b_cap = self._boton("⤓  Captura", self.captura)
        self.b_full = self._boton("⛶  Pantalla completa", self.completa)
        self.b_cerrar = self._boton("✕  Quitar video", self.quitar)
        self.b_multi = self._boton("▦  Multipantalla", self.multipantalla, checable=True)
        for b in (self.b_multi, self.b_cerrar, self.b_pausa, self.b_lock, self.b_rec, self.b_cap):
            bh.addWidget(b)
        bh.addStretch()
        self.estado = QLabel("SISTEMA LISTO", objectName="estado")
        bh.addWidget(self.estado)
        bh.addWidget(self.b_full)
        centro.addWidget(barra)
        fila.addLayout(centro, 1)

        # ===== derecha: inteligencia =====
        der = QFrame(objectName="derecha")
        der.setFixedWidth(312)
        dv = QVBoxLayout(der)
        dv.setContentsMargins(12, 4, 12, 12)
        dv.addWidget(QLabel("05  INTELIGENCIA", objectName="seccion"))
        rej = QGridLayout()
        rej.setSpacing(6)
        self.kpi, self._tarjetas, self._destello = {}, {}, {}
        for i, (clave, nombre) in enumerate((("PER", "PERSONAS"), ("VEH", "VEHÍCULOS"), ("ANI", "ANIMALES"), ("ACT", "ACTIVOS"),
                                             ("AB", "FLUJO ▶"), ("BA", "FLUJO ◀"))):
            t = QFrame(objectName="tarjeta")
            tv = QVBoxLayout(t)
            tv.setContentsMargins(10, 8, 10, 8)
            tv.setSpacing(0)
            n = QLabel("0", objectName="num")
            tv.addWidget(n)
            tv.addWidget(QLabel(nombre, objectName="numsub"))
            rej.addWidget(t, i // 2, i % 2)
            self.kpi[clave] = n
            self._tarjetas[clave] = t
        dv.addLayout(rej)
        dv.addWidget(QLabel("06  OBJETIVOS", objectName="seccion"))
        self.tabla = QTableWidget(0, 4)
        self.tabla.setHorizontalHeaderLabels(["ID", "CLASE", "ESTADO", "DIST"])
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tabla.setShowGrid(False)
        self.tabla.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabla.cellClicked.connect(self.fijar_desde_tabla)
        dv.addWidget(self.tabla, 1)
        dv.addWidget(QLabel("07  ASISTENTE", objectName="seccion"))
        self.ia_texto = QTextEdit(objectName="respuesta", readOnly=True)
        self.ia_texto.setPlaceholderText("Pregunta por lo que ve la cámara o por lo que pasó hoy. La IA corre en esta PC, sin internet.")
        self.ia_texto.setFixedHeight(118)
        dv.addWidget(self.ia_texto)
        self.ia_pregunta = QLineEdit(placeholderText="¿Cuántas personas hay?", maxLength=400)
        self.ia_pregunta.returnPressed.connect(lambda: self.preguntar_ia("pregunta"))
        dv.addWidget(self.ia_pregunta)
        ih = QHBoxLayout()
        self.ia_botones = [self._boton("¿Qué ves?", lambda: self.preguntar_ia("ver")), self._boton("Resumen del día", lambda: self.preguntar_ia("dia"))]
        for b in self.ia_botones:
            ih.addWidget(b)
        dv.addLayout(ih)
        self.respondio.connect(self._mostrar_ia)
        self._ia_ocupada, self._enviada = False, None
        dv.addWidget(QLabel("08  ATAJOS", objectName="seccion"))
        at = QLabel("ESPACIO pausa · K lock · R grabar\nS captura · F pantalla completa")
        at.setStyleSheet(f"color:{T2};font:10px Consolas;line-height:150%")
        dv.addWidget(at)
        fila.addWidget(der)
        self.laterales = (lat, der, barra, mando)

        for tecla, fn in ((Qt.Key_Space, lambda: self.b_pausa.click()), (Qt.Key_K, lambda: self.b_lock.click()),
                          (Qt.Key_R, lambda: self.b_rec.click()), (Qt.Key_S, self.captura), (Qt.Key_F, self.completa),
                          (Qt.Key_Escape, self.salir_completa)):
            a = QAction(self)
            a.setShortcut(QKeySequence(tecla))
            a.triggered.connect(fn)
            self.addAction(a)
        self.t_lista = QTimer(self, timeout=lambda: (self.actualizar_remotos(), self._sync_mosaico()))
        self.t_lista.start(3000)
        self.t_mando = QTimer(self, timeout=self._refrescar_mando)
        self.t_mando.start(500)
        self._t_ia, self._n_ia = time.time(), 0
        self._kpi_meta, self._kpi_val = {}, {k: 0.0 for k in self.kpi}
        self.t_anim = QTimer(self, timeout=self._animar)      # 60 fps: números que cuentan y punto que late
        self.t_anim.start(16)
        self._fase = 0.0
        self.pila.currentChanged.connect(self._fundir_pagina)
        self.actualizar_remotos()
        threading.Thread(target=self._vigilar_gpu, daemon=True).start()

    def _animar(self):
        """Números de las tarjetas que cuentan hacia su valor y el punto de estado que late."""
        for k, f in list(self._destello.items()):     # borde rojo que se apaga suave cuando cambia un número
            f = max(0.0, f - 0.035)
            self._destello[k] = f
            self._tarjetas[k].setStyleSheet(f"QFrame#tarjeta {{ border-color: rgba(232,52,60,{f:.2f}); }}" if f > 0 else "")
            if f <= 0:
                del self._destello[k]
        for k, lab in self.kpi.items():
            meta = float(self._kpi_meta.get(k, 0))
            v = self._kpi_val[k]
            if int(round(meta)) != int(round(getattr(self, "_kpi_ult", {}).get(k, meta))):
                self._destello[k] = 1.0
            self._kpi_ult = getattr(self, "_kpi_ult", {})
            self._kpi_ult[k] = meta
            if abs(meta - v) > 0.01:
                v += (meta - v) * 0.10
                if abs(meta - v) < 0.5:
                    v = meta
                self._kpi_val[k] = v
                lab.setText(str(int(round(v))))
        self._fase = (self._fase + 0.016) % 1.6
        a = 0.45 + 0.55 * abs(1 - self._fase / 0.8)
        vivo = self._analizando()
        col = "232,52,60" if getattr(self, "escritor", None) else ("111,208,140" if vivo else "143,153,168")
        self.chip_vivo.setStyleSheet(f"color: rgba({col},{a:.2f});")

    def _fundir_pagina(self, _i):
        """Cambio de pestaña con fundido y pequeño deslizamiento."""
        w = self.pila.currentWidget()
        ef = QGraphicsOpacityEffect(w)
        w.setGraphicsEffect(ef)
        a = QPropertyAnimation(ef, b"opacity", w)
        a.setDuration(320)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        a.setEasingCurve(QEasingCurve.OutCubic)
        a.finished.connect(lambda: w.setGraphicsEffect(None))
        a.start()
        self._anim_pag = a

    def entrada_escalonada(self):
        """Al abrir: barra de mando, columnas y barra inferior entran una tras otra (fundido + deslizamiento)."""
        grupo = QParallelAnimationGroup(self)       # todas a la vez, cada una 90 ms después de la anterior
        desp = {"mando": QPoint(0, -14), "lateral": QPoint(-18, 0), "derecha": QPoint(18, 0), "barra": QPoint(0, 14)}
        for w in self.laterales:
            ef = QGraphicsOpacityEffect(w)
            ef.setOpacity(0.0)
            w.setGraphicsEffect(ef)
        for i, w in enumerate((self.laterales[3], self.laterales[0], self.laterales[1], self.laterales[2])):
            sec = QSequentialAnimationGroup(grupo)
            sec.addPause(90 * i)
            par = QParallelAnimationGroup(sec)
            ef = w.graphicsEffect()
            a = QPropertyAnimation(ef, b"opacity", par)
            a.setDuration(620)
            a.setStartValue(0.0)
            a.setEndValue(1.0)
            a.setEasingCurve(QEasingCurve.OutCubic)
            par.addAnimation(a)
            fin = w.pos()
            m = QPropertyAnimation(w, b"pos", par)
            m.setDuration(680)
            m.setStartValue(fin + desp.get(w.objectName(), QPoint()))
            m.setEndValue(fin)
            m.setEasingCurve(QEasingCurve.OutQuint)
            par.addAnimation(m)
            sec.addAnimation(par)
            grupo.addAnimation(sec)
        grupo.finished.connect(lambda: [w.setGraphicsEffect(None) for w in self.laterales])
        grupo.start()
        self._anim_ent = grupo

    def precargar_motor(self):
        """En segundo plano, apenas abre la app: carga y calienta los modelos (detector rápido y preciso, especies,
        verificador, pose). El primer video ya no espera 5-10 s a que cargue la IA."""
        self._precarga = "cargando"
        try:
            import rastreador as R
            act = v1.modelos_activos()
            R.precargar([act["preciso"], act["rapido"]])
            self._precarga = "listo"
        except Exception:
            self._precarga = "error"

    def _modo_linea(self, activo):
        """Línea de conteo: dos clics en el video la dibujan; volver a tocar el botón la quita."""
        if activo:
            self._puntos_linea = []
            self.estado.setText("LÍNEA DE CONTEO: toca el PRIMER punto en el video")
        else:
            self._puntos_linea = None
            if self.motor:
                self.motor.poner_linea(None)
            self.estado.setText("LÍNEA DE CONTEO apagada")

    def clic_lienzo(self, x, y):
        if self._puntos_linea is not None and self.motor:
            e = getattr(self.motor, "escala_entrada", 1.0) or 1.0
            self._puntos_linea.append((x / e, y / e))
            if len(self._puntos_linea) == 1:
                self.estado.setText("LÍNEA DE CONTEO: toca el SEGUNDO punto")
            else:
                (a, b), (c, d) = self._puntos_linea
                self.motor.poner_linea((a, b, c, d))
                self._puntos_linea = None
                self.estado.setText("LÍNEA DE CONTEO activa · vuelve a tocar el botón para quitarla")
            return
        super().clic_lienzo(x, y)

    def _analizando(self):
        """¿Hay una cámara o video analizándose AHORA? Si la fuente se cortó, su hilo ya terminó aunque siga guardado en self.trab."""
        return isinstance(self.trab, v1.Trabajador) and self.trab.isRunning()

    def preguntar_ia(self, que):
        """La IA local contesta en otro hilo: el video no se detiene."""
        texto = self.ia_pregunta.text().strip()
        if self._ia_ocupada or (que == "pregunta" and not texto):
            return
        activo = self.trab is not None and self.trab.isRunning()      # también un celular o cámara del servidor (sin conteo)
        info, img = (self.ult_info, self.lienzo.cuadro_limpio()) if activo else (None, None)
        if que == "ver" and img is None:
            self.ia_texto.setPlainText("Abre una cámara o un video y vuelve a tocar «¿Qué ves?».")
            return
        self._ia_ocupada = True
        self._enviada = texto if que == "pregunta" else None
        for w in self.ia_botones:         # la caja se queda prendida: si se apaga, el foco brinca y lo que se teclea dispara atajos (R graba)
            w.setEnabled(False)
        if self._enviada:
            self.ia_pregunta.selectAll()  # lo siguiente que se escriba reemplaza la pregunta que ya se mandó
        self.ia_texto.setPlainText("Pensando… la primera vez tarda unos segundos en abrir.")

        def pensar():
            bien = False
            try:
                import ia_local as IA
                try:
                    r = IA.describir(img) if que == "ver" else IA.resumir_eventos() if que == "dia" else IA.preguntar(texto, info, img)
                    bien = True
                except IA.IAFallo as e:
                    r = str(e)
            except Exception as e:
                r = f"La IA local falló: {e}"
            self.respondio.emit(r, bien)
        threading.Thread(target=pensar, daemon=True).start()

    def _mostrar_ia(self, r, bien=True):
        self._ia_ocupada = False
        for w in self.ia_botones:
            w.setEnabled(True)
        self.ia_texto.setPlainText(r)
        if bien and self._enviada and self.ia_pregunta.text().strip() == self._enviada:
            self.ia_pregunta.clear()      # solo la pregunta ya contestada: ni lo que se esté escribiendo ni una que falló

    def _marcar_pestana(self, nombre):
        for n, b in self.pestanas.items():
            b.setChecked(n == nombre)

    def nuevo_cuadro(self, img, info):
        super().nuevo_cuadro(img, info)
        self._n_ia += 1

    def _refrescar_mando(self):
        self.reloj.setText(time.strftime("%Y-%m-%d  %H:%M:%S"))
        gpu = getattr(self.lienzo, "gpu", "") or "GPU —"
        self.chip_gpu.setText(gpu.replace(" · ", "  "))
        dt = time.time() - self._t_ia
        if dt >= 1.0:
            self.chip_ia.setText(f"VIDEO {self._n_ia / dt:4.0f} FPS")
            self._t_ia, self._n_ia = time.time(), 0
        info = self.ult_info or {}
        vivo = self._analizando()
        objs = info.get("objetivos", []) if vivo else []
        self.chip_obj.setText(f"OBJ {len(objs)}")
        cn = info.get("conteo") or {}
        cuenta = {"PER": 0, "VEH": 0, "ANI": 0, "ACT": 0, "AB": cn.get("ab", 0), "BA": cn.get("ba", 0)}
        for o in objs:
            f = o.get("familia", "")
            if f in cuenta:
                cuenta[f] += 1
            cuenta["ACT"] += 1 if o.get("activo") else 0
        self._kpi_meta = cuenta
        pre = getattr(self, "_precarga", "")
        self.chip_vivo.setText("● GRABANDO" if self.escritor else ("● ANALIZANDO" if vivo else
                               ("● CARGANDO IA" if pre == "cargando" else "● EN LÍNEA")))


def main():
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("MR Technologies")
    app.setStyleSheet(ESTILO)
    v = CentroMando()

    def mostrar():
        v.setWindowOpacity(0.0)
        v.show()
        a = QPropertyAnimation(v, b"windowOpacity", v)
        a.setDuration(600)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        a.setEasingCurve(QEasingCurve.OutCubic)
        a.start()
        v._anim = a
        QTimer.singleShot(30, v.entrada_escalonada)
        threading.Thread(target=v.precargar_motor, daemon=True).start()
        if "--youtube" in sys.argv:
            enlace = sys.argv[sys.argv.index("--youtube") + 1]

            def abrir_youtube():
                try:
                    import yt_dlp
                    with yt_dlp.YoutubeDL({"quiet": True, "format": "best[height<=1080]/best"}) as y:
                        info = y.extract_info(enlace, download=False)
                    v.iniciar_local(info["url"], "YouTube · " + (info.get("title") or "en vivo")[:30], en_vivo=False)
                except Exception as e:
                    v.estado.setText(f"No pude abrir YouTube: {e}")
            QTimer.singleShot(400, abrir_youtube)

    if "--sin-entrada" in sys.argv:
        mostrar()
    else:
        import mr_splash
        e = mr_splash.Entrada()
        e.centrar(app.primaryScreen())
        e.terminada.connect(mostrar)
        e.show()
        v._entrada = e
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
