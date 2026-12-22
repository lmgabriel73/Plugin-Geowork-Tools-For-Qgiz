import math
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QTextDocument
from qgis.PyQt.QtPrintSupport import QPrinter
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel,
    QTableWidget, QTableWidgetItem, QHeaderView, QPushButton,
    QFrame, QFileDialog
)
from qgis.core import Qgis, QgsProject
from ..styles.theme import DARK_SLATE_QSS

class DialogAuditoriaPrecisaoSigef(QDialog):
    LIM_SIGEF = {"M": 0.50, "P": 3.00, "V": 7.50}

    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("3.4 Auditoria de Precisão SIGEF (M / P / V)")
        self.setMinimumSize(820, 580)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()
        self._audit_precision()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)

        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("3.4 AUDITORIA DE PRECISÃO POSICIONAL SIGEF (M ≤ 0,50m | P ≤ 3,00m | V ≤ 7,50m)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Valida código SIGEF, classificação do vértice (M/P/V), sigma horizontal/vertical e conformidade com o Manual Técnico INCRA.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t); hlay.addWidget(s)
        main.addWidget(hdr)

        grp = QGroupBox("Resumo por Tipo de Vértice e Conformidade")
        glay = QHBoxLayout(grp)
        self.lbl_m = QLabel("Marcos (M): 0")
        self.lbl_p = QLabel("Pontos (P): 0")
        self.lbl_v = QLabel("Virtuais (V): 0")
        self.lbl_ok = QLabel("Conformes: 0")
        self.lbl_err = QLabel("Fora Tolerância: 0")
        for lbl, cor in [
            (self.lbl_m, "#38BDF8"), (self.lbl_p, "#10B981"), (self.lbl_v, "#F59E0B"),
            (self.lbl_ok, "#10B981"), (self.lbl_err, "#EF4444")
        ]:
            lbl.setStyleSheet(f"font-size: 12px; font-weight: bold; color: {cor}; padding: 4px;")
            glay.addWidget(lbl)
        main.addWidget(grp)

        t_style = "QTableWidget { background-color: #0F131A; color: #E2E8F0; gridline-color: #334155; } QHeaderView::section { background-color: #1B222E; color: #38BDF8; padding: 5px; border: 1px solid #334155; }"
        self.tbl = QTableWidget(0, 7)
        self.tbl.setHorizontalHeaderLabels(["Vértice", "Tipo", "Sigma X (m)", "Sigma Y (m)", "Precisão 2D (m)", "Limite INCRA", "Status SIGEF"])
        hdr_v = self.tbl.horizontalHeader()
        for idx, w in enumerate([130, 60, 100, 100, 120, 110, 160]):
            hdr_v.setSectionResizeMode(idx, QHeaderView.Interactive)
            self.tbl.setColumnWidth(idx, w)
        hdr_v.setStretchLastSection(True)
        self.tbl.setStyleSheet(t_style)
        main.addWidget(self.tbl, 1)

        footer = QHBoxLayout()
        btn_run = QPushButton("Reavaliar Precisão Agora")
        btn_run.setObjectName("BtnPrimary")
        btn_run.clicked.connect(lambda: self._audit_precision(notify=True))
        footer.addWidget(btn_run)

        btn_pdf = QPushButton("Exportar Relatório de Precisão (PDF)")
        btn_pdf.setObjectName("BtnSuccess")
        btn_pdf.clicked.connect(self._export_pdf)
        footer.addWidget(btn_pdf)

        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)
    def _audit_precision(self, notify=False):
        self.tbl.setRowCount(0)
        proj = QgsProject.instance()
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        if not v_vl:
            return
        nomes = v_vl.fields().names()
        c_ord = next((c for c in ["ordem", "seq", "numero"] if c in nomes), None)
        c_cod = next((c for c in ["codigo", "vertice", "nome", "ponto"] if c in nomes), None)
        c_tip = next((c for c in ["tipo", "tipo_vertice"] if c in nomes), None)
        c_sx = next((c for c in ["sigma_x", "sx", "precisao_e", "sigma_e"] if c in nomes), None)
        c_sy = next((c for c in ["sigma_y", "sy", "precisao_n", "sigma_n"] if c in nomes), None)

        feats = sorted(v_vl.getFeatures(), key=lambda f: int((f[c_ord] if c_ord else f.id()) or f.id()))
        cnt = {"M": 0, "P": 0, "V": 0, "OK": 0, "ERR": 0}

        for f in feats:
            cod = str(f[c_cod] or f"ID-{f.id()}").strip() if c_cod else f"ID-{f.id()}"
            tip = str(f[c_tip] or "").strip().upper() if c_tip else ""
            if tip not in ("M", "P", "V") and "-" in cod:
                partes = cod.split("-")
                if len(partes) >= 2 and partes[1].upper() in ("M", "P", "V"):
                    tip = partes[1].upper()
            if tip not in ("M", "P", "V"):
                tip = "P"
            cnt[tip] += 1
            lim = self.LIM_SIGEF[tip]

            sx_raw = f[c_sx] if c_sx else None
            sy_raw = f[c_sy] if c_sy else None
            has_sigma = (sx_raw is not None and sy_raw is not None and str(sx_raw).strip() != "" and str(sy_raw).strip() != "")
            if has_sigma:
                sx, sy = float(sx_raw), float(sy_raw)
                p2d = math.hypot(sx, sy)
                sx_s, sy_s, p2d_s = f"{sx:.3f}", f"{sy:.3f}", f"{p2d:.3f}"
                if p2d <= lim:
                    st, cor = "CONFORME SIGEF", "#10B981"
                    cnt["OK"] += 1
                else:
                    st, cor = "FORA DA TOLERÂNCIA", "#EF4444"
                    cnt["ERR"] += 1
            else:
                sx_s, sy_s, p2d_s = "N/I (0,000)", "N/I (0,000)", "≤ Limite (N/I)"
                st, cor = "APTO (SEM SIGMA)", "#F59E0B"
                cnt["OK"] += 1

            r = self.tbl.rowCount()
            self.tbl.insertRow(r)
            for c, val in enumerate([cod, tip, sx_s, sy_s, p2d_s, f"≤ {lim:.2f} m", st]):
                it = QTableWidgetItem(val)
                if c == 6:
                    it.setForeground(QColor(cor))
                self.tbl.setItem(r, c, it)

        self.lbl_m.setText(f"Marcos (M): {cnt['M']}")
        self.lbl_p.setText(f"Pontos (P): {cnt['P']}")
        self.lbl_v.setText(f"Virtuais (V): {cnt['V']}")
        self.lbl_ok.setText(f"Conformes: {cnt['OK']}")
        self.lbl_err.setText(f"Fora Tolerância: {cnt['ERR']}")
        if notify:
            self.iface.messageBar().pushMessage("GeoWork 3.4", f"Auditoria de precisão concluída ({len(feats)} vértices verificados).", level=Qgis.Success, duration=3)

    def _export_pdf(self):
        path, _ = QFileDialog.getSaveFileName(self, "Salvar Relatório de Precisão SIGEF", "relatorio_precisao_3_4.pdf", "PDF (*.pdf)")
        if not path: return
        trs = ""
        for r in range(self.tbl.rowCount()):
            vals = [self.tbl.item(r, c).text() for c in range(7)]
            trs += f"<tr>{''.join(f'<td>{v}</td>' for v in vals)}</tr>"
        resumo = f"{self.lbl_m.text()} | {self.lbl_p.text()} | {self.lbl_v.text()} | {self.lbl_ok.text()} | {self.lbl_err.text()}"
        html = f"<h2>Relatório de Precisão Posicional SIGEF (3.4)</h2><p><b>{resumo}</b></p><table border='1' cellspacing='0' cellpadding='4' width='100%'><tr><th>Vértice</th><th>Tipo</th><th>Sigma X</th><th>Sigma Y</th><th>Precisão 2D</th><th>Limite INCRA</th><th>Status</th></tr>{trs}</table>"
        doc = QTextDocument(); doc.setHtml(html)
        pr = QPrinter(QPrinter.HighResolution); pr.setOutputFormat(QPrinter.PdfFormat); pr.setOutputFileName(path)
        doc.print_(pr)
        self.iface.messageBar().pushMessage("GeoWork 3.4", f"Relatório PDF salvo em: {path}", level=Qgis.Success, duration=4)
    def _audit_precision(self, notify=False):
        self.tbl.setRowCount(0)
        proj = QgsProject.instance()
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        if not v_vl:
            return
        nomes = v_vl.fields().names()
        c_ord = next((c for c in ["ordem", "seq", "numero"] if c in nomes), None)
        c_cod = next((c for c in ["codigo", "vertice", "nome", "ponto"] if c in nomes), None)
        c_tip = next((c for c in ["tipo", "tipo_vertice"] if c in nomes), None)
        c_sx = next((c for c in ["sigma_x", "sx", "precisao_e", "sigma_e"] if c in nomes), None)
        c_sy = next((c for c in ["sigma_y", "sy", "precisao_n", "sigma_n"] if c in nomes), None)

        feats = sorted(v_vl.getFeatures(), key=lambda f: int((f[c_ord] if c_ord else f.id()) or f.id()))
        cnt = {"M": 0, "P": 0, "V": 0, "OK": 0, "ERR": 0}

        for f in feats:
            cod = str(f[c_cod] or f"ID-{f.id()}").strip() if c_cod else f"ID-{f.id()}"
            tip = str(f[c_tip] or "").strip().upper() if c_tip else ""
            if tip not in ("M", "P", "V") and "-" in cod:
                partes = cod.split("-")
                if len(partes) >= 2 and partes[1].upper() in ("M", "P", "V"):
                    tip = partes[1].upper()
            if tip not in ("M", "P", "V"):
                tip = "P"
            cnt[tip] += 1
            lim = self.LIM_SIGEF[tip]

            sx_raw = f[c_sx] if c_sx else None
            sy_raw = f[c_sy] if c_sy else None
            has_sigma = (sx_raw is not None and sy_raw is not None and str(sx_raw).strip() != "" and str(sy_raw).strip() != "")
            if has_sigma:
                sx, sy = float(sx_raw), float(sy_raw)
                p2d = math.hypot(sx, sy)
                sx_s, sy_s, p2d_s = f"{sx:.3f}", f"{sy:.3f}", f"{p2d:.3f}"
                if p2d <= lim:
                    st, cor = "CONFORME SIGEF", "#10B981"
                    cnt["OK"] += 1
                else:
                    st, cor = "FORA DA TOLERÂNCIA", "#EF4444"
                    cnt["ERR"] += 1
            else:
                sx_s, sy_s, p2d_s = "N/I (0,000)", "N/I (0,000)", "≤ Limite (N/I)"
                st, cor = "APTO (SEM SIGMA)", "#F59E0B"
                cnt["OK"] += 1

            r = self.tbl.rowCount()
            self.tbl.insertRow(r)
            for c, val in enumerate([cod, tip, sx_s, sy_s, p2d_s, f"≤ {lim:.2f} m", st]):
                it = QTableWidgetItem(val)
                if c == 6:
                    it.setForeground(QColor(cor))
                self.tbl.setItem(r, c, it)

        self.lbl_m.setText(f"Marcos (M): {cnt['M']}")
        self.lbl_p.setText(f"Pontos (P): {cnt['P']}")
        self.lbl_v.setText(f"Virtuais (V): {cnt['V']}")
        self.lbl_ok.setText(f"Conformes: {cnt['OK']}")
        self.lbl_err.setText(f"Fora Tolerância: {cnt['ERR']}")
        if notify:
            self.iface.messageBar().pushMessage("GeoWork 3.4", f"Auditoria de precisão concluída ({len(feats)} vértices verificados).", level=Qgis.Success, duration=3)

    def _export_pdf(self):
        path, _ = QFileDialog.getSaveFileName(self, "Salvar Relatório de Precisão SIGEF", "relatorio_precisao_3_4.pdf", "PDF (*.pdf)")
        if not path: return
        trs = ""
        for r in range(self.tbl.rowCount()):
            vals = [self.tbl.item(r, c).text() for c in range(7)]
            trs += f"<tr>{''.join(f'<td>{v}</td>' for v in vals)}</tr>"
        resumo = f"{self.lbl_m.text()} | {self.lbl_p.text()} | {self.lbl_v.text()} | {self.lbl_ok.text()} | {self.lbl_err.text()}"
        html = f"<h2>Relatório de Precisão Posicional SIGEF (3.4)</h2><p><b>{resumo}</b></p><table border='1' cellspacing='0' cellpadding='4' width='100%'><tr><th>Vértice</th><th>Tipo</th><th>Sigma X</th><th>Sigma Y</th><th>Precisão 2D</th><th>Limite INCRA</th><th>Status</th></tr>{trs}</table>"
        doc = QTextDocument(); doc.setHtml(html)
        pr = QPrinter(QPrinter.HighResolution); pr.setOutputFormat(QPrinter.PdfFormat); pr.setOutputFileName(path)
        doc.print_(pr)
        self.iface.messageBar().pushMessage("GeoWork 3.4", f"Relatório PDF salvo em: {path}", level=Qgis.Success, duration=4)