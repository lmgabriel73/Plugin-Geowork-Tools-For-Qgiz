from qgis.PyQt.QtGui import QColor, QFont
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel,
    QTextEdit, QPushButton, QFrame, QFileDialog
)
from qgis.core import (
    Qgis, QgsProject, QgsLayoutExporter, QgsLayoutItemLabel,
    QgsLayoutPoint, QgsLayoutSize, QgsUnitTypes
)
from ..styles.theme import DARK_SLATE_QSS

LAYOUT_NAME = "PRANCHA_ABNT_INCRA"

class DialogNotasExportarPDF(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("5.6 Notas Técnicas Automáticas e Exportar Prancha (PDF)")
        self.setMinimumSize(700, 440)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()

    def _default_notes(self):
        proj = QgsProject.instance()
        crs_txt = proj.crs().description() or proj.crs().authid()
        area_ha, perim_m = 0.0, 0.0
        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        if p_vl and p_vl.featureCount() > 0:
            g = next(p_vl.getFeatures()).geometry()
            area_ha, perim_m = g.area() / 10000.0, g.length()
        return (
            "NOTAS TÉCNICAS:\n"
            f"1. Sistema de Referência: {proj.crs().authid()} ({crs_txt}).\n"
            f"2. Área calculada no plano de projeção: {area_ha:.4f} ha  |  Perímetro: {perim_m:.2f} m.\n"
            "3. Levantamento conforme a Norma Técnica para Georreferenciamento de Imóveis Rurais (INCRA)."
        )

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)
        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("5.6 NOTAS TÉCNICAS AUTOMÁTICAS E EXPORTAÇÃO DE PRANCHA (PDF)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Insere as notas técnicas no rodapé esquerdo da folha e exporta o layout em PDF (300 DPI).")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t)
        hlay.addWidget(s)
        main.addWidget(hdr)

        grp = QGroupBox("Texto das Notas Técnicas")
        glay = QVBoxLayout(grp)
        self.txt_notas = QTextEdit()
        self.txt_notas.setPlainText(self._default_notes())
        glay.addWidget(self.txt_notas)
        main.addWidget(grp, 1)

        footer = QHBoxLayout()
        btn_ins = QPushButton("Inserir Notas na Prancha")
        btn_ins.setObjectName("BtnPrimary")
        btn_ins.clicked.connect(self._insert_notes)
        footer.addWidget(btn_ins)

        btn_pdf = QPushButton("Exportar Prancha em PDF")
        btn_pdf.setObjectName("BtnSuccess")
        btn_pdf.clicked.connect(self._export_pdf)
        footer.addWidget(btn_pdf)
        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)

    def _insert_notes(self):
        proj = QgsProject.instance()
        layout = proj.layoutManager().layoutByName(LAYOUT_NAME)
        if not layout:
            self.iface.messageBar().pushMessage("GeoWork 5.6", "Crie a prancha antes na ferramenta 5.1.", level=Qgis.Warning, duration=4)
            return None
        old = layout.itemById("NOTAS_TECNICAS")
        if old:
            layout.removeLayoutItem(old)
        pg = layout.pageCollection().pages()[0].pageSize()
        pw, ph = pg.width(), pg.height()
        nw = min(185.0, (pw - 35.0) * 0.68)
        lbl = QgsLayoutItemLabel(layout)
        lbl.setText(self.txt_notas.toPlainText().strip())
        lbl.setFont(QFont("Arial", 7))
        lbl.setFontColor(QColor("#0F172A"))
        lbl.setBackgroundEnabled(True)
        lbl.setBackgroundColor(QColor(255, 255, 255, 235))
        lbl.setFrameEnabled(True)
        lbl.setMargin(2.0)
        lbl.attemptMove(QgsLayoutPoint(31.0, ph - 32.0, QgsUnitTypes.LayoutMillimeters))
        lbl.attemptResize(QgsLayoutSize(nw, 18.0, QgsUnitTypes.LayoutMillimeters))
        lbl.setId("NOTAS_TECNICAS")
        layout.addLayoutItem(lbl)
        layout.refresh()
        self.iface.messageBar().pushMessage("GeoWork 5.6", "Notas técnicas inseridas na prancha!", level=Qgis.Success, duration=3)
        return layout

    def _export_pdf(self):
        layout = self._insert_notes()
        if not layout:
            return
        arq, _ = QFileDialog.getSaveFileName(self, "Exportar Prancha ABNT (PDF)", "prancha_abnt_incra.pdf", "PDF (*.pdf)")
        if not arq:
            return
        exp = QgsLayoutExporter(layout)
        opts = QgsLayoutExporter.PdfExportSettings()
        opts.dpi = 300
        res = exp.exportToPdf(arq, opts)
        if res == QgsLayoutExporter.Success:
            self.iface.messageBar().pushMessage("GeoWork 5.6", f"PDF exportado em: {arq}", level=Qgis.Success, duration=5)
        else:
            self.iface.messageBar().pushMessage("GeoWork 5.6", f"Falha ao exportar PDF (código {res}).", level=Qgis.Warning, duration=5)