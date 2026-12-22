from qgis.PyQt.QtCore import Qt, QMetaType
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel, QLineEdit,
    QTableWidget, QTableWidgetItem, QHeaderView, QPushButton, QFrame, QMessageBox
)
from qgis.core import (
    Qgis, QgsProject, QgsVectorLayer, QgsFeature, QgsGeometry,
    QgsPointXY, QgsField, QgsFillSymbol, QgsWkbTypes, edit
)
from ..styles.theme import DARK_SLATE_QSS

class DialogUnificarParcelas(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("2.4 Unificar / Remembrar Parcelas")
        self.setMinimumSize(680, 500)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()
        self._load_polygons()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(10)

        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("2.4 UNIFICAR / REMEMBRAR PARCELAS CONTÍGUAS (INCRA / SIGEF)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #10B981;")
        s = QLabel("Unifica glebas ou parcelas contíguas, elimina a divisa interna e incorpora vértices virtuais ao perímetro.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t); hlay.addWidget(s)
        main.addWidget(hdr)

        grp_tbl = QGroupBox("Selecione as Parcelas / Glebas para Remembramento")
        tlay = QVBoxLayout(grp_tbl)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Sel.", "Camada de Origem", "Identificação / Gleba", "Área (ha)"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setColumnWidth(0, 65)
        self.table.setStyleSheet("QTableWidget { background-color: #0F131A; color: #E2E8F0; gridline-color: #2A3446; } QHeaderView::section { background-color: #1B222E; color: #38BDF8; padding: 4px; border: 1px solid #2A3446; }")
        tlay.addWidget(self.table)
        main.addWidget(grp_tbl, 1)

        grp_out = QGroupBox("Parcela Resultante")
        orow = QHBoxLayout(grp_out)
        orow.addWidget(QLabel("Denominação da Nova Parcela:"))
        self.ed_nome = QLineEdit("PARCELA_UNIFICADA")
        orow.addWidget(self.ed_nome, 1)
        main.addWidget(grp_out)

        footer = QHBoxLayout()
        btn_rev = QPushButton("Reverter / Remover Unificada")
        btn_rev.setObjectName("BtnDanger")
        btn_rev.clicked.connect(self._revert_union)
        footer.addWidget(btn_rev); footer.addStretch()

        btn_merge = QPushButton("Unificar Parcelas Selecionadas (Concluir)")
        btn_merge.setObjectName("BtnSuccess")
        btn_merge.clicked.connect(self._execute_union)

        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.reject)

        footer.addWidget(btn_merge); footer.addWidget(btn_close)
        main.addLayout(footer)
    def _load_polygons(self):
        self._items = []
        has_glebas = bool(QgsProject.instance().mapLayersByName("GLEBAS_DESMEMBRADAS"))
        for lyr in QgsProject.instance().mapLayers().values():
            if isinstance(lyr, QgsVectorLayer) and lyr.geometryType() == QgsWkbTypes.PolygonGeometry:
                if lyr.name() in ("PARCELA_UNIFICADA", "APP_PRESERVACAO", "RESERVA_LEGAL", "VEGETACAO_NATIVA", "AREA_CONSOLIDADA", "BENFEITORIAS"):
                    continue
                for ft in lyr.getFeatures():
                    g = ft.geometry()
                    if not g or g.isEmpty(): continue
                    lbl = ""
                    for f_name in ("gleba", "denominacao", "classe", "nome"):
                        if lyr.fields().indexOf(f_name) >= 0 and ft[f_name]:
                            lbl = str(ft[f_name]); break
                    if not lbl: lbl = f"Feição #{ft.id()}"
                    is_ref = (lyr.name() == "PERIMETRO_IMOVEL" and has_glebas)
                    self._items.append((lyr.name(), lbl, round(g.area() / 10000.0, 4), QgsGeometry(g), is_ref, ft.id()))

        selectable_count = sum(1 for it in self._items if not it[4])
        lock_two = (selectable_count == 2)

        self.table.setRowCount(len(self._items))
        for r, (lname, lbl, aha, _, is_ref, _) in enumerate(self._items):
            if is_ref:
                chk = QTableWidgetItem("Matriz")
                chk.setFlags(Qt.NoItemFlags)
                chk.setForeground(Qt.gray)
                lbl_disp = f"{lbl} (Imóvel Matriz - Referência)"
            else:
                chk = QTableWidgetItem()
                chk.setCheckState(Qt.Checked if (lock_two or lname == "GLEBAS_DESMEMBRADAS") else Qt.Unchecked)
                chk.setFlags(Qt.ItemIsEnabled if lock_two else (Qt.ItemIsUserCheckable | Qt.ItemIsEnabled))
                lbl_disp = f"{lbl} (Obrigatória)" if lock_two else lbl
            self.table.setItem(r, 0, chk)
            self.table.setItem(r, 1, QTableWidgetItem(lname))
            self.table.setItem(r, 2, QTableWidgetItem(lbl_disp))
            self.table.setItem(r, 3, QTableWidgetItem(f"{aha:.4f}"))

    def _execute_union(self):
        sel_rows = [r for r in range(self.table.rowCount()) if not self._items[r][4] and self.table.item(r, 0).checkState() == Qt.Checked]
        unsel_glebas = [self._items[r] for r in range(self.table.rowCount()) if not self._items[r][4] and self._items[r][0] == "GLEBAS_DESMEMBRADAS" and r not in sel_rows]

        if len(sel_rows) < 2:
            QMessageBox.warning(self, "Aviso", "Marque pelo menos 2 parcelas para unificar.")
            return

        selected = [self._items[r][3] for r in sel_rows]
        merged = QgsGeometry.unaryUnion(selected)
        if not merged or merged.isEmpty():
            QMessageBox.warning(self, "Erro", "Falha ao unir geometrias.")
            return
        if merged.isMultipart():
            QMessageBox.warning(self, "Parcelas Não Contíguas", "As parcelas selecionadas não se tocam! O remembramento INCRA exige parcelas adjacentes.")
            return

        proj = QgsProject.instance()
        root = proj.layerTreeRoot()
        mg = root.findGroup("GEOWORK - PROJETO INCRA") or root.insertGroup(0, "GEOWORK - PROJETO INCRA")
        sg = mg.findGroup("01_VERTICES_E_PERIMETRO") or mg.addGroup("01_VERTICES_E_PERIMETRO")
        authid = proj.crs().authid() or "EPSG:31982"

        if unsel_glebas:
            for old in proj.mapLayersByName("GLEBAS_DESMEMBRADAS"): proj.removeMapLayer(old.id())
            g_vl = QgsVectorLayer(f"Polygon?crs={authid}", "GLEBAS_DESMEMBRADAS", "memory")
            g_vl.dataProvider().addAttributes([
                QgsField("gleba", QMetaType.Type.QString), QgsField("area_ha", QMetaType.Type.Double),
                QgsField("area_m2", QMetaType.Type.Double), QgsField("perimetro_m", QMetaType.Type.Double)
            ])
            g_vl.updateFields()
            new_geoms = [merged] + [it[3] for it in unsel_glebas]
            feats = []
            for idx, g in enumerate(new_geoms, start=1):
                am2, pm = round(g.area(), 4), round(g.length(), 2)
                ft = QgsFeature(g_vl.fields()); ft.setGeometry(g)
                ft.setAttributes([f"GLEBA {idx:02d}", round(am2/10000.0, 4), am2, pm])
                feats.append(ft)
            g_vl.dataProvider().addFeatures(feats); g_vl.updateExtents()
            proj.addMapLayer(g_vl, False); sg.addLayer(g_vl)
            self.iface.mapCanvas().refreshAllLayers()
            self.iface.messageBar().pushMessage("GeoWork 2.4", f"Glebas parcialmente remembradas! Restam {len(new_geoms)} glebas no perímetro.", level=Qgis.Success, duration=4)
            self.accept()
            return

        for old_n in ("PARCELA_UNIFICADA", "GLEBAS_DESMEMBRADAS"):
            for old in proj.mapLayersByName(old_n): proj.removeMapLayer(old.id())

        u_vl = QgsVectorLayer(f"Polygon?crs={authid}", "PARCELA_UNIFICADA", "memory")
        u_vl.dataProvider().addAttributes([
            QgsField("denominacao", QMetaType.Type.QString), QgsField("area_ha", QMetaType.Type.Double),
            QgsField("area_m2", QMetaType.Type.Double), QgsField("perimetro_m", QMetaType.Type.Double)
        ])
        u_vl.updateFields()
        am2, pm = round(merged.area(), 4), round(merged.length(), 2)
        aha = round(am2 / 10000.0, 4)
        ft = QgsFeature(u_vl.fields()); ft.setGeometry(merged)
        ft.setAttributes([self.ed_nome.text().strip() or "PARCELA_UNIFICADA", aha, am2, pm])
        u_vl.dataProvider().addFeatures([ft]); u_vl.updateExtents()
        u_vl.renderer().setSymbol(QgsFillSymbol.createSimple({"color": "16,185,129,45", "outline_color": "#10B981", "outline_width": "0.75"}))
        proj.addMapLayer(u_vl, False); sg.addLayer(u_vl)
        v_lyrs = proj.mapLayersByName("VERTICES_IMOVEL")
        p_lyrs = proj.mapLayersByName("PERIMETRO_IMOVEL")
        if v_lyrs and p_lyrs:
            v_vl, p_vl = v_lyrs[0], p_lyrs[0]
            v_names = v_vl.fields().names()
            c_obs = next((c for c in ["confrontante", "obs", "observacao", "descricao"] if c in v_names), None)
            c_cod = next((c for c in ["vertice", "codigo", "nome", "ponto"] if c in v_names), None)
            idx_cf = v_vl.fields().indexOf(c_obs) if c_obs else -1
            idx_ord = v_vl.fields().indexOf("ordem")

            def _pt_v(f):
                if f.hasGeometry() and not f.geometry().isEmpty():
                    g = f.geometry()
                    p = next(iter(g.asMultiPoint()), None) if g.isMultipart() else g.asPoint()
                    if p is not None: return QgsPointXY(p.x(), p.y())
                return QgsPointXY(0.0, 0.0)

            p_ft = next(p_vl.getFeatures())
            g_poly = p_ft.geometry()
            poly_list = g_poly.asMultiPolygon()[0] if g_poly.isMultipart() else g_poly.asPolygon()
            ring = [QgsPointXY(pt.x(), pt.y()) for pt in (poly_list[0][:-1] if poly_list else [])]
            v_feats = [f for f in v_vl.getFeatures() if f.hasGeometry()]
            virt_feats = [
                ft for ft in v_feats
                if (c_obs and str(ft[c_obs] or "") == "DIVISAO GLEBA")
                or (c_cod and "-V-" in str(ft[c_cod] or "").upper())
            ]

            attr_changes = {}
            for vf in virt_feats:
                vpt = _pt_v(vf)
                if any(vpt.distance(rp) < 0.05 for rp in ring):
                    continue
                if merged.distance(QgsGeometry.fromPointXY(vpt)) > 0.05:
                    continue
                best_i, best_d, seg_cf = 0, 1e18, ""
                for i in range(len(ring)):
                    a, b = ring[i], ring[(i + 1) % len(ring)]
                    d = QgsGeometry.fromPolylineXY([a, b]).distance(QgsGeometry.fromPointXY(vpt))
                    if d < best_d:
                        best_d = d
                        best_i = i + 1
                        if c_obs:
                            m_a = next((af for af in v_feats if a.distance(_pt_v(af)) < 0.05), None)
                            seg_cf = str(m_a[c_obs] or "") if m_a else ""
                ring.insert(best_i, vpt)
                if idx_cf >= 0:
                    attr_changes.setdefault(vf.id(), {})[idx_cf] = seg_cf

            if ring:
                new_poly = QgsGeometry.fromPolygonXY([ring + [ring[0]]])
                if p_vl.geometryType() == Qgis.GeometryType.Polygon and p_vl.wkbType() != new_poly.wkbType():
                    new_poly.convertToMultiType()
                p_vl.dataProvider().changeGeometryValues({p_ft.id(): new_poly})
                idx_vq = p_vl.fields().indexOf("vertices_qtd")
                if idx_vq >= 0:
                    p_vl.dataProvider().changeAttributeValues({p_ft.id(): {idx_vq: len(ring)}})
                u_ft = next(u_vl.getFeatures())
                u_poly = QgsGeometry.fromPolygonXY([ring + [ring[0]]])
                u_vl.dataProvider().changeGeometryValues({u_ft.id(): u_poly})

            if idx_ord >= 0:
                for ft in v_feats:
                    fpt = _pt_v(ft)
                    pos = next((k + 1 for k, rp in enumerate(ring) if fpt.distance(rp) < 0.05), None)
                    if pos:
                        attr_changes.setdefault(ft.id(), {})[idx_ord] = pos

            if attr_changes:
                v_vl.dataProvider().changeAttributeValues(attr_changes)
            v_vl.updateExtents(); v_vl.reload(); v_vl.triggerRepaint()
            p_vl.updateExtents(); p_vl.reload(); p_vl.triggerRepaint()

        self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage("GeoWork 2.4", f"Parcelas reunificadas ({aha:.4f} ha) e vértices virtuais incorporados ao perímetro!", level=Qgis.Success, duration=4)
        self.accept()

    def _revert_union(self):
        proj = QgsProject.instance()
        for old in proj.mapLayersByName("PARCELA_UNIFICADA"):
            proj.removeMapLayer(old.id())
        self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage("GeoWork 2.4", "Camada PARCELA_UNIFICADA removida!", level=Qgis.Warning, duration=3)