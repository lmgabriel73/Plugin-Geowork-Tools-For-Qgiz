import csv
import os
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox,
    QLabel, QComboBox, QPushButton, QFrame, QFileDialog
)
from qgis.core import (
    Qgis, QgsProject, QgsVectorFileWriter,
    QgsCoordinateReferenceSystem, QgsCoordinateTransform
)
from ..styles.theme import DARK_SLATE_QSS

class DialogExportarGeoJSONTxtCsv(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("6.5 Exportar GeoJSON / Listagem TXT-CSV")
        self.setMinimumSize(620, 340)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)
        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("6.5 EXPORTAR GEOJSON / LISTAGEM DE COORDENADAS TXT-CSV")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Exporta qualquer camada vetorial do projeto para GeoJSON (EPSG:4326) ou listagem tabular de vértices.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t)
        hlay.addWidget(s)
        main.addWidget(hdr)

        grp = QGroupBox("Configuração")
        form = QFormLayout(grp)
        self.cmb_lyr = QComboBox()
        for lyr in QgsProject.instance().mapLayers().values():
            if hasattr(lyr, "geometryType"):
                self.cmb_lyr.addItem(lyr.name(), lyr.id())
        form.addRow("Camada:", self.cmb_lyr)
        self.cmb_fmt = QComboBox()
        self.cmb_fmt.addItems(["GeoJSON (.geojson - WGS84)", "Listagem CSV (.csv)", "Listagem TXT (.txt)"])
        form.addRow("Formato:", self.cmb_fmt)
        main.addWidget(grp)

        footer = QHBoxLayout()
        btn_ok = QPushButton("Exportar Arquivo")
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
        lyr = proj.mapLayer(self.cmb_lyr.currentData())
        if not lyr:
            return
        idx = self.cmb_fmt.currentIndex()
        opts_map = {
            0: (f"{lyr.name().lower()}.geojson", "GeoJSON (*.geojson)"),
            1: (f"{lyr.name().lower()}.csv", "CSV (*.csv)"),
            2: (f"{lyr.name().lower()}.txt", "Texto (*.txt)")
        }
        padrao, filtro = opts_map[idx]
        arq, _ = QFileDialog.getSaveFileName(self, "Exportar Dados", padrao, filtro)
        if not arq:
            return
        if idx == 0:
            opts = QgsVectorFileWriter.SaveVectorOptions()
            opts.driverName = "GeoJSON"
            opts.fileEncoding = "UTF-8"
            opts.ct = QgsCoordinateTransform(lyr.crs(), QgsCoordinateReferenceSystem("EPSG:4326"), proj)
            QgsVectorFileWriter.writeAsVectorFormatV3(lyr, arq, proj.transformContext(), opts)
        else:
            sep = ";" if idx == 1 else "\t"
            with open(arq, "w", newline="", encoding="utf-8-sig") as fp:
                wr = csv.writer(fp, delimiter=sep)
                wr.writerow(["id", "x", "y"] + lyr.fields().names())
                for f in lyr.getFeatures():
                    g = f.geometry() if (f.hasGeometry() and not f.geometry().isEmpty()) else None
                    pt = ((next(iter(g.asMultiPoint()), None) if g.isMultipart() else g.asPoint()) if (g and g.type() == 0) else (g.centroid().asPoint() if g else None))
                    wr.writerow([f.id(), f"{pt.x():.3f}" if pt else "", f"{pt.y():.3f}" if pt else ""] + [f[c] for c in lyr.fields().names()])
        self.iface.messageBar().pushMessage("GeoWork 6.5", f"Exportado em: {os.path.basename(arq)}", level=Qgis.Success, duration=5)