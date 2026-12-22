from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel,
    QCheckBox, QDoubleSpinBox, QComboBox, QTableWidget,
    QTableWidgetItem, QHeaderView, QPushButton, QFrame, QFileDialog
)
from qgis.core import (
    Qgis, QgsProject, QgsLineSymbol, QgsRendererCategory,
    QgsCategorizedSymbolRenderer, QgsPalLayerSettings,
    QgsVectorLayerSimpleLabeling, QgsTextFormat, QgsTextBufferSettings
)
from ..styles.theme import DARK_SLATE_QSS

class DialogMapaTematicoLimites(QDialog):
    ESTILOS = [
        ("LA1: Cerca", "#F59E0B", "dash"),
        ("LA2: Muro", "#EF4444", "solid"),
        ("LA3: Estrada", "#94A3B8", "dash dot"),
        ("LA4: Vala", "#D97706", "dot"),
        ("LA5: Canal", "#06B6D4", "dash dot dot"),
        ("LA6: Linha ideal", "#A855F7", "dash"),
        ("LA7: Limite artificial não tipificado", "#F97316", "solid"),
        ("LN1: Corpo d'água ou curso d'água", "#0284C7", "solid"),
        ("LN2: Linha de cumeada", "#84CC16", "dash dot"),
        ("LN3: Grota", "#10B981", "dot"),
        ("LN4: Crista de encosta", "#22C55E", "dash"),
        ("LN5: Pé de encosta", "#14B8A6", "dash dot"),
        ("LN6: Limite natural não tipificado", "#0D9488", "solid"),
        ("", "#CBD5E1", "solid")
    ]

    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("4.3 Mapa Temático de Limites (ABNT / INCRA)")
        self.setMinimumSize(880, 560)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()
        self._refresh_summary()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)

        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("4.3 MAPA TEMÁTICO DE LIMITES (ABNT / INCRA — LA1..LA7 E LN1..LN6)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Aplica simbologia categorizada por tipo de limite na camada LIMITES_IMOVEL e configura rótulos para planta.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t); hlay.addWidget(s)
        main.addWidget(hdr)

        cfg = QGroupBox("Opções de Simbologia e Rotulagem")
        clay = QHBoxLayout(cfg)
        clay.addWidget(QLabel("Agrupar por:"))
        self.cmb_mode = QComboBox()
        self.cmb_mode.addItems(["Subtipo detalhado (LA1..LA7 / LN1..LN6)", "Classe geral (LA / LN)"])
        self.cmb_mode.currentIndexChanged.connect(self._refresh_summary)
        clay.addWidget(self.cmb_mode)

        clay.addSpacing(12)
        clay.addWidget(QLabel("Espessura (mm):"))
        self.spn_width = QDoubleSpinBox()
        self.spn_width.setRange(0.2, 3.0); self.spn_width.setValue(0.8); self.spn_width.setSingleStep(0.1)
        clay.addWidget(self.spn_width)

        clay.addSpacing(12)
        self.chk_labels = QCheckBox("Exibir rótulos (tipo + confrontante)")
        self.chk_labels.setChecked(True)
        clay.addWidget(self.chk_labels)
        clay.addStretch()
        main.addWidget(cfg)

        t_style = "QTableWidget { background-color: #0F131A; color: #E2E8F0; gridline-color: #334155; } QHeaderView::section { background-color: #1B222E; color: #38BDF8; padding: 5px; border: 1px solid #334155; }"
        self.tbl = QTableWidget(0, 5)
        self.tbl.setHorizontalHeaderLabels(["Categoria", "Cor", "Traço", "Trechos", "Extensão (m)"])
        hdr_v = self.tbl.horizontalHeader()
        for idx, w in enumerate([310, 100, 110, 90, 130]):
            hdr_v.setSectionResizeMode(idx, QHeaderView.Interactive)
            self.tbl.setColumnWidth(idx, w)
        hdr_v.setStretchLastSection(True)
        self.tbl.setStyleSheet(t_style)
        main.addWidget(self.tbl, 1)

        footer = QHBoxLayout()
        btn_apply = QPushButton("Aplicar Estilo Temático")
        btn_apply.setObjectName("BtnSuccess")
        btn_apply.clicked.connect(self._apply_style)
        footer.addWidget(btn_apply)

        btn_qml = QPushButton("Exportar Estilo (.qml)")
        btn_qml.setObjectName("BtnPrimary")
        btn_qml.clicked.connect(self._export_qml)
        footer.addWidget(btn_qml)

        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)
    def _get_layer(self):
        return next(iter(QgsProject.instance().mapLayersByName("LIMITES_IMOVEL")), None)

    def _active_specs(self):
        if self.cmb_mode.currentIndex() == 1:
            return [
                ("LA", "LA — Limite Artificial", "#F59E0B", "dash"),
                ("LN", "LN — Limite Natural", "#0284C7", "solid"),
                ("", "Não classificado", "#CBD5E1", "solid")
            ]
        return [
            (cod, cod if cod else "Não classificado", cor, traco)
            for cod, cor, traco in self.ESTILOS
        ]

    def _refresh_summary(self):
        self.tbl.setRowCount(0)
        lvl = self._get_layer()
        campo = "classe" if self.cmb_mode.currentIndex() == 1 else "subtipo"
        contagem = {}
        extensao = {}
        if lvl:
            for f in lvl.getFeatures():
                k = str(f[campo] or "").strip() if campo in f.fields().names() else ""
                contagem[k] = contagem.get(k, 0) + 1
                extensao[k] = extensao.get(k, 0.0) + (f.geometry().length() if f.hasGeometry() else 0.0)

        for cod, rotulo, cor, traco in self._active_specs():
            r = self.tbl.rowCount()
            self.tbl.insertRow(r)
            vals = [rotulo, cor, traco, str(contagem.get(cod, 0)), f"{extensao.get(cod, 0.0):.2f}"]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(val)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if c == 1:
                    it.setForeground(QColor(cor))
                self.tbl.setItem(r, c, it)

    def _apply_style(self):
        lvl = self._get_layer()
        if not lvl:
            self.iface.messageBar().pushMessage(
                "GeoWork 4.3",
                "Camada LIMITES_IMOVEL não encontrada. Salve antes na 4.1 ou 4.2.",
                level=Qgis.Warning,
                duration=4
            )
            return

        campo = "classe" if self.cmb_mode.currentIndex() == 1 else "subtipo"
        larg = str(round(self.spn_width.value(), 2))
        cats = []
        for cod, rotulo, cor, traco in self._active_specs():
            sym = QgsLineSymbol.createSimple({
                "line_color": cor,
                "line_width": larg,
                "line_style": traco,
                "capstyle": "round",
                "joinstyle": "round"
            })
            cats.append(QgsRendererCategory(cod, sym, rotulo))

        lvl.setRenderer(QgsCategorizedSymbolRenderer(campo, cats))

        if self.chk_labels.isChecked():
            pal = QgsPalLayerSettings()
            pal.isExpression = True
            pal.fieldName = "trim(coalesce(\"subtipo\", '') || CASE WHEN coalesce(\"confrontante\", '') <> '' THEN ' - ' || \"confrontante\" ELSE '' END)"
            pal.placement = Qgis.LabelPlacement.Line
            fmt = QgsTextFormat()
            fmt.setSize(8)
            fmt.setColor(QColor("#F8FAFC"))
            buf = QgsTextBufferSettings()
            buf.setEnabled(True)
            buf.setSize(0.8)
            buf.setColor(QColor("#0F131A"))
            fmt.setBuffer(buf)
            pal.setFormat(fmt)
            lvl.setLabeling(QgsVectorLayerSimpleLabeling(pal))
            lvl.setLabelsEnabled(True)
        else:
            lvl.setLabelsEnabled(False)

        lvl.triggerRepaint()
        self.iface.layerTreeView().refreshLayerSymbology(lvl.id())
        self.iface.mapCanvas().refreshAllLayers()
        self._refresh_summary()
        self.iface.messageBar().pushMessage("GeoWork 4.3", "Mapa temático aplicado em LIMITES_IMOVEL!", level=Qgis.Success, duration=4)

    def _export_qml(self):
        lvl = self._get_layer()
        if not lvl:
            self.iface.messageBar().pushMessage("GeoWork 4.3", "Camada LIMITES_IMOVEL não encontrada.", level=Qgis.Warning, duration=4)
            return
        arq, _ = QFileDialog.getSaveFileName(self, "Salvar Estilo QML", "limites_abnt_incra.qml", "Estilo QGIS (*.qml)")
        if arq:
            msg, ok = lvl.saveNamedStyle(arq)
            lvl_msg = Qgis.Success if ok else Qgis.Warning
            self.iface.messageBar().pushMessage("GeoWork 4.3", msg or "Estilo QML exportado!", level=lvl_msg, duration=4)
    def _get_layer(self):
        return next(iter(QgsProject.instance().mapLayersByName("LIMITES_IMOVEL")), None)

    def _active_specs(self):
        if self.cmb_mode.currentIndex() == 1:
            return [
                ("LA", "LA — Limite Artificial", "#F59E0B", "dash"),
                ("LN", "LN — Limite Natural", "#0284C7", "solid"),
                ("", "Não classificado", "#CBD5E1", "solid")
            ]
        return [
            (cod, cod if cod else "Não classificado", cor, traco)
            for cod, cor, traco in self.ESTILOS
        ]

    def _refresh_summary(self):
        self.tbl.setRowCount(0)
        lvl = self._get_layer()
        campo = "classe" if self.cmb_mode.currentIndex() == 1 else "subtipo"
        contagem = {}
        extensao = {}
        if lvl:
            for f in lvl.getFeatures():
                k = str(f[campo] or "").strip() if campo in f.fields().names() else ""
                contagem[k] = contagem.get(k, 0) + 1
                extensao[k] = extensao.get(k, 0.0) + (f.geometry().length() if f.hasGeometry() else 0.0)

        for cod, rotulo, cor, traco in self._active_specs():
            r = self.tbl.rowCount()
            self.tbl.insertRow(r)
            vals = [rotulo, cor, traco, str(contagem.get(cod, 0)), f"{extensao.get(cod, 0.0):.2f}"]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(val)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if c == 1:
                    it.setForeground(QColor(cor))
                self.tbl.setItem(r, c, it)

    def _apply_style(self):
        lvl = self._get_layer()
        if not lvl:
            self.iface.messageBar().pushMessage(
                "GeoWork 4.3",
                "Camada LIMITES_IMOVEL não encontrada. Salve antes na 4.1 ou 4.2.",
                level=Qgis.Warning,
                duration=4
            )
            return

        campo = "classe" if self.cmb_mode.currentIndex() == 1 else "subtipo"
        larg = str(round(self.spn_width.value(), 2))
        cats = []
        for cod, rotulo, cor, traco in self._active_specs():
            sym = QgsLineSymbol.createSimple({
                "line_color": cor,
                "line_width": larg,
                "line_style": traco,
                "capstyle": "round",
                "joinstyle": "round"
            })
            cats.append(QgsRendererCategory(cod, sym, rotulo))

        lvl.setRenderer(QgsCategorizedSymbolRenderer(campo, cats))

        if self.chk_labels.isChecked():
            pal = QgsPalLayerSettings()
            pal.isExpression = True
            pal.fieldName = "trim(coalesce(\"subtipo\", '') || CASE WHEN coalesce(\"confrontante\", '') <> '' THEN ' - ' || \"confrontante\" ELSE '' END)"
            pal.placement = Qgis.LabelPlacement.Line
            fmt = QgsTextFormat()
            fmt.setSize(8)
            fmt.setColor(QColor("#F8FAFC"))
            buf = QgsTextBufferSettings()
            buf.setEnabled(True)
            buf.setSize(0.8)
            buf.setColor(QColor("#0F131A"))
            fmt.setBuffer(buf)
            pal.setFormat(fmt)
            lvl.setLabeling(QgsVectorLayerSimpleLabeling(pal))
            lvl.setLabelsEnabled(True)
        else:
            lvl.setLabelsEnabled(False)

        lvl.triggerRepaint()
        self.iface.layerTreeView().refreshLayerSymbology(lvl.id())
        self.iface.mapCanvas().refreshAllLayers()
        self._refresh_summary()
        self.iface.messageBar().pushMessage("GeoWork 4.3", "Mapa temático aplicado em LIMITES_IMOVEL!", level=Qgis.Success, duration=4)

    def _export_qml(self):
        lvl = self._get_layer()
        if not lvl:
            self.iface.messageBar().pushMessage("GeoWork 4.3", "Camada LIMITES_IMOVEL não encontrada.", level=Qgis.Warning, duration=4)
            return
        arq, _ = QFileDialog.getSaveFileName(self, "Salvar Estilo QML", "limites_abnt_incra.qml", "Estilo QGIS (*.qml)")
        if arq:
            msg, ok = lvl.saveNamedStyle(arq)
            lvl_msg = Qgis.Success if ok else Qgis.Warning
            self.iface.messageBar().pushMessage("GeoWork 4.3", msg or "Estilo QML exportado!", level=lvl_msg, duration=4)