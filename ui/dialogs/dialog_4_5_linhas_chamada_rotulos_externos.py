import math
from qgis.PyQt.QtCore import QMetaType
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel,
    QDoubleSpinBox, QCheckBox, QPushButton, QFrame
)
from qgis.core import (
    Qgis, QgsProject, QgsPointXY, QgsGeometry, QgsFeature,
    QgsField, QgsVectorLayer, QgsLineSymbol, QgsSingleSymbolRenderer,
    QgsPalLayerSettings, QgsVectorLayerSimpleLabeling,
    QgsTextFormat, QgsTextBufferSettings
)
from ..styles.theme import DARK_SLATE_QSS

class DialogLinhasChamadaRotulosExternos(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("4.5 Linhas de Chamada e Rótulos Externos")
        self.setMinimumSize(640, 380)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)

        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("4.5 LINHAS DE CHAMADA E RÓTULOS EXTERNOS")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Projeta linhas de chamada para fora do perímetro com texto na extremidade externa para trechos curtos ou congestionados.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t); hlay.addWidget(s)
        main.addWidget(hdr)

        cfg = QGroupBox("Geometria e Conteúdo da Chamada")
        clay = QVBoxLayout(cfg)
        row = QHBoxLayout()
        row.addWidget(QLabel("Afastamento externo (m):"))
        self.spn_off = QDoubleSpinBox()
        self.spn_off.setRange(1.0, 500.0); self.spn_off.setValue(25.0); self.spn_off.setDecimals(1)
        row.addWidget(self.spn_off)
        row.addSpacing(14)
        row.addWidget(QLabel("Apenas trechos até (m, 0 = todos):"))
        self.spn_max = QDoubleSpinBox()
        self.spn_max.setRange(0.0, 2000.0); self.spn_max.setValue(0.0); self.spn_max.setDecimals(1)
        row.addWidget(self.spn_max)
        row.addStretch()
        clay.addLayout(row)

        self.chk_cf = QCheckBox("Incluir confrontante no rótulo externo")
        self.chk_cf.setChecked(True)
        clay.addWidget(self.chk_cf)
        main.addWidget(cfg)

        main.addStretch()
        footer = QHBoxLayout()
        btn_gen = QPushButton("Gerar CHAMADAS_EXTERNAS e ROTULOS_EXTERNOS")
        btn_gen.setObjectName("BtnSuccess")
        btn_gen.clicked.connect(self._generate)
        footer.addWidget(btn_gen)

        btn_rem = QPushButton("Remover Camadas")
        btn_rem.setObjectName("BtnDanger")
        btn_rem.clicked.connect(self._remove_layers)
        footer.addWidget(btn_rem)

        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)

    def _remove_layers(self):
        proj = QgsProject.instance()
        for nm in ("CHAMADAS_EXTERNAS", "ROTULOS_EXTERNOS"):
            for lyr in proj.mapLayersByName(nm):
                proj.removeMapLayer(lyr.id())
        self.iface.mapCanvas().refreshAllLayers()

    def _generate(self):
        proj = QgsProject.instance()
        p_vl = next(iter(proj.mapLayersByName("PERIMETRO_IMOVEL")), None)
        l_vl = next(iter(proj.mapLayersByName("LIMITES_IMOVEL")), None)
        if not p_vl or p_vl.featureCount() == 0:
            self.iface.messageBar().pushMessage("GeoWork 4.5", "Camada PERIMETRO_IMOVEL não encontrada.", level=Qgis.Warning, duration=4)
            return

        p_geom = next(p_vl.getFeatures()).geometry()
        centroid = p_geom.centroid().asPoint()
        off = self.spn_off.value()
        max_len = self.spn_max.value()

        segmentos = []
        if l_vl and l_vl.featureCount() > 0:
            nomes = l_vl.fields().names()
            for ft in l_vl.getFeatures():
                if not ft.hasGeometry():
                    continue
                g = ft.geometry()
                if max_len > 0 and g.length() > max_len:
                    continue
                pts = g.asMultiPolyline()[0] if g.isMultipart() else g.asPolyline()
                if len(pts) < 2:
                    continue
                tr = str(ft["trecho"] or "") if "trecho" in nomes else ""
                az = str(ft["azimute"] or "") if "azimute" in nomes else ""
                cf = str(ft["confrontante"] or "") if "confrontante" in nomes else ""
                comp = float(ft["comp_m"]) if ("comp_m" in nomes and ft["comp_m"] is not None) else g.length()
                partes = [p for p in (tr, az, f"{comp:.2f} m") if p]
                if self.chk_cf.isChecked() and cf:
                    partes.append(cf)
                segmentos.append((QgsPointXY(pts[0]), QgsPointXY(pts[-1]), " | ".join(partes)))
        else:
            poly = p_geom.asMultiPolygon()[0] if p_geom.isMultipart() else p_geom.asPolygon()
            ring = [QgsPointXY(pt.x(), pt.y()) for pt in (poly[0][:-1] if poly else [])]
            n = len(ring)
            for i in range(n):
                p1, p2 = ring[i], ring[(i + 1) % n]
                comp = p1.distance(p2)
                if max_len > 0 and comp > max_len:
                    continue
                segmentos.append((p1, p2, f"T-{i+1} | {comp:.2f} m"))

        self._remove_layers()
        crs_id = proj.crs().authid()
        ln_vl = QgsVectorLayer(f"LineString?crs={crs_id}", "CHAMADAS_EXTERNAS", "memory")
        ln_vl.dataProvider().addAttributes([QgsField("texto", QMetaType.Type.QString)])
        ln_vl.updateFields()

        pt_vl = QgsVectorLayer(f"Point?crs={crs_id}", "ROTULOS_EXTERNOS", "memory")
        pt_vl.dataProvider().addAttributes([QgsField("texto", QMetaType.Type.QString)])
        pt_vl.updateFields()

        ln_feats, pt_feats = [], []
        for p1, p2, txt in segmentos:
            mid = QgsPointXY((p1.x() + p2.x()) / 2.0, (p1.y() + p2.y()) / 2.0)
            dx, dy = p2.x() - p1.x(), p2.y() - p1.y()
            norm = math.hypot(dx, dy)
            if norm == 0:
                continue
            nx, ny = -dy / norm, dx / norm
            cand_a = QgsPointXY(mid.x() + nx * off, mid.y() + ny * off)
            cand_b = QgsPointXY(mid.x() - nx * off, mid.y() - ny * off)
            ext = cand_a if cand_a.distance(centroid) >= cand_b.distance(centroid) else cand_b

            fl = QgsFeature(ln_vl.fields())
            fl.setGeometry(QgsGeometry.fromPolylineXY([mid, ext]))
            fl.setAttributes([txt])
            ln_feats.append(fl)

            fp = QgsFeature(pt_vl.fields())
            fp.setGeometry(QgsGeometry.fromPointXY(ext))
            fp.setAttributes([txt])
            pt_feats.append(fp)

        ln_vl.dataProvider().addFeatures(ln_feats)
        pt_vl.dataProvider().addFeatures(pt_feats)
        ln_vl.updateExtents()
        pt_vl.updateExtents()

        sym = QgsLineSymbol.createSimple({"line_color": "#38BDF8", "line_width": "0.35", "line_style": "dash"})
        ln_vl.setRenderer(QgsSingleSymbolRenderer(sym))

        pal = QgsPalLayerSettings()
        pal.fieldName = "texto"
        pal.dist = 1.0
        fmt = QgsTextFormat()
        fmt.setSize(8)
        fmt.setColor(QColor("#E2E8F0"))
        buf = QgsTextBufferSettings()
        buf.setEnabled(True)
        buf.setSize(0.8)
        buf.setColor(QColor("#0F131A"))
        fmt.setBuffer(buf)
        pal.setFormat(fmt)
        pt_vl.setLabeling(QgsVectorLayerSimpleLabeling(pal))
        pt_vl.setLabelsEnabled(True)

        root = proj.layerTreeRoot()
        mg = root.findGroup("GEOWORK - PROJETO INCRA") or root
        sg = mg.findGroup("03_CONFRONTANTES_E_LIMITES") or mg
        for lyr in (ln_vl, pt_vl):
            proj.addMapLayer(lyr, False)
            sg.addLayer(lyr)

        self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage("GeoWork 4.5", f"{len(pt_feats)} chamada(s) externa(s) gerada(s)!", level=Qgis.Success, duration=4)