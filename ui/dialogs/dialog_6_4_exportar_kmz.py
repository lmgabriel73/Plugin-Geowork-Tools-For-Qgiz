import os
import zipfile
from xml.sax.saxutils import escape
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel,
    QCheckBox, QPushButton, QFrame, QFileDialog
)
from qgis.core import (
    Qgis, QgsProject, QgsCoordinateReferenceSystem, QgsCoordinateTransform
)
from ..styles.theme import DARK_SLATE_QSS

class DialogExportarKMZ(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("6.4 Exportar Google Earth (.KMZ / .KML)")
        self.setMinimumSize(620, 340)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)
        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("6.4 EXPORTAR GOOGLE EARTH (.KMZ / .KML — WGS84)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Reprojeta perímetro, limites e vértices para WGS84 (EPSG:4326) e empacota em KMZ ou KML.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t)
        hlay.addWidget(s)
        main.addWidget(hdr)

        grp = QGroupBox("Camadas Incluídas")
        glay = QVBoxLayout(grp)
        self.chk_p = QCheckBox("PERIMETRO_IMOVEL")
        self.chk_p.setChecked(True)
        self.chk_v = QCheckBox("VERTICES_IMOVEL")
        self.chk_v.setChecked(True)
        glay.addWidget(self.chk_p)
        glay.addWidget(self.chk_v)
        main.addWidget(grp)

        footer = QHBoxLayout()
        btn_ok = QPushButton("Exportar KMZ / KML")
        btn_ok.setObjectName("BtnSuccess")
        btn_ok.clicked.connect(self._export)
        footer.addWidget(btn_ok)
        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)

    def _export(self):
        proj = QgsProject.instance()
        ct = QgsCoordinateTransform(proj.crs(), QgsCoordinateReferenceSystem("EPSG:4326"), proj)
        marks = []
        if self.chk_p.isChecked():
            p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
            if p_vl:
                for f in p_vl.getFeatures():
                    if not f.hasGeometry():
                        continue
                    g = f.geometry()
                    poly = g.asMultiPolygon()[0] if g.isMultipart() else g.asPolygon()
                    if poly:
                        coords = " ".join(f"{ct.transform(pt.x(), pt.y()).x():.7f},{ct.transform(pt.x(), pt.y()).y():.7f},0" for pt in poly[0])
                        marks.append(f"<Placemark><name>Perímetro #{f.id()}</name><Style><LineStyle><color>ff00ffff</color><width>2.5</width></LineStyle><PolyStyle><color>3300ffff</color></PolyStyle></Style><Polygon><outerBoundaryIs><LinearRing><coordinates>{coords}</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>")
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
                        ll = ct.transform(pt.x(), pt.y())
                        nm = escape(str(f[c_cod] or f"V-{f.id()}") if c_cod else f"V-{f.id()}")
                        marks.append(f"<Placemark><name>{nm}</name><Point><coordinates>{ll.x():.7f},{ll.y():.7f},0</coordinates></Point></Placemark>")
        if not marks:
            self.iface.messageBar().pushMessage("GeoWork 6.4", "Nenhuma feição encontrada para exportar.", level=Qgis.Warning, duration=4)
            return
        arq, _ = QFileDialog.getSaveFileName(self, "Salvar Google Earth", "imovel_geowork.kmz", "KMZ (*.kmz);;KML (*.kml)")
        if not arq:
            return
        kml = f'<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://opengis.net"><Document><name>GeoWork Tools</name>{"".join(marks)}</Document></kml>'
        if arq.lower().endswith(".kmz"):
            with zipfile.ZipFile(arq, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("doc.kml", kml.encode("utf-8"))
        else:
            with open(arq, "w", encoding="utf-8") as fp:
                fp.write(kml)
        self.iface.messageBar().pushMessage("GeoWork 6.4", f"Arquivo salvo em: {os.path.basename(arq)}", level=Qgis.Success, duration=5)