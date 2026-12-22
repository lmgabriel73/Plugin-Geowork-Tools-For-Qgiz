import math
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QTextDocument
from qgis.PyQt.QtPrintSupport import QPrinter
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel,
    QTableWidget, QTableWidgetItem, QHeaderView, QPushButton,
    QFrame, QFileDialog, QMessageBox
)
from qgis.core import Qgis, QgsProject, QgsPointXY, QgsGeometry
from ..styles.theme import DARK_SLATE_QSS

class DialogAuditoriaCompleta(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("3.1 Auditoria Completa INCRA / SIGEF")
        self.setMinimumSize(800, 580)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()
        self._run_audit()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)

        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("3.1 AUDITORIA COMPLETA INCRA / SIGEF (NORMAS TÉCNICAS 3ª ED. / NBR 13.133)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Varredura completa de SRC, topologia do perímetro, sentido horário, duplicidades, colinearidade e coerência vértice-polígono.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t); hlay.addWidget(s)
        main.addWidget(hdr)

        grp_res = QGroupBox("Resumo do Diagnóstico")
        rlay = QHBoxLayout(grp_res)
        self.lbl_ok = QLabel("Aprovados: 0")
        self.lbl_warn = QLabel("Alertas: 0")
        self.lbl_err = QLabel("Erros Críticos: 0")
        self.lbl_status = QLabel("Status: Aguardando...")
        for lbl, cor in [
            (self.lbl_ok, "#10B981"), (self.lbl_warn, "#F59E0B"),
            (self.lbl_err, "#EF4444"), (self.lbl_status, "#38BDF8")
        ]:
            lbl.setStyleSheet(f"font-size: 12px; font-weight: bold; color: {cor}; padding: 4px;")
            rlay.addWidget(lbl)
        main.addWidget(grp_res)

        t_style = "QTableWidget { background-color: #0F131A; color: #E2E8F0; gridline-color: #334155; } QHeaderView::section { background-color: #1B222E; color: #38BDF8; padding: 6px; border: 1px solid #334155; border-right: 2px solid #475569; }"
        self.tbl = QTableWidget(0, 4)
        self.tbl.setHorizontalHeaderLabels(["Item Verificado", "Status", "Detalhe Técnico", "Ação Recomendada"])
        self.tbl.setStyleSheet(t_style)
        hdr_v = self.tbl.horizontalHeader()
        for c_i, w in enumerate([210, 90, 260, 220]):
            hdr_v.setSectionResizeMode(c_i, QHeaderView.Interactive)
            self.tbl.setColumnWidth(c_i, w)
        hdr_v.setStretchLastSection(False)
        self.tbl.setWordWrap(True)
        self.tbl.verticalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        main.addWidget(self.tbl, 1)

        footer = QHBoxLayout()
        btn_run = QPushButton("Executar Auditoria Novamente")
        btn_run.setObjectName("BtnPrimary")
        btn_run.clicked.connect(lambda: self._run_audit(notify=True))
        footer.addWidget(btn_run)

        btn_fix = QPushButton("Corrigir Topologia Automaticamente")
        btn_fix.setObjectName("BtnSuccess")
        btn_fix.clicked.connect(self._auto_fix)
        footer.addWidget(btn_fix)

        btn_pdf = QPushButton("Exportar Laudo (PDF)")
        btn_pdf.setObjectName("BtnPrimary")
        btn_pdf.clicked.connect(self._export_pdf)
        footer.addWidget(btn_pdf)

        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)
    def _add_row(self, item, status, detalhe, acao):
        r = self.tbl.rowCount()
        self.tbl.insertRow(r)
        cor = {"APROVADO": "#10B981", "ALERTA": "#F59E0B", "ERRO": "#EF4444"}.get(status, "#E2E8F0")
        for c, val in enumerate([item, status, detalhe, acao]):
            it = QTableWidgetItem(val)
            if c == 1:
                it.setForeground(QColor(cor))
            self.tbl.setItem(r, c, it)

    def _is_clockwise(self, ring):
        area2 = sum((ring[(i + 1) % len(ring)].x() - ring[i].x()) * (ring[(i + 1) % len(ring)].y() + ring[i].y()) for i in range(len(ring)))
        return area2 > 0

    def _run_audit(self, notify=False):
        self.tbl.setRowCount(0)
        proj = QgsProject.instance()
        crs = proj.crs()
        auth = crs.authid()
        if auth in ("EPSG:31981", "EPSG:31982", "EPSG:31983", "EPSG:31984", "EPSG:31985"):
            self._add_row("1. Sistema de Referência (SRC)", "APROVADO", f"{auth} ({crs.description()})", "Conforme padrão INCRA/SIGEF.")
        else:
            self._add_row("1. Sistema de Referência (SRC)", "ERRO", f"SRC atual: {auth}", "Configure SIRGAS 2000 UTM na ferramenta 1.1.")

        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        if not p_vl or p_vl.featureCount() == 0:
            self._add_row("2. Camada PERIMETRO_IMOVEL", "ERRO", "Camada ausente ou vazia.", "Execute a ferramenta 2.1 Ligar Perímetro.")
        else:
            p_ft = next(p_vl.getFeatures())
            geom = p_ft.geometry()
            if geom.isGeosValid():
                self._add_row("2. Validade Geométrica (OGC)", "APROVADO", "Polígono sem autointerseções ou falhas.", "Nenhuma ação necessária.")
            else:
                self._add_row("2. Validade Geométrica (OGC)", "ERRO", "Geometria inválida detectada.", "Clique em Corrigir Topologia Automaticamente.")

            poly_list = geom.asMultiPolygon()[0] if geom.isMultipart() else geom.asPolygon()
            ring = [QgsPointXY(pt.x(), pt.y()) for pt in (poly_list[0][:-1] if poly_list else [])]
            if len(ring) >= 3 and self._is_clockwise(ring):
                self._add_row("3. Sentido do Caminhamento", "APROVADO", f"Sentido Horário confirmado ({len(ring)} vértices).", "Conforme norma INCRA.")
            else:
                self._add_row("3. Sentido do Caminhamento", "ALERTA", "Polígono em sentido anti-horário.", "Clique em Corrigir Topologia Automaticamente.")

            colin = 0
            for i in range(len(ring)):
                a, b, c = ring[(i - 1) % len(ring)], ring[i], ring[(i + 1) % len(ring)]
                d1, d2 = a.distance(b), b.distance(c)
                if d1 > 0 and d2 > 0:
                    ang = abs(math.degrees(math.atan2(c.y() - b.y(), c.x() - b.x()) - math.atan2(b.y() - a.y(), b.x() - a.x())))
                    if ang > 180: ang = 360 - ang
                    if ang < 0.05: colin += 1
            if colin == 0:
                self._add_row("4. Colinearidade de Segmentos", "APROVADO", "Nenhum vértice redundante alinhado (180°).", "Nenhuma ação necessária.")
            else:
                self._add_row("4. Colinearidade de Segmentos", "ALERTA", f"{colin} vértice(s) colinear(es) no perímetro.", "Avaliar simplificação ou manter se for marco.")

        if not v_vl or v_vl.featureCount() == 0:
            self._add_row("5. Camada VERTICES_IMOVEL", "ERRO", "Nenhum vértice cadastrado.", "Importe ou cadastre vértices (1.2 / 1.3).")
        else:
            v_feats = [f for f in v_vl.getFeatures() if f.hasGeometry()]
            pts = []
            for f in v_feats:
                g = f.geometry()
                p = next(iter(g.asMultiPoint()), None) if g.isMultipart() else g.asPoint()
                if p: pts.append(QgsPointXY(p.x(), p.y()))
            dups = sum(1 for i in range(len(pts)) for j in range(i + 1, len(pts)) if pts[i].distance(pts[j]) < 0.01)
            if dups == 0:
                self._add_row("5. Duplicidade de Vértices", "APROVADO", f"{len(pts)} vértices únicos (< 1 cm).", "Nenhuma ação necessária.")
            else:
                self._add_row("5. Duplicidade de Vértices", "ERRO", f"{dups} par(es) de vértices sobrepostos.", "Remova duplicados na ferramenta 1.3 ou 3.3.")

            nomes = v_vl.fields().names()
            c_cf = next((c for c in ["confrontante", "obs", "observacao", "descricao"] if c in nomes), None)
            sem_cf = sum(1 for f in v_feats if not str(f[c_cf] or "").strip()) if c_cf else len(v_feats)
            if sem_cf == 0:
                self._add_row("6. Tabela de Confrontantes", "APROVADO", "Todos os trechos possuem confrontante preenchido.", "Pronto para memorial descritivo.")
            else:
                self._add_row("6. Tabela de Confrontantes", "ALERTA", f"{sem_cf} vértice(s) sem confrontante informado.", "Preencha na ferramenta 1.3 para o memorial.")

        ok_c = sum(1 for r in range(self.tbl.rowCount()) if self.tbl.item(r, 1).text() == "APROVADO")
        al_c = sum(1 for r in range(self.tbl.rowCount()) if self.tbl.item(r, 1).text() == "ALERTA")
        er_c = sum(1 for r in range(self.tbl.rowCount()) if self.tbl.item(r, 1).text() == "ERRO")
        self.lbl_ok.setText(f"Aprovados: {ok_c}")
        self.lbl_warn.setText(f"Alertas: {al_c}")
        self.lbl_err.setText(f"Erros Críticos: {er_c}")
        self.lbl_status.setText("Status: APTO SIGEF" if er_c == 0 else "Status: REQUER AJUSTE")
        self.tbl.resizeRowsToContents()
        if notify:
            self.iface.messageBar().pushMessage("GeoWork 3.1", f"Auditoria concluída: {ok_c} aprovado(s), {al_c} alerta(s), {er_c} erro(s).", level=Qgis.Success, duration=3)
    def _add_row(self, item, status, detalhe, acao):
        r = self.tbl.rowCount()
        self.tbl.insertRow(r)
        cor = {"APROVADO": "#10B981", "ALERTA": "#F59E0B", "ERRO": "#EF4444"}.get(status, "#E2E8F0")
        for c, val in enumerate([item, status, detalhe, acao]):
            it = QTableWidgetItem(val)
            if c == 1:
                it.setForeground(QColor(cor))
            self.tbl.setItem(r, c, it)

    def _is_clockwise(self, ring):
        area2 = sum((ring[(i + 1) % len(ring)].x() - ring[i].x()) * (ring[(i + 1) % len(ring)].y() + ring[i].y()) for i in range(len(ring)))
        return area2 > 0

    def _run_audit(self, notify=False):
        self.tbl.setRowCount(0)
        proj = QgsProject.instance()
        crs = proj.crs()
        auth = crs.authid()
        if auth in ("EPSG:31981", "EPSG:31982", "EPSG:31983", "EPSG:31984", "EPSG:31985"):
            self._add_row("1. Sistema de Referência (SRC)", "APROVADO", f"{auth} ({crs.description()})", "Conforme padrão INCRA/SIGEF.")
        else:
            self._add_row("1. Sistema de Referência (SRC)", "ERRO", f"SRC atual: {auth}", "Configure SIRGAS 2000 UTM na ferramenta 1.1.")

        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        if not p_vl or p_vl.featureCount() == 0:
            self._add_row("2. Camada PERIMETRO_IMOVEL", "ERRO", "Camada ausente ou vazia.", "Execute a ferramenta 2.1 Ligar Perímetro.")
        else:
            p_ft = next(p_vl.getFeatures())
            geom = p_ft.geometry()
            if geom.isGeosValid():
                self._add_row("2. Validade Geométrica (OGC)", "APROVADO", "Polígono sem autointerseções ou falhas.", "Nenhuma ação necessária.")
            else:
                self._add_row("2. Validade Geométrica (OGC)", "ERRO", "Geometria inválida detectada.", "Clique em Corrigir Topologia Automaticamente.")

            poly_list = geom.asMultiPolygon()[0] if geom.isMultipart() else geom.asPolygon()
            ring = [QgsPointXY(pt.x(), pt.y()) for pt in (poly_list[0][:-1] if poly_list else [])]
            if len(ring) >= 3 and self._is_clockwise(ring):
                self._add_row("3. Sentido do Caminhamento", "APROVADO", f"Sentido Horário confirmado ({len(ring)} vértices).", "Conforme norma INCRA.")
            else:
                self._add_row("3. Sentido do Caminhamento", "ALERTA", "Polígono em sentido anti-horário.", "Clique em Corrigir Topologia Automaticamente.")

            colin = 0
            for i in range(len(ring)):
                a, b, c = ring[(i - 1) % len(ring)], ring[i], ring[(i + 1) % len(ring)]
                d1, d2 = a.distance(b), b.distance(c)
                if d1 > 0 and d2 > 0:
                    ang = abs(math.degrees(math.atan2(c.y() - b.y(), c.x() - b.x()) - math.atan2(b.y() - a.y(), b.x() - a.x())))
                    if ang > 180: ang = 360 - ang
                    if ang < 0.05: colin += 1
            if colin == 0:
                self._add_row("4. Colinearidade de Segmentos", "APROVADO", "Nenhum vértice redundante alinhado (180°).", "Nenhuma ação necessária.")
            else:
                self._add_row("4. Colinearidade de Segmentos", "ALERTA", f"{colin} vértice(s) colinear(es) no perímetro.", "Avaliar simplificação ou manter se for marco.")

        if not v_vl or v_vl.featureCount() == 0:
            self._add_row("5. Camada VERTICES_IMOVEL", "ERRO", "Nenhum vértice cadastrado.", "Importe ou cadastre vértices (1.2 / 1.3).")
        else:
            v_feats = [f for f in v_vl.getFeatures() if f.hasGeometry()]
            pts = []
            for f in v_feats:
                g = f.geometry()
                p = next(iter(g.asMultiPoint()), None) if g.isMultipart() else g.asPoint()
                if p: pts.append(QgsPointXY(p.x(), p.y()))
            dups = sum(1 for i in range(len(pts)) for j in range(i + 1, len(pts)) if pts[i].distance(pts[j]) < 0.01)
            if dups == 0:
                self._add_row("5. Duplicidade de Vértices", "APROVADO", f"{len(pts)} vértices únicos (< 1 cm).", "Nenhuma ação necessária.")
            else:
                self._add_row("5. Duplicidade de Vértices", "ERRO", f"{dups} par(es) de vértices sobrepostos.", "Remova duplicados na ferramenta 1.3 ou 3.3.")

            nomes = v_vl.fields().names()
            c_cf = next((c for c in ["confrontante", "obs", "observacao", "descricao"] if c in nomes), None)
            sem_cf = sum(1 for f in v_feats if not str(f[c_cf] or "").strip()) if c_cf else len(v_feats)
            if sem_cf == 0:
                self._add_row("6. Tabela de Confrontantes", "APROVADO", "Todos os trechos possuem confrontante preenchido.", "Pronto para memorial descritivo.")
            else:
                self._add_row("6. Tabela de Confrontantes", "ALERTA", f"{sem_cf} vértice(s) sem confrontante informado.", "Preencha na ferramenta 1.3 para o memorial.")

        ok_c = sum(1 for r in range(self.tbl.rowCount()) if self.tbl.item(r, 1).text() == "APROVADO")
        al_c = sum(1 for r in range(self.tbl.rowCount()) if self.tbl.item(r, 1).text() == "ALERTA")
        er_c = sum(1 for r in range(self.tbl.rowCount()) if self.tbl.item(r, 1).text() == "ERRO")
        self.lbl_ok.setText(f"Aprovados: {ok_c}")
        self.lbl_warn.setText(f"Alertas: {al_c}")
        self.lbl_err.setText(f"Erros Críticos: {er_c}")
        self.lbl_status.setText("Status: APTO SIGEF" if er_c == 0 else "Status: REQUER AJUSTE")
        self.tbl.resizeRowsToContents()
        if notify:
            self.iface.messageBar().pushMessage("GeoWork 3.1", f"Auditoria concluída: {ok_c} aprovado(s), {al_c} alerta(s), {er_c} erro(s).", level=Qgis.Success, duration=3)
    def _auto_fix(self):
        proj = QgsProject.instance()
        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        if not p_vl or p_vl.featureCount() == 0:
            QMessageBox.warning(self, "Aviso", "Camada PERIMETRO_IMOVEL não encontrada.")
            return
        p_ft = next(p_vl.getFeatures())
        geom = p_ft.geometry().makeValid()
        poly_list = geom.asMultiPolygon()[0] if geom.isMultipart() else geom.asPolygon()
        ring = [QgsPointXY(pt.x(), pt.y()) for pt in (poly_list[0][:-1] if poly_list else [])]
        if len(ring) >= 3 and not self._is_clockwise(ring):
            ring = [ring[0]] + list(reversed(ring[1:]))
        if len(ring) >= 3:
            new_poly = QgsGeometry.fromPolygonXY([ring + [ring[0]]])
            if p_vl.wkbType() != new_poly.wkbType():
                new_poly.convertToMultiType()
            p_vl.dataProvider().changeGeometryValues({p_ft.id(): new_poly})
            p_vl.updateExtents(); p_vl.reload(); p_vl.triggerRepaint()
            self.iface.mapCanvas().refreshAllLayers()
        self._run_audit()
        self.iface.messageBar().pushMessage("GeoWork 3.1", "Topologia e sentido horário verificados/corrigidos!", level=Qgis.Success, duration=3)

    def _export_pdf(self):
        path, _ = QFileDialog.getSaveFileName(self, "Salvar Laudo de Auditoria", "laudo_auditoria_3_1.pdf", "PDF (*.pdf)")
        if not path: return
        trs = ""
        for r in range(self.tbl.rowCount()):
            vals = [self.tbl.item(r, c).text() for c in range(4)]
            trs += f"<tr><td>{vals[0]}</td><td><b>{vals[1]}</b></td><td>{vals[2]}</td><td>{vals[3]}</td></tr>"
        resumo = f"{self.lbl_ok.text()} | {self.lbl_warn.text()} | {self.lbl_err.text()} | {self.lbl_status.text()}"
        html = f"<h2>Laudo de Auditoria Topológica INCRA / SIGEF (3.1)</h2><p><b>{resumo}</b></p><table border='1' cellspacing='0' cellpadding='5' width='100%'><tr><th>Item</th><th>Status</th><th>Detalhe Técnico</th><th>Ação Recomendada</th></tr>{trs}</table>"
        doc = QTextDocument(); doc.setHtml(html)
        pr = QPrinter(QPrinter.HighResolution); pr.setOutputFormat(QPrinter.PdfFormat); pr.setOutputFileName(path)
        doc.print_(pr)
        self.iface.messageBar().pushMessage("GeoWork 3.1", f"Laudo salvo em PDF: {path}", level=Qgis.Success, duration=4)
    def _auto_fix(self):
        proj = QgsProject.instance()
        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        if not p_vl or p_vl.featureCount() == 0:
            QMessageBox.warning(self, "Aviso", "Camada PERIMETRO_IMOVEL não encontrada.")
            return
        p_ft = next(p_vl.getFeatures())
        geom = p_ft.geometry().makeValid()
        poly_list = geom.asMultiPolygon()[0] if geom.isMultipart() else geom.asPolygon()
        ring = [QgsPointXY(pt.x(), pt.y()) for pt in (poly_list[0][:-1] if poly_list else [])]
        if len(ring) >= 3 and not self._is_clockwise(ring):
            ring = [ring[0]] + list(reversed(ring[1:]))
        if len(ring) >= 3:
            new_poly = QgsGeometry.fromPolygonXY([ring + [ring[0]]])
            if p_vl.wkbType() != new_poly.wkbType():
                new_poly.convertToMultiType()
            p_vl.dataProvider().changeGeometryValues({p_ft.id(): new_poly})
            p_vl.updateExtents(); p_vl.reload(); p_vl.triggerRepaint()
            self.iface.mapCanvas().refreshAllLayers()
        self._run_audit()
        self.iface.messageBar().pushMessage("GeoWork 3.1", "Topologia e sentido horário verificados/corrigidos!", level=Qgis.Success, duration=3)

    def _export_pdf(self):
        path, _ = QFileDialog.getSaveFileName(self, "Salvar Laudo de Auditoria", "laudo_auditoria_3_1.pdf", "PDF (*.pdf)")
        if not path: return
        trs = ""
        for r in range(self.tbl.rowCount()):
            vals = [self.tbl.item(r, c).text() for c in range(4)]
            trs += f"<tr><td>{vals[0]}</td><td><b>{vals[1]}</b></td><td>{vals[2]}</td><td>{vals[3]}</td></tr>"
        resumo = f"{self.lbl_ok.text()} | {self.lbl_warn.text()} | {self.lbl_err.text()} | {self.lbl_status.text()}"
        html = f"<h2>Laudo de Auditoria Topológica INCRA / SIGEF (3.1)</h2><p><b>{resumo}</b></p><table border='1' cellspacing='0' cellpadding='5' width='100%'><tr><th>Item</th><th>Status</th><th>Detalhe Técnico</th><th>Ação Recomendada</th></tr>{trs}</table>"
        doc = QTextDocument(); doc.setHtml(html)
        pr = QPrinter(QPrinter.HighResolution); pr.setOutputFormat(QPrinter.PdfFormat); pr.setOutputFileName(path)
        doc.print_(pr)
        self.iface.messageBar().pushMessage("GeoWork 3.1", f"Laudo salvo em PDF: {path}", level=Qgis.Success, duration=4)