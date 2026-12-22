import math, csv
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QTextDocument
from qgis.PyQt.QtPrintSupport import QPrinter
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel, QComboBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QPushButton, QFrame,
    QFileDialog, QMessageBox
)
from qgis.core import Qgis, QgsProject, QgsPointXY, QgsGeometry
from ..styles.theme import DARK_SLATE_QSS

class DialogCalcularAreaAzimutes(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("2.7 Calcular Área, Perímetro e Azimutes")
        self.setMinimumSize(780, 580)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()
        self._populate_layers()
        self._recalcular(show_export_modal=False)

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)

        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("2.7 CALCULAR ÁREA, PERÍMETRO E AZIMUTES (NBR 13.133 / INCRA)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #10B981;")
        s = QLabel("Cálculo analítico geodésico/plano em SIRGAS 2000 UTM com memorial trecho a trecho (Azimute, Rumo e Distância).")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t); hlay.addWidget(s)
        main.addWidget(hdr)

        top = QHBoxLayout()
        top.addWidget(QLabel("Camada Poligonal:"))
        self.cmb_layer = QComboBox()
        self.cmb_layer.currentIndexChanged.connect(lambda _: self._recalcular(show_export_modal=False))
        top.addWidget(self.cmb_layer, 1)

        btn_calc = QPushButton("Recalcular Agora")
        btn_calc.setObjectName("BtnPrimary")
        btn_calc.clicked.connect(lambda: self._recalcular(show_export_modal=True))
        top.addWidget(btn_calc)
        main.addLayout(top)

        grp_res = QGroupBox("Resumo Analítico do Polígono")
        rlay = QHBoxLayout(grp_res)
        self.lbl_area_ha = QLabel("Área: 0,0000 ha")
        self.lbl_area_m2 = QLabel("Área (m²): 0,00 m²")
        self.lbl_alq = QLabel("Alqueires (SP): 0,0000 alq")
        self.lbl_perim = QLabel("Perímetro: 0,00 m")
        for lbl, cor in [
            (self.lbl_area_ha, "#10B981"), (self.lbl_area_m2, "#38BDF8"),
            (self.lbl_alq, "#F59E0B"), (self.lbl_perim, "#E2E8F0")
        ]:
            lbl.setStyleSheet(f"font-size: 12px; font-weight: bold; color: {cor}; padding: 4px;")
            rlay.addWidget(lbl)
        main.addWidget(grp_res)

        t_style = "QTableWidget { background-color: #0F131A; color: #E2E8F0; gridline-color: #2A3446; } QHeaderView::section { background-color: #1B222E; color: #38BDF8; padding: 4px; border: 1px solid #2A3446; }"
        self.tbl = QTableWidget(0, 7)
        self.tbl.setHorizontalHeaderLabels(["Trecho", "De", "Para", "Este X (m)", "Norte Y (m)", "Distância (m)", "Azimute / Rumo"])
        self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl.setStyleSheet(t_style)
        main.addWidget(self.tbl, 1)

        footer = QHBoxLayout()
        footer.addStretch()
        btn_close = QPushButton("Fechar / Concluir")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)

    def _populate_layers(self):
        self.cmb_layer.blockSignals(True)
        self.cmb_layer.clear()
        proj = QgsProject.instance()
        for nome in ["PERIMETRO_IMOVEL", "PARCELA_UNIFICADA", "GLEBAS_DESMEMBRADAS"]:
            for lyr in proj.mapLayersByName(nome):
                self.cmb_layer.addItem(lyr.name(), lyr.id())
        for lyr in proj.mapLayers().values():
            if hasattr(lyr, "geometryType") and lyr.geometryType() == 2 and lyr.name() not in ["PERIMETRO_IMOVEL", "PARCELA_UNIFICADA", "GLEBAS_DESMEMBRADAS"]:
                self.cmb_layer.addItem(lyr.name(), lyr.id())
        self.cmb_layer.blockSignals(False)

    def _azimute_rumo(self, p1, p2):
        dx, dy = p2.x() - p1.x(), p2.y() - p1.y()
        az = math.degrees(math.atan2(dx, dy)) % 360.0
        d = int(az); m = int((az - d) * 60); s = ((az - d) * 60 - m) * 60
        az_s = f"{d:03d}°{m:02d}'{s:05.2f}\""
        if az <= 90: r_ang, quad = az, "NE"
        elif az <= 180: r_ang, quad = 180 - az, "SE"
        elif az <= 270: r_ang, quad = az - 180, "SO"
        else: r_ang, quad = 360 - az, "NO"
        rd = int(r_ang); rm = int((r_ang - rd) * 60); rs = ((r_ang - rd) * 60 - rm) * 60
        return f"{az_s} ({rd:02d}°{rm:02d}'{rs:04.1f}\" {quad})"

    def _recalcular(self, show_export_modal=False):
        self.tbl.setRowCount(0)
        lid = self.cmb_layer.currentData()
        if not lid: return
        proj = QgsProject.instance()
        lyr = proj.mapLayer(lid)
        if not lyr: return
        feats = [f for f in lyr.getFeatures() if f.hasGeometry()]
        if not feats: return
        geom = QgsGeometry.unaryUnion([f.geometry() for f in feats])
        am2, pm = geom.area(), geom.length()
        aha, aalq = am2 / 10000.0, am2 / 24200.0
        self.lbl_area_ha.setText(f"Área: {aha:,.4f} ha")
        self.lbl_area_m2.setText(f"Área (m²): {am2:,.2f} m²")
        self.lbl_alq.setText(f"Alqueires (SP): {aalq:,.4f} alq")
        self.lbl_perim.setText(f"Perímetro: {pm:,.2f} m")
        poly_list = geom.asMultiPolygon()[0] if geom.isMultipart() else geom.asPolygon()
        ring = [QgsPointXY(pt.x(), pt.y()) for pt in (poly_list[0][:-1] if poly_list else [])]
        if not ring: return
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        v_map = []
        if v_vl:
            c_cod = next((c for c in ["vertice", "codigo", "nome", "ponto"] if c in v_vl.fields().names()), None)
            for vf in v_vl.getFeatures():
                if vf.hasGeometry():
                    vg = vf.geometry(); vp = next(iter(vg.asMultiPoint()), None) if vg.isMultipart() else vg.asPoint()
                    if vp: v_map.append((QgsPointXY(vp.x(), vp.y()), str(vf[c_cod] or f"V-{vf.id()}") if c_cod else f"V-{vf.id()}"))
        nomes_ring = [next((cod for vpt, cod in v_map if pt.distance(vpt) < 0.15), f"P-{i+1:04d}") for i, pt in enumerate(ring)]
        self.tbl.setRowCount(len(ring))
        for i in range(len(ring)):
            p1, p2 = ring[i], ring[(i + 1) % len(ring)]
            for c, val in enumerate([str(i + 1), nomes_ring[i], nomes_ring[(i + 1) % len(ring)], f"{p1.x():.4f}", f"{p1.y():.4f}", f"{p1.distance(p2):.2f}", self._azimute_rumo(p1, p2)]):
                self.tbl.setItem(i, c, QTableWidgetItem(val))
        if show_export_modal and self.tbl.rowCount() > 0:
            self._open_export_modal()
    def _open_export_modal(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Exportar Cálculo Analítico e Memorial")
        dlg.setStyleSheet(DARK_SLATE_QSS)
        dlg.setFixedSize(410, 260)
        lay = QVBoxLayout(dlg)
        lay.setSpacing(10)
        lbl_t = QLabel("CÁLCULO CONCLUÍDO • EXPORTAR RELATÓRIO")
        lbl_t.setStyleSheet("font-size: 13px; font-weight: bold; color: #10B981;")
        lbl_t.setAlignment(Qt.AlignCenter)
        lay.addWidget(lbl_t)
        lbl_s = QLabel(f"{self.lbl_area_ha.text()}  |  {self.lbl_perim.text()}\nEscolha o formato para salvar a planilha e o resumo:")
        lbl_s.setStyleSheet("font-size: 11px; color: #CBD5E1;")
        lbl_s.setAlignment(Qt.AlignCenter)
        lay.addWidget(lbl_s)
        for fmt, titulo, obj_name in [
            ("PDF", "Salvar em PDF (.pdf)", "BtnPrimary"),
            ("DOCX", "Salvar em Word (.docx)", "BtnSuccess"),
            ("TXT", "Salvar em Texto (.txt)", "BtnPrimary"),
            ("CSV", "Salvar em Planilha (.csv)", "BtnSuccess"),
        ]:
            b = QPushButton(titulo)
            b.setObjectName(obj_name)
            b.clicked.connect(lambda _, f=fmt: (dlg.accept(), self._save_report(f)))
            lay.addWidget(b)
        geo = self.geometry()
        dlg.move(geo.center().x() - dlg.width() // 2, geo.center().y() - dlg.height() // 2)
        dlg.exec_()

    def _collect_rows(self):
        return [[self.tbl.item(r, c).text() if self.tbl.item(r, c) else "" for c in range(self.tbl.columnCount())] for r in range(self.tbl.rowCount())]
    def _open_export_modal(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Exportar Cálculo Analítico e Memorial")
        dlg.setStyleSheet(DARK_SLATE_QSS)
        dlg.setFixedSize(410, 260)
        lay = QVBoxLayout(dlg)
        lay.setSpacing(10)
        lbl_t = QLabel("CÁLCULO CONCLUÍDO • EXPORTAR RELATÓRIO")
        lbl_t.setStyleSheet("font-size: 13px; font-weight: bold; color: #10B981;")
        lbl_t.setAlignment(Qt.AlignCenter)
        lay.addWidget(lbl_t)
        lbl_s = QLabel(f"{self.lbl_area_ha.text()}  |  {self.lbl_perim.text()}\nEscolha o formato para salvar a planilha e o resumo:")
        lbl_s.setStyleSheet("font-size: 11px; color: #CBD5E1;")
        lbl_s.setAlignment(Qt.AlignCenter)
        lay.addWidget(lbl_s)
        for fmt, titulo, obj_name in [
            ("PDF", "Salvar em PDF (.pdf)", "BtnPrimary"),
            ("DOCX", "Salvar em Word (.docx)", "BtnSuccess"),
            ("TXT", "Salvar em Texto (.txt)", "BtnPrimary"),
            ("CSV", "Salvar em Planilha (.csv)", "BtnSuccess"),
        ]:
            b = QPushButton(titulo)
            b.setObjectName(obj_name)
            b.clicked.connect(lambda _, f=fmt: (dlg.accept(), self._save_report(f)))
            lay.addWidget(b)
        geo = self.geometry()
        dlg.move(geo.center().x() - dlg.width() // 2, geo.center().y() - dlg.height() // 2)
        dlg.exec_()

    def _collect_rows(self):
        return [[self.tbl.item(r, c).text() if self.tbl.item(r, c) else "" for c in range(self.tbl.columnCount())] for r in range(self.tbl.rowCount())]
    def _save_report(self, fmt):
        ext_map = {
            "PDF": ("memorial_azimutes_2_7.pdf", "PDF (*.pdf)"),
            "DOCX": ("memorial_azimutes_2_7.docx", "Word (*.docx)"),
            "TXT": ("memorial_azimutes_2_7.txt", "Texto (*.txt)"),
            "CSV": ("memorial_azimutes_2_7.csv", "CSV (*.csv)")
        }
        def_name, filt = ext_map[fmt]
        path, _ = QFileDialog.getSaveFileName(self, f"Salvar Relatório ({fmt})", def_name, filt)
        if not path: return
        rows = self._collect_rows()
        resumo = f"{self.lbl_area_ha.text()} | {self.lbl_area_m2.text()} | {self.lbl_alq.text()} | {self.lbl_perim.text()}"
        headers = ["Trecho", "De", "Para", "Este X (m)", "Norte Y (m)", "Distância (m)", "Azimute / Rumo"]
        if fmt == "CSV":
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["Resumo", resumo]); w.writerow(headers); w.writerows(rows)
        elif fmt == "TXT":
            with open(path, "w", encoding="utf-8") as f:
                f.write("RELATÓRIO ANALÍTICO DE ÁREA, PERÍMETRO E AZIMUTES\n" + resumo + "\n" + "=" * 90 + "\n")
                for r in rows: f.write(" | ".join(r) + "\n")
        elif fmt == "PDF":
            trs = "".join(f"<tr>{''.join(f'<td>{v}</td>' for v in r)}</tr>" for r in rows)
            ths = "".join(f"<th>{h}</th>" for h in headers)
            html = f"<h2>Relatório Analítico de Área, Perímetro e Azimutes</h2><p><b>{resumo}</b></p><table border='1' cellspacing='0' cellpadding='4' width='100%'><tr>{ths}</tr>{trs}</table>"
            doc = QTextDocument(); doc.setHtml(html)
            pr = QPrinter(QPrinter.HighResolution); pr.setOutputFormat(QPrinter.PdfFormat); pr.setOutputFileName(path)
            doc.print_(pr)
        elif fmt == "DOCX":
            import zipfile
            trs = "".join("<w:tr>" + "".join(f"<w:tc><w:p><w:r><w:t>{v}</w:t></w:r></w:p></w:tc>" for v in r) + "</w:tr>" for r in [headers] + rows)
            xml = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="http://openxmlformats.org"><w:body><w:p><w:r><w:t>{resumo}</w:t></w:r></w:p><w:tbl>{trs}</w:tbl></w:body></w:document>'
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://openxmlformats.org"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
                z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://openxmlformats.org"><Relationship Id="rId1" Type="http://openxmlformats.org" Target="word/document.xml"/></Relationships>')
                z.writestr("word/document.xml", xml)
        self.iface.messageBar().pushMessage("GeoWork 2.7", f"Arquivo {fmt} salvo com sucesso: {path}", level=Qgis.Success, duration=4)
    def _save_report(self, fmt):
        ext_map = {
            "PDF": ("memorial_azimutes_2_7.pdf", "PDF (*.pdf)"),
            "DOCX": ("memorial_azimutes_2_7.docx", "Word (*.docx)"),
            "TXT": ("memorial_azimutes_2_7.txt", "Texto (*.txt)"),
            "CSV": ("memorial_azimutes_2_7.csv", "CSV (*.csv)")
        }
        def_name, filt = ext_map[fmt]
        path, _ = QFileDialog.getSaveFileName(self, f"Salvar Relatório ({fmt})", def_name, filt)
        if not path: return
        rows = self._collect_rows()
        resumo = f"{self.lbl_area_ha.text()} | {self.lbl_area_m2.text()} | {self.lbl_alq.text()} | {self.lbl_perim.text()}"
        headers = ["Trecho", "De", "Para", "Este X (m)", "Norte Y (m)", "Distância (m)", "Azimute / Rumo"]
        if fmt == "CSV":
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["Resumo", resumo]); w.writerow(headers); w.writerows(rows)
        elif fmt == "TXT":
            with open(path, "w", encoding="utf-8") as f:
                f.write("RELATÓRIO ANALÍTICO DE ÁREA, PERÍMETRO E AZIMUTES\n" + resumo + "\n" + "=" * 90 + "\n")
                for r in rows: f.write(" | ".join(r) + "\n")
        elif fmt == "PDF":
            trs = "".join(f"<tr>{''.join(f'<td>{v}</td>' for v in r)}</tr>" for r in rows)
            ths = "".join(f"<th>{h}</th>" for h in headers)
            html = f"<h2>Relatório Analítico de Área, Perímetro e Azimutes</h2><p><b>{resumo}</b></p><table border='1' cellspacing='0' cellpadding='4' width='100%'><tr>{ths}</tr>{trs}</table>"
            doc = QTextDocument(); doc.setHtml(html)
            pr = QPrinter(QPrinter.HighResolution); pr.setOutputFormat(QPrinter.PdfFormat); pr.setOutputFileName(path)
            doc.print_(pr)
        elif fmt == "DOCX":
            import zipfile
            trs = "".join("<w:tr>" + "".join(f"<w:tc><w:p><w:r><w:t>{v}</w:t></w:r></w:p></w:tc>" for v in r) + "</w:tr>" for r in [headers] + rows)
            xml = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="http://openxmlformats.org"><w:body><w:p><w:r><w:t>{resumo}</w:t></w:r></w:p><w:tbl>{trs}</w:tbl></w:body></w:document>'
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://openxmlformats.org"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
                z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://openxmlformats.org"><Relationship Id="rId1" Type="http://openxmlformats.org" Target="word/document.xml"/></Relationships>')
                z.writestr("word/document.xml", xml)
        self.iface.messageBar().pushMessage("GeoWork 2.7", f"Arquivo {fmt} salvo com sucesso: {path}", level=Qgis.Success, duration=4)