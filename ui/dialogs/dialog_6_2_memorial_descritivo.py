import math
import os
import zipfile
from xml.sax.saxutils import escape
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox,
    QLabel, QLineEdit, QComboBox, QTextEdit, QPushButton, QFrame, QFileDialog
)
from qgis.core import Qgis, QgsProject, QgsPointXY
from ..styles.theme import DARK_SLATE_QSS

class DialogMemorialDescritivo(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("6.2 Gerar Memorial Descritivo (.DOCX / .RTF / .TXT)")
        self.setMinimumSize(740, 500)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()
        self._preview()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)
        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("6.2 GERAR MEMORIAL DESCRITIVO (.DOCX / .RTF / .TXT)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Redige o caminhamento perimétrico completo com coordenadas E/N, azimutes, distâncias e confrontantes.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t)
        hlay.addWidget(s)
        main.addWidget(hdr)

        grp = QGroupBox("Cabeçalho do Memorial")
        form = QFormLayout(grp)
        self.edt_imovel = QLineEdit("Imóvel Rural Georreferenciado")
        form.addRow("Imóvel:", self.edt_imovel)
        self.edt_prop = QLineEdit("")
        form.addRow("Proprietário:", self.edt_prop)
        self.edt_mun = QLineEdit("Itapeva - SP")
        form.addRow("Município / UF:", self.edt_mun)
        self.edt_mat = QLineEdit("")
        form.addRow("Matrícula / Comarca:", self.edt_mat)
        self.cmb_fmt = QComboBox()
        self.cmb_fmt.addItems(["Word (.docx)", "Rich Text (.rtf)", "Texto UTF-8 (.txt)"])
        form.addRow("Formato:", self.cmb_fmt)
        main.addWidget(grp)

        self.txt_prev = QTextEdit()
        main.addWidget(self.txt_prev, 1)

        footer = QHBoxLayout()
        btn_upd = QPushButton("Atualizar Prévia")
        btn_upd.setObjectName("BtnPrimary")
        btn_upd.clicked.connect(self._preview)
        footer.addWidget(btn_upd)
        btn_exp = QPushButton("Exportar Memorial")
        btn_exp.setObjectName("BtnSuccess")
        btn_exp.clicked.connect(self._export)
        footer.addWidget(btn_exp)
        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)

    def _az_dms(self, p1, p2):
        az = math.degrees(math.atan2(p2.x() - p1.x(), p2.y() - p1.y())) % 360.0
        g = int(az)
        mf = (az - g) * 60.0
        m = int(mf)
        s = (mf - m) * 60.0
        return f"{g:03d}°{m:02d}'{s:04.1f}\""

    def _build_text(self):
        proj = QgsProject.instance()
        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        if not p_vl or p_vl.featureCount() == 0:
            return "Camada PERIMETRO_IMOVEL não encontrada no projeto."
        g = next(p_vl.getFeatures()).geometry()
        poly = g.asMultiPolygon()[0] if g.isMultipart() else g.asPolygon()
        ring = [QgsPointXY(pt.x(), pt.y()) for pt in (poly[0][:-1] if poly else [])]
        if len(ring) < 3:
            return "Polígono inválido em PERIMETRO_IMOVEL."

        v_map = []
        if v_vl:
            nomes = v_vl.fields().names()
            c_cod = next((c for c in ["codigo", "vertice", "nome", "ponto"] if c in nomes), None)
            c_cf = next((c for c in ["confrontante", "obs", "observacao"] if c in nomes), None)
            for f in v_vl.getFeatures():
                if f.hasGeometry():
                    fg = f.geometry()
                    pt = next(iter(fg.asMultiPoint()), None) if fg.isMultipart() else fg.asPoint()
                    if pt:
                        v_map.append((
                            QgsPointXY(pt.x(), pt.y()),
                            str(f[c_cod] or f"P-{f.id()}") if c_cod else f"P-{f.id()}",
                            str(f[c_cf] or "").strip() if c_cf else ""
                        ))

        n = len(ring)
        info = []
        for i, pt in enumerate(ring):
            hit = next((v for v in v_map if pt.distance(v[0]) <= 0.15), None)
            info.append((hit[1] if hit else f"P-{i+1:04d}", hit[2] if hit else ""))

        trechos = []
        for i in range(n):
            j = (i + 1) % n
            p1, p2 = ring[i], ring[j]
            c1, cf1 = info[i]
            c2, _ = info[j]
            cf_txt = cf1 if cf1 else "confrontante não informado"
            trechos.append(
                f"deste segue confrontando com {cf_txt}, com azimute plano de {self._az_dms(p1, p2)} "
                f"e distância de {p1.distance(p2):.2f} m até o vértice {c2}, de coordenadas "
                f"E = {p2.x():.3f} m e N = {p2.y():.3f} m"
            )

        c0 = info[0][0]
        p0 = ring[0]
        cab = [
            "MEMORIAL DESCRITIVO",
            f"Imóvel: {self.edt_imovel.text().strip()}",
            f"Proprietário: {self.edt_prop.text().strip() or '-'}",
            f"Município/UF: {self.edt_mun.text().strip() or '-'}",
            f"Matrícula/Comarca: {self.edt_mat.text().strip() or '-'}",
            f"Sistema de Referência: {proj.crs().authid()} | Área: {g.area()/10000.0:.4f} ha | Perímetro: {g.length():.2f} m",
            ""
        ]
        corpo = (
            f"Inicia-se a descrição deste perímetro no vértice {c0}, de coordenadas "
            f"E = {p0.x():.3f} m e N = {p0.y():.3f} m; "
            + "; ".join(trechos)
            + ", ponto inicial da descrição deste perímetro."
        )
        return "\n".join(cab) + corpo

    def _preview(self):
        self.txt_prev.setPlainText(self._build_text())

    def _write_docx(self, path, text):
        pars = "".join(
            f"<w:p><w:r><w:t xml:space=\"preserve\">{escape(ln)}</w:t></w:r></w:p>"
            for ln in text.splitlines()
        )
        doc_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="http://openxmlformats.org">'
            f"<w:body>{pars}<w:sectPr/></w:body></w:document>"
        )
        ctypes = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://openxmlformats.org">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            "</Types>"
        )
        rels = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://openxmlformats.org">'
            '<Relationship Id="rId1" Type="http://openxmlformats.org" Target="word/document.xml"/>'
            "</Relationships>"
        )
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("[Content_Types].xml", ctypes)
            zf.writestr("_rels/.rels", rels)
            zf.writestr("word/document.xml", doc_xml)

    def _export(self):
        txt = self.txt_prev.toPlainText().strip()
        idx = self.cmb_fmt.currentIndex()
        ext_map = {0: ("memorial_descritivo.docx", "Word (*.docx)"), 1: ("memorial_descritivo.rtf", "RTF (*.rtf)"), 2: ("memorial_descritivo.txt", "Texto (*.txt)")}
        padrao, filtro = ext_map[idx]
        arq, _ = QFileDialog.getSaveFileName(self, "Salvar Memorial Descritivo", padrao, filtro)
        if not arq:
            return
        if idx == 0:
            self._write_docx(arq, txt)
        elif idx == 1:
            esc = "".join(f"\\u{ord(ch)}?" if ord(ch) > 127 else ch for ch in txt.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").replace("\n", "\\par\n"))
            with open(arq, "w", encoding="ascii") as fp:
                fp.write("{\\rtf1\\ansi\\deff0 " + esc + "}")
        else:
            with open(arq, "w", encoding="utf-8") as fp:
                fp.write(txt)
        self.iface.messageBar().pushMessage("GeoWork 6.2", f"Memorial exportado em: {os.path.basename(arq)}", level=Qgis.Success, duration=5)