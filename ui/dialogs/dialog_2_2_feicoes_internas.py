from qgis.PyQt.QtCore import Qt, QVariant
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel,
    QListWidget, QListWidgetItem, QCheckBox, QPushButton, QFrame
)
from qgis.core import (
    Qgis, QgsProject, QgsVectorLayer, QgsField,
    QgsFillSymbol, QgsLineSymbol, QgsDefaultValue, QgsEditFormConfig
)
from ..styles.theme import DARK_SLATE_QSS

INTERNAL_CLASSES = [
    ("APP - Área de Preservação Permanente", "APP_PRESERVACAO", "Polygon", "#10B981"),
    ("Reserva Legal (RL)", "RESERVA_LEGAL", "Polygon", "#15803D"),
    ("Remanescente de Vegetação Nativa", "VEGETACAO_NATIVA", "Polygon", "#22C55E"),
    ("Área Rural Consolidada (Lavoura/Pastagem)", "AREA_CONSOLIDADA", "Polygon", "#EAB308"),
    ("Benfeitorias / Edificações / Açude", "BENFEITORIAS", "Polygon", "#F97316"),
    ("Hidrografia (Rios, Córregos e Drenagens)", "HIDROGRAFIA_RIOS", "LineString", "#0EA5E9"),
    ("Estradas, Acessos e Servidões", "ESTRADAS_ACESSOS", "LineString", "#A8A29E"),
    ("Cercas Internas e Carreadores", "CERCAS_INTERNAS", "LineString", "#EC4899"),
]

