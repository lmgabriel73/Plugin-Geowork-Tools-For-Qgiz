from qgis.PyQt.QtGui import QColor, QFont
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox,
    QLabel, QDoubleSpinBox, QPushButton, QFrame
)
from qgis.core import (
    Qgis, QgsProject, QgsLayoutItemMap, QgsLayoutItemLabel,
    QgsLayoutPoint, QgsLayoutSize, QgsUnitTypes
)
from ..styles.theme import DARK_SLATE_QSS

LAYOUT_NAME = "PRANCHA_ABNT_INCRA"

class DialogPlantaSituacao(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("5.3 Inserir Planta de Situação / Localização")
        self.setMinimumSize(620, 340)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)
        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("5.3 INSERIR PLANTA DE SITUAÇÃO / LOCALIZAÇÃO")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Adiciona um mapa de contexto ampliado na coluna lateral direita da prancha.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t)
        hlay.addWidget(s)
        main.addWidget(hdr)

        grp = QGroupBox("Escala de Contexto")
        form = QFormLayout(grp)
        self.spn_mult = QDoubleSpinBox()
        self.spn_mult.setRange(3.0, 50.0)
        self.spn_mult.setValue(10.0)
        self.spn_mult.setSingleStep(1.0)
        form.addRow("Fator de ampliação sobre o perímetro:", self.spn_mult)
        main.addWidget(grp)

        footer = QHBoxLayout()
        btn_ok = QPushButton("Inserir Planta de Situação")
        btn_ok.setObjectName("BtnSuccess")
        btn_ok.clicked.connect(self._insert)
        footer.addWidget(btn_ok)
        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)

    def _insert(self):
        proj = QgsProject.instance()
        layout = proj.layoutManager().layoutByName(LAYOUT_NAME)
        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        if not layout or not p_vl:
            self.iface.messageBar().pushMessage("GeoWork 5.3", "Crie a prancha na 5.1 e tenha PERIMETRO_IMOVEL no projeto.", level=Qgis.Warning, duration=4)
            return
        for item_id in ("MAPA_SITUACAO", "TITULO_SITUACAO"):
            old = layout.itemById(item_id)
            if old:
                layout.removeLayoutItem(old)
        page = layout.pageCollection().pages()[0]
        pw, ph = page.pageSize().width(), page.pageSize().height()
        col_w = min(178.0, (pw - 35.0) * 0.28)
        sx = pw - 10.0 - col_w
        sy = 16.0
        sh = min(55.0, max(26.0, (ph - 70.0) * 0.24))

        tit = QgsLayoutItemLabel(layout)
        tit.setText("PLANTA DE SITUAÇÃO / LOCALIZAÇÃO (S/ ESCALA)")
        tit.setFont(QFont("Arial", 7, QFont.Bold))
        tit.setFontColor(QColor("#0F172A"))
        tit.attemptMove(QgsLayoutPoint(sx, sy - 4.5, QgsUnitTypes.LayoutMillimeters))
        tit.attemptResize(QgsLayoutSize(col_w, 4.5, QgsUnitTypes.LayoutMillimeters))
        tit.setId("TITULO_SITUACAO")
        layout.addLayoutItem(tit)

        mapa = QgsLayoutItemMap(layout)
        mapa.attemptMove(QgsLayoutPoint(sx, sy, QgsUnitTypes.LayoutMillimeters))
        mapa.attemptResize(QgsLayoutSize(col_w, sh, QgsUnitTypes.LayoutMillimeters))
        mapa.setFrameEnabled(True)
        mapa.setFrameStrokeColor(QColor("#0F172A"))
        ext = p_vl.extent()
        ext.scale(self.spn_mult.value())
        mapa.zoomToExtent(ext)
        mapa.setId("MAPA_SITUACAO")
        layout.addLayoutItem(mapa)

        layout.refresh()
        self.iface.messageBar().pushMessage("GeoWork 5.3", "Planta de Situação inserida na prancha!", level=Qgis.Success, duration=4)