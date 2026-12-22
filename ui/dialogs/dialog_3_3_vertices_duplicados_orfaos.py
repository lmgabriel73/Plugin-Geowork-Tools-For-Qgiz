import math, sqlite3
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel,
    QDoubleSpinBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QPushButton, QFrame, QMessageBox
)
from qgis.core import Qgis, QgsProject, QgsPointXY, QgsGeometry, QgsFeature
from ..styles.theme import DARK_SLATE_QSS

class DialogVerticesDuplicadosOrfaos(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("3.3 Vértices Duplicados, Colineares e Órfãos")
        self.setMinimumSize(820, 580)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()
        self._scan_vertices()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)

        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("3.3 AUDITORIA DE VÉRTICES: DUPLICADOS, COLINEARES E ÓRFÃOS")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Identifica pontos sobrepostos, vértices alinhados em reta (180°), pontos soltos fora do perímetro e nós sem código.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t); hlay.addWidget(s)
        main.addWidget(hdr)

        cfg = QGroupBox("Tolerâncias de Detecção")
        clay = QHBoxLayout(cfg)
        clay.addWidget(QLabel("Distância Duplicidade / Snap (m):"))
        self.spn_dist = QDoubleSpinBox()
        self.spn_dist.setRange(0.001, 5.0); self.spn_dist.setValue(0.02); self.spn_dist.setDecimals(3)
        clay.addWidget(self.spn_dist)

        clay.addSpacing(15)
        clay.addWidget(QLabel("Deflexão Máx. Colinear (°):"))
        self.spn_ang = QDoubleSpinBox()
        self.spn_ang.setRange(0.001, 5.0); self.spn_ang.setValue(0.05); self.spn_ang.setDecimals(3)
        clay.addWidget(self.spn_ang)

        clay.addStretch()
        btn_scan = QPushButton("Analisar Vértices Agora")
        btn_scan.setObjectName("BtnPrimary")
        btn_scan.clicked.connect(lambda: self._scan_vertices(notify=True))
        clay.addWidget(btn_scan)
        main.addWidget(cfg)

        res = QHBoxLayout()
        self.lbl_dup = QLabel("Duplicados: 0")
        self.lbl_col = QLabel("Colineares: 0")
        self.lbl_orf = QLabel("Órfãos / Sem Código: 0")
        for lbl, cor in [(self.lbl_dup, "#EF4444"), (self.lbl_col, "#F59E0B"), (self.lbl_orf, "#38BDF8")]:
            lbl.setStyleSheet(f"font-size: 12px; font-weight: bold; color: {cor};")
            res.addWidget(lbl); res.addSpacing(18)
        res.addStretch()
        main.addLayout(res)

        t_style = "QTableWidget { background-color: #0F131A; color: #E2E8F0; gridline-color: #334155; } QHeaderView::section { background-color: #1B222E; color: #38BDF8; padding: 5px; border: 1px solid #334155; }"
        self.tbl = QTableWidget(0, 5)
        self.tbl.setHorizontalHeaderLabels(["Classificação", "Vértice / Nó", "Coordenadas (E, N)", "Diagnóstico", "Ação Sugerida"])
        hdr_v = self.tbl.horizontalHeader()
        for idx, w in enumerate([135, 135, 175, 210, 150]):
            hdr_v.setSectionResizeMode(idx, QHeaderView.Interactive)
            self.tbl.setColumnWidth(idx, w)
        hdr_v.setStretchLastSection(True)
        self.tbl.setWordWrap(True)
        self.tbl.verticalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tbl.setStyleSheet(t_style)
        main.addWidget(self.tbl, 1)

        footer = QHBoxLayout()
        btn_clean_dup = QPushButton("Remover Duplicados / Órfãos")
        btn_clean_dup.setObjectName("BtnDanger")
        btn_clean_dup.clicked.connect(self._remove_dups_and_orphans)
        footer.addWidget(btn_clean_dup)

        btn_fix_col = QPushButton("Simplificar Colineares (Não-Marcos)")
        btn_fix_col.setObjectName("BtnSuccess")
        btn_fix_col.clicked.connect(self._simplify_collinear)
        footer.addWidget(btn_fix_col)

        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)
    def _add_issue(self, cls_txt, cor, cod, pt, diag, acao, meta=None):
        r = self.tbl.rowCount()
        self.tbl.insertRow(r)
        vals = [cls_txt, cod, f"{pt.x():.4f}, {pt.y():.4f}", diag, acao]
        for c, v in enumerate(vals):
            it = QTableWidgetItem(v)
            if c == 0:
                it.setForeground(QColor(cor))
                it.setData(Qt.UserRole, meta)
            self.tbl.setItem(r, c, it)

    def _scan_vertices(self, notify=False):
        self.tbl.setRowCount(0)
        self._dup_fids, self._orphan_fids, self._col_pts = [], [], []
        proj = QgsProject.instance()
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        tol_d, tol_a = self.spn_dist.value(), self.spn_ang.value()

        v_items = []
        if v_vl:
            nomes = v_vl.fields().names()
            c_cod = next((c for c in ["codigo", "vertice", "nome", "ponto"] if c in nomes), None)
            c_tip = next((c for c in ["tipo", "tipo_vertice"] if c in nomes), None)
            c_cf = next((c for c in ["confrontante", "obs", "observacao"] if c in nomes), None)
            for f in v_vl.getFeatures():
                if not f.hasGeometry(): continue
                g = f.geometry()
                p = next(iter(g.asMultiPoint()), None) if g.isMultipart() else g.asPoint()
                if p:
                    v_items.append({
                        "fid": int(f.id()),
                        "pt": QgsPointXY(p.x(), p.y()),
                        "cod": str(f[c_cod] or f"ID-{f.id()}") if c_cod else f"ID-{f.id()}",
                        "tip": str(f[c_tip] or "P").upper() if c_tip else "P",
                        "cf": str(f[c_cf] or "").strip() if c_cf else ""
                    })

        for i in range(len(v_items)):
            for j in range(i + 1, len(v_items)):
                d = v_items[i]["pt"].distance(v_items[j]["pt"])
                if d <= tol_d and v_items[j]["fid"] not in self._dup_fids:
                    self._dup_fids.append(v_items[j]["fid"])
                    self._add_issue("DUPLICADO", "#EF4444", v_items[j]["cod"], v_items[j]["pt"],
                                    f"Sobreposto a {v_items[i]['cod']} (dist: {d:.4f} m)", "Remover cópia excedente")

        ring = []
        if p_vl and p_vl.featureCount() > 0:
            geom = next(p_vl.getFeatures()).geometry()
            poly = geom.asMultiPolygon()[0] if geom.isMultipart() else geom.asPolygon()
            ring = [QgsPointXY(pt.x(), pt.y()) for pt in (poly[0][:-1] if poly else [])]

        if ring:
            for item in v_items:
                if not any(item["pt"].distance(rp) <= tol_d for rp in ring):
                    self._orphan_fids.append(item["fid"])
                    self._add_issue("ÓRFÃO (TABELA)", "#38BDF8", item["cod"], item["pt"],
                                    "Vértice cadastrado não pertence ao perímetro atual.", "Excluir ou religar 2.1")

            for idx_r, rp in enumerate(ring):
                if not any(rp.distance(it["pt"]) <= tol_d for it in v_items):
                    self._add_issue("NÓ SEM CÓDIGO", "#38BDF8", f"Nó #{idx_r+1}", rp,
                                    "Canto do polígono sem ponto em VERTICES_IMOVEL.", "Extrair/cadastrar vértice")

            for i in range(len(ring)):
                a, b, c = ring[(i - 1) % len(ring)], ring[i], ring[(i + 1) % len(ring)]
                if a.distance(b) > 0 and b.distance(c) > 0:
                    ang = abs(math.degrees(math.atan2(c.y() - b.y(), c.x() - b.x()) - math.atan2(b.y() - a.y(), b.x() - a.x())))
                    if ang > 180: ang = 360 - ang
                    if ang <= tol_a:
                        match_v = next((it for it in v_items if it["pt"].distance(b) <= tol_d), None)
                        cod = match_v["cod"] if match_v else f"Nó #{i+1}"
                        tip = match_v["tip"] if match_v else "P"
                        self._col_pts.append((b, tip, match_v["fid"] if match_v else None))
                        obs_m = "Marco físico (M) — avaliar manter" if tip == "M" else f"Deflexão {ang:.4f}° (quase 180°)"
                        self._add_issue("COLINEAR", "#F59E0B", cod, b, obs_m, "Simplificar se não houver marco")

        if self.tbl.rowCount() == 0:
            self._add_issue("CONFORME", "#10B981", "TODOS", QgsPointXY(0, 0),
                            "Nenhum vértice duplicado, colinear ou órfão encontrado.", "Base 100% limpa")

        self.lbl_dup.setText(f"Duplicados: {len(self._dup_fids)}")
        self.lbl_col.setText(f"Colineares: {len(self._col_pts)}")
        self.lbl_orf.setText(f"Órfãos / Sem Código: {len(self._orphan_fids)}")
        self.tbl.resizeRowsToContents()
        if notify:
            self.iface.messageBar().pushMessage("GeoWork 3.3", f"Análise concluída: {len(self._dup_fids)} duplicado(s), {len(self._col_pts)} colinear(es), {len(self._orphan_fids)} órfão(s).", level=Qgis.Info, duration=3)

    def _delete_v_fids(self, v_vl, fids):
        if not fids: return
        src = v_vl.source()
        if ".gpkg" in src.lower():
            partes = src.split("|")
            conn = sqlite3.connect(partes[0])
            cur = conn.cursor()
            tbl = next((p.split("=")[1] for p in partes[1:] if p.startswith("layername=")), v_vl.name())
            pk = "fid"
            cur.execute(f'PRAGMA table_info("{tbl}")')
            for ci in cur.fetchall():
                if ci[5] == 1: pk = ci[1]; break
            cur.execute(f'DELETE FROM "{tbl}" WHERE "{pk}" IN ({",".join("?" for _ in fids)})', fids)
            conn.commit(); conn.close()
        else:
            v_vl.dataProvider().deleteFeatures(fids)
        v_vl.updateExtents(); v_vl.reload(); v_vl.triggerRepaint()

    def _remove_dups_and_orphans(self):
        alvo = sorted(set(self._dup_fids + self._orphan_fids))
        if not alvo:
            QMessageBox.information(self, "Aviso", "Não há vértices duplicados ou órfãos para remover.")
            return
        v_vl = next(iter(QgsProject.instance().mapLayersByName("VERTICES_IMOVEL")), None)
        if v_vl:
            self._delete_v_fids(v_vl, alvo)
            self.iface.mapCanvas().refreshAllLayers()
            self._scan_vertices()
            self.iface.messageBar().pushMessage("GeoWork 3.3", f"{len(alvo)} vértice(s) duplicado(s)/órfão(s) removido(s)!", level=Qgis.Success, duration=3)

    def _simplify_collinear(self):
        removiveis = [(pt, fid) for pt, tip, fid in self._col_pts if tip != "M"]
        if not removiveis:
            QMessageBox.information(self, "Aviso", "Nenhum vértice colinear não-marco (P/V) encontrado para simplificar.")
            return
        proj = QgsProject.instance()
        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        tol_d = self.spn_dist.value()
        if p_vl and p_vl.featureCount() > 0:
            p_ft = next(p_vl.getFeatures())
            geom = p_ft.geometry()
            poly = geom.asMultiPolygon()[0] if geom.isMultipart() else geom.asPolygon()
            ring = [QgsPointXY(pt.x(), pt.y()) for pt in (poly[0][:-1] if poly else [])]
            novo_ring = [rp for rp in ring if not any(rp.distance(cpt) <= tol_d for cpt, _ in removiveis)]
            if len(novo_ring) >= 3:
                ng = QgsGeometry.fromPolygonXY([novo_ring + [novo_ring[0]]])
                if p_vl.wkbType() != ng.wkbType(): ng.convertToMultiType()
                p_vl.dataProvider().changeGeometryValues({p_ft.id(): ng})
                p_vl.updateExtents(); p_vl.reload(); p_vl.triggerRepaint()
        fids_v = [fid for _, fid in removiveis if fid is not None]
        if v_vl and fids_v:
            self._delete_v_fids(v_vl, fids_v)
        self.iface.mapCanvas().refreshAllLayers()
        self._scan_vertices()
        self.iface.messageBar().pushMessage("GeoWork 3.3", f"{len(removiveis)} vértice(s) colinear(es) simplificado(s)!", level=Qgis.Success, duration=3)
    def _add_issue(self, cls_txt, cor, cod, pt, diag, acao, meta=None):
        r = self.tbl.rowCount()
        self.tbl.insertRow(r)
        vals = [cls_txt, cod, f"{pt.x():.4f}, {pt.y():.4f}", diag, acao]
        for c, v in enumerate(vals):
            it = QTableWidgetItem(v)
            if c == 0:
                it.setForeground(QColor(cor))
                it.setData(Qt.UserRole, meta)
            self.tbl.setItem(r, c, it)

    def _scan_vertices(self, notify=False):
        self.tbl.setRowCount(0)
        self._dup_fids, self._orphan_fids, self._col_pts = [], [], []
        proj = QgsProject.instance()
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        tol_d, tol_a = self.spn_dist.value(), self.spn_ang.value()

        v_items = []
        if v_vl:
            nomes = v_vl.fields().names()
            c_cod = next((c for c in ["codigo", "vertice", "nome", "ponto"] if c in nomes), None)
            c_tip = next((c for c in ["tipo", "tipo_vertice"] if c in nomes), None)
            c_cf = next((c for c in ["confrontante", "obs", "observacao"] if c in nomes), None)
            for f in v_vl.getFeatures():
                if not f.hasGeometry(): continue
                g = f.geometry()
                p = next(iter(g.asMultiPoint()), None) if g.isMultipart() else g.asPoint()
                if p:
                    v_items.append({
                        "fid": int(f.id()),
                        "pt": QgsPointXY(p.x(), p.y()),
                        "cod": str(f[c_cod] or f"ID-{f.id()}") if c_cod else f"ID-{f.id()}",
                        "tip": str(f[c_tip] or "P").upper() if c_tip else "P",
                        "cf": str(f[c_cf] or "").strip() if c_cf else ""
                    })

        for i in range(len(v_items)):
            for j in range(i + 1, len(v_items)):
                d = v_items[i]["pt"].distance(v_items[j]["pt"])
                if d <= tol_d and v_items[j]["fid"] not in self._dup_fids:
                    self._dup_fids.append(v_items[j]["fid"])
                    self._add_issue("DUPLICADO", "#EF4444", v_items[j]["cod"], v_items[j]["pt"],
                                    f"Sobreposto a {v_items[i]['cod']} (dist: {d:.4f} m)", "Remover cópia excedente")

        ring = []
        if p_vl and p_vl.featureCount() > 0:
            geom = next(p_vl.getFeatures()).geometry()
            poly = geom.asMultiPolygon()[0] if geom.isMultipart() else geom.asPolygon()
            ring = [QgsPointXY(pt.x(), pt.y()) for pt in (poly[0][:-1] if poly else [])]

        if ring:
            for item in v_items:
                if not any(item["pt"].distance(rp) <= tol_d for rp in ring):
                    self._orphan_fids.append(item["fid"])
                    self._add_issue("ÓRFÃO (TABELA)", "#38BDF8", item["cod"], item["pt"],
                                    "Vértice cadastrado não pertence ao perímetro atual.", "Excluir ou religar 2.1")

            for idx_r, rp in enumerate(ring):
                if not any(rp.distance(it["pt"]) <= tol_d for it in v_items):
                    self._add_issue("NÓ SEM CÓDIGO", "#38BDF8", f"Nó #{idx_r+1}", rp,
                                    "Canto do polígono sem ponto em VERTICES_IMOVEL.", "Extrair/cadastrar vértice")

            for i in range(len(ring)):
                a, b, c = ring[(i - 1) % len(ring)], ring[i], ring[(i + 1) % len(ring)]
                if a.distance(b) > 0 and b.distance(c) > 0:
                    ang = abs(math.degrees(math.atan2(c.y() - b.y(), c.x() - b.x()) - math.atan2(b.y() - a.y(), b.x() - a.x())))
                    if ang > 180: ang = 360 - ang
                    if ang <= tol_a:
                        match_v = next((it for it in v_items if it["pt"].distance(b) <= tol_d), None)
                        cod = match_v["cod"] if match_v else f"Nó #{i+1}"
                        tip = match_v["tip"] if match_v else "P"
                        self._col_pts.append((b, tip, match_v["fid"] if match_v else None))
                        obs_m = "Marco físico (M) — avaliar manter" if tip == "M" else f"Deflexão {ang:.4f}° (quase 180°)"
                        self._add_issue("COLINEAR", "#F59E0B", cod, b, obs_m, "Simplificar se não houver marco")

        if self.tbl.rowCount() == 0:
            self._add_issue("CONFORME", "#10B981", "TODOS", QgsPointXY(0, 0),
                            "Nenhum vértice duplicado, colinear ou órfão encontrado.", "Base 100% limpa")

        self.lbl_dup.setText(f"Duplicados: {len(self._dup_fids)}")
        self.lbl_col.setText(f"Colineares: {len(self._col_pts)}")
        self.lbl_orf.setText(f"Órfãos / Sem Código: {len(self._orphan_fids)}")
        self.tbl.resizeRowsToContents()
        if notify:
            self.iface.messageBar().pushMessage("GeoWork 3.3", f"Análise concluída: {len(self._dup_fids)} duplicado(s), {len(self._col_pts)} colinear(es), {len(self._orphan_fids)} órfão(s).", level=Qgis.Info, duration=3)

    def _delete_v_fids(self, v_vl, fids):
        if not fids: return
        src = v_vl.source()
        if ".gpkg" in src.lower():
            partes = src.split("|")
            conn = sqlite3.connect(partes[0])
            cur = conn.cursor()
            tbl = next((p.split("=")[1] for p in partes[1:] if p.startswith("layername=")), v_vl.name())
            pk = "fid"
            cur.execute(f'PRAGMA table_info("{tbl}")')
            for ci in cur.fetchall():
                if ci[5] == 1: pk = ci[1]; break
            cur.execute(f'DELETE FROM "{tbl}" WHERE "{pk}" IN ({",".join("?" for _ in fids)})', fids)
            conn.commit(); conn.close()
        else:
            v_vl.dataProvider().deleteFeatures(fids)
        v_vl.updateExtents(); v_vl.reload(); v_vl.triggerRepaint()

    def _remove_dups_and_orphans(self):
        alvo = sorted(set(self._dup_fids + self._orphan_fids))
        if not alvo:
            QMessageBox.information(self, "Aviso", "Não há vértices duplicados ou órfãos para remover.")
            return
        v_vl = next(iter(QgsProject.instance().mapLayersByName("VERTICES_IMOVEL")), None)
        if v_vl:
            self._delete_v_fids(v_vl, alvo)
            self.iface.mapCanvas().refreshAllLayers()
            self._scan_vertices()
            self.iface.messageBar().pushMessage("GeoWork 3.3", f"{len(alvo)} vértice(s) duplicado(s)/órfão(s) removido(s)!", level=Qgis.Success, duration=3)

    def _simplify_collinear(self):
        removiveis = [(pt, fid) for pt, tip, fid in self._col_pts if tip != "M"]
        if not removiveis:
            QMessageBox.information(self, "Aviso", "Nenhum vértice colinear não-marco (P/V) encontrado para simplificar.")
            return
        proj = QgsProject.instance()
        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        tol_d = self.spn_dist.value()
        if p_vl and p_vl.featureCount() > 0:
            p_ft = next(p_vl.getFeatures())
            geom = p_ft.geometry()
            poly = geom.asMultiPolygon()[0] if geom.isMultipart() else geom.asPolygon()
            ring = [QgsPointXY(pt.x(), pt.y()) for pt in (poly[0][:-1] if poly else [])]
            novo_ring = [rp for rp in ring if not any(rp.distance(cpt) <= tol_d for cpt, _ in removiveis)]
            if len(novo_ring) >= 3:
                ng = QgsGeometry.fromPolygonXY([novo_ring + [novo_ring[0]]])
                if p_vl.wkbType() != ng.wkbType(): ng.convertToMultiType()
                p_vl.dataProvider().changeGeometryValues({p_ft.id(): ng})
                p_vl.updateExtents(); p_vl.reload(); p_vl.triggerRepaint()
        fids_v = [fid for _, fid in removiveis if fid is not None]
        if v_vl and fids_v:
            self._delete_v_fids(v_vl, fids_v)
        self.iface.mapCanvas().refreshAllLayers()
        self._scan_vertices()
        self.iface.messageBar().pushMessage("GeoWork 3.3", f"{len(removiveis)} vértice(s) colinear(es) simplificado(s)!", level=Qgis.Success, duration=3)