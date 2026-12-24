from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QTableWidget, QTableWidgetItem, QHeaderView, QPushButton, QFrame
)
from qgis.core import Qgis, QgsProject
from ..styles.theme import DARK_SLATE_QSS
from ...core.controle_vertices import (
    CAMADA_VERTICES,
    listar_vertices,
    obter_caminho_banco,
    renomear_codigo,
    sincronizar_de_camada,
)

class DialogControleVertices(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("6.7 Controlador de Vértices (Banco SQLite)")
        self.setMinimumSize(780, 520)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()
        self._refresh()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)
        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("6.7 CONTROLADOR DE VÉRTICES (BANCO SQLITE)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #22C55E;")
        s = QLabel(f"Banco: {obter_caminho_banco()}")
        s.setStyleSheet("font-size: 10.5px; color: #94A3B8;")
        hlay.addWidget(t)
        hlay.addWidget(s)
        main.addWidget(hdr)

        ren_row = QHBoxLayout()
        ren_row.addWidget(QLabel("Código atual:"))
        self.ed_old = QLineEdit()
        ren_row.addWidget(self.ed_old)
        ren_row.addWidget(QLabel("Novo código:"))
        self.ed_new = QLineEdit()
        ren_row.addWidget(self.ed_new)
        btn_ren = QPushButton("Renomear no Banco")
        btn_ren.setObjectName("BtnPrimary")
        btn_ren.clicked.connect(self._rename)
        ren_row.addWidget(btn_ren)
        main.addLayout(ren_row)

        self.tbl = QTableWidget(0, 6)
        self.tbl.setHorizontalHeaderLabels(
            ["Código", "Tipo", "Este / Lon", "Norte / Lat", "Altitude", "Confrontante"]
        )
        self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl.itemSelectionChanged.connect(self._on_select)
        main.addWidget(self.tbl, 1)

        footer = QHBoxLayout()
        btn_sync = QPushButton("Sincronizar de VERTICES_IMOVEL")
        btn_sync.setObjectName("BtnSuccess")
        btn_sync.clicked.connect(self._sync)
        footer.addWidget(btn_sync)
        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)

    def _on_select(self):
        row = self.tbl.currentRow()
        if row >= 0 and self.tbl.item(row, 0):
            self.ed_old.setText(self.tbl.item(row, 0).text())

    def _refresh(self):
        rows = listar_vertices()
        self.tbl.setRowCount(len(rows))
        for r, item in enumerate(rows):
            x = item["este"] if item["este"] is not None else item["lon"]
            y = item["norte"] if item["norte"] is not None else item["lat"]
            vals = [
                item["codigo"],
                item["tipo"] or "",
                f"{x:.4f}" if x is not None else "",
                f"{y:.4f}" if y is not None else "",
                f"{item['altitude']:.3f}" if item["altitude"] is not None else "",
                item["confrontante"] or "",
            ]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(str(val))
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                self.tbl.setItem(r, c, it)

    def _sync(self):
        vl = next(iter(QgsProject.instance().mapLayersByName(CAMADA_VERTICES)), None)
        if not vl:
            self.iface.messageBar().pushMessage(
                "GeoWork 6.7", "Camada VERTICES_IMOVEL não encontrada.", level=Qgis.Warning, duration=4
            )
            return
        qtd = sincronizar_de_camada(vl)
        self._refresh()
        self.iface.messageBar().pushMessage(
            "GeoWork 6.7", f"{qtd} vértice(s) sincronizado(s) no SQLite.", level=Qgis.Success, duration=4
        )

    def _rename(self):
        antigo = self.ed_old.text().strip()
        novo = self.ed_new.text().strip()
        if not antigo or not novo:
            return
        if renomear_codigo(antigo, novo):
            self.ed_old.setText(novo)
            self.ed_new.clear()
            self._refresh()
            self.iface.messageBar().pushMessage(
                "GeoWork 6.7", f"Renomeado: {antigo} -> {novo}", level=Qgis.Success, duration=4
            )
