import math, sqlite3
from qgis.PyQt.QtCore import Qt, QMetaType
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel, QLineEdit,
    QComboBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QPushButton, QFrame
)
from qgis.core import (
    Qgis, QgsProject, QgsPointXY, QgsGeometry, QgsFeature,
    QgsField, QgsVectorLayer
)
from ..styles.theme import DARK_SLATE_QSS

class DialogGestorConfrontantes(QDialog):
    SUBTIPOS = [
        "",
        "LA1: Cerca",
        "LA2: Muro",
        "LA3: Estrada",
        "LA4: Vala",
        "LA5: Canal",
        "LA6: Linha ideal",
        "LA7: Limite artificial não tipificado",
        "LN1: Corpo d'água ou curso d'água",
        "LN2: Linha de cumeada",
        "LN3: Grota",
        "LN4: Crista de encosta",
        "LN5: Pé de encosta",
        "LN6: Limite natural não tipificado"
    ]

    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self._segments = []
        self._autofilling = False
        self._locked = False
        self.setWindowTitle("4.1 Gestor de Confrontantes e Limites (LA / LN)")
        self.setMinimumSize(1120, 620)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()
        self._load_segments()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)

        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("4.1 GESTOR DE CONFRONTANTES E LIMITES (LA — ARTIFICIAL / LN — NATURAL)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Ao repetir o mesmo Tipo de Limite ou Confrontante em dois trechos (ex.: 10 e 30), o intervalo vazio é preenchido automaticamente.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t); hlay.addWidget(s)
        main.addWidget(hdr)

        grp = QGroupBox("Dados de Referência do Confrontante")
        glay = QHBoxLayout(grp)
        glay.addWidget(QLabel("Imóvel:"))
        self.edt_imovel = QLineEdit()
        self.edt_imovel.setPlaceholderText("Ex.: Fazenda Santa Rita")
        glay.addWidget(self.edt_imovel, 2)

        glay.addWidget(QLabel("Proprietário:"))
        self.edt_prop = QLineEdit()
        self.edt_prop.setPlaceholderText("Ex.: João Silva")
        glay.addWidget(self.edt_prop, 2)

        glay.addWidget(QLabel("Matrícula / CNS:"))
        self.edt_mat = QLineEdit()
        self.edt_mat.setPlaceholderText("Ex.: Mat. 12.345")
        glay.addWidget(self.edt_mat, 1)
        main.addWidget(grp)

        t_style = "QTableWidget { background-color: #0F131A; color: #E2E8F0; gridline-color: #334155; } QHeaderView::section { background-color: #1B222E; color: #38BDF8; padding: 5px; border: 1px solid #334155; }"
        self.tbl = QTableWidget(0, 8)
        self.tbl.setHorizontalHeaderLabels(["Trecho", "De -> Para", "Coord X", "Coord Y", "Dist. (m)", "Azimute", "Tipo de Limite", "Confrontante / Matrícula"])
        self.tbl.setSelectionBehavior(QTableWidget.SelectRows)
        self.tbl.setSelectionMode(QTableWidget.ExtendedSelection)
        self.tbl.itemChanged.connect(self._on_item_changed)
        hdr_v = self.tbl.horizontalHeader()
        for idx, w in enumerate([60, 155, 110, 115, 80, 105, 220, 250]):
            hdr_v.setSectionResizeMode(idx, QHeaderView.Interactive)
            self.tbl.setColumnWidth(idx, w)
        hdr_v.setStretchLastSection(True)
        self.tbl.setStyleSheet(t_style)
        main.addWidget(self.tbl, 1)

        footer = QHBoxLayout()
        self.btn_gen = QPushButton("Salvar Confrontantes e Gerar LIMITES_IMOVEL")
        self.btn_gen.setObjectName("BtnSuccess")
        self.btn_gen.clicked.connect(self._save_all)
        footer.addWidget(self.btn_gen)

        self.btn_edit = QPushButton("Editar")
        self.btn_edit.setMinimumSize(130, 38)
        self.btn_edit.setStyleSheet(
            "QPushButton { background-color: #F59E0B; color: #0F131A; font-size: 13px; font-weight: bold; padding: 6px 20px; border-radius: 5px; border: 1px solid #FBBF24; }"
            "QPushButton:hover { background-color: #FBBF24; }"
            "QPushButton:disabled { background-color: #78350F; color: #FDE68A; border: 1px solid #B45309; }"
        )
        self.btn_edit.setEnabled(False)
        self.btn_edit.clicked.connect(lambda: self._set_locked(False))
        footer.addWidget(self.btn_edit)

        self.btn_save = QPushButton("Salvar")
        self.btn_save.setMinimumSize(130, 38)
        self.btn_save.setStyleSheet(
            "QPushButton { background-color: #2563EB; color: #FFFFFF; font-size: 13px; font-weight: bold; padding: 6px 20px; border-radius: 5px; border: 1px solid #60A5FA; }"
            "QPushButton:hover { background-color: #3B82F6; }"
            "QPushButton:disabled { background-color: #1E3A5F; color: #93C5FD; border: 1px solid #2563EB; }"
        )
        self.btn_save.clicked.connect(self._save_all)
        footer.addWidget(self.btn_save)

        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)
    def _fmt_azimute(self, p1, p2):
        az = math.degrees(math.atan2(p2.x() - p1.x(), p2.y() - p1.y())) % 360.0
        g = int(az)
        m_full = (az - g) * 60.0
        m = int(m_full)
        s = (m_full - m) * 60.0
        if s >= 59.995:
            s = 0.0
            m += 1
        if m >= 60:
            m = 0
            g = (g + 1) % 360
        return f"{g:03d}° {m:02d}' {s:05.2f}\""

    def _set_locked(self, locked):
        self._locked = locked
        for w in (self.edt_imovel, self.edt_prop, self.edt_mat):
            w.setReadOnly(locked)
            w.setEnabled(not locked)
        self._autofilling = True
        try:
            for r in range(self.tbl.rowCount()):
                cmb = self.tbl.cellWidget(r, 6)
                if cmb:
                    cmb.setEnabled(not locked)
                it = self.tbl.item(r, 7)
                if it:
                    fl = it.flags()
                    it.setFlags((fl & ~Qt.ItemIsEditable) if locked else (fl | Qt.ItemIsEditable))
        finally:
            self._autofilling = False
        self.btn_edit.setEnabled(locked)
        self.btn_save.setEnabled(not locked)

    def _autofill_span(self, row, val, getter, setter):
        norm = val.strip().lower()
        if not norm or self._autofilling or self._locked:
            return
        cands = [r for r in range(self.tbl.rowCount()) if r != row and getter(r).strip().lower() == norm]
        cands.sort(key=lambda r: abs(r - row))
        self._autofilling = True
        try:
            for anc in cands:
                lo, hi = min(row, anc), max(row, anc)
                if hi - lo > 1 and all(getter(k).strip() == "" for k in range(lo + 1, hi)):
                    for k in range(lo + 1, hi):
                        setter(k, val.strip())
                    break
        finally:
            self._autofilling = False

    def _on_limit_changed(self, row, txt):
        if self._autofilling or self._locked:
            return
        self._autofill_span(
            row, txt,
            lambda r: self.tbl.cellWidget(r, 6).currentText() if self.tbl.cellWidget(r, 6) else "",
            lambda r, v: self.tbl.cellWidget(r, 6).setCurrentText(v) if self.tbl.cellWidget(r, 6) else None
        )

    def _on_item_changed(self, item):
        if self._autofilling or self._locked or item.column() != 7:
            return
        self._autofill_span(
            item.row(), item.text(),
            lambda r: self.tbl.item(r, 7).text() if self.tbl.item(r, 7) else "",
            lambda r, v: self.tbl.item(r, 7).setText(v) if self.tbl.item(r, 7) else None
        )

    def _load_segments(self):
        self._autofilling = True
        try:
            self.tbl.setRowCount(0)
            self._segments = []
            proj = QgsProject.instance()
            p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
            v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
            if not p_vl or p_vl.featureCount() == 0:
                return
            geom = next(p_vl.getFeatures()).geometry()
            poly = geom.asMultiPolygon()[0] if geom.isMultipart() else geom.asPolygon()
            ring = [QgsPointXY(pt.x(), pt.y()) for pt in (poly[0][:-1] if poly else [])]
            if len(ring) < 3:
                return
            v_map = []
            if v_vl:
                nomes = v_vl.fields().names()
                c_cod = next((c for c in ["codigo", "vertice", "nome", "ponto"] if c in nomes), None)
                c_cf = next((c for c in ["confrontante", "obs", "observacao"] if c in nomes), None)
                for f in v_vl.getFeatures():
                    if not f.hasGeometry():
                        continue
                    g = f.geometry()
                    pt = next(iter(g.asMultiPoint()), None) if g.isMultipart() else g.asPoint()
                    if pt:
                        v_map.append({
                            "fid": int(f.id()),
                            "pt": QgsPointXY(pt.x(), pt.y()),
                            "cod": str(f[c_cod] or f"V-{f.id()}") if c_cod else f"V-{f.id()}",
                            "cf": str(f[c_cf] or "").strip() if c_cf else ""
                        })
            n = len(ring)
            for i in range(n):
                p1, p2 = ring[i], ring[(i + 1) % n]
                m1 = next((v for v in v_map if p1.distance(v["pt"]) <= 0.15), None)
                m2 = next((v for v in v_map if p2.distance(v["pt"]) <= 0.15), None)
                de = m1["cod"] if m1 else f"P-{i+1:04d}"
                para = m2["cod"] if m2 else f"P-{((i+1)%n)+1:04d}"
                cf_ini = m1["cf"] if m1 else ""
                sub_ini = ""
                if "|" in cf_ini:
                    partes = [p.strip() for p in cf_ini.split("|", 1)]
                    if partes[0] in self.SUBTIPOS:
                        sub_ini, cf_ini = partes[0], partes[1]
                elif cf_ini in self.SUBTIPOS:
                    sub_ini, cf_ini = cf_ini, ""
                az_str = self._fmt_azimute(p1, p2)
                self._segments.append((p1, p2, m1["fid"] if m1 else None, de, para, az_str))
                r = self.tbl.rowCount()
                self.tbl.insertRow(r)
                cols = [
                    (0, str(i + 1)), (1, f"{de} -> {para}"),
                    (2, f"{p1.x():.4f}"), (3, f"{p1.y():.4f}"),
                    (4, f"{p1.distance(p2):.2f}"), (5, az_str), (7, cf_ini)
                ]
                for c, val in cols:
                    it = QTableWidgetItem(val)
                    if c in (0, 1, 2, 3, 4, 5):
                        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                    self.tbl.setItem(r, c, it)
                cmb = QComboBox()
                cmb.addItems(self.SUBTIPOS)
                idx_s = cmb.findText(sub_ini)
                cmb.setCurrentIndex(idx_s if idx_s >= 0 else 0)
                cmb.currentTextChanged.connect(lambda txt, row_i=r: self._on_limit_changed(row_i, txt))
                self.tbl.setCellWidget(r, 6, cmb)
        finally:
            self._autofilling = False

    def _save_all(self):
        proj = QgsProject.instance()
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        updates, line_feats = [], []
        for r, (p1, p2, fid, de, para, az_str) in enumerate(self._segments):
            cmb = self.tbl.cellWidget(r, 6)
            sub = cmb.currentText().strip() if cmb else ""
            cls_txt = "LN" if sub.startswith("LN") else ("LA" if sub.startswith("LA") else "")
            cf = self.tbl.item(r, 7).text().strip()
            if fid is not None:
                updates.append((fid, f"{sub} | {cf}" if (sub and cf) else (sub or cf)))
            line_feats.append((p1, p2, f"{de}->{para}", cls_txt, sub, cf, az_str))
        if v_vl and updates:
            nomes = v_vl.fields().names()
            c_cf = next((c for c in ["confrontante", "obs", "observacao"] if c in nomes), None)
            if c_cf:
                src = v_vl.source()
                if ".gpkg" in src.lower():
                    partes = src.split("|")
                    conn = sqlite3.connect(partes[0])
                    cur = conn.cursor()
                    tbl = next((p.split("=")[1] for p in partes[1:] if p.startswith("layername=")), v_vl.name())
                    cur.execute(f'PRAGMA table_info("{tbl}")')
                    pk = next((ci[1] for ci in cur.fetchall() if ci[5] == 1), "fid")
                    cur.executemany(f'UPDATE "{tbl}" SET "{c_cf}" = ? WHERE "{pk}" = ?', [(v, f) for f, v in updates])
                    conn.commit(); conn.close()
                else:
                    idx_f = v_vl.fields().indexOf(c_cf)
                    v_vl.dataProvider().changeAttributeValues({f: {idx_f: v} for f, v in updates})
                v_vl.reload(); v_vl.triggerRepaint()
        for old in proj.mapLayersByName("LIMITES_IMOVEL"):
            proj.removeMapLayer(old.id())
        lvl = QgsVectorLayer(f"LineString?crs={proj.crs().authid()}", "LIMITES_IMOVEL", "memory")
        lvl.dataProvider().addAttributes([
            QgsField("trecho", QMetaType.Type.QString),
            QgsField("classe", QMetaType.Type.QString),
            QgsField("subtipo", QMetaType.Type.QString),
            QgsField("confrontante", QMetaType.Type.QString),
            QgsField("azimute", QMetaType.Type.QString),
            QgsField("comp_m", QMetaType.Type.Double)
        ])
        lvl.updateFields()
        feats = []
        for p1, p2, tr, cls_txt, sub, cf, az_str in line_feats:
            ft = QgsFeature(lvl.fields())
            g = QgsGeometry.fromPolylineXY([p1, p2])
            ft.setGeometry(g)
            ft.setAttributes([tr, cls_txt, sub, cf, az_str, round(g.length(), 2)])
            feats.append(ft)
        lvl.dataProvider().addFeatures(feats)
        lvl.updateExtents()
        root = proj.layerTreeRoot()
        mg = root.findGroup("GEOWORK - PROJETO INCRA") or root
        sg = mg.findGroup("02_VETORIZACAO") or mg
        proj.addMapLayer(lvl, False)
        sg.addLayer(lvl)
        self._set_locked(True)
        self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage("GeoWork 4.1", f"{len(line_feats)} trechos salvos e bloqueados para edição!", level=Qgis.Success, duration=4)
    def _fmt_azimute(self, p1, p2):
        az = math.degrees(math.atan2(p2.x() - p1.x(), p2.y() - p1.y())) % 360.0
        g = int(az)
        m_full = (az - g) * 60.0
        m = int(m_full)
        s = (m_full - m) * 60.0
        if s >= 59.995:
            s = 0.0
            m += 1
        if m >= 60:
            m = 0
            g = (g + 1) % 360
        return f"{g:03d}° {m:02d}' {s:05.2f}\""

    def _set_locked(self, locked):
        self._locked = locked
        for w in (self.edt_imovel, self.edt_prop, self.edt_mat):
            w.setReadOnly(locked)
            w.setEnabled(not locked)
        self._autofilling = True
        try:
            for r in range(self.tbl.rowCount()):
                cmb = self.tbl.cellWidget(r, 6)
                if cmb:
                    cmb.setEnabled(not locked)
                it = self.tbl.item(r, 7)
                if it:
                    fl = it.flags()
                    it.setFlags((fl & ~Qt.ItemIsEditable) if locked else (fl | Qt.ItemIsEditable))
        finally:
            self._autofilling = False
        self.btn_edit.setEnabled(locked)
        self.btn_save.setEnabled(not locked)

    def _autofill_span(self, row, val, getter, setter):
        norm = val.strip().lower()
        if not norm or self._autofilling or self._locked:
            return
        cands = [r for r in range(self.tbl.rowCount()) if r != row and getter(r).strip().lower() == norm]
        cands.sort(key=lambda r: abs(r - row))
        self._autofilling = True
        try:
            for anc in cands:
                lo, hi = min(row, anc), max(row, anc)
                if hi - lo > 1 and all(getter(k).strip() == "" for k in range(lo + 1, hi)):
                    for k in range(lo + 1, hi):
                        setter(k, val.strip())
                    break
        finally:
            self._autofilling = False

    def _on_limit_changed(self, row, txt):
        if self._autofilling or self._locked:
            return
        self._autofill_span(
            row, txt,
            lambda r: self.tbl.cellWidget(r, 6).currentText() if self.tbl.cellWidget(r, 6) else "",
            lambda r, v: self.tbl.cellWidget(r, 6).setCurrentText(v) if self.tbl.cellWidget(r, 6) else None
        )

    def _on_item_changed(self, item):
        if self._autofilling or self._locked or item.column() != 7:
            return
        self._autofill_span(
            item.row(), item.text(),
            lambda r: self.tbl.item(r, 7).text() if self.tbl.item(r, 7) else "",
            lambda r, v: self.tbl.item(r, 7).setText(v) if self.tbl.item(r, 7) else None
        )

    def _load_segments(self):
        self._autofilling = True
        try:
            self.tbl.setRowCount(0)
            self._segments = []
            proj = QgsProject.instance()
            p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
            v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
            if not p_vl or p_vl.featureCount() == 0:
                return
            geom = next(p_vl.getFeatures()).geometry()
            poly = geom.asMultiPolygon()[0] if geom.isMultipart() else geom.asPolygon()
            ring = [QgsPointXY(pt.x(), pt.y()) for pt in (poly[0][:-1] if poly else [])]
            if len(ring) < 3:
                return
            v_map = []
            if v_vl:
                nomes = v_vl.fields().names()
                c_cod = next((c for c in ["codigo", "vertice", "nome", "ponto"] if c in nomes), None)
                c_cf = next((c for c in ["confrontante", "obs", "observacao"] if c in nomes), None)
                for f in v_vl.getFeatures():
                    if not f.hasGeometry():
                        continue
                    g = f.geometry()
                    pt = next(iter(g.asMultiPoint()), None) if g.isMultipart() else g.asPoint()
                    if pt:
                        v_map.append({
                            "fid": int(f.id()),
                            "pt": QgsPointXY(pt.x(), pt.y()),
                            "cod": str(f[c_cod] or f"V-{f.id()}") if c_cod else f"V-{f.id()}",
                            "cf": str(f[c_cf] or "").strip() if c_cf else ""
                        })
            n = len(ring)
            for i in range(n):
                p1, p2 = ring[i], ring[(i + 1) % n]
                m1 = next((v for v in v_map if p1.distance(v["pt"]) <= 0.15), None)
                m2 = next((v for v in v_map if p2.distance(v["pt"]) <= 0.15), None)
                de = m1["cod"] if m1 else f"P-{i+1:04d}"
                para = m2["cod"] if m2 else f"P-{((i+1)%n)+1:04d}"
                cf_ini = m1["cf"] if m1 else ""
                sub_ini = ""
                if "|" in cf_ini:
                    partes = [p.strip() for p in cf_ini.split("|", 1)]
                    if partes[0] in self.SUBTIPOS:
                        sub_ini, cf_ini = partes[0], partes[1]
                elif cf_ini in self.SUBTIPOS:
                    sub_ini, cf_ini = cf_ini, ""
                az_str = self._fmt_azimute(p1, p2)
                self._segments.append((p1, p2, m1["fid"] if m1 else None, de, para, az_str))
                r = self.tbl.rowCount()
                self.tbl.insertRow(r)
                cols = [
                    (0, str(i + 1)), (1, f"{de} -> {para}"),
                    (2, f"{p1.x():.4f}"), (3, f"{p1.y():.4f}"),
                    (4, f"{p1.distance(p2):.2f}"), (5, az_str), (7, cf_ini)
                ]
                for c, val in cols:
                    it = QTableWidgetItem(val)
                    if c in (0, 1, 2, 3, 4, 5):
                        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                    self.tbl.setItem(r, c, it)
                cmb = QComboBox()
                cmb.addItems(self.SUBTIPOS)
                idx_s = cmb.findText(sub_ini)
                cmb.setCurrentIndex(idx_s if idx_s >= 0 else 0)
                cmb.currentTextChanged.connect(lambda txt, row_i=r: self._on_limit_changed(row_i, txt))
                self.tbl.setCellWidget(r, 6, cmb)
        finally:
            self._autofilling = False

    def _save_all(self):
        proj = QgsProject.instance()
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        updates, line_feats = [], []
        for r, (p1, p2, fid, de, para, az_str) in enumerate(self._segments):
            cmb = self.tbl.cellWidget(r, 6)
            sub = cmb.currentText().strip() if cmb else ""
            cls_txt = "LN" if sub.startswith("LN") else ("LA" if sub.startswith("LA") else "")
            cf = self.tbl.item(r, 7).text().strip()
            if fid is not None:
                updates.append((fid, f"{sub} | {cf}" if (sub and cf) else (sub or cf)))
            line_feats.append((p1, p2, f"{de}->{para}", cls_txt, sub, cf, az_str))
        if v_vl and updates:
            nomes = v_vl.fields().names()
            c_cf = next((c for c in ["confrontante", "obs", "observacao"] if c in nomes), None)
            if c_cf:
                src = v_vl.source()
                if ".gpkg" in src.lower():
                    partes = src.split("|")
                    conn = sqlite3.connect(partes[0])
                    cur = conn.cursor()
                    tbl = next((p.split("=")[1] for p in partes[1:] if p.startswith("layername=")), v_vl.name())
                    cur.execute(f'PRAGMA table_info("{tbl}")')
                    pk = next((ci[1] for ci in cur.fetchall() if ci[5] == 1), "fid")
                    cur.executemany(f'UPDATE "{tbl}" SET "{c_cf}" = ? WHERE "{pk}" = ?', [(v, f) for f, v in updates])
                    conn.commit(); conn.close()
                else:
                    idx_f = v_vl.fields().indexOf(c_cf)
                    v_vl.dataProvider().changeAttributeValues({f: {idx_f: v} for f, v in updates})
                v_vl.reload(); v_vl.triggerRepaint()
        for old in proj.mapLayersByName("LIMITES_IMOVEL"):
            proj.removeMapLayer(old.id())
        lvl = QgsVectorLayer(f"LineString?crs={proj.crs().authid()}", "LIMITES_IMOVEL", "memory")
        lvl.dataProvider().addAttributes([
            QgsField("trecho", QMetaType.Type.QString),
            QgsField("classe", QMetaType.Type.QString),
            QgsField("subtipo", QMetaType.Type.QString),
            QgsField("confrontante", QMetaType.Type.QString),
            QgsField("azimute", QMetaType.Type.QString),
            QgsField("comp_m", QMetaType.Type.Double)
        ])
        lvl.updateFields()
        feats = []
        for p1, p2, tr, cls_txt, sub, cf, az_str in line_feats:
            ft = QgsFeature(lvl.fields())
            g = QgsGeometry.fromPolylineXY([p1, p2])
            ft.setGeometry(g)
            ft.setAttributes([tr, cls_txt, sub, cf, az_str, round(g.length(), 2)])
            feats.append(ft)
        lvl.dataProvider().addFeatures(feats)
        lvl.updateExtents()
        root = proj.layerTreeRoot()
        mg = root.findGroup("GEOWORK - PROJETO INCRA") or root
        sg = mg.findGroup("02_VETORIZACAO") or mg
        proj.addMapLayer(lvl, False)
        sg.addLayer(lvl)
        self._set_locked(True)
        self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage("GeoWork 4.1", f"{len(line_feats)} trechos salvos e bloqueados para edição!", level=Qgis.Success, duration=4)