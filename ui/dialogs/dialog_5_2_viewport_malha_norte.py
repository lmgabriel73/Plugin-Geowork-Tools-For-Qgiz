import math
from qgis.PyQt.QtGui import QColor, QFont
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox,
    QLabel, QDoubleSpinBox, QCheckBox, QPushButton, QFrame
)
from qgis.core import (
    Qgis, QgsProject, QgsLayoutItemMap, QgsLayoutItemMapGrid,
    QgsLayoutItemLabel, QgsLayoutPoint, QgsLayoutSize, QgsUnitTypes,
    QgsCoordinateReferenceSystem, QgsCoordinateTransform
)
from ..styles.theme import DARK_SLATE_QSS

LAYOUT_NAME = "PRANCHA_ABNT_INCRA"

class DialogViewportMalhaNorte(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("5.2 Viewport (Auto-Fit Escala), Malha UTM e Norte (Conv. Meridiana)")
        self.setMinimumSize(680, 400)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)
        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("5.2 VIEWPORT (AUTO-FIT ESCALA), MALHA UTM E NORTE (CONVERGÊNCIA MERIDIANA)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Enquadra PERIMETRO_IMOVEL em escala comercial redonda, ativa grade UTM e calcula a convergência meridiana.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t)
        hlay.addWidget(s)
        main.addWidget(hdr)

        grp = QGroupBox("Parâmetros da Viewport Principal")
        form = QFormLayout(grp)
        self.spn_folga = QDoubleSpinBox()
        self.spn_folga.setRange(1.05, 2.0)
        self.spn_folga.setValue(1.25)
        self.spn_folga.setSingleStep(0.05)
        form.addRow("Fator de folga do enquadramento:", self.spn_folga)

        self.spn_grid = QDoubleSpinBox()
        self.spn_grid.setRange(0.0, 50000.0)
        self.spn_grid.setValue(0.0)
        self.spn_grid.setDecimals(0)
        form.addRow("Intervalo da malha UTM (m, 0 = auto):", self.spn_grid)

        self.chk_norte = QCheckBox("Inserir indicador de Norte + Convergência Meridiana")
        self.chk_norte.setChecked(True)
        form.addRow("", self.chk_norte)
        main.addWidget(grp)

        self.lbl_conv = QLabel("Convergência meridiana: aguardando execução")
        self.lbl_conv.setStyleSheet("font-size: 12px; color: #10B981; font-weight: bold;")
        main.addWidget(self.lbl_conv)

        footer = QHBoxLayout()
        btn_ok = QPushButton("Aplicar Viewport, Malha UTM e Norte")
        btn_ok.setObjectName("BtnSuccess")
        btn_ok.clicked.connect(self._apply)
        footer.addWidget(btn_ok)
        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)

    def _round_scale(self, raw):
        padroes = [100, 200, 250, 500, 750, 1000, 1250, 1500, 2000, 2500, 3000, 4000, 5000, 7500, 10000, 15000, 20000, 25000, 50000]
        return float(next((s for s in padroes if s >= raw), math.ceil(raw / 10000.0) * 10000.0))

    def _calc_conv(self, proj, pt_proj):
        ct = QgsCoordinateTransform(proj.crs(), QgsCoordinateReferenceSystem("EPSG:4674"), proj)
        pt_ll = ct.transform(pt_proj)
        lon, lat = pt_ll.x(), pt_ll.y()
        fuso = int(math.floor((lon + 180.0) / 6.0)) + 1
        mc = -183.0 + 6.0 * fuso
        return (lon - mc) * math.sin(math.radians(lat)), mc, fuso

    def _apply(self):
        proj = QgsProject.instance()
        layout = proj.layoutManager().layoutByName(LAYOUT_NAME)
        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        if not layout or not p_vl or p_vl.featureCount() == 0:
            self.iface.messageBar().pushMessage("GeoWork 5.2", "Crie a prancha na 5.1 e tenha PERIMETRO_IMOVEL no projeto.", level=Qgis.Warning, duration=4)
            return
        for item_id in ("MAPA_PRINCIPAL", "NORTE_CONV"):
            old = layout.itemById(item_id)
            if old:
                layout.removeLayoutItem(old)
        page = layout.pageCollection().pages()[0]
        pw, ph = page.pageSize().width(), page.pageSize().height()
        mx, my = 31.0, 16.0
        mw = (pw - 35.0) * 0.68
        mh = ph - 34.0
        mapa = QgsLayoutItemMap(layout)
        mapa.attemptMove(QgsLayoutPoint(mx, my, QgsUnitTypes.LayoutMillimeters))
        mapa.attemptResize(QgsLayoutSize(mw, mh, QgsUnitTypes.LayoutMillimeters))
        mapa.setFrameEnabled(True)
        mapa.setFrameStrokeColor(QColor("#0F172A"))
        mapa.setId("MAPA_PRINCIPAL")
        ext = p_vl.extent()
        ext.scale(self.spn_folga.value())
        mapa.zoomToExtent(ext)
        escala = self._round_scale(mapa.scale())
        mapa.setScale(escala)
        step = self.spn_grid.value()
        if step <= 0:
            raw_step = max(ext.width(), ext.height()) / 5.0
            base = 10 ** math.floor(math.log10(max(raw_step, 1.0)))
            step = math.ceil(raw_step / base) * base
        grid = QgsLayoutItemMapGrid("MALHA_UTM", mapa)
        grid.setEnabled(True)
        grid.setStyle(QgsLayoutItemMapGrid.Cross)
        grid.setCrossLength(2.0)
        grid.setIntervalX(step)
        grid.setIntervalY(step)
        grid.setAnnotationEnabled(True)
        grid.setAnnotationPrecision(0)
        grid.setFrameStyle(QgsLayoutItemMapGrid.Zebra)
        grid.setFrameWidth(1.5)
        mapa.grids().addGrid(grid)
        layout.addLayoutItem(mapa)
        conv, mc, fuso = self._calc_conv(proj, ext.center())
        self.lbl_conv.setText(f"Escala 1:{int(escala)} | Malha: {step:.0f} m | Conv. Meridiana: {conv:+.4f}° (Fuso {fuso}S, MC {mc:.0f}°)")
        if self.chk_norte.isChecked():
            norte = QgsLayoutItemLabel(layout)
            norte.setText(f"▲\nN\nγ = {conv:+.4f}°\nMC {mc:.0f}°")
            norte.setFont(QFont("Arial", 8, QFont.Bold))
            norte.setFontColor(QColor("#0F172A"))
            norte.setBackgroundEnabled(True)
            norte.setBackgroundColor(QColor(255, 255, 255, 220))
            norte.setFrameEnabled(True)
            norte.attemptMove(QgsLayoutPoint(mx + mw - 30.0, my + 4.0, QgsUnitTypes.LayoutMillimeters))
            norte.attemptResize(QgsLayoutSize(26.0, 22.0, QgsUnitTypes.LayoutMillimeters))
            norte.setId("NORTE_CONV")
            layout.addLayoutItem(norte)
        layout.refresh()
        self.iface.messageBar().pushMessage("GeoWork 5.2", f"Viewport 1:{int(escala)} e malha UTM ({step:.0f} m) aplicados!", level=Qgis.Success, duration=4)