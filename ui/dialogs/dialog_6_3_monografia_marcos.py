import os
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel,
    QCheckBox, QPushButton, QFrame, QFileDialog
)
from qgis.core import (
    Qgis, QgsProject, QgsCoordinateReferenceSystem, QgsCoordinateTransform
)
from ..styles.theme import DARK_SLATE_QSS

class DialogMonografiaMarcos(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("6.3 Gerar Monografia de Marcos (M / P / N)")
        self.setMinimumSize(640, 350)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)
        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("6.3 GERAR MONOGRAFIA DE MARCOS (TIPOS M / P / N)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Gera fichas HTML imprimíveis com coordenadas UTM e geográficas SIRGAS 2000 para cada vértice selecionado.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t)
        hlay.addWidget(s)
        main.addWidget(hdr)

        grp = QGroupBox("Tipos de Vértices Incluídos")
        glay = QVBoxLayout(grp)
        self.chk_m = QCheckBox("Marcos materializados (M)")
        self.chk_m.setChecked(True)
        self.chk_p = QCheckBox("Pontos não materializados (P)")
        self.chk_p.setChecked(True)
        self.chk_n = QCheckBox("Vértices virtuais / naturais (N / V)")
        self.chk_n.setChecked(False)
        glay.addWidget(self.chk_m)
        glay.addWidget(self.chk_p)
        glay.addWidget(self.chk_n)
        main.addWidget(grp)

        footer = QHBoxLayout()
        btn_ok = QPushButton("Exportar Monografia (.html)")
        btn_ok.setObjectName("BtnSuccess")
        btn_ok.clicked.connect(self._export)
        footer.addWidget(btn_ok)
        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)

    def _match_type(self, cod):
        u = cod.upper()
        if "-M-" in u or u.startswith("M"):
            return self.chk_m.isChecked()
        if "-P-" in u or u.startswith("P"):
            return self.chk_p.isChecked()
        return self.chk_n.isChecked()

    def _export(self):
        proj = QgsProject.instance()
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        if not v_vl or v_vl.featureCount() == 0:
            self.iface.messageBar().pushMessage("GeoWork 6.3", "Camada VERTICES_IMOVEL ausente ou vazia.", level=Qgis.Warning, duration=4)
            return
        arq, _ = QFileDialog.getSaveFileName(self, "Salvar Monografia de Marcos", "monografia_marcos.html", "HTML (*.html)")
        if not arq:
            return
        nomes = v_vl.fields().names()
        c_cod = next((c for c in ["codigo", "vertice", "nome", "ponto"] if c in nomes), None)
        c_cf = next((c for c in ["confrontante", "obs", "observacao"] if c in nomes), None)
        ct = QgsCoordinateTransform(proj.crs(), QgsCoordinateReferenceSystem("EPSG:4674"), proj)

        cards = []
        for f in v_vl.getFeatures():
            if not f.hasGeometry():
                continue
            cod = str(f[c_cod] or f"P-{f.id()}") if c_cod else f"P-{f.id()}"
            if not self._match_type(cod):
                continue
            g = f.geometry()
            pt = next(iter(g.asMultiPoint()), None) if g.isMultipart() else g.asPoint()
            if not pt:
                continue
            ll = ct.transform(pt)
            cf = str(f[c_cf] or "-") if c_cf else "-"
            cards.append(
                f"<div style='border:1px solid #1e293b;padding:12px;margin-bottom:14px;page-break-inside:avoid;'>"
                f"<h3 style='margin:0 0 6px 0;'>VÉRTICE / MARCO: {cod}</h3>"
                f"<p style='margin:2px 0;'><b>SRC Plano ({proj.crs().authid()}):</b> E = {pt.x():.3f} m | N = {pt.y():.3f} m</p>"
                f"<p style='margin:2px 0;'><b>SIRGAS 2000 (EPSG:4674):</b> Lon = {ll.x():.7f}° | Lat = {ll.y():.7f}°</p>"
                f"<p style='margin:2px 0;'><b>Limite / Confrontante:</b> {cf}</p>"
                f"</div>"
            )
        html = f"<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'><title>Monografia de Marcos</title></head><body style='font-family:Arial,sans-serif;'><h2>MONOGRAFIA DE MARCOS (M / P / N)</h2>{''.join(cards) or '<p>Nenhum vértice nos filtros selecionados.</p>'}</body></html>"
        with open(arq, "w", encoding="utf-8") as fp:
            fp.write(html)
        self.iface.messageBar().pushMessage("GeoWork 6.3", f"{len(cards)} ficha(s) salva(s) em {os.path.basename(arq)}!", level=Qgis.Success, duration=5)