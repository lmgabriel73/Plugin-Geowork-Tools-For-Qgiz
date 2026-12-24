import re
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QComboBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QPushButton, QFrame,
    QAbstractItemView
)
from qgis.core import Qgis, QgsProject, edit
from ..styles.theme import DARK_SLATE_QSS
from ...core.controle_vertices import (
    CAMADA_VERTICES,
    campo_codigo_na_camada,
    ler_codigo_vertice,
    listar_vertices,
    obter_caminho_banco,
    renomear_codigo,
    sincronizar_de_camada,
)

class DialogControleVertices(QDialog):
    COR_TIPO = {"M": "#F87171", "P": "#38BDF8", "V": "#FACC15"}
    PAT_BY_TYPE = re.compile(r"^[A-Z]{4}-(M|P|V)-\d{4,}$")
    PAT_GLOBAL = re.compile(r"^Vertice-(M|P|V)-\d{4,}$")

    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self._all_rows = []
        self.setWindowTitle("6.7 Controlador de Vértices (Banco SQLite)")
        self.setMinimumSize(900, 560)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()
        if not listar_vertices():
            vl = next(iter(QgsProject.instance().mapLayersByName(CAMADA_VERTICES)), None)
            if vl and vl.featureCount() > 0:
                sincronizar_de_camada(vl)
        self._refresh()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)
        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("6.7 CONTROLADOR DE VÉRTICES (BANCO SQLITE)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #22C55E;")
        s = QLabel(f"Banco: {obter_caminho_banco()}  •  Duplo clique na linha foca o vértice no mapa")
        s.setStyleSheet("font-size: 10.5px; color: #94A3B8;")
        hlay.addWidget(t)
        hlay.addWidget(s)
        main.addWidget(hdr)

        stats = QHBoxLayout()
        self.lbl_tot = QLabel("Total: 0")
        self.lbl_m = QLabel("M: 0")
        self.lbl_p = QLabel("P: 0")
        self.lbl_v = QLabel("V: 0")
        for lbl, cor in [
            (self.lbl_tot, "#E2E8F0"),
            (self.lbl_m, "#F87171"),
            (self.lbl_p, "#38BDF8"),
            (self.lbl_v, "#FACC15"),
        ]:
            lbl.setStyleSheet(
                f"background:#0F172A; border:1px solid #2A3446; border-radius:6px;"
                f"padding:5px 10px; font-weight:bold; color:{cor};"
            )
            stats.addWidget(lbl)
        stats.addSpacing(8)
        self.ed_busca = QLineEdit()
        self.ed_busca.setPlaceholderText("Buscar código ou confrontante...")
        self.ed_busca.textChanged.connect(self._apply_filter)
        stats.addWidget(self.ed_busca, 1)
        self.cmb_tipo = QComboBox()
        self.cmb_tipo.addItems(["Todos", "M", "P", "V"])
        self.cmb_tipo.currentTextChanged.connect(self._apply_filter)
        stats.addWidget(self.cmb_tipo)
        main.addLayout(stats)

        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("Numeração:"))
        self.cmb_mode = QComboBox()
        self.cmb_mode.addItem("Todos os tipos de numeração", "ALL")
        self.cmb_mode.addItem("Sequência independente por tipo (CRED-M-0001, P-0001, V-0001)", "BY_TYPE")
        self.cmb_mode.addItem("Sequência padrão (Vertice-M-0001, Vertice-P-0001, Vertice-V-0001)", "GLOBAL")
        saved_mode = QgsProject.instance().readEntry("geowork", "coding_mode", "ALL")[0]
        idx_m = self.cmb_mode.findData(saved_mode)
        if idx_m >= 0:
            self.cmb_mode.setCurrentIndex(idx_m)
        self.cmb_mode.currentIndexChanged.connect(self._apply_filter)
        mode_row.addWidget(self.cmb_mode, 1)
        main.addLayout(mode_row)

        ren_row = QHBoxLayout()
        ren_row.addWidget(QLabel("Código atual:"))
        self.ed_old = QLineEdit()
        ren_row.addWidget(self.ed_old)
        ren_row.addWidget(QLabel("Novo código:"))
        self.ed_new = QLineEdit()
        ren_row.addWidget(self.ed_new)
        btn_ren = QPushButton("Renomear (Banco + Camada)")
        btn_ren.setObjectName("BtnPrimary")
        btn_ren.clicked.connect(self._rename)
        ren_row.addWidget(btn_ren)
        main.addLayout(ren_row)

        self.tbl = QTableWidget(0, 7)
        self.tbl.setHorizontalHeaderLabels(
            ["Código", "Tipo", "Numeração", "Este / Lon", "Norte / Lat", "Altitude", "Confrontante"]
        )
        self.tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl.setAlternatingRowColors(True)
        self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl.itemSelectionChanged.connect(self._on_select)
        self.tbl.cellDoubleClicked.connect(self._focus_vertex)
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

    def _tipo_real(self, item):
        cod = (item['codigo'] or '').strip().upper()
        m = re.search(r'-(M|P|V)-\d+$', cod)
        if m:
            return m.group(1)
        raw = item['tipo'] if 'tipo' in item.keys() else ''
        tp = (raw or '').strip().upper()
        return tp if tp in ('M', 'P', 'V') else ''

    def _detect_mode(self, codigo):
        if self.PAT_BY_TYPE.match(codigo):
            return "BY_TYPE", "Por tipo (CRED)"
        if self.PAT_GLOBAL.match(codigo):
            return "GLOBAL", "Padrão (Vertice)"
        return "OTHER", "Outro"

    def _on_select(self):
        row = self.tbl.currentRow()
        if row >= 0 and self.tbl.item(row, 0):
            self.ed_old.setText(self.tbl.item(row, 0).text())

    def _refresh(self):
        self._all_rows = listar_vertices()
        self._apply_filter()

    def _apply_filter(self):
        termo = self.ed_busca.text().strip().lower()
        tipo_sel = self.cmb_tipo.currentText()
        mode_sel = self.cmb_mode.currentData()
        vis = []
        for item in self._all_rows:
            tp = self._tipo_real(item)
            mode_key, mode_lbl = self._detect_mode(item["codigo"])
            if tipo_sel != "Todos" and tp != tipo_sel:
                continue
            if mode_sel != "ALL" and mode_key != mode_sel:
                continue
            alvo = f"{item['codigo']} {item['confrontante'] or ''}".lower()
            if termo and termo not in alvo:
                continue
            vis.append((item, mode_lbl))
        cnt = {"M": 0, "P": 0, "V": 0}
        for item, _ in vis:
            tp = self._tipo_real(item)
            if tp in cnt:
                cnt[tp] += 1
        self.lbl_tot.setText(f"Total: {len(vis)}")
        self.lbl_m.setText(f"M: {cnt['M']}")
        self.lbl_p.setText(f"P: {cnt['P']}")
        self.lbl_v.setText(f"V: {cnt['V']}")
        self.tbl.setRowCount(len(vis))
        for r, (item, mode_lbl) in enumerate(vis):
            tp = self._tipo_real(item)
            x = item["este"] if item["este"] is not None else item["lon"]
            y = item["norte"] if item["norte"] is not None else item["lat"]
            vals = [
                item["codigo"],
                tp,
                mode_lbl,
                f"{x:.4f}" if x is not None else "",
                f"{y:.4f}" if y is not None else "",
                f"{item['altitude']:.3f}" if item["altitude"] is not None else "",
                item["confrontante"] or "",
            ]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(str(val))
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if c == 1 and tp in self.COR_TIPO:
                    it.setForeground(QColor(self.COR_TIPO[tp]))
                    it.setTextAlignment(Qt.AlignCenter)
                self.tbl.setItem(r, c, it)

    def _focus_vertex(self, row, _col):
        it = self.tbl.item(row, 0)
        vl = next(iter(QgsProject.instance().mapLayersByName(CAMADA_VERTICES)), None)
        if not it or not vl:
            return
        cod = it.text().strip()
        for ft in vl.getFeatures():
            if ler_codigo_vertice(ft) == cod and ft.hasGeometry():
                vl.selectByIds([ft.id()])
                box = ft.geometry().boundingBox()
                box.grow(15.0)
                self.iface.mapCanvas().setExtent(box)
                self.iface.mapCanvas().refresh()
                break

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
        if not antigo or not novo or antigo == novo:
            return
        if not renomear_codigo(antigo, novo):
            self.iface.messageBar().pushMessage(
                "GeoWork 6.7", f"Código não encontrado ou duplicado: {novo}", level=Qgis.Warning, duration=4
            )
            return
        vl = next(iter(QgsProject.instance().mapLayersByName(CAMADA_VERTICES)), None)
        if vl:
            campo = campo_codigo_na_camada(vl)
            idx_cod = vl.fields().indexOf(campo) if campo else -1
            if idx_cod >= 0:
                with edit(vl):
                    for ft in vl.getFeatures():
                        if ler_codigo_vertice(ft) == antigo:
                            vl.changeAttributeValue(ft.id(), idx_cod, novo)
                vl.triggerRepaint()
                self.iface.mapCanvas().refreshAllLayers()
        self.ed_old.setText(novo)
        self.ed_new.clear()
        self._refresh()
        self.iface.messageBar().pushMessage(
            "GeoWork 6.7", f"Renomeado no banco e na camada: {antigo} -> {novo}", level=Qgis.Success, duration=4
        )
