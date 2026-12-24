import os, csv, re
from qgis.PyQt.QtCore import Qt, QVariant
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox,
    QLabel, QLineEdit, QComboBox, QPushButton, QCheckBox, QFrame,
    QFileDialog, QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox
)
from qgis.core import (
    Qgis, QgsProject, QgsVectorLayer, QgsFeature, QgsGeometry,
    QgsPointXY, QgsField, QgsCategorizedSymbolRenderer,
    QgsRendererCategory, QgsMarkerSymbol, QgsPalLayerSettings,
    QgsTextFormat, QgsVectorLayerSimpleLabeling, QgsFillSymbol,
    QgsCoordinateTransform, QgsWkbTypes
)
from ..styles.theme import DARK_SLATE_QSS

class DialogImportarCoordenadas(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.raw_rows = []
        self.setWindowTitle("1.2 Importar Coordenadas e Vetores (TXT/CSV/DXF/SHP/KML)")
        self.setMinimumSize(780, 610)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)

        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("1.2 IMPORTAR COORDENADAS E VETORES (TXT / CSV / DXF / SHP / KML / GPKG)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Importa vértices ou polígonos certificados para o Imóvel Principal ou Confrontante/Vizinho.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t); hlay.addWidget(s)
        main.addWidget(hdr)

        grp_file = QGroupBox("Arquivo de Coordenadas ou Vetor")
        frow = QHBoxLayout(grp_file)
        self.ed_path = QLineEdit()
        self.ed_path.setPlaceholderText("Selecione .TXT, .CSV, .DXF, .SHP, .KML ou .GPKG...")
        btn_browse = QPushButton("Selecionar Arquivo...")
        btn_browse.setObjectName("BtnPrimary")
        btn_browse.setCursor(Qt.PointingHandCursor)
        btn_browse.clicked.connect(self._browse_file)
        frow.addWidget(self.ed_path, 1)
        frow.addWidget(btn_browse)
        main.addWidget(grp_file)

        grp_dest = QGroupBox("Destino da Importação no Projeto")
        drow = QHBoxLayout(grp_dest)
        self.cmb_dest = QComboBox()
        self.cmb_dest.addItem("Imóvel Principal (01_VERTICES_E_PERIMETRO -> VERTICES_IMOVEL)", "PRINCIPAL")
        self.cmb_dest.addItem("Confrontante / Vizinho Certificado (03_CONFRONTANTES_E_LIMITES)", "VIZINHO")
        self.ed_viz_nome = QLineEdit()
        self.ed_viz_nome.setPlaceholderText("Nome do vizinho (ex: FAZENDA_VIZINHA)")
        self.ed_viz_nome.setEnabled(False)
        self.cmb_dest.currentIndexChanged.connect(lambda: self.ed_viz_nome.setEnabled(self.cmb_dest.currentData() == "VIZINHO"))
        drow.addWidget(self.cmb_dest, 2)
        drow.addWidget(self.ed_viz_nome, 1)
        main.addWidget(grp_dest)
        grp_map = QGroupBox("Formatação e Mapeamento de Colunas (para TXT/CSV)")
        grid = QGridLayout(grp_map)
        self.cmb_sep = QComboBox()
        for lbl, sep in [("Ponto e vírgula (;)", ";"), ("Vírgula (,)", ","), ("Tabulação (TAB)", "\t"), ("Espaço(s)", "SPACE")]:
            self.cmb_sep.addItem(lbl, sep)
        self.cmb_sep.currentIndexChanged.connect(self._parse_preview)

        self.chk_header = QCheckBox("Ignorar 1ª linha (Cabeçalho)")
        self.chk_header.setChecked(True)
        self.chk_header.toggled.connect(self._parse_preview)

        self.chk_comma_dec = QCheckBox("Decimal com vírgula")
        self.chk_comma_dec.setChecked(True)
        self.chk_comma_dec.toggled.connect(self._parse_preview)

        grid.addWidget(QLabel("Separador:"), 0, 0); grid.addWidget(self.cmb_sep, 0, 1)
        grid.addWidget(self.chk_header, 0, 2, 1, 2); grid.addWidget(self.chk_comma_dec, 0, 4, 1, 2)

        self.cmb_cod, self.cmb_e, self.cmb_n = QComboBox(), QComboBox(), QComboBox()
        self.cmb_z, self.cmb_tipo, self.cmb_conf = QComboBox(), QComboBox(), QComboBox()
        for cmb in (self.cmb_cod, self.cmb_e, self.cmb_n, self.cmb_z, self.cmb_tipo, self.cmb_conf):
            cmb.currentIndexChanged.connect(self._refresh_table)

        grid.addWidget(QLabel("Vértice (Código):"), 1, 0); grid.addWidget(self.cmb_cod, 1, 1)
        grid.addWidget(QLabel("Coord. E (X):"), 1, 2); grid.addWidget(self.cmb_e, 1, 3)
        grid.addWidget(QLabel("Coord. N (Y):"), 1, 4); grid.addWidget(self.cmb_n, 1, 5)
        grid.addWidget(QLabel("Altitude Z (Opc.):"), 2, 0); grid.addWidget(self.cmb_z, 2, 1)
        grid.addWidget(QLabel("Tipo M/P/V (Opc.):"), 2, 2); grid.addWidget(self.cmb_tipo, 2, 3)
        grid.addWidget(QLabel("Confrontante (Opc.):"), 2, 4); grid.addWidget(self.cmb_conf, 2, 5)
        main.addWidget(grp_map)

        grp_prev = QGroupBox("Pré-Visualização dos Vértices")
        play = QVBoxLayout(grp_prev)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["Ordem", "Código", "Tipo", "Este (X)", "Norte (Y)", "Altitude (Z)", "Confrontante"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setStyleSheet("QTableWidget { background-color: #0F131A; color: #E2E8F0; gridline-color: #2A3446; } QHeaderView::section { background-color: #1B222E; color: #38BDF8; padding: 4px; border: 1px solid #2A3446; }")
        play.addWidget(self.table)
        self.lbl_count = QLabel("Nenhum arquivo carregado.")
        play.addWidget(self.lbl_count)
        main.addWidget(grp_prev, 1)

        footer = QHBoxLayout()
        footer.addStretch()
        btn_imp = QPushButton("Importar para o Mapa (Concluir)")
        btn_imp.setObjectName("BtnSuccess")
        btn_imp.clicked.connect(self._import_to_qgis)
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.reject)
        footer.addWidget(btn_imp); footer.addWidget(btn_close)
        main.addLayout(footer)
    def _browse_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Selecionar Arquivo", "", "Coordenadas e Vetores (*.txt *.csv *.xyz *.dat *.dxf *.shp *.kml *.kmz *.gpkg);;Todos (*.*)")
        if path:
            self.ed_path.setText(path)
            self._parse_preview()

    def _parse_preview(self):
        path = self.ed_path.text().strip()
        if not path or not os.path.exists(path): return
        if os.path.splitext(path)[1].lower() in (".dxf", ".shp", ".kml", ".kmz", ".gpkg"):
            for _old_v in list(QgsProject.instance().mapLayersByName("VERTICES_IMOVEL")):
                if _old_v.featureCount() == 0:
                    QgsProject.instance().removeMapLayer(_old_v.id())
            src = QgsVectorLayer(path, "tmp", "ogr")
            if not src.isValid(): return
            tr = QgsCoordinateTransform(src.crs(), QgsProject.instance().crs(), QgsProject.instance())
            self.raw_rows, idx = [], 1
            for ft in src.getFeatures():
                g = ft.geometry()
                if not g or g.isEmpty(): continue
                g.transform(tr)
                for pt in g.vertices():
                    self.raw_rows.append([f"V-{idx:04d}", f"{pt.x():.4f}", f"{pt.y():.4f}", f"{pt.z() if pt.is3D() else 0.0:.3f}", ""])
                    idx += 1
            self.chk_comma_dec.setChecked(False)
            self._fill_combos(5, [0, 1, 2, 3, -1, 4])
            return
        for enc in ("utf-8-sig", "latin-1"):
            try:
                with open(path, "r", encoding=enc) as f:
                    lines = [ln.strip() for ln in f.readlines() if ln.strip()]
                break
            except Exception: lines = []
        if not lines: return
        sep = self.cmb_sep.currentData()
        rows = [re.split(r"\s+", ln) if sep == "SPACE" else next(csv.reader([ln], delimiter=sep)) for ln in lines]
        self.raw_rows = rows[1:] if (self.chk_header.isChecked() and len(rows) > 1) else rows
        cols = len(self.raw_rows[0]) if self.raw_rows else 0
        self._fill_combos(cols, [0, 1, 2, 3 if cols >= 4 else -1, -1, 4 if cols >= 5 else -1])

    def _fill_combos(self, cols, defaults):
        for cmb, d_idx in zip((self.cmb_cod, self.cmb_e, self.cmb_n, self.cmb_z, self.cmb_tipo, self.cmb_conf), defaults):
            cmb.blockSignals(True); cmb.clear(); cmb.addItem("(Nenhum)", -1)
            for idx in range(cols):
                sample = self.raw_rows[0][idx] if (self.raw_rows and idx < len(self.raw_rows[0])) else ""
                cmb.addItem(f"Col {idx+1} ({sample})", idx)
            cmb.setCurrentIndex(d_idx + 1 if d_idx >= 0 else 0)
            cmb.blockSignals(False)
        self._refresh_table()

    def _to_float(self, val):
        s = str(val).strip()
        if self.chk_comma_dec.isChecked():
            s = s.replace(".", "").replace(",", ".") if ("," in s and "." in s) else s.replace(",", ".")
        return float(s)

    def _extract_vertices(self):
        ic, ie, in_ = self.cmb_cod.currentData(), self.cmb_e.currentData(), self.cmb_n.currentData()
        iz, it, iconf = self.cmb_z.currentData(), self.cmb_tipo.currentData(), self.cmb_conf.currentData()
        if ie is None or ie < 0 or in_ is None or in_ < 0: return []
        out = []
        for idx, r in enumerate(self.raw_rows, start=1):
            try:
                ev, nv = self._to_float(r[ie]), self._to_float(r[in_])
                zv = self._to_float(r[iz]) if (iz is not None and iz >= 0 and iz < len(r) and r[iz].strip()) else 0.0
                cod = r[ic].strip() if (ic is not None and ic >= 0 and ic < len(r)) else f"V-{idx:04d}"
                raw_t = r[it].strip().upper() if (it is not None and it >= 0 and it < len(r)) else ""
                m = re.search(r"-(M|P|V)-", cod.upper())
                tipo = raw_t if raw_t in ("M", "P", "V") else (m.group(1) if m else "P")
                conf = r[iconf].strip() if (iconf is not None and iconf >= 0 and iconf < len(r)) else ""
                out.append((idx, cod, tipo, ev, nv, zv, conf))
            except Exception: continue
        return out

    def _refresh_table(self):
        verts = self._extract_vertices()
        self.table.setRowCount(len(verts))
        for r, v in enumerate(verts):
            for c, val in enumerate(v):
                self.table.setItem(r, c, QTableWidgetItem(f"{val:.4f}" if isinstance(val, float) and c in (3,4) else (f"{val:.3f}" if isinstance(val, float) else str(val))))
        self.lbl_count.setText(f"Vértices válidos prontos para importação: {len(verts)}")
    def _import_to_qgis(self):
        path = self.ed_path.text().strip()
        ext = os.path.splitext(path)[1].lower()
        proj = QgsProject.instance()
        authid = proj.crs().authid() or "EPSG:31982"
        is_viz = (self.cmb_dest.currentData() == "VIZINHO")
        viz_tag = re.sub(r"[^A-Z0-9_]", "_", (self.ed_viz_nome.text().strip().upper() or "VIZINHO"))
        sub_name = "03_CONFRONTANTES_E_LIMITES" if is_viz else "01_VERTICES_E_PERIMETRO"
        root = proj.layerTreeRoot()
        main_grp = root.findGroup("GEOWORK - PROJETO INCRA") or root.insertGroup(0, "GEOWORK - PROJETO INCRA")
        sub_grp = main_grp.findGroup(sub_name) or main_grp.addGroup(sub_name)

        if ext in (".dxf", ".shp", ".kml", ".kmz", ".gpkg") and os.path.exists(path):
            src = QgsVectorLayer(path, "src", "ogr")
            if src.isValid() and src.geometryType() in (QgsWkbTypes.PolygonGeometry, QgsWkbTypes.LineGeometry):
                gtype = "Polygon" if src.geometryType() == QgsWkbTypes.PolygonGeometry else "LineString"
                p_name = f"PERIMETRO_{viz_tag}" if is_viz else "PERIMETRO_IMOVEL"
                v_poly = QgsVectorLayer(f"{gtype}?crs={authid}", p_name, "memory")
                tr = QgsCoordinateTransform(src.crs(), proj.crs(), proj)
                feats_p = []
                for ft in src.getFeatures():
                    g = ft.geometry()
                    if g and not g.isEmpty():
                        g.transform(tr)
                        nf = QgsFeature(); nf.setGeometry(g); feats_p.append(nf)
                v_poly.dataProvider().addFeatures(feats_p); v_poly.updateExtents()
                if gtype == "Polygon":
                    sym = QgsFillSymbol.createSimple({"color": "56,189,248,25", "outline_color": "#38BDF8", "outline_width": "0.6", "outline_style": "dash"})
                    v_poly.renderer().setSymbol(sym)
                proj.addMapLayer(v_poly, False); sub_grp.addLayer(v_poly)

        verts = self._extract_vertices()
        if not verts:
            self.iface.mapCanvas().refreshAllLayers(); self.accept(); return

        lyr_name = f"VERTICES_{viz_tag}" if is_viz else "VERTICES_IMOVEL"
        vl = QgsVectorLayer(f"Point?crs={authid}", lyr_name, "memory")
        vl.dataProvider().addAttributes([
            QgsField("ordem", QVariant.Int), QgsField("codigo", QVariant.String),
            QgsField("tipo", QVariant.String), QgsField("coord_e", QVariant.Double),
            QgsField("coord_n", QVariant.Double), QgsField("altitude_z", QVariant.Double),
            QgsField("confrontante", QVariant.String)
        ])
        vl.updateFields()
        feats = []
        for idx, cod, tipo, ev, nv, zv, conf in verts:
            ft = QgsFeature(vl.fields())
            ft.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(ev, nv)))
            ft.setAttributes([idx, cod, tipo, ev, nv, zv, conf])
            feats.append(ft)
        vl.dataProvider().addFeatures(feats); vl.updateExtents()

        cats = [QgsRendererCategory(t, QgsMarkerSymbol.createSimple({"name": "circle", "color": c, "size": "3.0"}), l)
                for t, l, c in [("M", "Marco (M)", "#EF4444"), ("P", "Ponto (P)", "#38BDF8"), ("V", "Virtual (V)", "#FACC15")]]
        vl.setRenderer(QgsCategorizedSymbolRenderer("tipo", cats))
        pal = QgsPalLayerSettings(); pal.fieldName = "codigo"; pal.enabled = True
        fmt = QgsTextFormat(); fmt.setSize(8.5); fmt.setColor(QColor("#F8FAFC"))
        pal.setFormat(fmt); vl.setLabeling(QgsVectorLayerSimpleLabeling(pal)); vl.setLabelsEnabled(True)

        proj.addMapLayer(vl, False); sub_grp.addLayer(vl)
        self.iface.mapCanvas().setExtent(vl.extent()); self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage("GeoWork 1.2", f"{len(verts)} vértices importados em {sub_name}!", level=Qgis.Success, duration=4)
        self.accept()