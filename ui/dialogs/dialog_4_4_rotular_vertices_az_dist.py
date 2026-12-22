from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel,
    QCheckBox, QDoubleSpinBox, QSpinBox, QPushButton, QFrame
)
from qgis.core import (
    Qgis, QgsProject, QgsPalLayerSettings, QgsVectorLayerSimpleLabeling,
    QgsTextFormat, QgsTextBufferSettings
)
from ..styles.theme import DARK_SLATE_QSS

class DialogRotularVerticesAzDist(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("4.4 Rotular Vértices, Azimutes e Distâncias")
        self.setMinimumSize(640, 400)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)

        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("4.4 ROTULAR VÉRTICES, AZIMUTES E DISTÂNCIAS")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Configura rótulos técnicos em VERTICES_IMOVEL e LIMITES_IMOVEL com halo escuro para leitura em planta.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t); hlay.addWidget(s)
        main.addWidget(hdr)

        gv = QGroupBox("Vértices (VERTICES_IMOVEL)")
        vlay = QVBoxLayout(gv)
        self.chk_v = QCheckBox("Ativar rótulo do código do vértice")
        self.chk_v.setChecked(True)
        self.chk_xy = QCheckBox("Incluir coordenadas E / N abaixo do código")
        self.chk_xy.setChecked(False)
        vlay.addWidget(self.chk_v)
        vlay.addWidget(self.chk_xy)
        main.addWidget(gv)

        gl = QGroupBox("Segmentos (LIMITES_IMOVEL)")
        llay = QVBoxLayout(gl)
        self.chk_az = QCheckBox("Exibir Azimute")
        self.chk_az.setChecked(True)
        self.chk_dist = QCheckBox("Exibir Distância (m)")
        self.chk_dist.setChecked(True)
        llay.addWidget(self.chk_az)
        llay.addWidget(self.chk_dist)

        row = QHBoxLayout()
        row.addWidget(QLabel("Tamanho da fonte (pt):"))
        self.spn_font = QSpinBox()
        self.spn_font.setRange(5, 18); self.spn_font.setValue(8)
        row.addWidget(self.spn_font)
        row.addSpacing(14)
        row.addWidget(QLabel("Ocultar trechos menores que (m):"))
        self.spn_min = QDoubleSpinBox()
        self.spn_min.setRange(0.0, 500.0); self.spn_min.setValue(0.0); self.spn_min.setDecimals(1)
        row.addWidget(self.spn_min)
        row.addStretch()
        llay.addLayout(row)
        main.addWidget(gl)

        main.addStretch()
        footer = QHBoxLayout()
        btn_apply = QPushButton("Aplicar Rótulos")
        btn_apply.setObjectName("BtnSuccess")
        btn_apply.clicked.connect(self._apply)
        footer.addWidget(btn_apply)

        btn_off = QPushButton("Desativar Rótulos")
        btn_off.setObjectName("BtnDanger")
        btn_off.clicked.connect(self._clear)
        footer.addWidget(btn_off)

        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)

    def _make_format(self, color_hex):
        fmt = QgsTextFormat()
        fmt.setSize(self.spn_font.value())
        fmt.setColor(QColor(color_hex))
        buf = QgsTextBufferSettings()
        buf.setEnabled(True)
        buf.setSize(0.8)
        buf.setColor(QColor("#0F131A"))
        fmt.setBuffer(buf)
        return fmt

    def _apply(self):
        proj = QgsProject.instance()
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        l_vl = next(iter(proj.mapLayersByName("LIMITES_IMOVEL")), None)
        aplicados = []

        if v_vl:
            if self.chk_v.isChecked():
                nomes = v_vl.fields().names()
                c_cod = next((c for c in ["codigo", "vertice", "nome", "ponto"] if c in nomes), None)
                expr_cod = f'coalesce("{c_cod}", \'V-\' || $id)' if c_cod else "'V-' || $id"
                if self.chk_xy.isChecked():
                    expr = f"{expr_cod} || '\\nE: ' || format_number($x, 2) || ' N: ' || format_number($y, 2)"
                else:
                    expr = expr_cod
                pal = QgsPalLayerSettings()
                pal.isExpression = True
                pal.fieldName = expr
                pal.dist = 1.5
                pal.setFormat(self._make_format("#FACC15"))
                v_vl.setLabeling(QgsVectorLayerSimpleLabeling(pal))
                v_vl.setLabelsEnabled(True)
                aplicados.append("VERTICES_IMOVEL")
            else:
                v_vl.setLabelsEnabled(False)
            v_vl.triggerRepaint()

        if l_vl:
            partes = []
            if self.chk_az.isChecked():
                partes.append("coalesce(\"azimute\", '')")
            if self.chk_dist.isChecked():
                partes.append("format_number(coalesce(\"comp_m\", $length), 2) || ' m'")
            if partes:
                corpo = " || ' | ' || ".join(partes)
                min_d = self.spn_min.value()
                expr = f"CASE WHEN $length >= {min_d} THEN {corpo} ELSE '' END" if min_d > 0 else corpo
                pal = QgsPalLayerSettings()
                pal.isExpression = True
                pal.fieldName = expr
                pal.placement = Qgis.LabelPlacement.Line
                pal.setFormat(self._make_format("#F8FAFC"))
                l_vl.setLabeling(QgsVectorLayerSimpleLabeling(pal))
                l_vl.setLabelsEnabled(True)
                aplicados.append("LIMITES_IMOVEL")
            else:
                l_vl.setLabelsEnabled(False)
            l_vl.triggerRepaint()

        self.iface.mapCanvas().refreshAllLayers()
        if aplicados:
            self.iface.messageBar().pushMessage("GeoWork 4.4", f"Rótulos aplicados em: {', '.join(aplicados)}.", level=Qgis.Success, duration=4)
        else:
            self.iface.messageBar().pushMessage("GeoWork 4.4", "Nenhuma camada elegível encontrada (salve na 4.1/4.2 antes).", level=Qgis.Warning, duration=4)

    def _clear(self):
        proj = QgsProject.instance()
        for nm in ("VERTICES_IMOVEL", "LIMITES_IMOVEL"):
            vl = next(iter(proj.mapLayersByName(nm)), None)
            if vl:
                vl.setLabelsEnabled(False)
                vl.triggerRepaint()
        self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage("GeoWork 4.4", "Rótulos desativados.", level=Qgis.Info, duration=3)