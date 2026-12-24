import math, re
from qgis.PyQt.QtCore import Qt, QMetaType, QTimer
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel,
    QTableWidget, QTableWidgetItem, QHeaderView, QPushButton, QFrame, QMessageBox
)
from qgis.core import (
    Qgis, QgsProject, QgsVectorLayer, QgsFeature, QgsGeometry,
    QgsPointXY, QgsField, QgsCategorizedSymbolRenderer, QgsRendererCategory,
    QgsFillSymbol, QgsLineSymbol, QgsEditFormConfig, QgsCoordinateTransform,
    QgsPalLayerSettings, QgsTextFormat, QgsVectorLayerSimpleLabeling
)
from ..styles.theme import DARK_SLATE_QSS

def _resolver_camada_perimetro_2_3(proj):
    from qgis.core import QgsMapLayerType
    exatas = proj.mapLayersByName("PERIMETRO_IMOVEL")
    if exatas and exatas[0].featureCount() > 0:
        return exatas[0]
    candidatas = [
        lyr for lyr in proj.mapLayers().values()
        if lyr.type() == QgsMapLayerType.VectorLayer
        and lyr.geometryType() == 2
        and lyr.featureCount() > 0
        and lyr.name().strip().upper().startswith("PERIMETRO")
    ]
    return candidatas[0] if candidatas else None

