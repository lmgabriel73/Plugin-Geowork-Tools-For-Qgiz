import sqlite3
from qgis.PyQt.QtCore import Qt, QMetaType
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel,
    QDoubleSpinBox, QCheckBox, QTableWidget, QTableWidgetItem,
    QHeaderView, QPushButton, QFrame
)
from qgis.core import (
    Qgis, QgsProject, QgsPointXY, QgsGeometry, QgsFeature,
    QgsField, QgsVectorLayer
)
from ..styles.theme import DARK_SLATE_QSS

class DialogAutoDetectarConfrontantes(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self._rows_data = []
        self.setWindowTitle("4.2 Auto-Detecção Inteligente de Confrontantes")
        self.setMinimumSize(980, 600)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()
        self._detect()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)

        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("4.2 AUTO-DETECÇÃO INTELIGENTE DE CONFRONTANTES (SIGEF / CAR / HIDROGRAFIA / VIAS)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Analisa o ponto médio de cada trecho do perímetro contra as camadas vizinhas e sugere confrontante e código LA/LN.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t); hlay.addWidget(s)
        main.addWidget(hdr)

        cfg = QGroupBox("Parâmetros de Detecção")
        clay = QHBoxLayout(cfg)
        clay.addWidget(QLabel("Tolerância de Busca (m):"))
        self.spn_tol = QDoubleSpinBox()
        self.spn_tol.setRange(0.5, 200.0); self.spn_tol.setValue(15.0); self.spn_tol.setDecimals(1)
        clay.addWidget(self.spn_tol)
        clay.addSpacing(14)

        self.chk_only_empty = QCheckBox("Sobrescrever apenas trechos ainda vazios")
        self.chk_only_empty.setChecked(True)
        clay.addWidget(self.chk_only_empty)
        clay.addStretch()

        btn_scan = QPushButton("Detectar Novamente")
        btn_scan.setObjectName("BtnPrimary")
        btn_scan.clicked.connect(lambda: self._detect(notify=True))
        clay.addWidget(btn_scan)
        main.addWidget(cfg)

        self.lbl_res = QLabel("Trechos analisados: 0 | Detectados: 0")
        self.lbl_res.setStyleSheet("font-size: 12px; font-weight: bold; color: #10B981;")
        main.addWidget(self.lbl_res)

        t_style = "QTableWidget { background-color: #0F131A; color: #E2E8F0; gridline-color: #334155; } QHeaderView::section { background-color: #1B222E; color: #38BDF8; padding: 5px; border: 1px solid #334155; }"
        self.tbl = QTableWidget(0, 6)
        self.tbl.setHorizontalHeaderLabels([
            "Trecho", "De -> Para", "Camada Fonte", "Dist. (m)",
            "Tipo Sugerido", "Confrontante Detectado"
        ])
        hdr_v = self.tbl.horizontalHeader()
        for idx, w in enumerate([65, 165, 155, 80, 215, 250]):
            hdr_v.setSectionResizeMode(idx, QHeaderView.Interactive)
            self.tbl.setColumnWidth(idx, w)
        hdr_v.setStretchLastSection(True)
        self.tbl.setStyleSheet(t_style)
        main.addWidget(self.tbl, 1)

        footer = QHBoxLayout()
        btn_apply = QPushButton("Gravar Detectados em VERTICES_IMOVEL e LIMITES_IMOVEL")
        btn_apply.setObjectName("BtnSuccess")
        btn_apply.clicked.connect(self._apply_detected)
        footer.addWidget(btn_apply)

        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)
    def _infer_limit_type(self, lyr_name, label):
        txt = f"{lyr_name} {label}".lower()
        if any(k in txt for k in ("rio", "corrego", "córrego", "riacho", "hidro", "agua", "água", "canal")):
            return "LN1: Corpo d'água ou curso d'água"
        if any(k in txt for k in ("estrada", "rodovia", "via", "rua", "ferrovia")):
            return "LA3: Estrada"
        if "muro" in txt:
            return "LA2: Muro"
        return "LA1: Cerca"

    def _feat_label(self, ft, lyr_name):
        nomes = ft.fields().names()
        for c in ["nome_imovel", "denominacao", "proprietario", "confrontante", "cod_imovel", "parcela", "codigo", "nome"]:
            if c in nomes and str(ft[c] or "").strip():
                return str(ft[c]).strip()
        return f"{lyr_name} #{ft.id()}"

    def _detect(self, notify=False):
        self.tbl.setRowCount(0)
        self._rows_data = []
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

        ignoradas = {
            "PERIMETRO_IMOVEL", "VERTICES_IMOVEL", "PARCELA_UNIFICADA",
            "GLEBAS_DESMEMBRADAS", "LIMITES_IMOVEL",
            "AUDITORIA_SOBREPOSICOES", "AUDITORIA_LACUNAS"
        }
        ref_feats = []
        for lyr in proj.mapLayers().values():
            if not hasattr(lyr, "geometryType") or lyr.name() in ignoradas:
                continue
            if lyr.geometryType() not in (
                Qgis.GeometryType.Polygon,
                Qgis.GeometryType.Line,
                Qgis.GeometryType.Point,
            ):
                continue
            for rf in lyr.getFeatures():
                if rf.hasGeometry():
                    ref_feats.append((lyr.name(), lyr.geometryType(), rf.geometry(), self._feat_label(rf, lyr.name())))

        tol = self.spn_tol.value()
        achados = 0
        n = len(ring)
        for i in range(n):
            p1, p2 = ring[i], ring[(i + 1) % n]
            mid = QgsGeometry.fromPointXY(QgsPointXY((p1.x() + p2.x()) / 2.0, (p1.y() + p2.y()) / 2.0))
            m1 = next((v for v in v_map if p1.distance(v["pt"]) <= 0.15), None)
            m2 = next((v for v in v_map if p2.distance(v["pt"]) <= 0.15), None)
            de = m1["cod"] if m1 else f"P-{i+1:04d}"
            para = m2["cod"] if m2 else f"P-{((i+1)%n)+1:04d}"

            g_p1 = QgsGeometry.fromPointXY(p1)
            g_p2 = QgsGeometry.fromPointXY(p2)
            best = None
            for lname, gtype, rg, lbl in ref_feats:
                d = min(g_p1.distance(rg), g_p2.distance(rg)) if gtype == Qgis.GeometryType.Point else mid.distance(rg)
                if d <= tol and (best is None or d < best[0]):
                    best = (d, lname, lbl)

            if best:
                achados += 1
                dist_v, src_l, lbl = best
                sub = self._infer_limit_type(src_l, lbl)
                cor = "#10B981"
            else:
                dist_v, src_l, lbl, sub = -1.0, "-", "", ""
                cor = "#94A3B8"

            self._rows_data.append((p1, p2, m1["fid"] if m1 else None, m1["cf"] if m1 else "", f"{de}->{para}", sub, lbl))
            r = self.tbl.rowCount()
            self.tbl.insertRow(r)
            vals = [str(i + 1), f"{de} -> {para}", src_l, f"{dist_v:.2f}" if dist_v >= 0 else "-", sub, lbl]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(val)
                if c in (0, 1, 2, 3):
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if c == 2:
                    it.setForeground(QColor(cor))
                self.tbl.setItem(r, c, it)

        self.lbl_res.setText(f"Trechos analisados: {n} | Detectados no raio de {tol:.1f} m: {achados}")
        if notify:
            self.iface.messageBar().pushMessage("GeoWork 4.2", f"{achados} trecho(s) detectado(s) automaticamente.", level=Qgis.Success, duration=3)

    def _apply_detected(self):
        proj = QgsProject.instance()
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        only_empty = self.chk_only_empty.isChecked()
        updates, line_feats = [], []
        for r, (p1, p2, fid, old_cf, tr, _, _) in enumerate(self._rows_data):
            sub = self.tbl.item(r, 4).text().strip()
            cf = self.tbl.item(r, 5).text().strip()
            if only_empty and old_cf and not cf:
                val_final = old_cf
            elif only_empty and old_cf and cf:
                val_final = old_cf
            else:
                val_final = f"{sub} | {cf}" if (sub and cf) else (sub or cf or old_cf)
            if fid is not None and val_final:
                updates.append((fid, val_final))
            cls_txt = "LN" if sub.startswith("LN") else ("LA" if sub.startswith("LA") else "")
            line_feats.append((p1, p2, tr, cls_txt, sub, cf))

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
            QgsField("comp_m", QMetaType.Type.Double)
        ])
        lvl.updateFields()
        feats = []
        for p1, p2, tr, cls_txt, sub, cf in line_feats:
            ft = QgsFeature(lvl.fields())
            g = QgsGeometry.fromPolylineXY([p1, p2])
            ft.setGeometry(g)
            ft.setAttributes([tr, cls_txt, sub, cf, round(g.length(), 2)])
            feats.append(ft)
        lvl.dataProvider().addFeatures(feats)
        lvl.updateExtents()
        root = proj.layerTreeRoot()
        mg = root.findGroup("GEOWORK - PROJETO INCRA") or root
        sg = mg.findGroup("02_VETORIZACAO") or mg
        proj.addMapLayer(lvl, False)
        sg.addLayer(lvl)
        self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage("GeoWork 4.2", f"{len(updates)} trecho(s) gravado(s) com sucesso!", level=Qgis.Success, duration=4)
    def _infer_limit_type(self, lyr_name, label):
        txt = f"{lyr_name} {label}".lower()
        if any(k in txt for k in ("rio", "corrego", "córrego", "riacho", "hidro", "agua", "água", "canal")):
            return "LN1: Corpo d'água ou curso d'água"
        if any(k in txt for k in ("estrada", "rodovia", "via", "rua", "ferrovia")):
            return "LA3: Estrada"
        if "muro" in txt:
            return "LA2: Muro"
        return "LA1: Cerca"

    def _feat_label(self, ft, lyr_name):
        nomes = ft.fields().names()
        for c in ["nome_imovel", "denominacao", "proprietario", "confrontante", "cod_imovel", "parcela", "codigo", "nome"]:
            if c in nomes and str(ft[c] or "").strip():
                return str(ft[c]).strip()
        return f"{lyr_name} #{ft.id()}"

    def _detect(self, notify=False):
        self.tbl.setRowCount(0)
        self._rows_data = []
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

        ignoradas = {
            "PERIMETRO_IMOVEL", "VERTICES_IMOVEL", "PARCELA_UNIFICADA",
            "GLEBAS_DESMEMBRADAS", "LIMITES_IMOVEL",
            "AUDITORIA_SOBREPOSICOES", "AUDITORIA_LACUNAS"
        }
        ref_feats = []
        for lyr in proj.mapLayers().values():
            if not hasattr(lyr, "geometryType") or lyr.name() in ignoradas:
                continue
            if lyr.geometryType() not in (
                Qgis.GeometryType.Polygon,
                Qgis.GeometryType.Line,
                Qgis.GeometryType.Point,
            ):
                continue
            for rf in lyr.getFeatures():
                if rf.hasGeometry():
                    ref_feats.append((lyr.name(), lyr.geometryType(), rf.geometry(), self._feat_label(rf, lyr.name())))

        tol = self.spn_tol.value()
        achados = 0
        n = len(ring)
        for i in range(n):
            p1, p2 = ring[i], ring[(i + 1) % n]
            mid = QgsGeometry.fromPointXY(QgsPointXY((p1.x() + p2.x()) / 2.0, (p1.y() + p2.y()) / 2.0))
            m1 = next((v for v in v_map if p1.distance(v["pt"]) <= 0.15), None)
            m2 = next((v for v in v_map if p2.distance(v["pt"]) <= 0.15), None)
            de = m1["cod"] if m1 else f"P-{i+1:04d}"
            para = m2["cod"] if m2 else f"P-{((i+1)%n)+1:04d}"

            g_p1 = QgsGeometry.fromPointXY(p1)
            g_p2 = QgsGeometry.fromPointXY(p2)
            best = None
            for lname, gtype, rg, lbl in ref_feats:
                d = min(g_p1.distance(rg), g_p2.distance(rg)) if gtype == Qgis.GeometryType.Point else mid.distance(rg)
                if d <= tol and (best is None or d < best[0]):
                    best = (d, lname, lbl)

            if best:
                achados += 1
                dist_v, src_l, lbl = best
                sub = self._infer_limit_type(src_l, lbl)
                cor = "#10B981"
            else:
                dist_v, src_l, lbl, sub = -1.0, "-", "", ""
                cor = "#94A3B8"

            self._rows_data.append((p1, p2, m1["fid"] if m1 else None, m1["cf"] if m1 else "", f"{de}->{para}", sub, lbl))
            r = self.tbl.rowCount()
            self.tbl.insertRow(r)
            vals = [str(i + 1), f"{de} -> {para}", src_l, f"{dist_v:.2f}" if dist_v >= 0 else "-", sub, lbl]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(val)
                if c in (0, 1, 2, 3):
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if c == 2:
                    it.setForeground(QColor(cor))
                self.tbl.setItem(r, c, it)

        self.lbl_res.setText(f"Trechos analisados: {n} | Detectados no raio de {tol:.1f} m: {achados}")
        if notify:
            self.iface.messageBar().pushMessage("GeoWork 4.2", f"{achados} trecho(s) detectado(s) automaticamente.", level=Qgis.Success, duration=3)

    def _apply_detected(self):
        proj = QgsProject.instance()
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        only_empty = self.chk_only_empty.isChecked()
        updates, line_feats = [], []
        for r, (p1, p2, fid, old_cf, tr, _, _) in enumerate(self._rows_data):
            sub = self.tbl.item(r, 4).text().strip()
            cf = self.tbl.item(r, 5).text().strip()
            if only_empty and old_cf and not cf:
                val_final = old_cf
            elif only_empty and old_cf and cf:
                val_final = old_cf
            else:
                val_final = f"{sub} | {cf}" if (sub and cf) else (sub or cf or old_cf)
            if fid is not None and val_final:
                updates.append((fid, val_final))
            cls_txt = "LN" if sub.startswith("LN") else ("LA" if sub.startswith("LA") else "")
            line_feats.append((p1, p2, tr, cls_txt, sub, cf))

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
            QgsField("comp_m", QMetaType.Type.Double)
        ])
        lvl.updateFields()
        feats = []
        for p1, p2, tr, cls_txt, sub, cf in line_feats:
            ft = QgsFeature(lvl.fields())
            g = QgsGeometry.fromPolylineXY([p1, p2])
            ft.setGeometry(g)
            ft.setAttributes([tr, cls_txt, sub, cf, round(g.length(), 2)])
            feats.append(ft)
        lvl.dataProvider().addFeatures(feats)
        lvl.updateExtents()
        root = proj.layerTreeRoot()
        mg = root.findGroup("GEOWORK - PROJETO INCRA") or root
        sg = mg.findGroup("02_VETORIZACAO") or mg
        proj.addMapLayer(lvl, False)
        sg.addLayer(lvl)
        self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage("GeoWork 4.2", f"{len(updates)} trecho(s) gravado(s) com sucesso!", level=Qgis.Success, duration=4)