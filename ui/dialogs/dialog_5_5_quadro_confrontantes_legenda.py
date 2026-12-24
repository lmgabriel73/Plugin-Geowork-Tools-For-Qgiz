from qgis.PyQt.QtGui import QColor, QFont
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel,
    QCheckBox, QPushButton, QFrame
)
from qgis.core import (
    Qgis, QgsProject, QgsLayoutItemLabel, QgsLayoutItemLegend,
    QgsLayoutPoint, QgsLayoutSize, QgsUnitTypes
)
from ..styles.theme import DARK_SLATE_QSS

LAYOUT_NAME = "PRANCHA_ABNT_INCRA"

class DialogQuadroConfrontantesLegenda(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("5.5 Gerar Quadro de Confrontantes e Legenda Filtrada")
        self.setMinimumSize(640, 350)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)
        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("5.5 QUADRO DE CONFRONTANTES E LEGENDA FILTRADA")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Resume os confrontantes por tipo de limite (LA/LN) e insere legenda filtrada pelo mapa principal.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t)
        hlay.addWidget(s)
        main.addWidget(hdr)

        grp = QGroupBox("Itens a Inserir")
        glay = QVBoxLayout(grp)
        self.chk_cf = QCheckBox("Inserir Quadro Resumo de Confrontantes")
        self.chk_cf.setChecked(True)
        self.chk_leg = QCheckBox("Inserir Legenda Filtrada pelo Conteúdo do Mapa")
        self.chk_leg.setChecked(True)
        glay.addWidget(self.chk_cf)
        glay.addWidget(self.chk_leg)
        main.addWidget(grp)

        footer = QHBoxLayout()
        btn_ok = QPushButton("Inserir Quadro e Legenda")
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
        if not layout:
            self.iface.messageBar().pushMessage("GeoWork 5.5", "Crie a prancha antes na ferramenta 5.1.", level=Qgis.Warning, duration=4)
            return
        for item_id in ("QUADRO_CONFRONTANTES", "LEGENDA_FILTRADA"):
            old = layout.itemById(item_id)
            if old:
                layout.removeLayoutItem(old)

        page = layout.pageCollection().pages()[0]
        pw, ph = page.pageSize().width(), page.pageSize().height()
        col_w = min(178.0, (pw - 35.0) * 0.28)
        qx = pw - 10.0 - col_w
        util_h = max(90.0, ph - 70.0)
        bloco_h = min(32.0, max(18.0, (util_h * 0.30) / 2.0))
        qy = ph - 56.0 - (bloco_h * 2.0 + 2.0)

        if self.chk_cf.isChecked():
            l_vl = next(iter(proj.mapLayersByName("LIMITES_IMOVEL")), None)
            agrup = {}
            if l_vl:
                for f in l_vl.getFeatures():
                    sub = str(f["subtipo"] or "Não classificado").strip()
                    cf = str(f["confrontante"] or "Não informado").strip()
                    chave = (sub, cf)
                    agrup[chave] = agrup.get(chave, 0.0) + (f.geometry().length() if f.hasGeometry() else 0.0)

            linhas = ["QUADRO RESUMO DE CONFRONTANTES"]
            if agrup:
                for (sub, cf), ext_m in agrup.items():
                    linhas.append(f"• {sub} | {cf} ({ext_m:.2f} m)")
            else:
                linhas.append("• Sem confrontantes salvos em LIMITES_IMOVEL.")

            lbl = QgsLayoutItemLabel(layout)
            lbl.setText("\n".join(linhas))
            lbl.setFont(QFont("Arial", 7))
            lbl.setFontColor(QColor("#0F172A"))
            lbl.setBackgroundEnabled(True)
            lbl.setBackgroundColor(QColor("#FFFFFF"))
            lbl.setFrameEnabled(True)
            lbl.setMargin(2.0)
            lbl.attemptMove(QgsLayoutPoint(qx, qy, QgsUnitTypes.LayoutMillimeters))
            lbl.attemptResize(QgsLayoutSize(col_w, bloco_h, QgsUnitTypes.LayoutMillimeters))
            lbl.setId("QUADRO_CONFRONTANTES")
            layout.addLayoutItem(lbl)

        if self.chk_leg.isChecked():
            leg = QgsLayoutItemLegend(layout)
            leg.setTitle("LEGENDA")
            leg.setLegendFilterByMapEnabled(True)
            mapa = layout.itemById("MAPA_PRINCIPAL")
            if mapa:
                leg.setLinkedMap(mapa)
            leg.setFrameEnabled(True)
            leg.setBackgroundEnabled(True)
            leg.setBackgroundColor(QColor("#FFFFFF"))
            leg.attemptMove(QgsLayoutPoint(qx, qy + bloco_h + 2.0, QgsUnitTypes.LayoutMillimeters))
            leg.attemptResize(QgsLayoutSize(col_w, bloco_h, QgsUnitTypes.LayoutMillimeters))
            leg.setId("LEGENDA_FILTRADA")
            layout.addLayoutItem(leg)

        layout.refresh()
        self.iface.messageBar().pushMessage("GeoWork 5.5", "Quadro de Confrontantes e Legenda inseridos!", level=Qgis.Success, duration=4)