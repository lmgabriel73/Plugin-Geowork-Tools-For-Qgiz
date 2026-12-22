import re, json
from qgis.PyQt.QtCore import Qt, QVariant
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox,
    QLabel, QLineEdit, QComboBox, QCheckBox, QPushButton, QFrame, QMessageBox
)
from qgis.core import (
    Qgis, QgsProject, QgsVectorLayer, QgsFeature, QgsGeometry,
    QgsField, QgsFillSymbol, QgsWkbTypes, edit
)
from ..styles.theme import DARK_SLATE_QSS

class DialogLigarPerimetro(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("2.1 Ligar Perímetro (Sentido Horário)")
        self.setMinimumWidth(600)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()
        self._populate_vertex_layers()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(10)

        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("2.1 LIGAR PERÍMETRO (IMÓVEL PRINCIPAL OU CONFRONTANTE / VIZINHO)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #10B981;")
        s = QLabel("Conecta vértices em polígono fechado (Norte -> Sentido Horário) no grupo correspondente.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t); hlay.addWidget(s)
        main.addWidget(hdr)

        grp_src = QGroupBox("Camada de Vértices de Origem")
        srow = QHBoxLayout(grp_src)
        self.cmb_src = QComboBox()
        self.cmb_src.currentIndexChanged.connect(self._on_source_changed)
        srow.addWidget(QLabel("Camada:"))
        srow.addWidget(self.cmb_src, 1)
        main.addWidget(grp_src)

        grp_diag = QGroupBox("Diagnóstico Geométrico dos Vértices")
        form = QFormLayout(grp_diag)
        self.lbl_qtd, self.lbl_orient, self.lbl_norte = QLabel("-"), QLabel("-"), QLabel("-")
        self.lbl_area_ha, self.lbl_area_alq, self.lbl_perim = QLabel("-"), QLabel("-"), QLabel("-")
        for lbl in (self.lbl_qtd, self.lbl_orient, self.lbl_norte, self.lbl_area_ha, self.lbl_area_alq, self.lbl_perim):
            lbl.setStyleSheet("font-weight: bold; color: #F8FAFC;")
        form.addRow("Total de Vértices:", self.lbl_qtd)
        form.addRow("Sentido Atual:", self.lbl_orient)
        form.addRow("Vértice Mais ao Norte:", self.lbl_norte)
        form.addRow("Área Calculada (ha / m²):", self.lbl_area_ha)
        form.addRow("Área em Alqueire Paulista:", self.lbl_area_alq)
        form.addRow("Perímetro Total:", self.lbl_perim)
        main.addWidget(grp_diag)
        grp_opt = QGroupBox("Regras de Fechamento e Destino")
        olay = QVBoxLayout(grp_opt)
        row_nom = QHBoxLayout()
        row_nom.addWidget(QLabel("Nome da Parcela:"))
        self.ed_parcela = QLineEdit()
        row_nom.addWidget(self.ed_parcela, 1)
        olay.addLayout(row_nom)

        self.chk_cw = QCheckBox("Forçar sentido horário e renumerar vértices")
        self.chk_cw.setChecked(True)
        self.chk_north = QCheckBox("Iniciar sequência pelo vértice mais ao Norte (Padrão Norma INCRA)")
        self.chk_north.setChecked(True)
        self.chk_replace = QCheckBox("Substituir perímetro anterior desta parcela (se existir)")
        self.chk_replace.setChecked(True)
        olay.addWidget(self.chk_cw); olay.addWidget(self.chk_north); olay.addWidget(self.chk_replace)
        main.addWidget(grp_opt)

        footer = QHBoxLayout()
        btn_rev = QPushButton("Remover / Reverter Perímetro")
        btn_rev.setObjectName("BtnDanger")
        btn_rev.clicked.connect(self._revert_polygon)
        footer.addWidget(btn_rev)
        footer.addStretch()

        btn_build = QPushButton("Gerar Perímetro Fechado (Concluir)")
        btn_build.setObjectName("BtnSuccess")
        btn_build.clicked.connect(self._build_polygon)
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.reject)
        footer.addWidget(btn_build); footer.addWidget(btn_close)
        main.addLayout(footer)

    def _populate_vertex_layers(self):
        self.cmb_src.blockSignals(True)
        self.cmb_src.clear()
        for lyr in QgsProject.instance().mapLayers().values():
            if isinstance(lyr, QgsVectorLayer) and lyr.geometryType() == QgsWkbTypes.PointGeometry:
                self.cmb_src.addItem(lyr.name(), lyr.id())
        self.cmb_src.blockSignals(False)
        self._on_source_changed()

    def _on_source_changed(self):
        lyr_id = self.cmb_src.currentData()
        vl = QgsProject.instance().mapLayer(lyr_id) if lyr_id else None
        if vl and vl.name() == "VERTICES_IMOVEL":
            den = QgsProject.instance().readEntry("geowork", "denominacao", "IMOVEL_RURAL")[0] or "IMOVEL_RURAL"
            self.ed_parcela.setText(den)
        elif vl:
            self.ed_parcela.setText(vl.name().replace("VERTICES_", ""))
        self._analyze_vertices()

    def _get_ordered_features(self):
        lyr_id = self.cmb_src.currentData()
        vl = QgsProject.instance().mapLayer(lyr_id) if lyr_id else None
        if not vl: return None, []
        has_ord = vl.fields().indexOf("ordem") >= 0
        feats = sorted(vl.getFeatures(), key=lambda f: (f["ordem"] if has_ord else f.id()) or f.id())
        return vl, feats

    def _signed_area(self, pts):
        return sum(pts[i].x() * pts[(i + 1) % len(pts)].y() - pts[(i + 1) % len(pts)].x() * pts[i].y() for i in range(len(pts))) / 2.0

    def _analyze_vertices(self):
        _, feats = self._get_ordered_features()
        if len(feats) < 3:
            self.lbl_qtd.setText(f"{len(feats)} (mínimo 3 vértices necessários)")
            return
        pts = [ft.geometry().asPoint() for ft in feats]
        s_area = self._signed_area(pts)
        area_m2 = abs(s_area)
        is_cw = s_area < 0
        north_ft = max(feats, key=lambda f: f.geometry().asPoint().y())
        geom = QgsGeometry.fromPolygonXY([pts + [pts[0]]])
        self.lbl_qtd.setText(f"{len(feats)} vértices")
        self.lbl_orient.setText("Horário (OK)" if is_cw else "Anti-Horário (será invertido para Horário)")
        self.lbl_norte.setText(f"{north_ft['codigo'] if north_ft.fields().indexOf('codigo')>=0 else north_ft.id()} (N = {north_ft.geometry().asPoint().y():.4f})")
        self.lbl_area_ha.setText(f"{area_m2/10000.0:,.4f} ha  ({area_m2:,.2f} m²)")
        self.lbl_area_alq.setText(f"{area_m2/24200.0:,.4f} alq. paulista")
        self.lbl_perim.setText(f"{geom.length():,.2f} m")
    def _target_names(self, vl):
        if vl.name() == "VERTICES_IMOVEL":
            return "PERIMETRO_IMOVEL", "01_VERTICES_E_PERIMETRO", False
        tag = re.sub(r"[^A-Z0-9_]", "_", (self.ed_parcela.text().strip().upper() or vl.name().replace("VERTICES_", "") or "VIZINHO"))
        return f"PERIMETRO_{tag}", "03_CONFRONTANTES_E_LIMITES", True

    def _build_polygon(self):
        proj = QgsProject.instance()
        vl, feats = self._get_ordered_features()
        if not vl or len(feats) < 3:
            QMessageBox.warning(self, "Aviso", "São necessários pelo menos 3 vértices.")
            return
        poly_name, sub_name, is_viz = self._target_names(vl)
        snap = {str(ft.id()): [ft["ordem"] if ft.fields().indexOf("ordem")>=0 else i+1, ft["codigo"] if ft.fields().indexOf("codigo")>=0 else ""] for i, ft in enumerate(vl.getFeatures())}
        vl.setCustomProperty("geowork_perim_backup", json.dumps(snap))

        if self.chk_north.isChecked():
            idx_n = max(range(len(feats)), key=lambda i: feats[i].geometry().asPoint().y())
            feats = feats[idx_n:] + feats[:idx_n]
        pts = [ft.geometry().asPoint() for ft in feats]
        if self.chk_cw.isChecked() and self._signed_area(pts) > 0:
            feats = [feats[0]] + list(reversed(feats[1:]))
            pts = [ft.geometry().asPoint() for ft in feats]

        if self.chk_cw.isChecked() or self.chk_north.isChecked():
            idx_ord, idx_cod = vl.fields().indexOf("ordem"), vl.fields().indexOf("codigo")
            mode = proj.readEntry("geowork", "coding_mode", "BY_TYPE")[0]
            raw_cred = (proj.readEntry("geowork", "rt_cred", "KLKM")[0] or "KLKM").strip().upper()
            cred = (re.sub(r"[^A-Z]", "", raw_cred)[:4] or "KLKM")
            counters = {"M": 1, "P": 1, "V": 1}
            with edit(vl):
                for i, ft in enumerate(feats, start=1):
                    if idx_ord >= 0: vl.changeAttributeValue(ft.id(), idx_ord, i)
                    if idx_cod >= 0 and not is_viz:
                        t = (ft["tipo"] or "P").strip().upper()
                        if t not in ("M", "P", "V"): t = "P"
                        new_cod = f"{cred}-{t}-{counters[t]:04d}" if mode == "BY_TYPE" else f"Vertice-{t}-{counters[t]:04d}"
                        counters[t] += 1
                        vl.changeAttributeValue(ft.id(), idx_cod, new_cod)
            vl.triggerRepaint()

        root = proj.layerTreeRoot()
        mg = root.findGroup("GEOWORK - PROJETO INCRA") or root.insertGroup(0, "GEOWORK - PROJETO INCRA")
        sg = mg.findGroup(sub_name) or mg.addGroup(sub_name)
        if self.chk_replace.isChecked():
            for old in proj.mapLayersByName(poly_name): proj.removeMapLayer(old.id())

        authid = proj.crs().authid() or "EPSG:31982"
        poly_vl = QgsVectorLayer(f"Polygon?crs={authid}", poly_name, "memory")
        poly_vl.dataProvider().addAttributes([
            QgsField("denominacao", QVariant.String), QgsField("area_ha", QVariant.Double),
            QgsField("area_m2", QVariant.Double), QgsField("perimetro_m", QVariant.Double), QgsField("vertices_qtd", QVariant.Int)
        ])
        poly_vl.updateFields()
        geom = QgsGeometry.fromPolygonXY([pts + [pts[0]]])
        area_m2, perim_m = round(geom.area(), 4), round(geom.length(), 2)
        area_ha = round(area_m2 / 10000.0, 4)
        ft = QgsFeature(poly_vl.fields()); ft.setGeometry(geom)
        ft.setAttributes([self.ed_parcela.text().strip() or poly_name, area_ha, area_m2, perim_m, len(pts)])
        poly_vl.dataProvider().addFeatures([ft]); poly_vl.updateExtents()

        sym_props = {"color": "56,189,248,25", "outline_color": "#38BDF8", "outline_width": "0.6", "outline_style": "dash"} if is_viz else {"color": "239,68,68,35", "outline_color": "#EF4444", "outline_width": "0.65"}
        poly_vl.renderer().setSymbol(QgsFillSymbol.createSimple(sym_props))
        proj.addMapLayer(poly_vl, False); sg.addLayer(poly_vl)
        self.iface.mapCanvas().setExtent(poly_vl.extent()); self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage("GeoWork 2.1", f"{poly_name} criado: {area_ha:.4f} ha | {perim_m:.2f} m.", level=Qgis.Success, duration=4)
        self.accept()

    def _revert_polygon(self):
        proj = QgsProject.instance()
        vl, _ = self._get_ordered_features()
        if not vl: return
        poly_name, _, _ = self._target_names(vl)
        removed = False
        for old in proj.mapLayersByName(poly_name):
            proj.removeMapLayer(old.id()); removed = True
        raw = vl.customProperty("geowork_perim_backup", "")
        if raw:
            snap = json.loads(raw)
            idx_ord, idx_cod = vl.fields().indexOf("ordem"), vl.fields().indexOf("codigo")
            with edit(vl):
                for fid_s, vals in snap.items():
                    fid = int(fid_s)
                    if idx_ord >= 0: vl.changeAttributeValue(fid, idx_ord, vals[0])
                    if idx_cod >= 0: vl.changeAttributeValue(fid, idx_cod, vals[1])
            vl.removeCustomProperty("geowork_perim_backup"); vl.triggerRepaint()
        self.iface.mapCanvas().refreshAllLayers(); self._analyze_vertices()
        self.iface.messageBar().pushMessage("GeoWork 2.1", f"{poly_name} removido!" if removed else "Nenhum perímetro ativo.", level=Qgis.Warning, duration=3)