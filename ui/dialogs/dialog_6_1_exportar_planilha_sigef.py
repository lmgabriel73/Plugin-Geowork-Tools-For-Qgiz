import csv
import math
import os
import zipfile
from xml.sax.saxutils import escape
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox,
    QLabel, QLineEdit, QComboBox, QPushButton, QFrame, QFileDialog
)
from qgis.core import (
    Qgis, QgsProject, QgsPointXY,
    QgsCoordinateReferenceSystem, QgsCoordinateTransform
)
from ..styles.theme import DARK_SLATE_QSS

class DialogExportarPlanilhaSIGEF(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("6.1 Exportar Planilha SIGEF (.ODS / .CSV)")
        self.setMinimumSize(680, 400)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)
        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("6.1 EXPORTAR PLANILHA SIGEF (.ODS / .CSV — SIRGAS 2000)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Converte os vértices do perímetro para SIRGAS 2000 (EPSG:4674) e gera abas de identificação e perímetro.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t)
        hlay.addWidget(s)
        main.addWidget(hdr)

        grp = QGroupBox("Identificação da Parcela")
        form = QFormLayout(grp)
        self.edt_denom = QLineEdit("Imóvel Rural Georreferenciado")
        form.addRow("Denominação:", self.edt_denom)
        self.edt_sncr = QLineEdit("")
        self.edt_sncr.setPlaceholderText("Código do imóvel no SNCR")
        form.addRow("Código SNCR:", self.edt_sncr)
        self.edt_mat = QLineEdit("")
        self.edt_mat.setPlaceholderText("Matrícula / Transcrição")
        form.addRow("Matrícula:", self.edt_mat)
        self.cmb_nat = QComboBox()
        self.cmb_nat.addItems(["Particular", "Pública"])
        form.addRow("Natureza do Serviço:", self.cmb_nat)
        self.cmb_fmt = QComboBox()
        self.cmb_fmt.addItems(["Planilha OpenDocument (.ods)", "CSV UTF-8 (.csv)"])
        form.addRow("Formato de saída:", self.cmb_fmt)
        main.addWidget(grp)

        footer = QHBoxLayout()
        btn_ok = QPushButton("Exportar Planilha SIGEF")
        btn_ok.setObjectName("BtnSuccess")
        btn_ok.clicked.connect(self._export)
        footer.addWidget(btn_ok)
        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)

    def _dms(self, val, pos_hem, neg_hem):
        hem = pos_hem if val >= 0 else neg_hem
        av = abs(val)
        g = int(av)
        mf = (av - g) * 60.0
        m = int(mf)
        s = (mf - m) * 60.0
        return f"{g:02d} {m:02d} {s:06.3f} {hem}".replace(".", ",")

    def _parse_cf(self, txt):
        if "|" in txt:
            esq, dir_ = txt.split("|", 1)
            cod = esq.split(":", 1)[0].strip()
            return cod if cod[:2] in ("LA", "LN") else "LA1", dir_.strip()
        cod = txt.split(":", 1)[0].strip()
        if cod[:2] in ("LA", "LN"):
            return cod, ""
        return "LA1", txt.strip()

    def _collect_rows(self, proj):
        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        if not p_vl or p_vl.featureCount() == 0:
            return None
        geom = next(p_vl.getFeatures()).geometry()
        poly = geom.asMultiPolygon()[0] if geom.isMultipart() else geom.asPolygon()
        ring = [QgsPointXY(pt.x(), pt.y()) for pt in (poly[0][:-1] if poly else [])]
        if len(ring) < 3:
            return None

        v_map = []
        if v_vl:
            nomes = v_vl.fields().names()
            c_cod = next((c for c in ["codigo", "vertice", "nome", "ponto"] if c in nomes), None)
            c_cf = next((c for c in ["confrontante", "obs", "observacao"] if c in nomes), None)
            c_z = next((c for c in ["altitude", "cota", "z", "h"] if c in nomes), None)
            for f in v_vl.getFeatures():
                if not f.hasGeometry():
                    continue
                g = f.geometry()
                pt = next(iter(g.asMultiPoint()), None) if g.isMultipart() else g.asPoint()
                if pt:
                    z_val = float(f[c_z]) if (c_z and f[c_z] not in (None, "")) else 0.0
                    v_map.append((
                        QgsPointXY(pt.x(), pt.y()),
                        str(f[c_cod] or f"P-{f.id()}") if c_cod else f"P-{f.id()}",
                        str(f[c_cf] or "").strip() if c_cf else "",
                        z_val
                    ))

        ct = QgsCoordinateTransform(proj.crs(), QgsCoordinateReferenceSystem("EPSG:4674"), proj)
        rows = []
        for i, pt in enumerate(ring):
            hit = next((v for v in v_map if pt.distance(v[0]) <= 0.15), None)
            cod = hit[1] if hit else f"P-{i + 1:04d}"
            tipo_lim, conf = self._parse_cf(hit[2]) if hit else ("LA1", "")
            alt = hit[3] if hit else 0.0
            ll = ct.transform(pt)
            rows.append([
                cod,
                self._dms(ll.x(), "E", "W"),
                "0,01",
                self._dms(ll.y(), "N", "S"),
                "0,01",
                f"{alt:.2f}".replace(".", ","),
                "0,02",
                "PG1",
                tipo_lim,
                conf
            ])
        return rows

    def _write_ods(self, path, ident_rows, perim_rows):
        def table_xml(name, data):
            out = [f'<table:table table:name="{escape(name)}">']
            for row in data:
                out.append("<table:table-row>")
                for cell in row:
                    out.append(f'<table:table-cell office:value-type="string"><text:p>{escape(str(cell))}</text:p></table:table-cell>')
                out.append("</table:table-row>")
            out.append("</table:table>")
            return "".join(out)

        content = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<office:document-content '
            'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
            'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
            'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
            'office:version="1.2"><office:body><office:spreadsheet>'
            + table_xml("Identificação", ident_rows)
            + table_xml("Perímetro", perim_rows)
            + "</office:spreadsheet></office:body></office:document-content>"
        )
        manifest = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.2">'
            '<manifest:file-entry manifest:full-path="/" manifest:media-type="application/vnd.oasis.opendocument.spreadsheet"/>'
            '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>'
            "</manifest:manifest>"
        )
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet", compress_type=zipfile.ZIP_STORED)
            zf.writestr("META-INF/manifest.xml", manifest)
            zf.writestr("content.xml", content)

    def _export(self):
        proj = QgsProject.instance()
        rows = self._collect_rows(proj)
        if not rows:
            self.iface.messageBar().pushMessage("GeoWork 6.1", "Camada PERIMETRO_IMOVEL ausente ou inválida.", level=Qgis.Warning, duration=4)
            return
        header = [
            "Vértice", "Longitude", "Sigma Long (m)", "Latitude", "Sigma Lat (m)",
            "Altitude (m)", "Sigma Alt (m)", "Método Posicionamento", "Tipo Limite", "Confrontante"
        ]
        ident = [
            ["Campo", "Valor"],
            ["Denominação", self.edt_denom.text().strip()],
            ["Código SNCR", self.edt_sncr.text().strip()],
            ["Matrícula", self.edt_mat.text().strip()],
            ["Natureza", self.cmb_nat.currentText()],
            ["SRC Origem", proj.crs().authid()]
        ]
        perim = [header] + rows

        is_ods = self.cmb_fmt.currentIndex() == 0
        filtro = "Planilha ODS (*.ods)" if is_ods else "CSV UTF-8 (*.csv)"
        padrao = "planilha_sigef.ods" if is_ods else "planilha_sigef.csv"
        arq, _ = QFileDialog.getSaveFileName(self, "Salvar Planilha SIGEF", padrao, filtro)
        if not arq:
            return
        if is_ods:
            self._write_ods(arq, ident, perim)
        else:
            with open(arq, "w", newline="", encoding="utf-8-sig") as fp:
                wr = csv.writer(fp, delimiter=";")
                wr.writerows(perim)
        self.iface.messageBar().pushMessage("GeoWork 6.1", f"Planilha SIGEF salva em: {os.path.basename(arq)}", level=Qgis.Success, duration=5)