class DialogFeicoesInternas(QDialog):
    def _aplicar_rotulo_area(self, vl):
        if vl is None or vl.geometryType() not in (1, 2):
            return
        from qgis.PyQt.QtGui import QColor, QFont
        from qgis.core import (
            QgsPalLayerSettings,
            QgsTextBufferSettings,
            QgsTextFormat,
            QgsVectorLayerSimpleLabeling,
        )
        regras = [
            (("RESERVA",), "Reserva Legal"),
            (("CONSOLIDADA", "LAVOURA", "PASTAGEM"), "Área Rural Consolidada"),
            (("REMANESCENTE", "VEGETACAO", "VEGETAÇÃO", "NATIVA"), "Remanescente de Vegetação Nativa"),
            (("BENFEITORIA", "EDIFICAC", "EDIFICAÇ", "ACUDE", "AÇUDE"), "Benfeitorias"),
            (("HIDRO", "RIO", "CORREGO", "CÓRREGO", "DRENAGEM"), "Hidrografia"),
            (("ESTRADA", "ACESSO", "SERVID"), "Estradas e Acessos"),
            (("CERCA", "CARREADOR"), "Cercas Internas"),
            (("APP", "PRESERVAC", "PRESERVAÇÃO"), "APP"),
        ]
        chave = vl.name().strip().upper()
        titulo = next(
            (rot for kws, rot in regras if any(k in chave for k in kws)),
            None,
        )
        if titulo is None:
            return
        crs_dest = (
            self.iface.mapCanvas().mapSettings().destinationCrs().authid()
            or "EPSG:31982"
        )
        geom_m = f"transform($geometry, layer_property(@layer, 'crs'), '{crs_dest}')"
        quebra = chr(92) + "n"
        pal = QgsPalLayerSettings()
        pal.isExpression = True
        if vl.geometryType() == 2:
            pal.fieldName = (
                f"'{titulo}{quebra}(' || "
                f"format_number(area({geom_m}), 2, 'pt_BR') || 'm² / ' || "
                f"format_number(area({geom_m}) / 10000, 4, 'pt_BR') || 'ha)'"
            )
        else:
            pal.fieldName = (
                f"'{titulo}{quebra}(' || "
                f"format_number(length({geom_m}), 2, 'pt_BR') || 'm / ' || "
                f"format_number(length({geom_m}) / 1000, 3, 'pt_BR') || 'km)'"
            )
            pal.placement = QgsPalLayerSettings.Line
        pal.multilineAlign = QgsPalLayerSettings.MultiCenter
        fmt = QgsTextFormat()
        fmt.setFont(QFont("Arial", 9, QFont.Bold))
        fmt.setColor(QColor("#F8FAFC"))
        buf = QgsTextBufferSettings()
        buf.setEnabled(True)
        buf.setSize(1.0)
        buf.setColor(QColor("#0F172A"))
        fmt.setBuffer(buf)
        pal.setFormat(fmt)
        vl.setLabeling(QgsVectorLayerSimpleLabeling(pal))
        vl.setLabelsEnabled(True)
        vl.triggerRepaint()

    def _reaplicar_rotulos_2_2(self):
        from qgis.core import QgsMapLayerType
        for lyr in QgsProject.instance().mapLayers().values():
            if lyr.type() == QgsMapLayerType.VectorLayer and lyr.geometryType() in (1, 2):
                self._aplicar_rotulo_area(lyr)
        self.iface.mapCanvas().refresh()

    def _garantir_visivel_acima_fundo(self, vl):
        if vl is None:
            return
        from qgis.core import QgsMapLayerType
        proj = QgsProject.instance()
        root = proj.layerTreeRoot()
        vl.setOpacity(1.0)
        vl.setScaleBasedVisibility(False)
        node = root.findLayer(vl.id())
        cur = node
        while cur is not None:
            cur.setItemVisibilityChecked(True)
            cur = cur.parent()
        root.setHasCustomLayerOrder(True)
        atuais = [lyr for lyr in root.customLayerOrder() if lyr.id() != vl.id()]
        vetores_topo = []
        fundos = []
        for lyr in atuais:
            if lyr.type() == QgsMapLayerType.VectorLayer and lyr.geometryType() == 0:
                vetores_topo.append(lyr)
            elif lyr.type() == QgsMapLayerType.VectorLayer:
                fundos.append(lyr)
        rasters = [lyr for lyr in atuais if lyr.type() != QgsMapLayerType.VectorLayer]
        root.setCustomLayerOrder(vetores_topo + [vl] + fundos + rasters)
        vl.triggerRepaint()
        self.iface.mapCanvas().refreshAllLayers()

    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("2.2 Vetorizar Feições Internas (APP, RL, Rios, Estradas)")
        self.setMinimumSize(580, 480)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(10)

        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("2.2 VETORIZAR FEIÇÕES INTERNAS (APP, RL, RIOS, ESTRADAS)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #10B981;")
        s = QLabel("Cria camadas padronizadas em 02_FEICOES_INTERNAS e ativa a ferramenta de desenho no mapa.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t); hlay.addWidget(s)
        main.addWidget(hdr)

        grp = QGroupBox("Selecione a Classe da Feição Interna")
        glay = QVBoxLayout(grp)
        self.lst_classes = QListWidget()
        self.lst_classes.setStyleSheet("QListWidget { background-color: #0F131A; color: #F8FAFC; border: 1px solid #2E3A4E; border-radius: 4px; } QListWidget::item { padding: 7px; } QListWidget::item:selected { background-color: #2563EB; color: #FFF; }")
        for label, lyr_name, gtype, color in INTERNAL_CLASSES:
            it = QListWidgetItem(f"[{gtype}]  {label}")
            it.setData(Qt.UserRole, (label, lyr_name, gtype, color))
            self.lst_classes.addItem(it)
        self.lst_classes.setCurrentRow(0)
        glay.addWidget(self.lst_classes)

        self.chk_clip = QCheckBox("Recortar automaticamente feições pelo limite do PERIMETRO_IMOVEL ao salvar")
        self.chk_clip.setChecked(True)
        glay.addWidget(self.chk_clip)
        main.addWidget(grp, 1)
        footer = QHBoxLayout()
        btn_rev = QPushButton("Reverter / Remover Camada")
        btn_rev.setObjectName("BtnDanger")
        btn_rev.setCursor(Qt.PointingHandCursor)
        btn_rev.clicked.connect(self._revert_layer)
        footer.addWidget(btn_rev)

        btn_finish = QPushButton("Finalizar / Salvar Edições da Camada")
        btn_finish.setObjectName("BtnPrimary")
        btn_finish.setCursor(Qt.PointingHandCursor)
        btn_finish.clicked.connect(self._finish_editing)
        footer.addWidget(btn_finish)
        footer.addStretch()

        btn_draw = QPushButton("Iniciar Digitalização no Mapa")
        btn_draw.setObjectName("BtnSuccess")
        btn_draw.setCursor(Qt.PointingHandCursor)
        btn_draw.clicked.connect(self._start_digitizing)

        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.reject)

        footer.addWidget(btn_draw)
        footer.addWidget(btn_close)
        main.addLayout(footer)

    def _start_digitizing(self):
        it = self.lst_classes.currentItem()
        if not it: return
        label, lyr_name, gtype, color = it.data(Qt.UserRole)
        proj = QgsProject.instance()
        root = proj.layerTreeRoot()
        mg = root.findGroup("GEOWORK - PROJETO INCRA") or root.insertGroup(0, "GEOWORK - PROJETO INCRA")
        sg = mg.findGroup("02_FEICOES_INTERNAS") or mg.addGroup("02_FEICOES_INTERNAS")

        existing = proj.mapLayersByName(lyr_name)
        if existing:
            vl = existing[0]
        else:
            authid = proj.crs().authid() or "EPSG:31982"
            vl = QgsVectorLayer(f"{gtype}?crs={authid}", lyr_name, "memory")
            vl.dataProvider().addAttributes([
                QgsField("classe", QVariant.String),
                QgsField("descricao", QVariant.String),
                QgsField("area_ha", QVariant.Double),
                QgsField("extensao_m", QVariant.Double),
            ])
            vl.updateFields()
            vl.setDefaultValueDefinition(0, QgsDefaultValue(f"'{label}'"))
            cfg = vl.editFormConfig()
            cfg.setSuppress(QgsEditFormConfig.SuppressOn)
            vl.setEditFormConfig(cfg)
            if gtype == "Polygon":
                sym = QgsFillSymbol.createSimple({"color": color, "outline_color": color, "outline_width": "0.5"})
                sym.setOpacity(0.38)
            else:
                sym = QgsLineSymbol.createSimple({"color": color, "width": "0.65"})
            vl.renderer().setSymbol(sym)
            proj.addMapLayer(vl, False)
            self._garantir_visivel_acima_fundo(vl)
            sg.addLayer(vl)

        self.iface.setActiveLayer(vl)
        if not vl.isEditable():
            vl.startEditing()
        self.iface.actionAddFeature().trigger()
        self.iface.messageBar().pushMessage("GeoWork 2.2", f"Desenhe '{label}' no mapa (botão direito finaliza o traçado).", level=Qgis.Info, duration=5)
        self.accept()

    def _finish_editing(self):
        proj = QgsProject.instance()
        perim_lyrs = proj.mapLayersByName("PERIMETRO_IMOVEL")
        perim_geom = next(perim_lyrs[0].getFeatures()).geometry() if perim_lyrs and perim_lyrs[0].featureCount() > 0 else None

        mg = proj.layerTreeRoot().findGroup("GEOWORK - PROJETO INCRA")
        sg = mg.findGroup("02_FEICOES_INTERNAS") if mg else None
        if not sg: return

        count = 0
        for child in sg.children():
            vl = child.layer()
            if isinstance(vl, QgsVectorLayer):
                if not vl.isEditable(): vl.startEditing()
                idx_a, idx_e = vl.fields().indexOf("area_ha"), vl.fields().indexOf("extensao_m")
                for ft in vl.getFeatures():
                    g = ft.geometry()
                    if not g or g.isEmpty(): continue
                    if self.chk_clip.isChecked() and perim_geom:
                        g_clip = g.intersection(perim_geom)
                        if not g_clip.isEmpty():
                            vl.changeGeometry(ft.id(), g_clip)
                            g = g_clip
                    if idx_a >= 0: vl.changeAttributeValue(ft.id(), idx_a, round(g.area() / 10000.0, 4))
                    if idx_e >= 0: vl.changeAttributeValue(ft.id(), idx_e, round(g.length(), 2))
                    count += 1
                vl.commitChanges()
                vl.triggerRepaint()
        self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage("GeoWork 2.2", f"{count} feição(ões) interna(s) salva(s) e calculada(s)!", level=Qgis.Success, duration=4)
    def _revert_layer(self):
        it = self.lst_classes.currentItem()
        if not it: return
        label, lyr_name, _, _ = it.data(Qt.UserRole)
        proj = QgsProject.instance()
        removed = False
        for lyr in proj.mapLayersByName(lyr_name):
            if lyr.isEditable(): lyr.rollBack()
            proj.removeMapLayer(lyr.id())
            removed = True
        self.iface.mapCanvas().refreshAllLayers()
        msg = f"Camada '{lyr_name}' removida!" if removed else f"Nenhuma camada '{lyr_name}' ativa para remover."
        self.iface.messageBar().pushMessage("GeoWork 2.2", msg, level=Qgis.Warning, duration=3)