import math, sqlite3
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel,
    QCheckBox, QDoubleSpinBox, QTextEdit, QPushButton, QFrame, QMessageBox
)
from qgis.core import Qgis, QgsProject, QgsPointXY, QgsGeometry, QgsFeature
from ..styles.theme import DARK_SLATE_QSS

class DialogAutocorrecaoTopologica(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self._backup_perim = None
        self._backup_verts = None
        self.setWindowTitle("3.6 Autocorreção Topológica em 1 Clique")
        self.setMinimumSize(720, 520)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)
        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("3.6 AUTOCORREÇÃO TOPOLÓGICA EM 1 CLIQUE (INCRA / SIGEF)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #10B981;")
        s = QLabel("Reparo geométrico, sentido horário, remoção de duplicados e simplificação preservando marcos (M).")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t); hlay.addWidget(s)
        main.addWidget(hdr)

        grp = QGroupBox("Rotinas de Correção Automática")
        glay = QVBoxLayout(grp)
        self.chk_valid = QCheckBox("Reparar geometria inválida (OGC makeValid) no PERIMETRO_IMOVEL")
        self.chk_valid.setChecked(True)
        self.chk_cw = QCheckBox("Forçar caminhamento em sentido horário (padrão INCRA / SIGEF)")
        self.chk_cw.setChecked(True)
        self.chk_dup = QCheckBox("Remover nós/vértices duplicados dentro da tolerância")
        self.chk_dup.setChecked(True)
        self.chk_col = QCheckBox("Simplificar colineares não-marcos (preserva tipo M e confrontantes)")
        self.chk_col.setChecked(False)
        self.chk_tmp = QCheckBox("Remover camadas temporárias (AUDITORIA_SOBREPOSICOES / LACUNAS)")
        self.chk_tmp.setChecked(True)
        for cb in (self.chk_valid, self.chk_cw, self.chk_dup, self.chk_col, self.chk_tmp):
            glay.addWidget(cb)

        tol_row = QHBoxLayout()
        tol_row.addWidget(QLabel("Tolerância Duplicidade (m):"))
        self.spn_tol = QDoubleSpinBox()
        self.spn_tol.setRange(0.001, 1.0); self.spn_tol.setValue(0.01); self.spn_tol.setDecimals(3)
        tol_row.addWidget(self.spn_tol)
        tol_row.addSpacing(16)
        tol_row.addWidget(QLabel("Deflexão Colinear (°):"))
        self.spn_ang = QDoubleSpinBox()
        self.spn_ang.setRange(0.001, 5.0); self.spn_ang.setValue(0.05); self.spn_ang.setDecimals(3)
        tol_row.addWidget(self.spn_ang)
        tol_row.addStretch()
        glay.addLayout(tol_row)
        main.addWidget(grp)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setStyleSheet("background-color: #0F131A; color: #E2E8F0; border: 1px solid #334155;")
        self.log.setPlaceholderText("Clique em 'Executar Autocorreção Agora' para aplicar as rotinas...")
        main.addWidget(self.log, 1)

        footer = QHBoxLayout()
        btn_run = QPushButton("Executar Autocorreção Agora")
        btn_run.setObjectName("BtnSuccess")
        btn_run.clicked.connect(self._run_autofix)
        footer.addWidget(btn_run)

        self.btn_undo = QPushButton("Reverter Ação")
        self.btn_undo.setObjectName("BtnDanger")
        self.btn_undo.setEnabled(False)
        self.btn_undo.clicked.connect(self._revert_autofix)
        footer.addWidget(self.btn_undo)

        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)
    def _is_cw(self, ring):
        n = len(ring)
        return sum((ring[(i + 1) % n].x() - ring[i].x()) * (ring[(i + 1) % n].y() + ring[i].y()) for i in range(n)) > 0

    def _delete_fids(self, vl, fids):
        if not fids:
            return
        src = vl.source()
        if ".gpkg" in src.lower():
            partes = src.split("|")
            conn = sqlite3.connect(partes[0])
            cur = conn.cursor()
            tbl = next((p.split("=")[1] for p in partes[1:] if p.startswith("layername=")), vl.name())
            pk = "fid"
            cur.execute(f'PRAGMA table_info("{tbl}")')
            for ci in cur.fetchall():
                if ci[5] == 1:
                    pk = ci[1]
                    break
            cur.execute(f'DELETE FROM "{tbl}" WHERE "{pk}" IN ({",".join("?" for _ in fids)})', fids)
            conn.commit(); conn.close()
        else:
            vl.dataProvider().deleteFeatures(fids)
        vl.updateExtents(); vl.reload(); vl.triggerRepaint()

    def _take_snapshot(self):
        proj = QgsProject.instance()
        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        self._backup_perim = []
        if p_vl:
            for f in p_vl.getFeatures():
                self._backup_perim.append((int(f.id()), f.geometry().asWkt() if f.hasGeometry() else None))
        self._backup_verts = []
        if v_vl:
            for f in v_vl.getFeatures():
                self._backup_verts.append((f.geometry().asWkt() if f.hasGeometry() else None, list(f.attributes())))

    def _show_summary_modal(self, msgs):
        dlg = QDialog(self)
        dlg.setWindowTitle("Relatório da Autocorreção Topológica")
        dlg.setStyleSheet(DARK_SLATE_QSS)
        dlg.setFixedSize(490, 310)
        lay = QVBoxLayout(dlg)
        lay.setSpacing(10)

        lbl_t = QLabel("AUTOCORREÇÃO TOPOLÓGICA CONCLUÍDA")
        lbl_t.setStyleSheet("font-size: 13px; font-weight: bold; color: #10B981;")
        lbl_t.setAlignment(Qt.AlignCenter)
        lay.addWidget(lbl_t)

        txt = QTextEdit()
        txt.setReadOnly(True)
        txt.setStyleSheet("background-color: #0F131A; color: #E2E8F0; border: 1px solid #334155; padding: 6px;")
        txt.setPlainText("\n".join(msgs))
        lay.addWidget(txt, 1)

        row = QHBoxLayout()
        btn_rev = QPushButton("Reverter Ação Agora")
        btn_rev.setObjectName("BtnDanger")
        btn_rev.clicked.connect(lambda: (dlg.accept(), self._revert_autofix()))
        row.addWidget(btn_rev)

        row.addStretch()
        btn_ok = QPushButton("Confirmar / OK")
        btn_ok.setObjectName("BtnSuccess")
        btn_ok.clicked.connect(dlg.accept)
        row.addWidget(btn_ok)
        lay.addLayout(row)

        geo = self.geometry()
        dlg.move(geo.center().x() - dlg.width() // 2, geo.center().y() - dlg.height() // 2)
        dlg.exec_()

    def _revert_autofix(self):
        if self._backup_perim is None and self._backup_verts is None:
            return
        proj = QgsProject.instance()
        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        if p_vl and self._backup_perim:
            changes = {}
            for fid, wkt in self._backup_perim:
                if wkt:
                    g = QgsGeometry.fromWkt(wkt)
                    if p_vl.wkbType() != g.wkbType():
                        g.convertToMultiType()
                    changes[fid] = g
            if changes:
                p_vl.dataProvider().changeGeometryValues(changes)
                p_vl.updateExtents(); p_vl.reload(); p_vl.triggerRepaint()

        if v_vl and self._backup_verts is not None:
            cur_ids = [int(f.id()) for f in v_vl.getFeatures()]
            self._delete_fids(v_vl, cur_ids)
            novos = []
            for wkt, attrs in self._backup_verts:
                ft = QgsFeature(v_vl.fields())
                if wkt:
                    g = QgsGeometry.fromWkt(wkt)
                    if v_vl.wkbType() != g.wkbType():
                        g.convertToMultiType()
                    ft.setGeometry(g)
                ft.setAttributes(attrs[:len(v_vl.fields())])
                novos.append(ft)
            if novos:
                v_vl.dataProvider().addFeatures(novos)
            v_vl.updateExtents(); v_vl.reload(); v_vl.triggerRepaint()

        self.btn_undo.setEnabled(False)
        self.log.append("\n[REVERTIDO] Estado original do perímetro e vértices restaurado.")
        self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage("GeoWork 3.6", "Ação revertida! Geometria e vértices restaurados.", level=Qgis.Warning, duration=4)

    def _run_autofix(self):
        self._take_snapshot()
        msgs = []
        proj = QgsProject.instance()
        tol, tol_a = self.spn_tol.value(), self.spn_ang.value()
        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        protegidos, dup_v_fids = [], []
        if v_vl:
            nomes = v_vl.fields().names()
            c_tip = next((c for c in ["tipo", "tipo_vertice"] if c in nomes), None)
            c_cf = next((c for c in ["confrontante", "obs", "observacao"] if c in nomes), None)
            vistos = []
            for f in v_vl.getFeatures():
                if not f.hasGeometry():
                    continue
                g = f.geometry()
                pt = next(iter(g.asMultiPoint()), None) if g.isMultipart() else g.asPoint()
                if not pt:
                    continue
                pxy = QgsPointXY(pt.x(), pt.y())
                if self.chk_dup.isChecked() and any(pxy.distance(v) <= tol for v in vistos):
                    dup_v_fids.append(int(f.id()))
                    continue
                vistos.append(pxy)
                tip = str(f[c_tip] or "").strip().upper() if c_tip else ""
                cf = str(f[c_cf] or "").strip() if c_cf else ""
                if tip == "M" or cf:
                    protegidos.append(pxy)
        if p_vl and p_vl.featureCount() > 0:
            ft = next(p_vl.getFeatures())
            geom = ft.geometry().makeValid() if self.chk_valid.isChecked() else ft.geometry()
            poly = geom.asMultiPolygon()[0] if geom.isMultipart() else geom.asPolygon()
            ring = [QgsPointXY(pt.x(), pt.y()) for pt in (poly[0][:-1] if poly else [])]
            if self.chk_valid.isChecked():
                msgs.append("• Geometria OGC validada/reparada no PERIMETRO_IMOVEL.")
            if self.chk_dup.isChecked() and len(ring) >= 3:
                limpo = []
                for rp in ring:
                    if not limpo or rp.distance(limpo[-1]) > tol:
                        limpo.append(rp)
                if len(limpo) > 1 and limpo[0].distance(limpo[-1]) <= tol:
                    limpo.pop()
                msgs.append(f"• Nós duplicados removidos do perímetro: {len(ring) - len(limpo)}.")
                ring = limpo
            if self.chk_cw.isChecked() and len(ring) >= 3 and not self._is_cw(ring):
                ring = [ring[0]] + list(reversed(ring[1:]))
                msgs.append("• Caminhamento convertido para sentido horário.")
            elif self.chk_cw.isChecked():
                msgs.append("• Caminhamento já estava em sentido horário.")
            if self.chk_col.isChecked() and len(ring) > 3:
                n = len(ring)
                keep = []
                for i in range(n):
                    a, b, c = ring[(i - 1) % n], ring[i], ring[(i + 1) % n]
                    ang = abs(math.degrees(math.atan2(c.y() - b.y(), c.x() - b.x()) - math.atan2(b.y() - a.y(), b.x() - a.x())))
                    if ang > 180:
                        ang = 360 - ang
                    if ang <= tol_a and not any(b.distance(pp) <= tol for pp in protegidos):
                        continue
                    keep.append(b)
                if len(keep) >= 3:
                    msgs.append(f"• Nós colineares não-marcos removidos: {n - len(keep)}.")
                    ring = keep
            if len(ring) >= 3:
                ng = QgsGeometry.fromPolygonXY([ring + [ring[0]]])
                if p_vl.wkbType() != ng.wkbType():
                    ng.convertToMultiType()
                p_vl.dataProvider().changeGeometryValues({ft.id(): ng})
                p_vl.updateExtents(); p_vl.reload(); p_vl.triggerRepaint()
        if dup_v_fids and v_vl:
            self._delete_fids(v_vl, dup_v_fids)
            msgs.append(f"• Vértices duplicados removidos de VERTICES_IMOVEL: {len(dup_v_fids)}.")
        elif self.chk_dup.isChecked():
            msgs.append("• Vértices duplicados removidos de VERTICES_IMOVEL: 0.")
        if self.chk_tmp.isChecked():
            rem = sum(1 for ln in ("AUDITORIA_SOBREPOSICOES", "AUDITORIA_LACUNAS") for l in proj.mapLayersByName(ln) if proj.removeMapLayer(l.id()) is None)
            msgs.append(f"• Camadas temporárias removidas: {rem}.")

        self.btn_undo.setEnabled(True)
        self.iface.mapCanvas().refreshAllLayers()
        self.log.setPlainText("\n".join(msgs))
        self._show_summary_modal(msgs)
    def _is_cw(self, ring):
        n = len(ring)
        return sum((ring[(i + 1) % n].x() - ring[i].x()) * (ring[(i + 1) % n].y() + ring[i].y()) for i in range(n)) > 0

    def _delete_fids(self, vl, fids):
        if not fids:
            return
        src = vl.source()
        if ".gpkg" in src.lower():
            partes = src.split("|")
            conn = sqlite3.connect(partes[0])
            cur = conn.cursor()
            tbl = next((p.split("=")[1] for p in partes[1:] if p.startswith("layername=")), vl.name())
            pk = "fid"
            cur.execute(f'PRAGMA table_info("{tbl}")')
            for ci in cur.fetchall():
                if ci[5] == 1:
                    pk = ci[1]
                    break
            cur.execute(f'DELETE FROM "{tbl}" WHERE "{pk}" IN ({",".join("?" for _ in fids)})', fids)
            conn.commit(); conn.close()
        else:
            vl.dataProvider().deleteFeatures(fids)
        vl.updateExtents(); vl.reload(); vl.triggerRepaint()

    def _take_snapshot(self):
        proj = QgsProject.instance()
        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        self._backup_perim = []
        if p_vl:
            for f in p_vl.getFeatures():
                self._backup_perim.append((int(f.id()), f.geometry().asWkt() if f.hasGeometry() else None))
        self._backup_verts = []
        if v_vl:
            for f in v_vl.getFeatures():
                self._backup_verts.append((f.geometry().asWkt() if f.hasGeometry() else None, list(f.attributes())))

    def _show_summary_modal(self, msgs):
        dlg = QDialog(self)
        dlg.setWindowTitle("Relatório da Autocorreção Topológica")
        dlg.setStyleSheet(DARK_SLATE_QSS)
        dlg.setFixedSize(490, 310)
        lay = QVBoxLayout(dlg)
        lay.setSpacing(10)

        lbl_t = QLabel("AUTOCORREÇÃO TOPOLÓGICA CONCLUÍDA")
        lbl_t.setStyleSheet("font-size: 13px; font-weight: bold; color: #10B981;")
        lbl_t.setAlignment(Qt.AlignCenter)
        lay.addWidget(lbl_t)

        txt = QTextEdit()
        txt.setReadOnly(True)
        txt.setStyleSheet("background-color: #0F131A; color: #E2E8F0; border: 1px solid #334155; padding: 6px;")
        txt.setPlainText("\n".join(msgs))
        lay.addWidget(txt, 1)

        row = QHBoxLayout()
        btn_rev = QPushButton("Reverter Ação Agora")
        btn_rev.setObjectName("BtnDanger")
        btn_rev.clicked.connect(lambda: (dlg.accept(), self._revert_autofix()))
        row.addWidget(btn_rev)

        row.addStretch()
        btn_ok = QPushButton("Confirmar / OK")
        btn_ok.setObjectName("BtnSuccess")
        btn_ok.clicked.connect(dlg.accept)
        row.addWidget(btn_ok)
        lay.addLayout(row)

        geo = self.geometry()
        dlg.move(geo.center().x() - dlg.width() // 2, geo.center().y() - dlg.height() // 2)
        dlg.exec_()

    def _revert_autofix(self):
        if self._backup_perim is None and self._backup_verts is None:
            return
        proj = QgsProject.instance()
        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        if p_vl and self._backup_perim:
            changes = {}
            for fid, wkt in self._backup_perim:
                if wkt:
                    g = QgsGeometry.fromWkt(wkt)
                    if p_vl.wkbType() != g.wkbType():
                        g.convertToMultiType()
                    changes[fid] = g
            if changes:
                p_vl.dataProvider().changeGeometryValues(changes)
                p_vl.updateExtents(); p_vl.reload(); p_vl.triggerRepaint()

        if v_vl and self._backup_verts is not None:
            cur_ids = [int(f.id()) for f in v_vl.getFeatures()]
            self._delete_fids(v_vl, cur_ids)
            novos = []
            for wkt, attrs in self._backup_verts:
                ft = QgsFeature(v_vl.fields())
                if wkt:
                    g = QgsGeometry.fromWkt(wkt)
                    if v_vl.wkbType() != g.wkbType():
                        g.convertToMultiType()
                    ft.setGeometry(g)
                ft.setAttributes(attrs[:len(v_vl.fields())])
                novos.append(ft)
            if novos:
                v_vl.dataProvider().addFeatures(novos)
            v_vl.updateExtents(); v_vl.reload(); v_vl.triggerRepaint()

        self.btn_undo.setEnabled(False)
        self.log.append("\n[REVERTIDO] Estado original do perímetro e vértices restaurado.")
        self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage("GeoWork 3.6", "Ação revertida! Geometria e vértices restaurados.", level=Qgis.Warning, duration=4)

    def _run_autofix(self):
        self._take_snapshot()
        msgs = []
        proj = QgsProject.instance()
        tol, tol_a = self.spn_tol.value(), self.spn_ang.value()
        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        protegidos, dup_v_fids = [], []
        if v_vl:
            nomes = v_vl.fields().names()
            c_tip = next((c for c in ["tipo", "tipo_vertice"] if c in nomes), None)
            c_cf = next((c for c in ["confrontante", "obs", "observacao"] if c in nomes), None)
            vistos = []
            for f in v_vl.getFeatures():
                if not f.hasGeometry():
                    continue
                g = f.geometry()
                pt = next(iter(g.asMultiPoint()), None) if g.isMultipart() else g.asPoint()
                if not pt:
                    continue
                pxy = QgsPointXY(pt.x(), pt.y())
                if self.chk_dup.isChecked() and any(pxy.distance(v) <= tol for v in vistos):
                    dup_v_fids.append(int(f.id()))
                    continue
                vistos.append(pxy)
                tip = str(f[c_tip] or "").strip().upper() if c_tip else ""
                cf = str(f[c_cf] or "").strip() if c_cf else ""
                if tip == "M" or cf:
                    protegidos.append(pxy)
        if p_vl and p_vl.featureCount() > 0:
            ft = next(p_vl.getFeatures())
            geom = ft.geometry().makeValid() if self.chk_valid.isChecked() else ft.geometry()
            poly = geom.asMultiPolygon()[0] if geom.isMultipart() else geom.asPolygon()
            ring = [QgsPointXY(pt.x(), pt.y()) for pt in (poly[0][:-1] if poly else [])]
            if self.chk_valid.isChecked():
                msgs.append("• Geometria OGC validada/reparada no PERIMETRO_IMOVEL.")
            if self.chk_dup.isChecked() and len(ring) >= 3:
                limpo = []
                for rp in ring:
                    if not limpo or rp.distance(limpo[-1]) > tol:
                        limpo.append(rp)
                if len(limpo) > 1 and limpo[0].distance(limpo[-1]) <= tol:
                    limpo.pop()
                msgs.append(f"• Nós duplicados removidos do perímetro: {len(ring) - len(limpo)}.")
                ring = limpo
            if self.chk_cw.isChecked() and len(ring) >= 3 and not self._is_cw(ring):
                ring = [ring[0]] + list(reversed(ring[1:]))
                msgs.append("• Caminhamento convertido para sentido horário.")
            elif self.chk_cw.isChecked():
                msgs.append("• Caminhamento já estava em sentido horário.")
            if self.chk_col.isChecked() and len(ring) > 3:
                n = len(ring)
                keep = []
                for i in range(n):
                    a, b, c = ring[(i - 1) % n], ring[i], ring[(i + 1) % n]
                    ang = abs(math.degrees(math.atan2(c.y() - b.y(), c.x() - b.x()) - math.atan2(b.y() - a.y(), b.x() - a.x())))
                    if ang > 180:
                        ang = 360 - ang
                    if ang <= tol_a and not any(b.distance(pp) <= tol for pp in protegidos):
                        continue
                    keep.append(b)
                if len(keep) >= 3:
                    msgs.append(f"• Nós colineares não-marcos removidos: {n - len(keep)}.")
                    ring = keep
            if len(ring) >= 3:
                ng = QgsGeometry.fromPolygonXY([ring + [ring[0]]])
                if p_vl.wkbType() != ng.wkbType():
                    ng.convertToMultiType()
                p_vl.dataProvider().changeGeometryValues({ft.id(): ng})
                p_vl.updateExtents(); p_vl.reload(); p_vl.triggerRepaint()
        if dup_v_fids and v_vl:
            self._delete_fids(v_vl, dup_v_fids)
            msgs.append(f"• Vértices duplicados removidos de VERTICES_IMOVEL: {len(dup_v_fids)}.")
        elif self.chk_dup.isChecked():
            msgs.append("• Vértices duplicados removidos de VERTICES_IMOVEL: 0.")
        if self.chk_tmp.isChecked():
            rem = sum(1 for ln in ("AUDITORIA_SOBREPOSICOES", "AUDITORIA_LACUNAS") for l in proj.mapLayersByName(ln) if proj.removeMapLayer(l.id()) is None)
            msgs.append(f"• Camadas temporárias removidas: {rem}.")

        self.btn_undo.setEnabled(True)
        self.iface.mapCanvas().refreshAllLayers()
        self.log.setPlainText("\n".join(msgs))
        self._show_summary_modal(msgs)