import math
from qgis.PyQt.QtGui import QColor, QFont
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox,
    QLabel, QSpinBox, QPushButton, QFrame
)
from qgis.core import (
    Qgis, QgsProject, QgsPointXY, QgsLayoutItemLabel,
    QgsLayoutPoint, QgsLayoutSize, QgsUnitTypes
)
from ..styles.theme import DARK_SLATE_QSS

LAYOUT_NAME = "PRANCHA_ABNT_INCRA"

class DialogTabelaAnaliticaPrancha(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("5.4 Gerar Tabela Analítica (Coordenadas, Azimutes e Distâncias)")
        self.setMinimumSize(640, 350)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)
        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("5.4 TABELA ANALÍTICA (COORDENADAS E/N, AZIMUTES E DISTÂNCIAS)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Insere o quadro analítico dos vértices consecutivos do perímetro na coluna lateral da prancha.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t)
        hlay.addWidget(s)
        main.addWidget(hdr)

        grp = QGroupBox("Formatação")
        form = QFormLayout(grp)
        self.spn_max = QSpinBox()
        self.spn_max.setRange(5, 200)
        self.spn_max.setValue(40)
        form.addRow("Máximo de linhas exibidas na prancha:", self.spn_max)
        main.addWidget(grp)

        footer = QHBoxLayout()
        btn_ok = QPushButton("Inserir Tabela Analítica na Prancha")
        btn_ok.setObjectName("BtnSuccess")
        btn_ok.clicked.connect(self._insert_table)
        footer.addWidget(btn_ok)
        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)

    def _az_str(self, p1, p2):
        az = math.degrees(math.atan2(p2.x() - p1.x(), p2.y() - p1.y())) % 360.0
        g = int(az)
        mf = (az - g) * 60.0
        m = int(mf)
        s = (mf - m) * 60.0
        return f"{g:03d}°{m:02d}'{s:04.1f}\""

    def _insert_table(self):
        proj = QgsProject.instance()
        layout = proj.layoutManager().layoutByName(LAYOUT_NAME)
        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        if not layout or not p_vl or p_vl.featureCount() == 0:
            self.iface.messageBar().pushMessage("GeoWork 5.4", "Crie a prancha na 5.1 e tenha PERIMETRO_IMOVEL no projeto.", level=Qgis.Warning, duration=4)
            return
        old = layout.itemById("TABELA_ANALITICA")
        if old:
            layout.removeLayoutItem(old)

        geom = next(p_vl.getFeatures()).geometry()
        poly = geom.asMultiPolygon()[0] if geom.isMultipart() else geom.asPolygon()
        ring = [QgsPointXY(pt.x(), pt.y()) for pt in (poly[0][:-1] if poly else [])]

        v_pts = []
        if v_vl:
            nomes = v_vl.fields().names()
            c_cod = next((c for c in ["codigo", "vertice", "nome", "ponto"] if c in nomes), None)
            for f in v_vl.getFeatures():
                if f.hasGeometry():
                    g = f.geometry()
                    pt = next(iter(g.asMultiPoint()), None) if g.isMultipart() else g.asPoint()
                    if pt:
                        v_pts.append((QgsPointXY(pt.x(), pt.y()), str(f[c_cod] or f"V-{f.id()}") if c_cod else f"V-{f.id()}"))

        linhas = [
            "TABELA ANALÍTICA DE VÉRTICES E SEGMENTOS",
            "VÉRTICE      | E (m)        | N (m)         | AZIMUTE     | DIST. (m)"
        ]
        n = len(ring)
        limite = min(n, self.spn_max.value())
        for i in range(limite):
            p1, p2 = ring[i], ring[(i + 1) % n]
            cod = next((c for pt, c in v_pts if p1.distance(pt) <= 0.15), f"P-{i+1:04d}")
            linhas.append(f"{cod:<12} | {p1.x():>12.3f} | {p1.y():>13.3f} | {self._az_str(p1, p2):<11} | {p1.distance(p2):>8.2f}")
        if n > limite:
            linhas.append(f"... (+{n - limite} vértice(s) no memorial/planilha)")

        page = layout.pageCollection().pages()[0]
        pw, ph = page.pageSize().width(), page.pageSize().height()
        util_h = max(90.0, ph - 70.0)
        col_w = min(178.0, (pw - 35.0) * 0.28)
        tx = pw - 10.0 - col_w
        sh = min(55.0, max(26.0, util_h * 0.24))
        ty = 16.0 + sh + 3.0

        lbl = QgsLayoutItemLabel(layout)
        lbl.setText("\n".join(linhas))
        lbl.setFont(QFont("Courier New", 6))
        lbl.setFontColor(QColor("#0F172A"))
        lbl.setBackgroundEnabled(True)
        lbl.setBackgroundColor(QColor("#FFFFFF"))
        lbl.setFrameEnabled(True)
        lbl.setMargin(2.0)
        lbl.attemptMove(QgsLayoutPoint(tx, ty, QgsUnitTypes.LayoutMillimeters))
        max_th = max(28.0, util_h * 0.42)
        lbl.attemptResize(QgsLayoutSize(col_w, min(115.0, max_th, 4.0 + len(linhas) * 2.6), QgsUnitTypes.LayoutMillimeters))
        lbl.setId("TABELA_ANALITICA")
        layout.addLayoutItem(lbl)

        layout.refresh()
        self.iface.messageBar().pushMessage("GeoWork 5.4", f"Tabela analítica inserida com {limite} de {n} vértices!", level=Qgis.Success, duration=4)