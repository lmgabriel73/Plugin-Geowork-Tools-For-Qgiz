import re
from qgis.PyQt.QtCore import Qt, QMetaType
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel, QLineEdit,
    QComboBox, QCheckBox, QPushButton, QFrame, QFileDialog, QTableWidget,
    QTableWidgetItem, QHeaderView, QMessageBox
)
from qgis.core import (
    Qgis, QgsProject, QgsVectorLayer, QgsFeature, QgsGeometry, QgsPointXY,
    QgsField, QgsCoordinateTransform, QgsCoordinateReferenceSystem,
    QgsFillSymbol, QgsLineSymbol, QgsMarkerSymbol
)
from ..styles.theme import DARK_SLATE_QSS

class DialogImportarVetor(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("2.6 Importar / Converter Vetor Externo (DXF / SHP / KML)")
        self.setMinimumSize(740, 560)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._src_layer = None
        self._build_ui()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)

        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("2.6 IMPORTAR / CONVERTER VETOR EXTERNO (DXF / SHP / KML / GPKG)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Importa arquivos CAD/GIS externos, reprojeta automaticamente para o SIRGAS 2000 UTM do projeto e integra às camadas.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t); hlay.addWidget(s)
        main.addWidget(hdr)

        grp_arq = QGroupBox("1. Arquivo Vetorial Externo e Sistema de Referência (SRC)")
        alay = QVBoxLayout(grp_arq)
        r1 = QHBoxLayout()
        self.ed_path = QLineEdit()
        self.ed_path.setPlaceholderText("Selecione um arquivo .dxf, .shp, .kml, .kmz, .gpkg ou .geojson...")
        self.ed_path.setReadOnly(True)
        btn_browse = QPushButton("Selecionar Arquivo...")
        btn_browse.setObjectName("BtnPrimary")
        btn_browse.clicked.connect(self._browse_file)
        r1.addWidget(self.ed_path, 1); r1.addWidget(btn_browse)
        alay.addLayout(r1)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel("SRC de Origem (se DXF sem PRJ):"))
        self.cmb_src_crs = QComboBox()
        self.cmb_src_crs.addItem("Detectar Automaticamente / Mesmo do Projeto", "")
        for epsg, desc in [
            ("EPSG:31982", "SIRGAS 2000 / UTM zone 22S (EPSG:31982)"),
            ("EPSG:31983", "SIRGAS 2000 / UTM zone 23S (EPSG:31983)"),
            ("EPSG:31981", "SIRGAS 2000 / UTM zone 21S (EPSG:31981)"),
            ("EPSG:31984", "SIRGAS 2000 / UTM zone 24S (EPSG:31984)"),
            ("EPSG:4674", "SIRGAS 2000 Geográfico Lat/Lon (EPSG:4674)"),
            ("EPSG:4326", "WGS 84 Geográfico Lat/Lon (EPSG:4326)")
        ]:
            self.cmb_src_crs.addItem(desc, epsg)
        r2.addWidget(self.cmb_src_crs, 1)

        r2.addWidget(QLabel("Filtrar Geometria:"))
        self.cmb_geom_filter = QComboBox()
        self.cmb_geom_filter.addItem("Todas as Geometrias", "ALL")
        self.cmb_geom_filter.addItem("Apenas Polígonos", "POLYGON")
        self.cmb_geom_filter.addItem("Apenas Linhas / Polilinhas", "LINE")
        self.cmb_geom_filter.addItem("Apenas Pontos", "POINT")
        self.cmb_geom_filter.currentIndexChanged.connect(self._preview_source)
        r2.addWidget(self.cmb_geom_filter)
        alay.addLayout(r2)
        main.addWidget(grp_arq)

        grp_dest = QGroupBox("2. Destino no Projeto GeoWork e Extração de Vértices")
        dlay = QVBoxLayout(grp_dest)
        dr1 = QHBoxLayout()
        dr1.addWidget(QLabel("Destino no Projeto:"))
        self.cmb_destino = QComboBox()
        self.cmb_destino.addItem("01 • Atualizar / Criar PERIMETRO_IMOVEL (Polígono)", "PERIMETRO")
        self.cmb_destino.addItem("02 • Feições Internas (APP, RL, Estradas, Rios)", "INTERNA")
        self.cmb_destino.addItem("03 • Confrontantes e Limites", "CONFRONTANTE")
        self.cmb_destino.addItem("04 • Base e Apoio (Camada de Referência)", "APOIO")
        dr1.addWidget(self.cmb_destino, 1)

        dr1.addWidget(QLabel("Nome da Camada:"))
        self.ed_layer_name = QLineEdit("VETOR_IMPORTADO")
        dr1.addWidget(self.ed_layer_name)
        dlay.addLayout(dr1)

        dr2 = QHBoxLayout()
        self.chk_extract_verts = QCheckBox("Extrair vértices para VERTICES_IMOVEL (sem duplicar existentes)")
        self.chk_extract_verts.setChecked(False)
        self.cmb_tipo_v = QComboBox()
        self.cmb_tipo_v.addItem("Tipo P (Ponto)", "P")
        self.cmb_tipo_v.addItem("Tipo V (Virtual)", "V")
        self.cmb_tipo_v.addItem("Tipo M (Marco)", "M")
        dr2.addWidget(self.chk_extract_verts, 1)
        dr2.addWidget(self.cmb_tipo_v)
        dlay.addLayout(dr2)
        main.addWidget(grp_dest)

        t_style = "QTableWidget { background-color: #0F131A; color: #E2E8F0; gridline-color: #2A3446; } QHeaderView::section { background-color: #1B222E; color: #38BDF8; padding: 4px; border: 1px solid #2A3446; }"
        self.tbl_prev = QTableWidget(0, 4)
        self.tbl_prev.setHorizontalHeaderLabels(["ID", "Tipo Geometria", "Layer / Atributo", "Dimensão (m / m²)"])
        self.tbl_prev.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_prev.setStyleSheet(t_style)
        main.addWidget(self.tbl_prev, 1)

        footer = QHBoxLayout()
        self.lbl_status = QLabel("Aguardando seleção de arquivo...")
        self.lbl_status.setStyleSheet("color: #94A3B8; font-size: 11px;")
        footer.addWidget(self.lbl_status, 1)

        btn_imp = QPushButton("Converter e Importar para o Projeto")
        btn_imp.setObjectName("BtnSuccess")
        btn_imp.clicked.connect(self._execute_import)
        footer.addWidget(btn_imp)

        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)

    def _browse_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Selecionar Arquivo Vetorial", "",
            "Vetores CAD/GIS (*.dxf *.shp *.kml *.kmz *.gpkg *.geojson);;Todos os Arquivos (*.*)"
        )
        if not path: return
        self.ed_path.setText(path)
        import os
        base_name = re.sub(r"[^A-Za-z0-9_]", "_", os.path.splitext(os.path.basename(path))[0]).upper()
        self.ed_layer_name.setText(base_name or "VETOR_IMPORTADO")
        self._src_layer = QgsVectorLayer(path, base_name, "ogr")
        if not self._src_layer.isValid():
            QMessageBox.warning(self, "Erro", "Não foi possível ler as geometrias deste arquivo.")
            self._src_layer = None
            return
        self._preview_source()

    def _filtered_features(self):
        if not self._src_layer or not self._src_layer.isValid(): return []
        flt = self.cmb_geom_filter.currentData()
        out = []
        for ft in self._src_layer.getFeatures():
            if not ft.hasGeometry() or ft.geometry().isEmpty(): continue
            gt = ft.geometry().type()
            if flt == "POLYGON" and gt != Qgis.GeometryType.Polygon: continue
            if flt == "LINE" and gt != Qgis.GeometryType.Line: continue
            if flt == "POINT" and gt != Qgis.GeometryType.Point: continue
            out.append(ft)
        return out

    def _preview_source(self):
        feats = self._filtered_features()
        self.tbl_prev.setRowCount(min(len(feats), 200))
        names = self._src_layer.fields().names() if self._src_layer else []
        lbl_field = next((c for c in ["Layer", "layer", "Name", "name", "nome", "codigo", "descricao"] if c in names), None)
        for r, ft in enumerate(feats[:200]):
            g = ft.geometry()
            gt_name = {Qgis.GeometryType.Polygon: "Polígono", Qgis.GeometryType.Line: "Linha", Qgis.GeometryType.Point: "Ponto"}.get(g.type(), "Outro")
            dim = f"{g.area():,.2f} m²" if g.type() == Qgis.GeometryType.Polygon else (f"{g.length():,.2f} m" if g.type() == Qgis.GeometryType.Line else "-")
            atr = str(ft[lbl_field] or "-") if lbl_field else "-"
            for c, val in enumerate([str(ft.id()), gt_name, atr, dim]):
                self.tbl_prev.setItem(r, c, QTableWidgetItem(val))
        self.lbl_status.setText(f"{len(feats)} feição(ões) válida(s) pronta(s) para conversão.")
    def _execute_import(self):
        feats = self._filtered_features()
        if not feats:
            QMessageBox.warning(self, "Aviso", "Nenhuma feição válida selecionada para importar.")
            return
        proj = QgsProject.instance()
        dst_crs = proj.crs()
        manual_epsg = self.cmb_src_crs.currentData()
        src_crs = QgsCoordinateReferenceSystem(manual_epsg) if manual_epsg else (self._src_layer.crs() if self._src_layer.crs().isValid() else dst_crs)
        xform = QgsCoordinateTransform(src_crs, dst_crs, proj) if src_crs != dst_crs else None

        geoms_by_type = {Qgis.GeometryType.Polygon: [], Qgis.GeometryType.Line: [], Qgis.GeometryType.Point: []}
        names = self._src_layer.fields().names()
        lbl_field = next((c for c in ["Layer", "layer", "Name", "name", "nome", "codigo", "descricao"] if c in names), None)
        for ft in feats:
            g = QgsGeometry(ft.geometry())
            if xform: g.transform(xform)
            atr = str(ft[lbl_field] or "") if lbl_field else ""
            geoms_by_type.setdefault(g.type(), []).append((g, atr))

        dest_mode = self.cmb_destino.currentData()
        root = proj.layerTreeRoot()
        mg = root.findGroup("GEOWORK - PROJETO INCRA") or root.insertGroup(0, "GEOWORK - PROJETO INCRA")

        if dest_mode == "PERIMETRO":
            polys = [g for g, _ in geoms_by_type.get(Qgis.GeometryType.Polygon, [])]
            if not polys:
                lines = [g for g, _ in geoms_by_type.get(Qgis.GeometryType.Line, [])]
                if lines:
                    poly_try = QgsGeometry.polygonize(lines)
                    if not poly_try.isEmpty(): polys = [poly_try]
            if not polys:
                QMessageBox.warning(self, "Aviso", "O arquivo não contém polígonos fechados para gerar o PERIMETRO_IMOVEL.")
                return
            merged = QgsGeometry.unaryUnion(polys)
            p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
            if p_vl:
                p_feats = list(p_vl.getFeatures())
                if p_feats:
                    if p_vl.wkbType() != merged.wkbType(): merged.convertToMultiType()
                    p_vl.dataProvider().changeGeometryValues({p_feats[0].id(): merged})
                else:
                    nf = QgsFeature(p_vl.fields()); nf.setGeometry(merged)
                    p_vl.dataProvider().addFeatures([nf])
                p_vl.updateExtents(); p_vl.reload(); p_vl.triggerRepaint()
            else:
                p_vl = QgsVectorLayer(f"Polygon?crs={dst_crs.authid()}", "PERIMETRO_IMOVEL", "memory")
                p_vl.dataProvider().addAttributes([QgsField("area_ha", QMetaType.Type.Double), QgsField("perimetro_m", QMetaType.Type.Double)])
                p_vl.updateFields()
                nf = QgsFeature(p_vl.fields()); nf.setGeometry(merged); nf.setAttributes([round(merged.area()/10000.0, 4), round(merged.length(), 2)])
                p_vl.dataProvider().addFeatures([nf]); p_vl.updateExtents()
                p_vl.renderer().setSymbol(QgsFillSymbol.createSimple({"color": "56,189,248,35", "outline_color": "#EF4444", "outline_width": "0.8"}))
                sg = mg.findGroup("01_VERTICES_E_PERIMETRO") or mg.addGroup("01_VERTICES_E_PERIMETRO")
                proj.addMapLayer(p_vl, False); sg.addLayer(p_vl)
        else:
            grp_map = {"INTERNA": "02_FEICOES_INTERNAS", "CONFRONTANTE": "03_CONFRONTANTES_E_LIMITES", "APOIO": "04_BASE_E_APOIO"}
            sg = mg.findGroup(grp_map[dest_mode]) or mg.addGroup(grp_map[dest_mode])
            base_n = self.ed_layer_name.text().strip() or "VETOR_IMPORTADO"
            type_specs = [
                (Qgis.GeometryType.Polygon, "MultiPolygon", "_POL", QgsFillSymbol.createSimple({"color": "16,185,129,45", "outline_color": "#10B981", "outline_width": "0.6"})),
                (Qgis.GeometryType.Line, "MultiLineString", "_LIN", QgsLineSymbol.createSimple({"color": "#F59E0B", "width": "0.65"})),
                (Qgis.GeometryType.Point, "MultiPoint", "_PT", QgsMarkerSymbol.createSimple({"color": "#38BDF8", "size": "2.4"}))
            ]
            active_types = [t for t in type_specs if geoms_by_type.get(t[0])]
            for gt, uri_t, suf, sym in active_types:
                lname = base_n if len(active_types) == 1 else f"{base_n}{suf}"
                for old in proj.mapLayersByName(lname): proj.removeMapLayer(old.id())
                vl = QgsVectorLayer(f"{uri_t}?crs={dst_crs.authid()}", lname, "memory")
                vl.dataProvider().addAttributes([QgsField("origem_layer", QMetaType.Type.QString), QgsField("dimensao", QMetaType.Type.Double)])
                vl.updateFields()
                add_f = []
                for g, atr in geoms_by_type[gt]:
                    gm = QgsGeometry(g); gm.convertToMultiType()
                    dim = round(gm.area(), 4) if gt == Qgis.GeometryType.Polygon else (round(gm.length(), 2) if gt == Qgis.GeometryType.Line else 0.0)
                    nf = QgsFeature(vl.fields()); nf.setGeometry(gm); nf.setAttributes([atr, dim]); add_f.append(nf)
                vl.dataProvider().addFeatures(add_f); vl.updateExtents(); vl.renderer().setSymbol(sym)
                proj.addMapLayer(vl, False); sg.addLayer(vl)
    def _execute_import(self):
        feats = self._filtered_features()
        if not feats:
            QMessageBox.warning(self, "Aviso", "Nenhuma feição válida selecionada para importar.")
            return
        proj = QgsProject.instance()
        dst_crs = proj.crs()
        manual_epsg = self.cmb_src_crs.currentData()
        src_crs = QgsCoordinateReferenceSystem(manual_epsg) if manual_epsg else (self._src_layer.crs() if self._src_layer.crs().isValid() else dst_crs)
        xform = QgsCoordinateTransform(src_crs, dst_crs, proj) if src_crs != dst_crs else None

        geoms_by_type = {Qgis.GeometryType.Polygon: [], Qgis.GeometryType.Line: [], Qgis.GeometryType.Point: []}
        names = self._src_layer.fields().names()
        lbl_field = next((c for c in ["Layer", "layer", "Name", "name", "nome", "codigo", "descricao"] if c in names), None)
        for ft in feats:
            g = QgsGeometry(ft.geometry())
            if xform: g.transform(xform)
            atr = str(ft[lbl_field] or "") if lbl_field else ""
            geoms_by_type.setdefault(g.type(), []).append((g, atr))

        dest_mode = self.cmb_destino.currentData()
        root = proj.layerTreeRoot()
        mg = root.findGroup("GEOWORK - PROJETO INCRA") or root.insertGroup(0, "GEOWORK - PROJETO INCRA")

        if dest_mode == "PERIMETRO":
            polys = [g for g, _ in geoms_by_type.get(Qgis.GeometryType.Polygon, [])]
            if not polys:
                lines = [g for g, _ in geoms_by_type.get(Qgis.GeometryType.Line, [])]
                if lines:
                    poly_try = QgsGeometry.polygonize(lines)
                    if not poly_try.isEmpty(): polys = [poly_try]
            if not polys:
                QMessageBox.warning(self, "Aviso", "O arquivo não contém polígonos fechados para gerar o PERIMETRO_IMOVEL.")
                return
            merged = QgsGeometry.unaryUnion(polys)
            p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
            if p_vl:
                p_feats = list(p_vl.getFeatures())
                if p_feats:
                    if p_vl.wkbType() != merged.wkbType(): merged.convertToMultiType()
                    p_vl.dataProvider().changeGeometryValues({p_feats[0].id(): merged})
                else:
                    nf = QgsFeature(p_vl.fields()); nf.setGeometry(merged)
                    p_vl.dataProvider().addFeatures([nf])
                p_vl.updateExtents(); p_vl.reload(); p_vl.triggerRepaint()
            else:
                p_vl = QgsVectorLayer(f"Polygon?crs={dst_crs.authid()}", "PERIMETRO_IMOVEL", "memory")
                p_vl.dataProvider().addAttributes([QgsField("area_ha", QMetaType.Type.Double), QgsField("perimetro_m", QMetaType.Type.Double)])
                p_vl.updateFields()
                nf = QgsFeature(p_vl.fields()); nf.setGeometry(merged); nf.setAttributes([round(merged.area()/10000.0, 4), round(merged.length(), 2)])
                p_vl.dataProvider().addFeatures([nf]); p_vl.updateExtents()
                p_vl.renderer().setSymbol(QgsFillSymbol.createSimple({"color": "56,189,248,35", "outline_color": "#EF4444", "outline_width": "0.8"}))
                sg = mg.findGroup("01_VERTICES_E_PERIMETRO") or mg.addGroup("01_VERTICES_E_PERIMETRO")
                proj.addMapLayer(p_vl, False); sg.addLayer(p_vl)
        else:
            grp_map = {"INTERNA": "02_FEICOES_INTERNAS", "CONFRONTANTE": "03_CONFRONTANTES_E_LIMITES", "APOIO": "04_BASE_E_APOIO"}
            sg = mg.findGroup(grp_map[dest_mode]) or mg.addGroup(grp_map[dest_mode])
            base_n = self.ed_layer_name.text().strip() or "VETOR_IMPORTADO"
            type_specs = [
                (Qgis.GeometryType.Polygon, "MultiPolygon", "_POL", QgsFillSymbol.createSimple({"color": "16,185,129,45", "outline_color": "#10B981", "outline_width": "0.6"})),
                (Qgis.GeometryType.Line, "MultiLineString", "_LIN", QgsLineSymbol.createSimple({"color": "#F59E0B", "width": "0.65"})),
                (Qgis.GeometryType.Point, "MultiPoint", "_PT", QgsMarkerSymbol.createSimple({"color": "#38BDF8", "size": "2.4"}))
            ]
            active_types = [t for t in type_specs if geoms_by_type.get(t[0])]
            for gt, uri_t, suf, sym in active_types:
                lname = base_n if len(active_types) == 1 else f"{base_n}{suf}"
                for old in proj.mapLayersByName(lname): proj.removeMapLayer(old.id())
                vl = QgsVectorLayer(f"{uri_t}?crs={dst_crs.authid()}", lname, "memory")
                vl.dataProvider().addAttributes([QgsField("origem_layer", QMetaType.Type.QString), QgsField("dimensao", QMetaType.Type.Double)])
                vl.updateFields()
                add_f = []
                for g, atr in geoms_by_type[gt]:
                    gm = QgsGeometry(g); gm.convertToMultiType()
                    dim = round(gm.area(), 4) if gt == Qgis.GeometryType.Polygon else (round(gm.length(), 2) if gt == Qgis.GeometryType.Line else 0.0)
                    nf = QgsFeature(vl.fields()); nf.setGeometry(gm); nf.setAttributes([atr, dim]); add_f.append(nf)
                vl.dataProvider().addFeatures(add_f); vl.updateExtents(); vl.renderer().setSymbol(sym)
                proj.addMapLayer(vl, False); sg.addLayer(vl)
        if self.chk_extract_verts.isChecked():
            v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
            if v_vl:
                nomes = v_vl.fields().names()
                c_cod = next((c for c in ["vertice", "codigo", "nome", "ponto"] if c in nomes), None)
                c_tip = next((c for c in ["tipo", "tipo_vertice"] if c in nomes), None)
                c_ord = next((c for c in ["ordem", "seq", "numero"] if c in nomes), None)
                c_e = next((c for c in ["coord_e", "este", "x", "e"] if c in nomes), None)
                c_n = next((c for c in ["coord_n", "norte", "y", "n"] if c in nomes), None)
                tv = self.cmb_tipo_v.currentData()
                ex_pts = []
                prefixo, max_n = f"KLKM-{tv}-", 0
                for ef in v_vl.getFeatures():
                    if ef.hasGeometry():
                        eg = ef.geometry(); ep = next(iter(eg.asMultiPoint()), None) if eg.isMultipart() else eg.asPoint()
                        if ep: ex_pts.append(QgsPointXY(ep.x(), ep.y()))
                    val = str(ef[c_cod] or "") if c_cod else ""
                    m = re.match(rf"^([A-Za-z0-9_]+-)?{tv}-?(\d+)$", val, re.I)
                    if m:
                        if m.group(1): prefixo = f"{m.group(1)}{tv}-"
                        max_n = max(max_n, int(m.group(2)))
                novos = []
                for g_list in geoms_by_type.values():
                    for g, _ in g_list:
                        for v in g.vertices():
                            pxy = QgsPointXY(v.x(), v.y())
                            if not any(pxy.distance(p) < 0.05 for p in ex_pts) and not any(pxy.distance(p) < 0.05 for p in novos):
                                novos.append(pxy)
                if novos:
                    seq, ord_s, add_v = max_n + 1, v_vl.featureCount() + 1, []
                    for pxy in novos:
                        nf = QgsFeature(v_vl.fields()); nf.setGeometry(QgsGeometry.fromPointXY(pxy))
                        if c_ord: nf[c_ord] = ord_s
                        if c_cod: nf[c_cod] = f"{prefixo}{seq:04d}"
                        if c_tip: nf[c_tip] = tv
                        if c_e: nf[c_e] = round(pxy.x(), 4)
                        if c_n: nf[c_n] = round(pxy.y(), 4)
                        add_v.append(nf); seq += 1; ord_s += 1
                    v_vl.dataProvider().addFeatures(add_v); v_vl.updateExtents(); v_vl.reload(); v_vl.triggerRepaint()

        self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage("GeoWork 2.6", f"Vetor importado e reprojetado ({len(feats)} feições)!", level=Qgis.Success, duration=4)
        self.accept()
        if self.chk_extract_verts.isChecked():
            v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
            if v_vl:
                nomes = v_vl.fields().names()
                c_cod = next((c for c in ["vertice", "codigo", "nome", "ponto"] if c in nomes), None)
                c_tip = next((c for c in ["tipo", "tipo_vertice"] if c in nomes), None)
                c_ord = next((c for c in ["ordem", "seq", "numero"] if c in nomes), None)
                c_e = next((c for c in ["coord_e", "este", "x", "e"] if c in nomes), None)
                c_n = next((c for c in ["coord_n", "norte", "y", "n"] if c in nomes), None)
                tv = self.cmb_tipo_v.currentData()
                ex_pts = []
                prefixo, max_n = f"KLKM-{tv}-", 0
                for ef in v_vl.getFeatures():
                    if ef.hasGeometry():
                        eg = ef.geometry(); ep = next(iter(eg.asMultiPoint()), None) if eg.isMultipart() else eg.asPoint()
                        if ep: ex_pts.append(QgsPointXY(ep.x(), ep.y()))
                    val = str(ef[c_cod] or "") if c_cod else ""
                    m = re.match(rf"^([A-Za-z0-9_]+-)?{tv}-?(\d+)$", val, re.I)
                    if m:
                        if m.group(1): prefixo = f"{m.group(1)}{tv}-"
                        max_n = max(max_n, int(m.group(2)))
                novos = []
                for g_list in geoms_by_type.values():
                    for g, _ in g_list:
                        for v in g.vertices():
                            pxy = QgsPointXY(v.x(), v.y())
                            if not any(pxy.distance(p) < 0.05 for p in ex_pts) and not any(pxy.distance(p) < 0.05 for p in novos):
                                novos.append(pxy)
                if novos:
                    seq, ord_s, add_v = max_n + 1, v_vl.featureCount() + 1, []
                    for pxy in novos:
                        nf = QgsFeature(v_vl.fields()); nf.setGeometry(QgsGeometry.fromPointXY(pxy))
                        if c_ord: nf[c_ord] = ord_s
                        if c_cod: nf[c_cod] = f"{prefixo}{seq:04d}"
                        if c_tip: nf[c_tip] = tv
                        if c_e: nf[c_e] = round(pxy.x(), 4)
                        if c_n: nf[c_n] = round(pxy.y(), 4)
                        add_v.append(nf); seq += 1; ord_s += 1
                    v_vl.dataProvider().addFeatures(add_v); v_vl.updateExtents(); v_vl.reload(); v_vl.triggerRepaint()

        self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage("GeoWork 2.6", f"Vetor importado e reprojetado ({len(feats)} feições)!", level=Qgis.Success, duration=4)
        self.accept()