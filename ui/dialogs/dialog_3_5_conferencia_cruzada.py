import csv
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QTextDocument
from qgis.PyQt.QtPrintSupport import QPrinter
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel,
    QDoubleSpinBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QPushButton, QFrame, QFileDialog
)
from qgis.core import Qgis, QgsProject, QgsGeometry
from ..styles.theme import DARK_SLATE_QSS

class DialogConferenciaCruzada(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("3.5 Conferência Cruzada (SIGEF / CAR / Vizinhos)")
        self.setMinimumSize(820, 580)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()
        self._run_cross_check()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)

        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("3.5 CONFERÊNCIA CRUZADA MULTIBASES (SIGEF / INCRA / CAR / CONFRONTANTES)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Cruza o perímetro do imóvel com bases SIGEF, CAR e parcelas vizinhas, apurando divisas comuns e eventuais conflitos.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t); hlay.addWidget(s)
        main.addWidget(hdr)

        cfg = QGroupBox("Parâmetros de Busca e Confrontação")
        clay = QHBoxLayout(cfg)
        clay.addWidget(QLabel("Raio de Vizinhança / Buffer de Busca (m):"))
        self.spn_buf = QDoubleSpinBox()
        self.spn_buf.setRange(0.5, 500.0); self.spn_buf.setValue(10.0); self.spn_buf.setDecimals(1)
        clay.addWidget(self.spn_buf)
        clay.addStretch()

        btn_run = QPushButton("Executar Conferência Cruzada")
        btn_run.setObjectName("BtnPrimary")
        btn_run.clicked.connect(lambda: self._run_cross_check(notify=True))
        clay.addWidget(btn_run)
        main.addWidget(cfg)

        res = QHBoxLayout()
        self.lbl_tot = QLabel("Confrontantes/Bases Analisadas: 0")
        self.lbl_ok = QLabel("Divisas Limítrofes OK: 0")
        self.lbl_conf = QLabel("Conflitos/Sobreposições: 0")
        for lbl, cor in [(self.lbl_tot, "#38BDF8"), (self.lbl_ok, "#10B981"), (self.lbl_conf, "#EF4444")]:
            lbl.setStyleSheet(f"font-size: 12px; font-weight: bold; color: {cor};")
            res.addWidget(lbl); res.addSpacing(18)
        res.addStretch()
        main.addLayout(res)

        t_style = "QTableWidget { background-color: #0F131A; color: #E2E8F0; gridline-color: #334155; } QHeaderView::section { background-color: #1B222E; color: #38BDF8; padding: 5px; border: 1px solid #334155; }"
        self.tbl = QTableWidget(0, 6)
        self.tbl.setHorizontalHeaderLabels(["Base / Camada", "Identificação / Confrontante", "Relação Espacial", "Divisa Comum (m)", "Sobreposição (m²)", "Situação"])
        hdr_v = self.tbl.horizontalHeader()
        for idx, w in enumerate([135, 195, 155, 115, 115, 110]):
            hdr_v.setSectionResizeMode(idx, QHeaderView.Interactive)
            self.tbl.setColumnWidth(idx, w)
        hdr_v.setStretchLastSection(True)
        self.tbl.setWordWrap(True)
        self.tbl.verticalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tbl.setStyleSheet(t_style)
        main.addWidget(self.tbl, 1)

        footer = QHBoxLayout()
        btn_pdf = QPushButton("Exportar Quadro de Confrontação (PDF)")
        btn_pdf.setObjectName("BtnSuccess")
        btn_pdf.clicked.connect(self._export_pdf)
        footer.addWidget(btn_pdf)

        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)
    def _feat_label(self, ft, lyr_name):
        nomes = ft.fields().names()
        for c in ["nome_imovel", "proprietario", "confrontante", "cod_imovel", "parcela", "codigo", "nome", "denominacao"]:
            if c in nomes and str(ft[c] or "").strip():
                return str(ft[c]).strip()
        return f"{lyr_name} #{ft.id()}"

    def _run_cross_check(self, notify=False):
        self.tbl.setRowCount(0)
        proj = QgsProject.instance()
        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        if not p_vl or p_vl.featureCount() == 0:
            return
        imovel_geom = QgsGeometry.unaryUnion([f.geometry() for f in p_vl.getFeatures() if f.hasGeometry()])
        imovel_bound = imovel_geom.convertToType(Qgis.GeometryType.Line, True)
        buf_dist = self.spn_buf.value()
        zona_busca = imovel_geom.buffer(buf_dist, 8)

        tot_c, ok_c, conf_c = 0, 0, 0
        ignoradas = {"PERIMETRO_IMOVEL", "PARCELA_UNIFICADA", "GLEBAS_DESMEMBRADAS", "AUDITORIA_SOBREPOSICOES", "AUDITORIA_LACUNAS"}

        for lyr in proj.mapLayers().values():
            if not hasattr(lyr, "geometryType") or lyr.geometryType() != Qgis.GeometryType.Polygon:
                continue
            if lyr.name() in ignoradas:
                continue
            for rf in lyr.getFeatures():
                if not rf.hasGeometry(): continue
                rg = rf.geometry()
                if not zona_busca.intersects(rg):
                    continue
                tot_c += 1
                lbl_viz = self._feat_label(rf, lyr.name())
                inter_area = imovel_geom.intersection(rg).area()
                contato_len = imovel_bound.intersection(rg.convertToType(Qgis.GeometryType.Line, True)).length()

                if inter_area > 0.05:
                    rel, sit, cor = "SOBREPOSIÇÃO DE ÁREA", "CONFLITO", "#EF4444"
                    conf_c += 1
                elif contato_len > 0.05:
                    rel, sit, cor = "CONFRONTANTE LIMÍTROFE", "DIVISA OK", "#10B981"
                    ok_c += 1
                else:
                    rel, sit, cor = f"VIZINHO (≤ {buf_dist:.0f} m)", "OBSERVAR", "#F59E0B"

                r = self.tbl.rowCount()
                self.tbl.insertRow(r)
                vals = [lyr.name(), lbl_viz, rel, f"{contato_len:,.2f}", f"{inter_area:,.2f}", sit]
                for c, v in enumerate(vals):
                    it = QTableWidgetItem(v)
                    if c == 5:
                        it.setForeground(QColor(cor))
                    self.tbl.setItem(r, c, it)

        if self.tbl.rowCount() == 0:
            r = self.tbl.rowCount()
            self.tbl.insertRow(r)
            for c, v in enumerate(["PROJETO ATUAL", "Nenhuma camada poligonal vizinha no raio", "ISOLADO", "0,00", "0,00", "SEM VIZINHOS"]):
                it = QTableWidgetItem(v)
                if c == 5: it.setForeground(QColor("#38BDF8"))
                self.tbl.setItem(r, c, it)

        self.lbl_tot.setText(f"Confrontantes/Bases Analisadas: {tot_c}")
        self.lbl_ok.setText(f"Divisas Limítrofes OK: {ok_c}")
        self.lbl_conf.setText(f"Conflitos/Sobreposições: {conf_c}")
        self.tbl.resizeRowsToContents()
        if notify:
            self.iface.messageBar().pushMessage("GeoWork 3.5", f"Conferência cruzada concluída: {tot_c} feição(ões) vizinha(s) analisada(s).", level=Qgis.Success, duration=3)

    def _export_pdf(self):
        path, _ = QFileDialog.getSaveFileName(self, "Salvar Quadro de Confrontação", "conferencia_cruzada_3_5.pdf", "PDF (*.pdf)")
        if not path: return
        trs = ""
        for r in range(self.tbl.rowCount()):
            vals = [self.tbl.item(r, c).text() for c in range(6)]
            trs += f"<tr>{''.join(f'<td>{v}</td>' for v in vals)}</tr>"
        resumo = f"{self.lbl_tot.text()} | {self.lbl_ok.text()} | {self.lbl_conf.text()}"
        html = f"<h2>Quadro de Conferência Cruzada SIGEF / CAR / Vizinhos (3.5)</h2><p><b>{resumo}</b></p><table border='1' cellspacing='0' cellpadding='4' width='100%'><tr><th>Base</th><th>Confrontante</th><th>Relação</th><th>Divisa (m)</th><th>Sobreposição (m²)</th><th>Situação</th></tr>{trs}</table>"
        doc = QTextDocument(); doc.setHtml(html)
        pr = QPrinter(QPrinter.HighResolution); pr.setOutputFormat(QPrinter.PdfFormat); pr.setOutputFileName(path)
        doc.print_(pr)
        self.iface.messageBar().pushMessage("GeoWork 3.5", f"Relatório PDF salvo em: {path}", level=Qgis.Success, duration=4)
    def _feat_label(self, ft, lyr_name):
        nomes = ft.fields().names()
        for c in ["nome_imovel", "proprietario", "confrontante", "cod_imovel", "parcela", "codigo", "nome", "denominacao"]:
            if c in nomes and str(ft[c] or "").strip():
                return str(ft[c]).strip()
        return f"{lyr_name} #{ft.id()}"

    def _run_cross_check(self, notify=False):
        self.tbl.setRowCount(0)
        proj = QgsProject.instance()
        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        if not p_vl or p_vl.featureCount() == 0:
            return
        imovel_geom = QgsGeometry.unaryUnion([f.geometry() for f in p_vl.getFeatures() if f.hasGeometry()])
        imovel_bound = imovel_geom.convertToType(Qgis.GeometryType.Line, True)
        buf_dist = self.spn_buf.value()
        zona_busca = imovel_geom.buffer(buf_dist, 8)

        tot_c, ok_c, conf_c = 0, 0, 0
        ignoradas = {"PERIMETRO_IMOVEL", "PARCELA_UNIFICADA", "GLEBAS_DESMEMBRADAS", "AUDITORIA_SOBREPOSICOES", "AUDITORIA_LACUNAS"}

        for lyr in proj.mapLayers().values():
            if not hasattr(lyr, "geometryType") or lyr.geometryType() != Qgis.GeometryType.Polygon:
                continue
            if lyr.name() in ignoradas:
                continue
            for rf in lyr.getFeatures():
                if not rf.hasGeometry(): continue
                rg = rf.geometry()
                if not zona_busca.intersects(rg):
                    continue
                tot_c += 1
                lbl_viz = self._feat_label(rf, lyr.name())
                inter_area = imovel_geom.intersection(rg).area()
                contato_len = imovel_bound.intersection(rg.convertToType(Qgis.GeometryType.Line, True)).length()

                if inter_area > 0.05:
                    rel, sit, cor = "SOBREPOSIÇÃO DE ÁREA", "CONFLITO", "#EF4444"
                    conf_c += 1
                elif contato_len > 0.05:
                    rel, sit, cor = "CONFRONTANTE LIMÍTROFE", "DIVISA OK", "#10B981"
                    ok_c += 1
                else:
                    rel, sit, cor = f"VIZINHO (≤ {buf_dist:.0f} m)", "OBSERVAR", "#F59E0B"

                r = self.tbl.rowCount()
                self.tbl.insertRow(r)
                vals = [lyr.name(), lbl_viz, rel, f"{contato_len:,.2f}", f"{inter_area:,.2f}", sit]
                for c, v in enumerate(vals):
                    it = QTableWidgetItem(v)
                    if c == 5:
                        it.setForeground(QColor(cor))
                    self.tbl.setItem(r, c, it)

        if self.tbl.rowCount() == 0:
            r = self.tbl.rowCount()
            self.tbl.insertRow(r)
            for c, v in enumerate(["PROJETO ATUAL", "Nenhuma camada poligonal vizinha no raio", "ISOLADO", "0,00", "0,00", "SEM VIZINHOS"]):
                it = QTableWidgetItem(v)
                if c == 5: it.setForeground(QColor("#38BDF8"))
                self.tbl.setItem(r, c, it)

        self.lbl_tot.setText(f"Confrontantes/Bases Analisadas: {tot_c}")
        self.lbl_ok.setText(f"Divisas Limítrofes OK: {ok_c}")
        self.lbl_conf.setText(f"Conflitos/Sobreposições: {conf_c}")
        self.tbl.resizeRowsToContents()
        if notify:
            self.iface.messageBar().pushMessage("GeoWork 3.5", f"Conferência cruzada concluída: {tot_c} feição(ões) vizinha(s) analisada(s).", level=Qgis.Success, duration=3)

    def _export_pdf(self):
        path, _ = QFileDialog.getSaveFileName(self, "Salvar Quadro de Confrontação", "conferencia_cruzada_3_5.pdf", "PDF (*.pdf)")
        if not path: return
        trs = ""
        for r in range(self.tbl.rowCount()):
            vals = [self.tbl.item(r, c).text() for c in range(6)]
            trs += f"<tr>{''.join(f'<td>{v}</td>' for v in vals)}</tr>"
        resumo = f"{self.lbl_tot.text()} | {self.lbl_ok.text()} | {self.lbl_conf.text()}"
        html = f"<h2>Quadro de Conferência Cruzada SIGEF / CAR / Vizinhos (3.5)</h2><p><b>{resumo}</b></p><table border='1' cellspacing='0' cellpadding='4' width='100%'><tr><th>Base</th><th>Confrontante</th><th>Relação</th><th>Divisa (m)</th><th>Sobreposição (m²)</th><th>Situação</th></tr>{trs}</table>"
        doc = QTextDocument(); doc.setHtml(html)
        pr = QPrinter(QPrinter.HighResolution); pr.setOutputFormat(QPrinter.PdfFormat); pr.setOutputFileName(path)
        doc.print_(pr)
        self.iface.messageBar().pushMessage("GeoWork 3.5", f"Relatório PDF salvo em: {path}", level=Qgis.Success, duration=4)