class DialogDesmembrarGleba(QDialog):
    def _elevar_glebas_acima_fundo(self, vl):
        if vl is None:
            return
        from qgis.core import QgsMapLayerType
        root = QgsProject.instance().layerTreeRoot()
        vl.setOpacity(1.0)
        vl.setScaleBasedVisibility(False)
        cur = root.findLayer(vl.id())
        while cur is not None:
            cur.setItemVisibilityChecked(True)
            cur = cur.parent()
        root.setHasCustomLayerOrder(True)
        atuais = [lyr for lyr in root.customLayerOrder() if lyr.id() != vl.id()]
        pontos = [
            lyr for lyr in atuais
            if lyr.type() == QgsMapLayerType.VectorLayer and lyr.geometryType() == 0
        ]
        outros_vetores = [
            lyr for lyr in atuais
            if lyr.type() == QgsMapLayerType.VectorLayer and lyr.geometryType() != 0
        ]
        rasters = [lyr for lyr in atuais if lyr.type() != QgsMapLayerType.VectorLayer]
        root.setCustomLayerOrder(pontos + [vl] + outros_vetores + rasters)
        vl.triggerRepaint()
        self.iface.mapCanvas().refreshAllLayers()

    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("2.3 Desmembrar / Dividir Gleba")
        self.setMinimumSize(720, 560)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()
        self._refresh_glebas_table()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)

        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("2.3 DESMEMBRAR / DIVIDIR GLEBA (INCRA / SIGEF)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #10B981;")
        s = QLabel("Clique em Desenhar Linha de Corte -> trace atravessando o perímetro (botão direito finaliza) -> Executar Desmembramento.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t); hlay.addWidget(s)
        main.addWidget(hdr)

        grp_step = QGroupBox("Passo 1 • Linha de Divisão (Corte)")
        slay = QHBoxLayout(grp_step)
        btn_draw_cut = QPushButton("Desenhar Linha de Corte no Mapa")
        btn_draw_cut.setObjectName("BtnPrimary")
        btn_draw_cut.clicked.connect(self._start_cut_line)

        btn_exec = QPushButton("Executar Desmembramento (Dividir)")
        btn_exec.setObjectName("BtnSuccess")
        btn_exec.clicked.connect(self._execute_split)
        slay.addWidget(btn_draw_cut); slay.addWidget(btn_exec)
        main.addWidget(grp_step)

        t_style = "QTableWidget { background-color: #0F131A; color: #E2E8F0; gridline-color: #2A3446; } QHeaderView::section { background-color: #1B222E; color: #38BDF8; padding: 4px; border: 1px solid #2A3446; }"

        grp_tbl = QGroupBox("Glebas Resultantes (GLEBAS_DESMEMBRADAS)")
        tlay = QVBoxLayout(grp_tbl)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Gleba", "Área (ha)", "Área (m²)", "Perímetro (m)"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setStyleSheet(t_style)
        tlay.addWidget(self.table)
        main.addWidget(grp_tbl, 1)

        grp_v = QGroupBox("Vértices Virtuais Implantados na Linha de Divisão")
        vlay = QVBoxLayout(grp_v)
        self.tbl_verts = QTableWidget(0, 6)
        self.tbl_verts.setHorizontalHeaderLabels(["Código Vértice", "Vértice Seguinte", "Este X (m)", "Norte Y (m)", "Distância (m)", "Azimute"])
        self.tbl_verts.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_verts.setStyleSheet(t_style)
        vlay.addWidget(self.tbl_verts)
        main.addWidget(grp_v, 1)

        footer = QHBoxLayout()
        btn_rev = QPushButton("Reverter / Remover Glebas")
        btn_rev.setObjectName("BtnDanger")
        btn_rev.clicked.connect(self._revert_split)
        footer.addWidget(btn_rev); footer.addStretch()

        btn_close = QPushButton("Fechar / Concluir")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)

    def _azimute_dms(self, p1, p2):
        dx, dy = p2.x() - p1.x(), p2.y() - p1.y()
        az = math.degrees(math.atan2(dx, dy)) % 360.0
        d = int(az); m = int((az - d) * 60); s = ((az - d) * 60 - m) * 60
        return f"{d:03d}° {m:02d}' {s:05.2f}\""

    def _start_cut_line(self):
        proj = QgsProject.instance()
        p_lyrs = ([_resolver_camada_perimetro_2_3(proj)] if _resolver_camada_perimetro_2_3(proj) else [])
        if not p_lyrs:
            QMessageBox.warning(self, "Aviso", "Gere primeiro o PERIMETRO_IMOVEL na etapa 2.1.")
            return
        for old in proj.mapLayersByName("LINHA_CORTE_GLEBA"):
            proj.removeMapLayer(old.id())
        authid = p_lyrs[0].crs().authid() or proj.crs().authid() or "EPSG:31982"
        vl = QgsVectorLayer(f"LineString?crs={authid}", "LINHA_CORTE_GLEBA", "memory")
        vl.renderer().setSymbol(QgsLineSymbol.createSimple({"color": "#FACC15", "width": "0.9", "line_style": "dash"}))
        cfg = vl.editFormConfig(); cfg.setSuppress(QgsEditFormConfig.SuppressOn); vl.setEditFormConfig(cfg)
        proj.addMapLayer(vl, False)
        self._elevar_glebas_acima_fundo(vl)
        proj.layerTreeRoot().insertLayer(0, vl)
        self.iface.setActiveLayer(vl)
        vl.startEditing()
        vl.featureAdded.connect(self._on_cut_drawn)
        self.setModal(False)
        self.hide()
        self.iface.actionAddFeature().trigger()
        self.iface.messageBar().pushMessage("GeoWork 2.3", "Clique nos pontos da linha de corte atravessando o perímetro e finalize com o botão direito.", level=Qgis.Info, duration=10)

    def _on_cut_drawn(self, fid):
        QTimer.singleShot(80, self._finish_cut_and_reopen)

    def _finish_cut_and_reopen(self):
        proj = QgsProject.instance()
        c_lyrs = proj.mapLayersByName("LINHA_CORTE_GLEBA")
        if c_lyrs:
            try: c_lyrs[0].featureAdded.disconnect(self._on_cut_drawn)
            except Exception: pass
            if c_lyrs[0].isEditable():
                c_lyrs[0].commitChanges()
        self.iface.actionPan().trigger()
        self.setModal(False)
        self.show(); self.raise_(); self.activateWindow()
        self.iface.messageBar().pushMessage("GeoWork 2.3", "Linha capturada! Clique em 'Executar Desmembramento (Dividir)'.", level=Qgis.Info, duration=5)



    def _v_campos(self, v_vl):
        nomes = v_vl.fields().names()
        c_cod = next((c for c in ["vertice", "codigo", "nome", "ponto"] if c in nomes), None)
        c_obs = next((c for c in ["confrontante", "obs", "observacao", "descricao"] if c in nomes), None)
        c_tip = next((c for c in ["tipo", "tipo_vertice"] if c in nomes), None)
        c_ord = next((c for c in ["ordem", "seq", "numero"] if c in nomes), None)
        c_e = next((c for c in ["coord_e", "este", "x", "e"] if c in nomes), None)
        c_n = next((c for c in ["coord_n", "norte", "y", "n"] if c in nomes), None)
        c_z = next((c for c in ["altitude_z", "altitude", "z", "cota"] if c in nomes), None)
        return c_cod, c_obs, c_tip, c_ord, c_e, c_n, c_z

    def _pt_from_vfeat(self, ft, c_e=None, c_n=None):
        if ft.hasGeometry() and not ft.geometry().isEmpty():
            g = ft.geometry()
            pt = next(iter(g.asMultiPoint()), None) if g.isMultipart() else g.asPoint()
            if pt is not None:
                return QgsPointXY(pt.x(), pt.y())
        vx = float(ft[c_e] or 0.0) if c_e else 0.0
        vy = float(ft[c_n] or 0.0) if c_n else 0.0
        return QgsPointXY(vx, vy)
    def _execute_split(self):
        proj = QgsProject.instance()
        perim_vl = next(iter(([_resolver_camada_perimetro_2_3(proj)] if _resolver_camada_perimetro_2_3(proj) else [])), None)
        cut_vl = next(iter(proj.mapLayersByName("LINHA_CORTE_GLEBA")), None)
        if not perim_vl or not cut_vl:
            QMessageBox.warning(self, "Aviso", "Desenhe primeiro a linha de corte atravessando o perímetro.")
            return
        if cut_vl.isEditable(): cut_vl.commitChanges()
        p_feats = [f for f in perim_vl.getFeatures() if f.hasGeometry()]
        if not p_feats: return
        parts = [QgsGeometry.unaryUnion([f.geometry() for f in p_feats])]
        cut_geoms = []
        for c_ft in cut_vl.getFeatures():
            if not c_ft.hasGeometry(): continue
            cg = QgsGeometry(c_ft.geometry())
            if cut_vl.crs() != perim_vl.crs():
                cg.transform(QgsCoordinateTransform(cut_vl.crs(), perim_vl.crs(), proj))
            cut_geoms.append(cg)
            c_pts = next(iter(cg.asMultiPolyline()), []) if cg.isMultipart() else cg.asPolyline()
            if len(c_pts) < 2: continue
            nxt = []
            for g in parts:
                gc = QgsGeometry(g)
                res, new_g, _ = gc.splitGeometry(c_pts, True)
                if res == Qgis.GeometryOperationResult.Success and new_g:
                    nxt.append(gc); nxt.extend(new_g)
                else:
                    nxt.append(g)
            parts = nxt
        if len(parts) < 2 or not cut_geoms:
            QMessageBox.warning(self, "Aviso", "A linha de corte precisa atravessar o perímetro de um lado ao outro.")
            return
        cut_union = QgsGeometry.unaryUnion(cut_geoms)
        for old in proj.mapLayersByName("GLEBAS_DESMEMBRADAS"): proj.removeMapLayer(old.id())
        g_vl = QgsVectorLayer(f"Polygon?crs={perim_vl.crs().authid() or 'EPSG:31982'}", "GLEBAS_DESMEMBRADAS", "memory")
        g_vl.dataProvider().addAttributes([QgsField("gleba", QMetaType.Type.QString), QgsField("area_ha", QMetaType.Type.Double), QgsField("area_m2", QMetaType.Type.Double), QgsField("perimetro_m", QMetaType.Type.Double)])
        g_vl.updateFields()
        colors = ["#38BDF8", "#10B981", "#F59E0B", "#A855F7", "#EC4899"]
        cats, feats = [], []
        for idx, g in enumerate(parts, start=1):
            nome = f"GLEBA {idx:02d}"
            am2, pm = round(g.area(), 4), round(g.length(), 2)
            ft = QgsFeature(g_vl.fields()); ft.setGeometry(g); ft.setAttributes([nome, round(am2 / 10000.0, 4), am2, pm]); feats.append(ft)
            sym = QgsFillSymbol.createSimple({"color": colors[(idx - 1) % len(colors)], "outline_color": "#FFFFFF", "outline_width": "0.6"})
            sym.setOpacity(0.42); cats.append(QgsRendererCategory(nome, sym, nome))
        g_vl.dataProvider().addFeatures(feats); g_vl.updateExtents(); g_vl.setRenderer(QgsCategorizedSymbolRenderer("gleba", cats))
        pal = QgsPalLayerSettings(); pal.fieldName = "gleba"; pal.enabled = True
        g_vl.setLabeling(QgsVectorLayerSimpleLabeling(pal)); g_vl.setLabelsEnabled(True)
        root = proj.layerTreeRoot()
        mg = root.findGroup("GEOWORK - PROJETO INCRA") or root.insertGroup(0, "GEOWORK - PROJETO INCRA")
        sg = mg.findGroup("01_VERTICES_E_PERIMETRO") or mg.addGroup("01_VERTICES_E_PERIMETRO")
        proj.addMapLayer(g_vl, False); sg.addLayer(g_vl)
        self._elevar_glebas_acima_fundo(g_vl)
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        self._cut_existing_ids, self._cut_created_ids = [], []
        if v_vl:
            c_cod, c_obs, c_tip, c_ord, c_e, c_n, c_z = self._v_campos(v_vl)
            existing_feats = [ft for ft in v_vl.getFeatures() if ft.hasGeometry()]
            prefixo, max_num = "KLKM-V-", 0
            for ft in existing_feats:
                val = str(ft[c_cod] or "").strip() if c_cod else ""
                m = re.match(r"^([A-Za-z0-9_]+-)?([VvMmPp])-?(\d+)$", val)
                if m and m.group(1): prefixo = f"{m.group(1)}V-"
                mv = re.match(r"^([A-Za-z0-9_]+-)?[Vv]-?(\d+)$", val)
                if mv: max_num = max(max_num, int(mv.group(2)))
            new_pts = []
            for g in parts:
                for pt in g.vertices():
                    pxy = QgsPointXY(pt.x(), pt.y())
                    if cut_union.distance(QgsGeometry.fromPointXY(pxy)) > 0.05: continue
                    match_ex = next((ef for ef in existing_feats if pxy.distance(self._pt_from_vfeat(ef, c_e, c_n)) < 0.50), None)
                    if match_ex:
                        if match_ex.id() not in self._cut_existing_ids: self._cut_existing_ids.append(match_ex.id())
                    elif not any(pxy.distance(p) < 0.05 for p in new_pts):
                        new_pts.append(pxy)
            if new_pts:
                v_seq, ord_seq, add_list = max_num + 1, v_vl.featureCount() + 1, []
                for pxy in new_pts:
                    nft = QgsFeature(v_vl.fields()); nft.setGeometry(QgsGeometry.fromPointXY(pxy))
                    if c_ord: nft[c_ord] = ord_seq
                    if c_cod: nft[c_cod] = f"{prefixo}{v_seq:04d}"
                    if c_tip: nft[c_tip] = "V"
                    if c_e: nft[c_e] = round(pxy.x(), 4)
                    if c_n: nft[c_n] = round(pxy.y(), 4)
                    if c_z: nft[c_z] = 0.0
                    if c_obs: nft[c_obs] = "DIVISAO GLEBA"
                    add_list.append(nft); v_seq += 1; ord_seq += 1
                ok, added_feats = v_vl.dataProvider().addFeatures(add_list)
                if ok: self._cut_created_ids = [af.id() for af in added_feats]
                v_vl.updateExtents(); v_vl.reload(); v_vl.triggerRepaint()
        proj.removeMapLayer(cut_vl.id())
        self.iface.mapCanvas().refreshAllLayers()
        self._refresh_glebas_table()
        self.iface.messageBar().pushMessage("GeoWork 2.3", f"Imóvel desmembrado em {len(parts)} glebas!", level=Qgis.Success, duration=4)
    def _execute_split(self):
        proj = QgsProject.instance()
        perim_vl = next(iter(([_resolver_camada_perimetro_2_3(proj)] if _resolver_camada_perimetro_2_3(proj) else [])), None)
        cut_vl = next(iter(proj.mapLayersByName("LINHA_CORTE_GLEBA")), None)
        if not perim_vl or not cut_vl:
            QMessageBox.warning(self, "Aviso", "Desenhe primeiro a linha de corte atravessando o perímetro.")
            return
        if cut_vl.isEditable(): cut_vl.commitChanges()
        p_feats = [f for f in perim_vl.getFeatures() if f.hasGeometry()]
        if not p_feats: return
        parts = [QgsGeometry.unaryUnion([f.geometry() for f in p_feats])]
        cut_geoms = []
        for c_ft in cut_vl.getFeatures():
            if not c_ft.hasGeometry(): continue
            cg = QgsGeometry(c_ft.geometry())
            if cut_vl.crs() != perim_vl.crs():
                cg.transform(QgsCoordinateTransform(cut_vl.crs(), perim_vl.crs(), proj))
            cut_geoms.append(cg)
            c_pts = next(iter(cg.asMultiPolyline()), []) if cg.isMultipart() else cg.asPolyline()
            if len(c_pts) < 2: continue
            nxt = []
            for g in parts:
                gc = QgsGeometry(g)
                res, new_g, _ = gc.splitGeometry(c_pts, True)
                if res == Qgis.GeometryOperationResult.Success and new_g:
                    nxt.append(gc); nxt.extend(new_g)
                else:
                    nxt.append(g)
            parts = nxt
        if len(parts) < 2 or not cut_geoms:
            QMessageBox.warning(self, "Aviso", "A linha de corte precisa atravessar o perímetro de um lado ao outro.")
            return
        cut_union = QgsGeometry.unaryUnion(cut_geoms)
        for old in proj.mapLayersByName("GLEBAS_DESMEMBRADAS"): proj.removeMapLayer(old.id())
        g_vl = QgsVectorLayer(f"Polygon?crs={perim_vl.crs().authid() or 'EPSG:31982'}", "GLEBAS_DESMEMBRADAS", "memory")
        g_vl.dataProvider().addAttributes([QgsField("gleba", QMetaType.Type.QString), QgsField("area_ha", QMetaType.Type.Double), QgsField("area_m2", QMetaType.Type.Double), QgsField("perimetro_m", QMetaType.Type.Double)])
        g_vl.updateFields()
        colors = ["#38BDF8", "#10B981", "#F59E0B", "#A855F7", "#EC4899"]
        cats, feats = [], []
        for idx, g in enumerate(parts, start=1):
            nome = f"GLEBA {idx:02d}"
            am2, pm = round(g.area(), 4), round(g.length(), 2)
            ft = QgsFeature(g_vl.fields()); ft.setGeometry(g); ft.setAttributes([nome, round(am2 / 10000.0, 4), am2, pm]); feats.append(ft)
            sym = QgsFillSymbol.createSimple({"color": colors[(idx - 1) % len(colors)], "outline_color": "#FFFFFF", "outline_width": "0.6"})
            sym.setOpacity(0.42); cats.append(QgsRendererCategory(nome, sym, nome))
        g_vl.dataProvider().addFeatures(feats); g_vl.updateExtents(); g_vl.setRenderer(QgsCategorizedSymbolRenderer("gleba", cats))
        pal = QgsPalLayerSettings(); pal.fieldName = "gleba"; pal.enabled = True
        g_vl.setLabeling(QgsVectorLayerSimpleLabeling(pal)); g_vl.setLabelsEnabled(True)
        root = proj.layerTreeRoot()
        mg = root.findGroup("GEOWORK - PROJETO INCRA") or root.insertGroup(0, "GEOWORK - PROJETO INCRA")
        sg = mg.findGroup("01_VERTICES_E_PERIMETRO") or mg.addGroup("01_VERTICES_E_PERIMETRO")
        proj.addMapLayer(g_vl, False); sg.addLayer(g_vl)
        self._elevar_glebas_acima_fundo(g_vl)
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        self._cut_existing_ids, self._cut_created_ids = [], []
        if v_vl:
            c_cod, c_obs, c_tip, c_ord, c_e, c_n, c_z = self._v_campos(v_vl)
            existing_feats = [ft for ft in v_vl.getFeatures() if ft.hasGeometry()]
            prefixo, max_num = "KLKM-V-", 0
            for ft in existing_feats:
                val = str(ft[c_cod] or "").strip() if c_cod else ""
                m = re.match(r"^([A-Za-z0-9_]+-)?([VvMmPp])-?(\d+)$", val)
                if m and m.group(1): prefixo = f"{m.group(1)}V-"
                mv = re.match(r"^([A-Za-z0-9_]+-)?[Vv]-?(\d+)$", val)
                if mv: max_num = max(max_num, int(mv.group(2)))
            new_pts = []
            for g in parts:
                for pt in g.vertices():
                    pxy = QgsPointXY(pt.x(), pt.y())
                    if cut_union.distance(QgsGeometry.fromPointXY(pxy)) > 0.05: continue
                    match_ex = next((ef for ef in existing_feats if pxy.distance(self._pt_from_vfeat(ef, c_e, c_n)) < 0.50), None)
                    if match_ex:
                        if match_ex.id() not in self._cut_existing_ids: self._cut_existing_ids.append(match_ex.id())
                    elif not any(pxy.distance(p) < 0.05 for p in new_pts):
                        new_pts.append(pxy)
            if new_pts:
                v_seq, ord_seq, add_list = max_num + 1, v_vl.featureCount() + 1, []
                for pxy in new_pts:
                    nft = QgsFeature(v_vl.fields()); nft.setGeometry(QgsGeometry.fromPointXY(pxy))
                    if c_ord: nft[c_ord] = ord_seq
                    if c_cod: nft[c_cod] = f"{prefixo}{v_seq:04d}"
                    if c_tip: nft[c_tip] = "V"
                    if c_e: nft[c_e] = round(pxy.x(), 4)
                    if c_n: nft[c_n] = round(pxy.y(), 4)
                    if c_z: nft[c_z] = 0.0
                    if c_obs: nft[c_obs] = "DIVISAO GLEBA"
                    add_list.append(nft); v_seq += 1; ord_seq += 1
                ok, added_feats = v_vl.dataProvider().addFeatures(add_list)
                if ok: self._cut_created_ids = [af.id() for af in added_feats]
                v_vl.updateExtents(); v_vl.reload(); v_vl.triggerRepaint()
        proj.removeMapLayer(cut_vl.id())
        self.iface.mapCanvas().refreshAllLayers()
        self._refresh_glebas_table()
        self.iface.messageBar().pushMessage("GeoWork 2.3", f"Imóvel desmembrado em {len(parts)} glebas!", level=Qgis.Success, duration=4)
    def _refresh_glebas_table(self):
        proj = QgsProject.instance()
        g_vl = next(iter(proj.mapLayersByName("GLEBAS_DESMEMBRADAS")), None)
        if not g_vl:
            self.table.setRowCount(0); self.tbl_verts.setRowCount(0); return
        feats = list(g_vl.getFeatures())
        self.table.setRowCount(len(feats))
        for r, ft in enumerate(feats):
            for c, val in enumerate([ft["gleba"], f"{ft['area_ha']:.4f}", f"{ft['area_m2']:,.2f}", f"{ft['perimetro_m']:,.2f}"]):
                self.table.setItem(r, c, QTableWidgetItem(str(val)))
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        if v_vl:
            c_cod, c_obs, _, _, c_e, c_n, _ = self._v_campos(v_vl)
            ex_ids = getattr(self, "_cut_existing_ids", [])
            cr_ids = getattr(self, "_cut_created_ids", [])
            v_feats = [ft for ft in v_vl.getFeatures() if (c_obs and str(ft[c_obs] or "") == "DIVISAO GLEBA") or ft.id() in ex_ids or ft.id() in cr_ids]
            self.tbl_verts.setRowCount(len(v_feats))
            for r, ft in enumerate(v_feats):
                p1 = self._pt_from_vfeat(ft, c_e, c_n)
                cod_atual = str(ft[c_cod] or "-") if c_cod else f"V-{ft.id()}"
                if r + 1 < len(v_feats):
                    p2 = self._pt_from_vfeat(v_feats[r + 1], c_e, c_n)
                    v_next = str(v_feats[r + 1][c_cod] or "-") if c_cod else f"V-{v_feats[r + 1].id()}"
                    dist_s, az_s = f"{p1.distance(p2):.2f}", self._azimute_dms(p1, p2)
                else:
                    v_next, dist_s, az_s = "-", "-", "-"
                for c, val in enumerate([cod_atual, v_next, f"{p1.x():.4f}", f"{p1.y():.4f}", dist_s, az_s]):
                    self.tbl_verts.setItem(r, c, QTableWidgetItem(str(val)))

    def _revert_split(self):
        proj = QgsProject.instance()
        for name in ("GLEBAS_DESMEMBRADAS", "LINHA_CORTE_GLEBA"):
            for lyr in proj.mapLayersByName(name):
                if lyr.isEditable(): lyr.rollBack()
                proj.removeMapLayer(lyr.id())
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        if v_vl:
            _, c_obs, _, _, _, _, _ = self._v_campos(v_vl)
            cr_ids = getattr(self, "_cut_created_ids", [])
            del_ids = sorted(set(int(ft.id()) for ft in v_vl.getFeatures() if (c_obs and str(ft[c_obs] or "") == "DIVISAO GLEBA") or ft.id() in cr_ids))
            if del_ids:
                v_vl.removeSelection()
                if v_vl.isEditable(): v_vl.rollBack()
                src = v_vl.source()
                if ".gpkg" in src.lower():
                    import sqlite3
                    partes = src.split("|")
                    gpkg_path = next(iter(partes), "")
                    tbl_name = next((p.split("=")[1] for p in partes[1:] if p.startswith("layername=")), v_vl.name())
                    conn = sqlite3.connect(gpkg_path)
                    cur = conn.cursor()
                    q_marks = ",".join("?" for _ in del_ids)
                    cur.execute(f'DELETE FROM "{tbl_name}" WHERE fid IN ({q_marks})', del_ids)
                    conn.commit(); conn.close()
                else:
                    v_vl.dataProvider().deleteFeatures(del_ids)
                v_vl.updateExtents(); v_vl.reload(); v_vl.triggerRepaint()
        self._cut_existing_ids, self._cut_created_ids = [], []
        self.iface.mapCanvas().refreshAllLayers()
        self._refresh_glebas_table()
        self.iface.messageBar().pushMessage("GeoWork 2.3", "Desmembramento e vértices virtuais removidos!", level=Qgis.Warning, duration=3)
    def _refresh_glebas_table(self):
        proj = QgsProject.instance()
        g_vl = next(iter(proj.mapLayersByName("GLEBAS_DESMEMBRADAS")), None)
        if not g_vl:
            self.table.setRowCount(0); self.tbl_verts.setRowCount(0); return
        feats = list(g_vl.getFeatures())
        self.table.setRowCount(len(feats))
        for r, ft in enumerate(feats):
            for c, val in enumerate([ft["gleba"], f"{ft['area_ha']:.4f}", f"{ft['area_m2']:,.2f}", f"{ft['perimetro_m']:,.2f}"]):
                self.table.setItem(r, c, QTableWidgetItem(str(val)))
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        if v_vl:
            c_cod, c_obs, _, _, c_e, c_n, _ = self._v_campos(v_vl)
            ex_ids = getattr(self, "_cut_existing_ids", [])
            cr_ids = getattr(self, "_cut_created_ids", [])
            v_feats = [ft for ft in v_vl.getFeatures() if (c_obs and str(ft[c_obs] or "") == "DIVISAO GLEBA") or ft.id() in ex_ids or ft.id() in cr_ids]
            self.tbl_verts.setRowCount(len(v_feats))
            for r, ft in enumerate(v_feats):
                p1 = self._pt_from_vfeat(ft, c_e, c_n)
                cod_atual = str(ft[c_cod] or "-") if c_cod else f"V-{ft.id()}"
                if r + 1 < len(v_feats):
                    p2 = self._pt_from_vfeat(v_feats[r + 1], c_e, c_n)
                    v_next = str(v_feats[r + 1][c_cod] or "-") if c_cod else f"V-{v_feats[r + 1].id()}"
                    dist_s, az_s = f"{p1.distance(p2):.2f}", self._azimute_dms(p1, p2)
                else:
                    v_next, dist_s, az_s = "-", "-", "-"
                for c, val in enumerate([cod_atual, v_next, f"{p1.x():.4f}", f"{p1.y():.4f}", dist_s, az_s]):
                    self.tbl_verts.setItem(r, c, QTableWidgetItem(str(val)))

    def _revert_split(self):
        proj = QgsProject.instance()
        for name in ("GLEBAS_DESMEMBRADAS", "LINHA_CORTE_GLEBA"):
            for lyr in proj.mapLayersByName(name):
                if lyr.isEditable(): lyr.rollBack()
                proj.removeMapLayer(lyr.id())
        v_vl = next(iter(proj.mapLayersByName("VERTICES_IMOVEL")), None)
        if v_vl:
            _, c_obs, _, _, _, _, _ = self._v_campos(v_vl)
            cr_ids = getattr(self, "_cut_created_ids", [])
            del_ids = sorted(set(int(ft.id()) for ft in v_vl.getFeatures() if (c_obs and str(ft[c_obs] or "") == "DIVISAO GLEBA") or ft.id() in cr_ids))
            if del_ids:
                v_vl.removeSelection()
                if v_vl.isEditable(): v_vl.rollBack()
                src = v_vl.source()
                if ".gpkg" in src.lower():
                    import sqlite3
                    partes = src.split("|")
                    gpkg_path = next(iter(partes), "")
                    tbl_name = next((p.split("=")[1] for p in partes[1:] if p.startswith("layername=")), v_vl.name())
                    conn = sqlite3.connect(gpkg_path)
                    cur = conn.cursor()
                    q_marks = ",".join("?" for _ in del_ids)
                    cur.execute(f'DELETE FROM "{tbl_name}" WHERE fid IN ({q_marks})', del_ids)
                    conn.commit(); conn.close()
                else:
                    v_vl.dataProvider().deleteFeatures(del_ids)
                v_vl.updateExtents(); v_vl.reload(); v_vl.triggerRepaint()
        self._cut_existing_ids, self._cut_created_ids = [], []
        self.iface.mapCanvas().refreshAllLayers()
        self._refresh_glebas_table()
        self.iface.messageBar().pushMessage("GeoWork 2.3", "Desmembramento e vértices virtuais removidos!", level=Qgis.Warning, duration=3)