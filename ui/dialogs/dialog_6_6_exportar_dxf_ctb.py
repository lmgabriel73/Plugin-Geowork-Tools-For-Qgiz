import os
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel,
    QCheckBox, QPushButton, QFrame, QFileDialog
)
from qgis.core import Qgis, QgsProject
from ..styles.theme import DARK_SLATE_QSS

class DialogExportarDXFCTB(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("6.6 Exportar CAD (.DXF) Padronizado por Layers e Cores CTB")
        self.setMinimumSize(650, 360)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)
        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("6.6 EXPORTAR CAD (.DXF) PADRONIZADO POR LAYERS E CORES ACI/CTB")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Grava DXF R12 com layers separados (GW_PERIMETRO, GW_LIMITE_LA, GW_LIMITE_LN, GW_VERTICES e GW_TEXTOS).")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t)
        hlay.addWidget(s)
        main.addWidget(hdr)

        grp = QGroupBox("Layers Incluídos no DXF")
        glay = QVBoxLayout(grp)
        self.chk_p = QCheckBox("GW_PERIMETRO (Cor ACI 1 - Vermelho)")
        self.chk_p.setChecked(True)
        self.chk_l = QCheckBox("GW_LIMITE_LA / GW_LIMITE_LN (ACI 2 Amarelo / ACI 4 Ciano)")
        self.chk_l.setChecked(True)
        self.chk_v = QCheckBox("GW_VERTICES + GW_TEXTOS (Cor ACI 3 - Verde)")
        self.chk_v.setChecked(True)
        glay.addWidget(self.chk_p)
        glay.addWidget(self.chk_l)
        glay.addWidget(self.chk_v)
        main.addWidget(grp)

        footer = QHBoxLayout()
        btn_ok = QPushButton("Exportar DXF Padronizado")
        btn_ok.setObjectName("BtnSuccess")
        btn_ok.clicked.connect(self._export)
        footer.addWidget(btn_ok)
        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)

    def _dxf_line(self, layer, color, p1, p2):
        return f"0\nLINE\n8\n{layer}\n62\n{color}\n10\n{p1.x():.3f}\n20\n{p1.y():.3f}\n30\n0.0\n11\n{p2.x():.3f}\n21\n{p2.y():.3f}\n31\n0.0\n"

    def _export(self):
        proj = QgsProject.instance()
        ents = []
        if self.chk_p.isChecked():
            p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
            if p_vl:
                for f in p_vl.getFeatures():
                    if not f.hasGeometry():
                        continue
                    g = f.geometry()
                    poly = g.asMultiPolygon()[0] if g.isMultipart() else g.asPolygon()
                    if poly and len(poly[0]) >= 2:
                        pts = poly[0]
                        for i in range(len(pts) - 1):
                            ents.append(self._dxf_line("GW_PERIMETRO", 1, pts[i], pts[i + 1]))
        if self.chk_l.isChecked():
            l_vl = next(iter(proj.mapLayersByName("LIMITES_IMOVEL")), None)
            if l_vl:
                nomes = l_vl.fields().names()
                for f in l_vl.getFeatures():
                    if not f.hasGeometry():
                        continue
                    g = f.geometry()
                    pts = g.asMultiPolyline()[0] if g.isMultipart() else g.asPolyline()
                    cls = str(f["classe"] or "LA") if "classe" in nomes else "LA"
                    lay, cor = ("GW_LIMITE_LN", 4) if cls == "LN" else ("GW_LIMITE_LA", 2)
                    for i in range(len(pts) - 1):
                        ents.append(self._dxf_line(lay, cor, pts[i], pts[i + 1]))
        if self.chk_v.isChecked():
            v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
            if v_vl:
                nomes = v_vl.fields().names()
                c_cod = next((c for c in ["codigo", "vertice", "nome", "ponto"] if c in nomes), None)
                for f in v_vl.getFeatures():
                    if not f.hasGeometry():
                        continue
                    g = f.geometry()
                    pt = next(iter(g.asMultiPoint()), None) if g.isMultipart() else g.asPoint()
                    if pt:
                        cod = str(f[c_cod] or f"V-{f.id()}") if c_cod else f"V-{f.id()}"
                        ents.append(f"0\nPOINT\n8\nGW_VERTICES\n62\n3\n10\n{pt.x():.3f}\n20\n{pt.y():.3f}\n30\n0.0\n")
                        ents.append(f"0\nTEXT\n8\nGW_TEXTOS\n62\n3\n10\n{pt.x() + 0.5:.3f}\n20\n{pt.y() + 0.5:.3f}\n30\n0.0\n40\n1.5\n1\n{cod}\n")
        if not ents:
            self.iface.messageBar().pushMessage("GeoWork 6.6", "Nenhuma geometria encontrada para gerar o DXF.", level=Qgis.Warning, duration=4)
            return
        arq, _ = QFileDialog.getSaveFileName(self, "Salvar DXF Padronizado", "planta_geowork_ctb.dxf", "DXF (*.dxf)")
        if not arq:
            return
        dxf = "0\nSECTION\n2\nENTITIES\n" + "".join(ents) + "0\nENDSEC\n0\nEOF\n"
        with open(arq, "w", encoding="latin-1", errors="replace") as fp:
            fp.write(dxf)
        self.iface.messageBar().pushMessage("GeoWork 6.6", f"DXF salvo em: {os.path.basename(arq)} ({len(ents)} entidades)!", level=Qgis.Success, duration=5)