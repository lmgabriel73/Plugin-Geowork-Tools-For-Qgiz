from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel, QComboBox,
    QDoubleSpinBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QPushButton, QFrame, QMessageBox
)
from qgis.core import (
    Qgis, QgsProject, QgsFeature, QgsField, QgsVectorLayer,
    QgsFillSymbol, QgsGeometry, QgsWkbTypes
)
from qgis.PyQt.QtCore import QMetaType
from ..styles.theme import DARK_SLATE_QSS

class DialogSobreposicaoLacunas(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("3.2 Verificar Sobreposição e Lacunas")
        self.setMinimumSize(780, 560)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()
        self._populate_layers()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)

        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("3.2 VERIFICAR SOBREPOSIÇÃO E LACUNAS TOPOLÓGICAS (INCRA / SIGEF)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Detecta invasões de perímetro (overlaps) e frestas entre divisas adjacentes (gaps), gerando camadas visuais de alerta.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t); hlay.addWidget(s)
        main.addWidget(hdr)

        cfg = QGroupBox("Parâmetros de Confronto Topológico")
        clay = QHBoxLayout(cfg)
        clay.addWidget(QLabel("Camada Principal:"))
        self.cmb_main = QComboBox()
        clay.addWidget(self.cmb_main, 1)

        clay.addWidget(QLabel("Comparar com:"))
        self.cmb_ref = QComboBox()
        clay.addWidget(self.cmb_ref, 1)

        clay.addWidget(QLabel("Raio Busca Lacuna (m):"))
        self.spn_gap = QDoubleSpinBox()
        self.spn_gap.setRange(0.10, 100.0)
        self.spn_gap.setValue(5.0)
        self.spn_gap.setDecimals(2)
        clay.addWidget(self.spn_gap)
        main.addWidget(cfg)

        res = QHBoxLayout()
        self.lbl_ov = QLabel("Sobreposições: 0 (0,00 m²)")
        self.lbl_ov.setStyleSheet("font-size: 12px; font-weight: bold; color: #EF4444;")
        self.lbl_gp = QLabel("Lacunas Detectadas: 0 (0,00 m²)")
        self.lbl_gp.setStyleSheet("font-size: 12px; font-weight: bold; color: #F59E0B;")
        res.addWidget(self.lbl_ov); res.addSpacing(20); res.addWidget(self.lbl_gp); res.addStretch()
        main.addLayout(res)

        t_style = "QTableWidget { background-color: #0F131A; color: #E2E8F0; gridline-color: #334155; } QHeaderView::section { background-color: #1B222E; color: #38BDF8; padding: 5px; border: 1px solid #334155; }"
        self.tbl = QTableWidget(0, 4)
        self.tbl.setHorizontalHeaderLabels(["Tipo de Ocorrência", "Camada / Feição", "Área Afetada (m²)", "Área (ha)"])
        hdr_v = self.tbl.horizontalHeader()
        for idx, w in enumerate([190, 260, 150, 130]):
            hdr_v.setSectionResizeMode(idx, QHeaderView.Interactive)
            self.tbl.setColumnWidth(idx, w)
        hdr_v.setStretchLastSection(True)
        self.tbl.setStyleSheet(t_style)
        main.addWidget(self.tbl, 1)

        footer = QHBoxLayout()
        btn_run = QPushButton("Verificar Sobreposição e Lacunas")
        btn_run.setObjectName("BtnPrimary")
        btn_run.clicked.connect(self._run_check)
        footer.addWidget(btn_run)

        btn_clean = QPushButton("Limpar Camadas de Alerta")
        btn_clean.setObjectName("BtnSecondary")
        btn_clean.clicked.connect(self._clear_alert_layers)
        footer.addWidget(btn_clean)

        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)
    def _populate_layers(self):
        self.cmb_main.clear()
        self.cmb_ref.clear()
        self.cmb_ref.addItem("Todas as Demais Camadas Poligonais do Projeto", "__ALL__")
        proj = QgsProject.instance()
        for lyr in proj.mapLayers().values():
            if hasattr(lyr, "geometryType") and lyr.geometryType() == Qgis.GeometryType.Polygon:
                if lyr.name() not in ("AUDITORIA_SOBREPOSICOES", "AUDITORIA_LACUNAS"):
                    self.cmb_main.addItem(lyr.name(), lyr.id())
                    self.cmb_ref.addItem(lyr.name(), lyr.id())
        idx_p = self.cmb_main.findText("PERIMETRO_IMOVEL")
        if idx_p >= 0:
            self.cmb_main.setCurrentIndex(idx_p)

    def _clear_alert_layers(self):
        proj = QgsProject.instance()
        for lname in ("AUDITORIA_SOBREPOSICOES", "AUDITORIA_LACUNAS"):
            for l in proj.mapLayersByName(lname):
                proj.removeMapLayer(l.id())
        self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage("GeoWork 3.2", "Camadas temporárias de auditoria removidas.", level=Qgis.Info, duration=3)

    def _publish_geom_layer(self, name, geoms, fill_rgba, border_hex):
        proj = QgsProject.instance()
        for old in proj.mapLayersByName(name):
            proj.removeMapLayer(old.id())
        if not geoms: return
        crs_id = proj.crs().authid()
        vl = QgsVectorLayer(f"MultiPolygon?crs={crs_id}", name, "memory")
        vl.dataProvider().addAttributes([QgsField("tipo", QMetaType.Type.QString), QgsField("area_m2", QMetaType.Type.Double)])
        vl.updateFields()
        feats = []
        for lbl, g in geoms:
            gm = QgsGeometry(g); gm.convertToMultiType()
            ft = QgsFeature(vl.fields()); ft.setGeometry(gm); ft.setAttributes([lbl, round(gm.area(), 4)])
            feats.append(ft)
        vl.dataProvider().addFeatures(feats); vl.updateExtents()
        vl.renderer().setSymbol(QgsFillSymbol.createSimple({"color": fill_rgba, "outline_color": border_hex, "outline_width": "0.8"}))
        root = proj.layerTreeRoot()
        mg = root.findGroup("GEOWORK - PROJETO INCRA") or root
        sg = mg.findGroup("04_BASE_E_APOIO") or mg
        proj.addMapLayer(vl, False); sg.addLayer(vl)

    def _run_check(self):
        self.tbl.setRowCount(0)
        proj = QgsProject.instance()
        main_lyr = proj.mapLayer(self.cmb_main.currentData())
        if not main_lyr:
            QMessageBox.warning(self, "Aviso", "Selecione a camada poligonal principal.")
            return
        main_feats = [f for f in main_lyr.getFeatures() if f.hasGeometry()]
        if not main_feats:
            QMessageBox.warning(self, "Aviso", "A camada principal não possui geometrias.")
            return
        main_geom = QgsGeometry.unaryUnion([f.geometry() for f in main_feats])

        ref_mode = self.cmb_ref.currentData()
        ref_layers = []
        if ref_mode == "__ALL__":
            for lyr in proj.mapLayers().values():
                if hasattr(lyr, "geometryType") and lyr.geometryType() == Qgis.GeometryType.Polygon and lyr.id() != main_lyr.id():
                    if lyr.name() not in ("AUDITORIA_SOBREPOSICOES", "AUDITORIA_LACUNAS"):
                        ref_layers.append(lyr)
        else:
            rl = proj.mapLayer(ref_mode)
            if rl and rl.id() != main_lyr.id():
                ref_layers.append(rl)

        ov_list, gap_list = [], []
        if len(main_feats) > 1:
            for i in range(len(main_feats)):
                for j in range(i + 1, len(main_feats)):
                    inter = main_feats[i].geometry().intersection(main_feats[j].geometry())
                    if inter and inter.area() > 0.01:
                        ov_list.append((f"Auto-sobreposição ({main_lyr.name()} #{main_feats[i].id()} x #{main_feats[j].id()})", inter))

        all_ref_geoms = []
        for rl in ref_layers:
            for rf in rl.getFeatures():
                if not rf.hasGeometry(): continue
                rg = rf.geometry()
                all_ref_geoms.append(rg)
                inter = main_geom.intersection(rg)
                if inter and inter.area() > 0.01:
                    ov_list.append((f"{rl.name()} (Feição #{rf.id()})", inter))

        if all_ref_geoms:
            ref_union = QgsGeometry.unaryUnion(all_ref_geoms)
            tol = self.spn_gap.value()
            zona = main_geom.buffer(tol, 8).intersection(ref_union.buffer(tol, 8))
            gap_geom = zona.difference(main_geom).difference(ref_union)
            if gap_geom and gap_geom.area() > 0.05:
                gap_list.append((f"Lacuna entre {main_lyr.name()} e confrontantes (<= {tol:.1f} m)", gap_geom))

        for lbl, g in ov_list:
            r = self.tbl.rowCount(); self.tbl.insertRow(r)
            am2 = g.area()
            for c, val in enumerate(["SOBREPOSIÇÃO (INVASÃO)", lbl, f"{am2:,.2f}", f"{am2/10000.0:,.4f}"]):
                it = QTableWidgetItem(val)
                if c == 0: it.setForeground(QColor("#EF4444"))
                self.tbl.setItem(r, c, it)

        for lbl, g in gap_list:
            r = self.tbl.rowCount(); self.tbl.insertRow(r)
            am2 = g.area()
            for c, val in enumerate(["LACUNA (FRESTA)", lbl, f"{am2:,.2f}", f"{am2/10000.0:,.4f}"]):
                it = QTableWidgetItem(val)
                if c == 0: it.setForeground(QColor("#F59E0B"))
                self.tbl.setItem(r, c, it)

        if not ov_list and not gap_list:
            r = self.tbl.rowCount(); self.tbl.insertRow(r)
            for c, val in enumerate(["CONFORME", "Nenhuma sobreposição ou lacuna detectada", "0,00", "0,0000"]):
                it = QTableWidgetItem(val)
                if c == 0: it.setForeground(QColor("#10B981"))
                self.tbl.setItem(r, c, it)

        tot_ov = sum(g.area() for _, g in ov_list)
        tot_gp = sum(g.area() for _, g in gap_list)
        self.lbl_ov.setText(f"Sobreposições: {len(ov_list)} ({tot_ov:,.2f} m²)")
        self.lbl_gp.setText(f"Lacunas Detectadas: {len(gap_list)} ({tot_gp:,.2f} m²)")
        self._publish_geom_layer("AUDITORIA_SOBREPOSICOES", ov_list, "239,68,68,90", "#EF4444")
        self._publish_geom_layer("AUDITORIA_LACUNAS", gap_list, "245,158,11,90", "#F59E0B")
        self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage("GeoWork 3.2", f"Verificação concluída: {len(ov_list)} sobreposição(ões) e {len(gap_list)} lacuna(s).", level=Qgis.Success, duration=4)
    def _populate_layers(self):
        self.cmb_main.clear()
        self.cmb_ref.clear()
        self.cmb_ref.addItem("Todas as Demais Camadas Poligonais do Projeto", "__ALL__")
        proj = QgsProject.instance()
        for lyr in proj.mapLayers().values():
            if hasattr(lyr, "geometryType") and lyr.geometryType() == Qgis.GeometryType.Polygon:
                if lyr.name() not in ("AUDITORIA_SOBREPOSICOES", "AUDITORIA_LACUNAS"):
                    self.cmb_main.addItem(lyr.name(), lyr.id())
                    self.cmb_ref.addItem(lyr.name(), lyr.id())
        idx_p = self.cmb_main.findText("PERIMETRO_IMOVEL")
        if idx_p >= 0:
            self.cmb_main.setCurrentIndex(idx_p)

    def _clear_alert_layers(self):
        proj = QgsProject.instance()
        for lname in ("AUDITORIA_SOBREPOSICOES", "AUDITORIA_LACUNAS"):
            for l in proj.mapLayersByName(lname):
                proj.removeMapLayer(l.id())
        self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage("GeoWork 3.2", "Camadas temporárias de auditoria removidas.", level=Qgis.Info, duration=3)

    def _publish_geom_layer(self, name, geoms, fill_rgba, border_hex):
        proj = QgsProject.instance()
        for old in proj.mapLayersByName(name):
            proj.removeMapLayer(old.id())
        if not geoms: return
        crs_id = proj.crs().authid()
        vl = QgsVectorLayer(f"MultiPolygon?crs={crs_id}", name, "memory")
        vl.dataProvider().addAttributes([QgsField("tipo", QMetaType.Type.QString), QgsField("area_m2", QMetaType.Type.Double)])
        vl.updateFields()
        feats = []
        for lbl, g in geoms:
            gm = QgsGeometry(g); gm.convertToMultiType()
            ft = QgsFeature(vl.fields()); ft.setGeometry(gm); ft.setAttributes([lbl, round(gm.area(), 4)])
            feats.append(ft)
        vl.dataProvider().addFeatures(feats); vl.updateExtents()
        vl.renderer().setSymbol(QgsFillSymbol.createSimple({"color": fill_rgba, "outline_color": border_hex, "outline_width": "0.8"}))
        root = proj.layerTreeRoot()
        mg = root.findGroup("GEOWORK - PROJETO INCRA") or root
        sg = mg.findGroup("04_BASE_E_APOIO") or mg
        proj.addMapLayer(vl, False); sg.addLayer(vl)

    def _run_check(self):
        self.tbl.setRowCount(0)
        proj = QgsProject.instance()
        main_lyr = proj.mapLayer(self.cmb_main.currentData())
        if not main_lyr:
            QMessageBox.warning(self, "Aviso", "Selecione a camada poligonal principal.")
            return
        main_feats = [f for f in main_lyr.getFeatures() if f.hasGeometry()]
        if not main_feats:
            QMessageBox.warning(self, "Aviso", "A camada principal não possui geometrias.")
            return
        main_geom = QgsGeometry.unaryUnion([f.geometry() for f in main_feats])

        ref_mode = self.cmb_ref.currentData()
        ref_layers = []
        if ref_mode == "__ALL__":
            for lyr in proj.mapLayers().values():
                if hasattr(lyr, "geometryType") and lyr.geometryType() == Qgis.GeometryType.Polygon and lyr.id() != main_lyr.id():
                    if lyr.name() not in ("AUDITORIA_SOBREPOSICOES", "AUDITORIA_LACUNAS"):
                        ref_layers.append(lyr)
        else:
            rl = proj.mapLayer(ref_mode)
            if rl and rl.id() != main_lyr.id():
                ref_layers.append(rl)

        ov_list, gap_list = [], []
        if len(main_feats) > 1:
            for i in range(len(main_feats)):
                for j in range(i + 1, len(main_feats)):
                    inter = main_feats[i].geometry().intersection(main_feats[j].geometry())
                    if inter and inter.area() > 0.01:
                        ov_list.append((f"Auto-sobreposição ({main_lyr.name()} #{main_feats[i].id()} x #{main_feats[j].id()})", inter))

        all_ref_geoms = []
        for rl in ref_layers:
            for rf in rl.getFeatures():
                if not rf.hasGeometry(): continue
                rg = rf.geometry()
                all_ref_geoms.append(rg)
                inter = main_geom.intersection(rg)
                if inter and inter.area() > 0.01:
                    ov_list.append((f"{rl.name()} (Feição #{rf.id()})", inter))

        if all_ref_geoms:
            ref_union = QgsGeometry.unaryUnion(all_ref_geoms)
            tol = self.spn_gap.value()
            zona = main_geom.buffer(tol, 8).intersection(ref_union.buffer(tol, 8))
            gap_geom = zona.difference(main_geom).difference(ref_union)
            if gap_geom and gap_geom.area() > 0.05:
                gap_list.append((f"Lacuna entre {main_lyr.name()} e confrontantes (<= {tol:.1f} m)", gap_geom))

        for lbl, g in ov_list:
            r = self.tbl.rowCount(); self.tbl.insertRow(r)
            am2 = g.area()
            for c, val in enumerate(["SOBREPOSIÇÃO (INVASÃO)", lbl, f"{am2:,.2f}", f"{am2/10000.0:,.4f}"]):
                it = QTableWidgetItem(val)
                if c == 0: it.setForeground(QColor("#EF4444"))
                self.tbl.setItem(r, c, it)

        for lbl, g in gap_list:
            r = self.tbl.rowCount(); self.tbl.insertRow(r)
            am2 = g.area()
            for c, val in enumerate(["LACUNA (FRESTA)", lbl, f"{am2:,.2f}", f"{am2/10000.0:,.4f}"]):
                it = QTableWidgetItem(val)
                if c == 0: it.setForeground(QColor("#F59E0B"))
                self.tbl.setItem(r, c, it)

        if not ov_list and not gap_list:
            r = self.tbl.rowCount(); self.tbl.insertRow(r)
            for c, val in enumerate(["CONFORME", "Nenhuma sobreposição ou lacuna detectada", "0,00", "0,0000"]):
                it = QTableWidgetItem(val)
                if c == 0: it.setForeground(QColor("#10B981"))
                self.tbl.setItem(r, c, it)

        tot_ov = sum(g.area() for _, g in ov_list)
        tot_gp = sum(g.area() for _, g in gap_list)
        self.lbl_ov.setText(f"Sobreposições: {len(ov_list)} ({tot_ov:,.2f} m²)")
        self.lbl_gp.setText(f"Lacunas Detectadas: {len(gap_list)} ({tot_gp:,.2f} m²)")
        self._publish_geom_layer("AUDITORIA_SOBREPOSICOES", ov_list, "239,68,68,90", "#EF4444")
        self._publish_geom_layer("AUDITORIA_LACUNAS", gap_list, "245,158,11,90", "#F59E0B")
        self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage("GeoWork 3.2", f"Verificação concluída: {len(ov_list)} sobreposição(ões) e {len(gap_list)} lacuna(s).", level=Qgis.Success, duration=4)