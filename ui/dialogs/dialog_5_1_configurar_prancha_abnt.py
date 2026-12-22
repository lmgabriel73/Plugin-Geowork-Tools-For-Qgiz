from qgis.PyQt.QtGui import QColor, QFont
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox,
    QLabel, QComboBox, QLineEdit, QPushButton, QFrame
)
from qgis.core import (
    Qgis, QgsProject, QgsPrintLayout, QgsLayoutItemShape,
    QgsLayoutItemLabel, QgsLayoutPoint, QgsLayoutSize,
    QgsUnitTypes, QgsFillSymbol
)
from ..styles.theme import DARK_SLATE_QSS

LAYOUT_NAME = "PRANCHA_ABNT_INCRA"

class DialogConfigurarPranchaABNT(QDialog):
    FORMATOS = {
        "A0 (1189 x 841 mm)": (1189.0, 841.0),
        "A1 (841 x 594 mm)": (841.0, 594.0),
        "A2 (594 x 420 mm)": (594.0, 420.0),
        "A3 (420 x 297 mm)": (420.0, 297.0),
        "A4 (297 x 210 mm)": (297.0, 210.0)
    }

    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("5.1 Configurar Prancha ABNT (A0 a A4), Margens e Carimbo")
        self.setMinimumSize(680, 460)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)
        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("5.1 CONFIGURAR PRANCHA ABNT (A0 A A4), MARGENS E CARIMBO")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Margem esquerda de 25 mm e demais margens de 10 mm, com carimbo no canto inferior direito.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t)
        hlay.addWidget(s)
        main.addWidget(hdr)

        grp = QGroupBox("Folha e Dados do Carimbo")
        form = QFormLayout(grp)
        self.cmb_fmt = QComboBox()
        self.cmb_fmt.addItems(list(self.FORMATOS.keys()))
        self.cmb_fmt.setCurrentIndex(1)
        form.addRow("Formato ABNT:", self.cmb_fmt)

        self.cmb_ori = QComboBox()
        self.cmb_ori.addItems(["Paisagem", "Retrato"])
        form.addRow("Orientação:", self.cmb_ori)

        self.edt_imovel = QLineEdit("Imóvel Rural Georreferenciado")
        form.addRow("Imóvel / Denominação:", self.edt_imovel)

        self.edt_prop = QLineEdit("")
        self.edt_prop.setPlaceholderText("Nome do proprietário / CPF ou CNPJ")
        form.addRow("Proprietário:", self.edt_prop)

        self.edt_mun = QLineEdit("Itapeva - SP")
        form.addRow("Município / UF:", self.edt_mun)

        self.edt_mat = QLineEdit("")
        self.edt_mat.setPlaceholderText("Matrícula / CNS / Código SNCR")
        form.addRow("Matrícula / CNS / SNCR:", self.edt_mat)

        self.edt_rt = QLineEdit("")
        self.edt_rt.setPlaceholderText("Nome, credenciamento INCRA e ART/TRT")
        form.addRow("Responsável Técnico:", self.edt_rt)
        main.addWidget(grp)

        footer = QHBoxLayout()
        btn_ok = QPushButton("Criar / Atualizar Prancha e Abrir Designer")
        btn_ok.setObjectName("BtnSuccess")
        btn_ok.clicked.connect(self._create_layout)
        footer.addWidget(btn_ok)
        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)

    def _create_layout(self):
        proj = QgsProject.instance()
        mgr = proj.layoutManager()
        old = mgr.layoutByName(LAYOUT_NAME)
        if old:
            mgr.removeLayout(old)

        layout = QgsPrintLayout(proj)
        layout.initializeDefaults()
        layout.setName(LAYOUT_NAME)

        w, h = self.FORMATOS[self.cmb_fmt.currentText()]
        if self.cmb_ori.currentIndex() == 1:
            w, h = h, w
        page = layout.pageCollection().pages()[0]
        page.setPageSize(QgsLayoutSize(w, h, QgsUnitTypes.LayoutMillimeters))

        m_esq, m_out = 25.0, 10.0
        borda = QgsLayoutItemShape(layout)
        borda.setShapeType(QgsLayoutItemShape.Rectangle)
        borda.attemptMove(QgsLayoutPoint(m_esq, m_out, QgsUnitTypes.LayoutMillimeters))
        borda.attemptResize(QgsLayoutSize(w - m_esq - m_out, h - 2 * m_out, QgsUnitTypes.LayoutMillimeters))
        borda.setSymbol(QgsFillSymbol.createSimple({
            "color": "255,255,255,0",
            "outline_color": "#0F172A",
            "outline_width": "0.7"
        }))
        borda.setId("MOLDURA_ABNT")
        layout.addLayoutItem(borda)

        cw = min(178.0, (w - m_esq - m_out) * 0.48)
        ch = 44.0
        cx = w - m_out - cw
        cy = h - m_out - ch

        caixa = QgsLayoutItemShape(layout)
        caixa.setShapeType(QgsLayoutItemShape.Rectangle)
        caixa.attemptMove(QgsLayoutPoint(cx, cy, QgsUnitTypes.LayoutMillimeters))
        caixa.attemptResize(QgsLayoutSize(cw, ch, QgsUnitTypes.LayoutMillimeters))
        caixa.setSymbol(QgsFillSymbol.createSimple({
            "color": "#FFFFFF",
            "outline_color": "#0F172A",
            "outline_width": "0.5"
        }))
        caixa.setId("CARIMBO_BORDA")
        layout.addLayoutItem(caixa)

        linhas = [
            f"IMÓVEL: {self.edt_imovel.text().strip()}",
            f"PROPRIETÁRIO: {self.edt_prop.text().strip() or '-'}",
            f"MUNICÍPIO/UF: {self.edt_mun.text().strip() or '-'}",
            f"MATRÍCULA / CNS / SNCR: {self.edt_mat.text().strip() or '-'}",
            f"RESP. TÉCNICO: {self.edt_rt.text().strip() or '-'}",
            f"SRC: {proj.crs().authid()}  |  FOLHA: {self.cmb_fmt.currentText().split(' ')[0]}"
        ]
        lbl = QgsLayoutItemLabel(layout)
        lbl.setText("\n".join(linhas))
        lbl.setFont(QFont("Arial", 8))
        lbl.setFontColor(QColor("#0F172A"))
        lbl.setMargin(2.5)
        lbl.attemptMove(QgsLayoutPoint(cx, cy, QgsUnitTypes.LayoutMillimeters))
        lbl.attemptResize(QgsLayoutSize(cw, ch, QgsUnitTypes.LayoutMillimeters))
        lbl.setId("CARIMBO_TEXTO")
        layout.addLayoutItem(lbl)

        mgr.addLayout(layout)
        self.iface.openLayoutDesigner(layout)
        self.iface.messageBar().pushMessage("GeoWork 5.1", f"Prancha {LAYOUT_NAME} ({w:.0f}x{h:.0f} mm) criada!", level=Qgis.Success, duration=4)