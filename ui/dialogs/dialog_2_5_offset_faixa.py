import math, re
from qgis.PyQt.QtCore import Qt, QMetaType
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView, QLabel, QComboBox,
    QDoubleSpinBox, QCheckBox, QPushButton, QFrame, QMessageBox
)
from qgis.core import (
    Qgis, QgsProject, QgsVectorLayer, QgsFeature, QgsGeometry,
    QgsField, QgsFillSymbol, QgsLineSymbol, QgsWkbTypes, QgsPointXY,
    QgsCoordinateReferenceSystem, QgsCoordinateTransform
)
from ..styles.theme import DARK_SLATE_QSS

class DialogOffsetFaixa(QDialog):
    def _buscar_perimetro_ativo(self):
        from qgis.core import QgsMapLayerType
        exato = self._find_layer_by_name("PERIMETRO_IMOVEL")
        if exato is not None and exato.featureCount() > 0:
            return exato
        for lyr in QgsProject.instance().mapLayers().values():
            if (
                lyr.type() == QgsMapLayerType.VectorLayer
                and lyr.geometryType() == 2
                and lyr.featureCount() > 0
                and lyr.name().strip().upper().startswith("PERIMETRO")
            ):
                return lyr
        return None

    def _garantir_categoria_v_2_5(self, vl):
        from qgis.core import QgsCategorizedSymbolRenderer, QgsMarkerSymbol, QgsRendererCategory
        if vl is None:
            return
        rend = vl.renderer()
        if not isinstance(rend, QgsCategorizedSymbolRenderer):
            return
        for i, c in enumerate(rend.categories()):
            if str(c.value()).strip().upper() == "V":
                rend.updateCategoryRenderState(i, True)
                return
        sym = QgsMarkerSymbol.createSimple({
            "name": "triangle",
            "color": "#F59E0B",
            "outline_color": "#0F172A",
            "outline_width": "0.5",
            "size": "3.4",
        })
        rend.addCategory(QgsRendererCategory("V", sym, "Vértice Virtual (V)", True))

    def _elevar_acima_fundo_2_5(self, vl):
        if vl is None:
            return
        from qgis.core import QgsMapLayerType
        root = QgsProject.instance().layerTreeRoot()
        vl.setOpacity(1.0)
        vl.setScaleBasedVisibility(False)
        cur = root.findLayer(vl.id())
        if cur is not None:
            cur.setItemVisibilityCheckedParentRecursive(True)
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
        self._ultimos_fids_vertices = []
        self._propagando_selecao = False
        self._camadas_conectadas = set()
        self.setWindowTitle("2.5 Criar Offset / Faixa de Domínio e APP")
        self.setMinimumWidth(660)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()
        self._populate_layers()
        self._populate_vertices()
        self._conectar_selecao_em_grupo()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)

        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("2.5 CRIAR OFFSET / FAIXA DE DOMÍNIO, LINHA PARALELA E NOVOS VÉRTICES")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #10B981;")
        s = QLabel("Gera faixas (APP/Domínio), desloca trechos de vértices ou linhas selecionadas no mapa e lista os novos vértices.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t); hlay.addWidget(s)
        main.addWidget(hdr)

        grp_orig = QGroupBox("1. Origem da Geometria / Seleção no Mapa")
        form_orig = QFormLayout(grp_orig)

        self.cmb_modo = QComboBox()
        self.cmb_modo.addItem("Trecho Segmentado de Vértices do Perímetro (Combo ou Seleção no Mapa)", "VERTICES")
        self.cmb_modo.addItem("Camada Base ou Linhas/Polígonos Selecionados no Mapa", "LAYER")
        self.cmb_modo.currentIndexChanged.connect(self._on_modo_changed)

        lay_src = QHBoxLayout()
        self.cmb_src = QComboBox()
        self.btn_pick_map = QPushButton("Selecionar no Mapa")
        self.btn_pick_map.setStyleSheet("background-color: #0284C7; color: white; font-weight: bold; padding: 5px 10px; border-radius: 4px;")
        self.btn_pick_map.clicked.connect(self._ativar_selecao_mapa)
        lay_src.addWidget(self.cmb_src, 1); lay_src.addWidget(self.btn_pick_map)

        self.w_verts = QFrame()
        lay_v = QHBoxLayout(self.w_verts)
        lay_v.setContentsMargins(0, 0, 0, 0)
        self.cmb_v_ini = QComboBox(); self.cmb_v_fim = QComboBox()
        self.chk_v_inv = QCheckBox("Inverter")
        self.btn_sync_v = QPushButton("Usar Vértices Selecionados")
        self.btn_sync_v.setStyleSheet("background-color: #334155; color: #38BDF8; font-weight: bold; padding: 4px 8px; border-radius: 4px;")
        self.btn_sync_v.clicked.connect(self._sincronizar_vertices_selecionados)
        lay_v.addWidget(QLabel("De:")); lay_v.addWidget(self.cmb_v_ini, 1)
        lay_v.addWidget(QLabel("Até:")); lay_v.addWidget(self.cmb_v_fim, 1)
        lay_v.addWidget(self.chk_v_inv); lay_v.addWidget(self.btn_sync_v)

        form_orig.addRow("Modo de Captura:", self.cmb_modo)
        form_orig.addRow("Segmento de Vértices:", self.w_verts)
        form_orig.addRow("Camada Base / Mapa:", lay_src)
        main.addWidget(grp_orig)

        grp = QGroupBox("2. Parâmetros do Offset (Polígono de Faixa + Linha e Vértices)")
        form = QFormLayout(grp)

        self.cmb_tipo = QComboBox()
        for lbl, lyr_n, dist, col in [
            ("APP Marginal de Córrego/Rio (30 m - Código Florestal)", "FAIXA_APP_MARGINAL", 30.0, "#10B981"),
            ("APP de Rio Médio / Nascente (50 m)", "FAIXA_APP_50M", 50.0, "#059669"),
            ("Faixa de Domínio de Rodovia / Estrada (15 m)", "FAIXA_DOMINIO_VIA", 15.0, "#F59E0B"),
            ("Servidão Administrativa / Rede Elétrica (20 m)", "FAIXA_SERVIDAO", 20.0, "#A855F7"),
            ("Offset de Divisa / Linha Paralela Personalizada", "FAIXA_OFFSET_CUSTOM", 10.0, "#38BDF8"),
        ]:
            self.cmb_tipo.addItem(lbl, (lyr_n, dist, col))
        self.cmb_tipo.currentIndexChanged.connect(self._on_preset_changed)

        self.spn_dist = QDoubleSpinBox()
        self.spn_dist.setRange(0.10, 5000.0); self.spn_dist.setDecimals(2); self.spn_dist.setSuffix(" m"); self.spn_dist.setValue(30.0)

        self.cmb_side = QComboBox()
        self.cmb_side.addItem("Interno ao Perímetro (Para dentro do polígono)", "INTERNAL")
        self.cmb_side.addItem("Externo ao Perímetro (Para fora do polígono)", "EXTERNAL")
        self.cmb_side.addItem("Ambos os Lados (Buffer Completo)", "BOTH")
        self.cmb_side.addItem("Apenas Lado Esquerdo (Offset Unilateral)", "LEFT")
        self.cmb_side.addItem("Apenas Lado Direito (Offset Unilateral)", "RIGHT")

        self.chk_only_sel = QCheckBox("Aplicar apenas nas feições selecionadas no mapa (se houver)")
        self.chk_only_sel.setChecked(True)
        self.chk_clip = QCheckBox("Gerar Polígono de Faixa (recortado pelo PERIMETRO_IMOVEL se interno)")
        self.chk_clip.setChecked(True)
        self.chk_gen_verts = QCheckBox("Gerar Linha Paralela e Novos Vértices na camada VERTICES_IMOVEL (sequência V-0001...)")
        self.chk_gen_verts.setChecked(True)
        self.chk_gen_verts.setStyleSheet("color: #38BDF8; font-weight: bold;")

        form.addRow("Finalidade / Predefinição:", self.cmb_tipo)
        form.addRow("Distância / Largura do Offset:", self.spn_dist)
        form.addRow("Direção / Lado do Offset:", self.cmb_side)
        form.addRow("", self.chk_only_sel); form.addRow("", self.chk_clip); form.addRow("", self.chk_gen_verts)
        main.addWidget(grp)

        grp_tab = QGroupBox("3. Vértices Virtuais Implantados no Offset")
        v_tab = QVBoxLayout(grp_tab)

        self.tbl_vertices = QTableWidget(0, 6)
        self.tbl_vertices.setHorizontalHeaderLabels([
            "Código Vértice", "Vértice Seguinte", "Este X (m)", "Norte Y (m)", "Distância (m)", "Azimute"
        ])
        self.tbl_vertices.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_vertices.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_vertices.setEditTriggers(QAbstractItemView.DoubleClicked)
        self.tbl_vertices.setMinimumHeight(145)
        v_tab.addWidget(self.tbl_vertices)

        bar_tab = QHBoxLayout()
        self.lbl_resumo = QLabel("Pronto para gerar offset e listar os novos vértices.")
        self.lbl_resumo.setStyleSheet("font-size: 11px; color: #94A3B8;")

        self.btn_save_v = QPushButton("Salvar na Camada")
        self.btn_save_v.setStyleSheet("background-color: #0284C7; color: white; font-weight: bold; padding: 5px 12px; border-radius: 4px;")
        self.btn_save_v.clicked.connect(self._salvar_vertices_tabela)

        bar_tab.addWidget(self.lbl_resumo, 1); bar_tab.addWidget(self.btn_save_v)
        v_tab.addLayout(bar_tab)
        main.addWidget(grp_tab)

        btn_lay = QHBoxLayout()
        self.btn_revert = QPushButton("Reverter Último")
        self.btn_revert.setStyleSheet("background-color: #DC2626; color: white; font-weight: bold; padding: 8px 12px; border-radius: 5px;")
        self.btn_revert.clicked.connect(self._on_revert)

        self.btn_del_map = QPushButton("Excluir Selecionados no Mapa")
        self.btn_del_map.setStyleSheet("background-color: #991B1B; color: white; font-weight: bold; padding: 8px 12px; border-radius: 5px;")
        self.btn_del_map.clicked.connect(self._excluir_selecionados_mapa)

        self.btn_close = QPushButton("Fechar")
        self.btn_close.clicked.connect(self.close)

        self.btn_run = QPushButton("Gerar Offset / Vértices")
        self.btn_run.setStyleSheet("background-color: #10B981; color: #0F172A; font-weight: bold; padding: 8px 16px; border-radius: 5px;")
        self.btn_run.clicked.connect(self._on_generate)

        btn_lay.addWidget(self.btn_revert); btn_lay.addWidget(self.btn_del_map); btn_lay.addStretch(); btn_lay.addWidget(self.btn_close); btn_lay.addWidget(self.btn_run)
        main.addLayout(btn_lay)
        self._on_modo_changed()

    def _on_modo_changed(self):
        eh_vert = (self.cmb_modo.currentData() == "VERTICES")
        self.w_verts.setVisible(eh_vert); self.cmb_src.setEnabled(not eh_vert); self.chk_only_sel.setEnabled(not eh_vert)

    def _populate_layers(self):
        self.cmb_src.clear()
        for lyr in QgsProject.instance().mapLayers().values():
            if isinstance(lyr, QgsVectorLayer):
                self.cmb_src.addItem(f"{lyr.name()} [{QgsWkbTypes.displayString(lyr.wkbType())}]", lyr.id())

    def _find_layer_by_name(self, target_name):
        for lyr in QgsProject.instance().mapLayers().values():
            if isinstance(lyr, QgsVectorLayer) and lyr.name().strip().upper() == target_name.upper():
                return lyr
        return None

    def _populate_vertices(self):
        self.cmb_v_ini.clear(); self.cmb_v_fim.clear()
        v_lyr = self._find_layer_by_name("VERTICES_IMOVEL")
        if not v_lyr: return
        for idx, f in enumerate(sorted(v_lyr.getFeatures(), key=lambda f: f.id())):
            cod = next((str(f[fld]) for fld in ["vertice", "codigo", "nome", "id", "ponto"] if fld in f.fields().names() and f[fld]), f"Vértice {idx + 1}")
            pt = QgsPointXY(f.geometry().asPoint())
            self.cmb_v_ini.addItem(f"{idx + 1:02d} - {cod}", (f.id(), pt))
            self.cmb_v_fim.addItem(f"{idx + 1:02d} - {cod}", (f.id(), pt))
        if self.cmb_v_fim.count() > 1:
            self.cmb_v_fim.setCurrentIndex(min(6, self.cmb_v_fim.count() - 1))

    def _sincronizar_vertices_selecionados(self):
        v_lyr = self._find_layer_by_name("VERTICES_IMOVEL")
        if not v_lyr or v_lyr.selectedFeatureCount() < 2:
            QMessageBox.information(self, "Seleção no Mapa", "Selecione pelo menos 2 vértices da camada VERTICES_IMOVEL no mapa.")
            return
        sel_ids = set(v_lyr.selectedFeatureIds())
        indices = [i for i in range(self.cmb_v_ini.count()) if self.cmb_v_ini.itemData(i)[0] in sel_ids]
        if len(indices) >= 2:
            self.cmb_v_ini.setCurrentIndex(min(indices)); self.cmb_v_fim.setCurrentIndex(max(indices))
            self.lbl_resumo.setText(f"Trecho selecionado: {self.cmb_v_ini.currentText()} até {self.cmb_v_fim.currentText()}.")

    def _ativar_selecao_mapa(self):
        alvo = self._find_layer_by_name("VERTICES_IMOVEL") if self.cmb_modo.currentData() == "VERTICES" else QgsProject.instance().mapLayer(self.cmb_src.currentData())
        if not alvo: return
        self.iface.setActiveLayer(alvo); self.hide(); self.iface.actionSelect().trigger()
        self.iface.messageBar().pushMessage("GeoWork Tools", f"Selecione no mapa feições de '{alvo.name()}' e clique em 2.5 novamente.", level=Qgis.Info, duration=8)

    def _on_preset_changed(self):
        if self.cmb_tipo.currentData(): self.spn_dist.setValue(self.cmb_tipo.currentData()[1])
    def _calc_azimute_dms(self, p1, p2):
        dx, dy = p2.x() - p1.x(), p2.y() - p1.y()
        dist = math.hypot(dx, dy)
        az = math.degrees(math.atan2(dx, dy)) % 360.0
        g = int(az); m_f = (az - g) * 60.0; m = int(m_f); s = (m_f - m) * 60.0
        return dist, f"{g:03d}°{m:02d}'{s:05.2f}\""

    def _atualizar_tabela_vertices(self, lista_itens):
        self.tbl_vertices.setRowCount(0)
        for i, (fid, cod, pt) in enumerate(lista_itens):
            row = self.tbl_vertices.rowCount(); self.tbl_vertices.insertRow(row)
            if i + 1 < len(lista_itens):
                _, cod_seg, pt_seg = lista_itens[i + 1]
                dist_seg, az_str = self._calc_azimute_dms(pt, pt_seg); dist_txt = f"{dist_seg:.2f}"
            else:
                cod_seg, dist_txt, az_str = "-", "-", "-"
            it_cod = QTableWidgetItem(cod); it_cod.setData(Qt.UserRole, fid)
            self.tbl_vertices.setItem(row, 0, it_cod); self.tbl_vertices.setItem(row, 1, QTableWidgetItem(cod_seg))
            self.tbl_vertices.setItem(row, 2, QTableWidgetItem(f"{pt.x():.3f}")); self.tbl_vertices.setItem(row, 3, QTableWidgetItem(f"{pt.y():.3f}"))
            self.tbl_vertices.setItem(row, 4, QTableWidgetItem(dist_txt)); self.tbl_vertices.setItem(row, 5, QTableWidgetItem(az_str))

    def _conectar_selecao_em_grupo(self):
        pass

    def _coletar_grupo_por_ponto_ou_selecao(self, pt_mapa=None, tol_mapa=0.5):
        v_lyr = self._find_layer_by_name("VERTICES_IMOVEL")
        camadas_faixa = [lyr for lyr in QgsProject.instance().mapLayers().values() if isinstance(lyr, QgsVectorLayer) and "FAIXA_" in lyr.name().upper()]
        campo_cod = next((c for c in ["vertice", "codigo", "nome", "ponto"] if v_lyr and c in v_lyr.fields().names()), None)
        canvas_crs = self.iface.mapCanvas().mapSettings().destinationCrs()

        def _pt_no_crs(lyr, pt):
            if lyr.crs() == canvas_crs:
                return pt
            return QgsCoordinateTransform(canvas_crs, lyr.crs(), QgsProject.instance()).transform(pt)

        def _tol_no_crs(lyr, px=12.0):
            mup = self.iface.mapCanvas().mapUnitsPerPixel() * px
            if lyr.crs().isGeographic() and not canvas_crs.isGeographic():
                return mup / 111320.0
            if not lyr.crs().isGeographic() and canvas_crs.isGeographic():
                return mup * 111320.0
            return mup

        semente_geoms, lotes_alvo = [], set()
        if pt_mapa is not None:
            for lyr in camadas_faixa:
                pt_l, tol_l = _pt_no_crs(lyr, pt_mapa), _tol_no_crs(lyr, 14.0)
                pt_g = QgsGeometry.fromPointXY(pt_l)
                for f in lyr.getFeatures():
                    if f.hasGeometry() and f.geometry().distance(pt_g) <= tol_l:
                        semente_geoms.append((lyr.crs(), f.geometry()))
                        for fn in f.fields().names():
                            if str(f[fn]).startswith("OFFSET_"):
                                lotes_alvo.add(str(f[fn]))
            if v_lyr:
                pt_v, tol_v = _pt_no_crs(v_lyr, pt_mapa), _tol_no_crs(v_lyr, 14.0)
                pt_g = QgsGeometry.fromPointXY(pt_v)
                for f in v_lyr.getFeatures():
                    cod_v = str(f[campo_cod]) if (campo_cod and f[campo_cod]) else ""
                    if ("-V-" in cod_v.upper() or cod_v.upper().startswith("V-")) and f.hasGeometry() and f.geometry().distance(pt_g) <= tol_v:
                        semente_geoms.append((v_lyr.crs(), f.geometry()))
                        for fn in f.fields().names():
                            if str(f[fn]).startswith("OFFSET_"):
                                lotes_alvo.add(str(f[fn]))
        else:
            for lyr in ([v_lyr] if v_lyr else []) + camadas_faixa:
                if lyr.selectedFeatureCount() > 0:
                    for f in lyr.selectedFeatures():
                        if f.hasGeometry():
                            semente_geoms.append((lyr.crs(), f.geometry()))
                        for fn in f.fields().names():
                            if str(f[fn]).startswith("OFFSET_"):
                                lotes_alvo.add(str(f[fn]))

        fids_faixa_map = {lyr.id(): set() for lyr in camadas_faixa}
        fids_v = set()
        if not semente_geoms and not lotes_alvo:
            return v_lyr, fids_v, camadas_faixa, fids_faixa_map

        mudou = True
        while mudou:
            mudou = False
            for lyr in camadas_faixa:
                tol_l = _tol_no_crs(lyr, 4.0)
                for f in lyr.getFeatures():
                    if f.id() in fids_faixa_map[lyr.id()] or not f.hasGeometry():
                        continue
                    m_lote = any(str(f[fn]) in lotes_alvo for fn in f.fields().names() if f[fn] is not None)
                    m_geom = False
                    for src_crs, sg in semente_geoms:
                        g_cmp = QgsGeometry(sg)
                        if src_crs != lyr.crs():
                            g_cmp.transform(QgsCoordinateTransform(src_crs, lyr.crs(), QgsProject.instance()))
                        if f.geometry().distance(g_cmp) <= tol_l:
                            m_geom = True
                            break
                    if m_lote or m_geom:
                        fids_faixa_map[lyr.id()].add(f.id())
                        semente_geoms.append((lyr.crs(), f.geometry()))
                        mudou = True

            if v_lyr:
                tol_v = _tol_no_crs(v_lyr, 4.0)
                for f in v_lyr.getFeatures():
                    if f.id() in fids_v or not f.hasGeometry():
                        continue
                    cod_v = str(f[campo_cod]) if (campo_cod and f[campo_cod]) else ""
                    if not ("-V-" in cod_v.upper() or cod_v.upper().startswith("V-")):
                        continue
                    m_lote = any(str(f[fn]) in lotes_alvo for fn in f.fields().names() if f[fn] is not None)
                    m_geom = False
                    for src_crs, sg in semente_geoms:
                        g_cmp = QgsGeometry(sg)
                        if src_crs != v_lyr.crs():
                            g_cmp.transform(QgsCoordinateTransform(src_crs, v_lyr.crs(), QgsProject.instance()))
                        if f.geometry().distance(g_cmp) <= tol_v:
                            m_geom = True
                            break
                    if m_lote or m_geom:
                        fids_v.add(f.id())
                        semente_geoms.append((v_lyr.crs(), f.geometry()))
                        mudou = True

        return v_lyr, fids_v, camadas_faixa, fids_faixa_map

    def _restaurar_janela(self):
        self.setModal(False)
        self.show()
        self.raise_()
        self.activateWindow()

    def _on_mapa_clicado_grupo(self, pt_mapa, button):
        from qgis.PyQt.QtCore import QTimer
        canvas = self.iface.mapCanvas()
        tol = canvas.mapUnitsPerPixel() * 12.0
        v_lyr, fids_v, camadas_faixa, fids_faixa_map = self._coletar_grupo_por_ponto_ou_selecao(pt_mapa, tol)
        if v_lyr:
            v_lyr.selectByIds(list(fids_v))
        total_faixa = 0
        for lyr in camadas_faixa:
            ids = list(fids_faixa_map[lyr.id()])
            lyr.selectByIds(ids)
            total_faixa += len(ids)
        canvas.unsetMapTool(self._tool_clique_grupo)
        canvas.refresh()
        if fids_v or total_faixa:
            self.lbl_resumo.setText(f"Grupo selecionado ({len(fids_v)} vértices + {total_faixa} linha/faixa). Clique em 'Excluir Selecionados no Mapa' para apagar!")
        else:
            self.lbl_resumo.setText("Nenhum offset encontrado no ponto clicado.")
        QTimer.singleShot(20, self._restaurar_janela)

    def _apagar_feicoes_seguro(self, lyr, ids):
        if not lyr or not ids:
            return
        ids_unicos = sorted(set(int(i) for i in ids))
        lyr.removeSelection()
        if lyr.isEditable():
            lyr.rollBack()
        src = lyr.source()
        if ".gpkg" in src.lower():
            import sqlite3
            partes = src.split("|")
            gpkg_path = partes[0]
            tbl_name = next((p.split("=")[1] for p in partes[1:] if p.startswith("layername=")), lyr.name())
            conn = sqlite3.connect(gpkg_path)
            cur = conn.cursor()
            q_marks = ",".join("?" for _ in ids_unicos)
            cur.execute(f'DELETE FROM "{tbl_name}" WHERE fid IN ({q_marks})', ids_unicos)
            conn.commit()
            conn.close()
        else:
            lyr.dataProvider().deleteFeatures(ids_unicos)
        lyr.updateExtents()
        lyr.reload()
        lyr.triggerRepaint()

    def _excluir_selecionados_mapa(self):
        from qgis.gui import QgsMapToolEmitPoint
        v_lyr, fids_v_del, camadas_faixa, fids_faixa_map = self._coletar_grupo_por_ponto_ou_selecao()
        total_faixa = sum(len(ids) for ids in fids_faixa_map.values())

        if not fids_v_del and total_faixa == 0:
            canvas = self.iface.mapCanvas()
            self._tool_clique_grupo = QgsMapToolEmitPoint(canvas)
            self._tool_clique_grupo.canvasClicked.connect(self._on_mapa_clicado_grupo)
            self.setModal(False)
            self.hide()
            canvas.setMapTool(self._tool_clique_grupo)
            self.iface.messageBar().pushMessage(
                "GeoWork Tools",
                "Clique no mapa sobre QUALQUER vértice ou segmento da linha: o grupo ficará amarelo e a janela reabrirá!",
                level=Qgis.Info,
                duration=10
            )
            return

        for lyr in camadas_faixa:
            ids = list(fids_faixa_map[lyr.id()])
            if ids:
                self._apagar_feicoes_seguro(lyr, ids)
                if lyr.featureCount() == 0:
                    QgsProject.instance().removeMapLayer(lyr.id())

        if v_lyr and fids_v_del:
            self._apagar_feicoes_seguro(v_lyr, fids_v_del)

        for r in range(self.tbl_vertices.rowCount() - 1, -1, -1):
            if self.tbl_vertices.item(r, 0).data(Qt.UserRole) in fids_v_del:
                self.tbl_vertices.removeRow(r)
        self._populate_vertices()
        self.iface.mapCanvas().refresh()
        self.iface.messageBar().clearWidgets(); self.iface.messageBar().clearWidgets(); self.lbl_resumo.setText(f"Grupo completo excluído ({len(fids_v_del)} vértices + {total_faixa} linha/faixa)!")
    def _salvar_vertices_tabela(self):
        v_lyr = self._find_layer_by_name("VERTICES_IMOVEL")
        if not v_lyr or self.tbl_vertices.rowCount() == 0: return
        campo_cod = next((c for c in ["vertice", "codigo", "nome", "ponto"] if c in v_lyr.fields().names()), None)
        v_lyr.startEditing()
        for r in range(self.tbl_vertices.rowCount()):
            it_cod = self.tbl_vertices.item(r, 0); fid = it_cod.data(Qt.UserRole)
            if fid is not None and campo_cod: v_lyr.changeAttributeValue(fid, v_lyr.fields().indexFromName(campo_cod), it_cod.text().strip())
        v_lyr.commitChanges(); self._populate_vertices(); self.iface.mapCanvas().refresh()
        self.lbl_resumo.setText(f"Salvo! {self.tbl_vertices.rowCount()} vértice(s) confirmados em VERTICES_IMOVEL.")

    def _on_revert(self):
        self.iface.messageBar().clearWidgets()
        lyr_name = self.cmb_tipo.currentData()[0]
        for nome_alvo in [lyr_name, f"{lyr_name}_LINHA"]:
            for lyr in list(QgsProject.instance().mapLayers().values()):
                if lyr.name() == nome_alvo:
                    QgsProject.instance().removeMapLayer(lyr.id())
        v_lyr = self._find_layer_by_name("VERTICES_IMOVEL")
        if v_lyr and self._ultimos_fids_vertices:
            self._apagar_feicoes_seguro(v_lyr, self._ultimos_fids_vertices)
            self._ultimos_fids_vertices = []
            self._populate_vertices()
        self.tbl_vertices.setRowCount(0)
        self.iface.mapCanvas().refresh()
        self.lbl_resumo.setText("Último offset e vértices revertidos com sucesso.")

    def _build_segment_from_vertices(self):
        total = self.cmb_v_ini.count()
        if total < 2: return None, None
        i1, i2, inv = self.cmb_v_ini.currentIndex(), self.cmb_v_fim.currentIndex(), self.chk_v_inv.isChecked()
        pts, idx = [], i1
        while True:
            pts.append(self.cmb_v_ini.itemData(idx)[1])
            if idx == i2: break
            idx = (idx - 1 + total) % total if inv else (idx + 1) % total
        return (QgsGeometry.fromPolylineXY(pts), self._find_layer_by_name("VERTICES_IMOVEL").crs().authid()) if len(pts) >= 2 else (None, None)

    def _gerar_linha_e_vertices_paralelos(self, geoms_base, dist, side, perim_geom, crs_auth, lyr_name, hex_color, lote_id):
        linhas_offset = []
        for g in geoms_base:
            g_line = g if g.type() == QgsWkbTypes.LineGeometry else g.convertToType(QgsWkbTypes.LineGeometry, False)
            if not g_line or g_line.isEmpty(): continue
            c_esq, c_dir = g_line.offsetCurve(dist, 8, Qgis.JoinStyle.Miter, 2.0), g_line.offsetCurve(-dist, 8, Qgis.JoinStyle.Miter, 2.0)
            if side == "LEFT" and c_esq and not c_esq.isEmpty(): linhas_offset.append(c_esq)
            elif side == "RIGHT" and c_dir and not c_dir.isEmpty(): linhas_offset.append(c_dir)
            elif side == "BOTH":
                if c_esq and not c_esq.isEmpty(): linhas_offset.append(c_esq)
                if c_dir and not c_dir.isEmpty(): linhas_offset.append(c_dir)
            elif side in ("INTERNAL", "EXTERNAL") and perim_geom:
                for cand in (c_esq, c_dir):
                    if cand and not cand.isEmpty():
                        dentro = perim_geom.contains(cand.interpolate(cand.length() / 2.0))
                        if (side == "INTERNAL" and dentro) or (side == "EXTERNAL" and not dentro): linhas_offset.append(cand); break
        if not linhas_offset: return 0

        nome_linha = f"{lyr_name}_LINHA"
        l_lyr = self._find_layer_by_name(nome_linha)
        if not l_lyr:
            l_lyr = QgsVectorLayer(f"MultiLineString?crs={crs_auth}", nome_linha, "memory")
            l_lyr.dataProvider().addAttributes([QgsField("offset_m", QMetaType.Type.Double), QgsField("lado", QMetaType.Type.QString), QgsField("lote_id", QMetaType.Type.QString)])
            l_lyr.updateFields()
            l_lyr.renderer().setSymbol(QgsLineSymbol.createSimple({"color": hex_color, "width": "0.8", "line_style": "dash"}))
            QgsProject.instance().addMapLayer(l_lyr, False); QgsProject.instance().layerTreeRoot().insertLayer(0, l_lyr); self._elevar_acima_fundo_2_5(l_lyr)
        g_multi = QgsGeometry.unaryUnion(linhas_offset); g_multi.convertToMultiType(); fl = QgsFeature(l_lyr.fields()); fl.setGeometry(g_multi); fl.setAttributes([round(dist, 2), side, lote_id])
        l_lyr.dataProvider().addFeatures([fl]); l_lyr.updateExtents(); l_lyr.reload(); l_lyr.triggerRepaint(); l_lyr.reload(); l_lyr.triggerRepaint()

        v_lyr = self._find_layer_by_name("VERTICES_IMOVEL")
        if not v_lyr: return 0
        campo_cod = next((c for c in ["vertice", "codigo", "nome", "ponto"] if c in v_lyr.fields().names()), None)
        prefixo, max_num = "KLKM-V-", 0
        for f in v_lyr.getFeatures():
            val = str(f[campo_cod]) if (campo_cod and f[campo_cod]) else ""
            m = re.match(r"^([A-Za-z0-9_]+-)?([Vv])-?(\d+)$", val.strip())
            if m: prefixo = f"{m.group(1)}V-" if m.group(1) else "V-"; max_num = max(max_num, int(m.group(3)))
        tr = QgsCoordinateTransform(v_lyr.crs(), QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance())
        novos_pts = []
        for gl in linhas_offset:
            for v in gl.vertices():
                p_xy = QgsPointXY(v.x(), v.y())
                if not any(p_xy.distance(p_ex) < 0.005 for p_ex in novos_pts): novos_pts.append(p_xy)
        src_crs = QgsCoordinateReferenceSystem(crs_auth)
        if src_crs.isValid() and v_lyr.crs().isValid() and src_crs != v_lyr.crs():
            tr_v = QgsCoordinateTransform(src_crs, v_lyr.crs(), QgsProject.instance())
            novos_pts = [tr_v.transform(pt) for pt in novos_pts]
        idx_ord = v_lyr.fields().indexFromName('ordem')
        max_ord = 0
        if idx_ord >= 0:
            for f_ex in v_lyr.getFeatures():
                try:
                    if f_ex[idx_ord] is not None:
                        max_ord = max(max_ord, int(f_ex[idx_ord]))
                except Exception:
                    pass
        v_lyr.startEditing(); novas_feats, cods_gerados = [], []
        for idx, pt in enumerate(novos_pts, start=1):
            cod_novo = f"{prefixo}{max_num + idx:04d}"; cods_gerados.append((cod_novo, pt)); pt_geo = tr.transform(pt)
            fv = QgsFeature(v_lyr.fields()); fv.setGeometry(QgsGeometry.fromPointXY(pt))
            for fn in v_lyr.fields().names():
                fn_l = fn.lower()
                if fn == campo_cod: fv[fn] = cod_novo
                elif fn_l in ("tipo", "tipo_vertice"): fv[fn] = "V"
                elif fn_l in ("obs", "observacao", "descricao"): fv[fn] = lote_id
                elif fn_l in ("x", "e", "coord_e", "este"): fv[fn] = round(pt.x(), 3)
                elif fn_l in ("y", "n", "coord_n", "norte"): fv[fn] = round(pt.y(), 3)
                elif fn_l in ("lat", "latitude"): fv[fn] = round(pt_geo.y(), 8)
                elif fn_l in ("lon", "long", "longitude"): fv[fn] = round(pt_geo.x(), 8)
            novas_feats.append(fv)
        if idx_ord >= 0:
            for k_i, nf in enumerate(novas_feats, 1):
                nf[idx_ord] = max_ord + k_i
        v_lyr.setSubsetString('')
        v_lyr.addFeatures(novas_feats); v_lyr.commitChanges()
        mapa_fids = {str(f[campo_cod]).strip(): f.id() for f in v_lyr.getFeatures() if campo_cod and f[campo_cod]}
        lista_tab = [(mapa_fids.get(c), c, p) for c, p in cods_gerados]
        self._ultimos_fids_vertices = [fid for fid, _, _ in lista_tab if fid is not None]
        self._atualizar_tabela_vertices(lista_tab); self._populate_vertices()
        return len(novas_feats)

    def _on_generate(self):
        import time
        lote_id = f"OFFSET_{int(time.time() * 1000)}"
        modo, preset_lbl = self.cmb_modo.currentData(), self.cmb_tipo.currentText()
        lyr_name, _, hex_color = self.cmb_tipo.currentData()
        dist, side = self.spn_dist.value(), self.cmb_side.currentData()
        perim_lyr = self._buscar_perimetro_ativo()
        perim_geom = QgsGeometry.unaryUnion([f.geometry() for f in perim_lyr.getFeatures() if f.hasGeometry()]) if perim_lyr else None
        if side in ("INTERNAL", "EXTERNAL") and not perim_geom: return
        if modo == "VERTICES":
            seg_geom, crs_auth = self._build_segment_from_vertices()
            if not seg_geom: return
            geoms_base, is_line = [seg_geom], True
        else:
            src_lyr = QgsProject.instance().mapLayer(self.cmb_src.currentData())
            if not src_lyr: return
            crs_auth = src_lyr.crs().authid()
            feats = list(src_lyr.selectedFeatures()) if (self.chk_only_sel.isChecked() and src_lyr.selectedFeatureCount() > 0) else list(src_lyr.getFeatures())
            if not feats: return
            geoms_base = [f.geometry() for f in feats if f.hasGeometry()]
            is_line = (src_lyr.geometryType() == QgsWkbTypes.LineGeometry)
        if side in ("LEFT", "RIGHT") and not is_line: return
        qtd_v = self._gerar_linha_e_vertices_paralelos(geoms_base, dist, side, perim_geom, crs_auth, lyr_name, hex_color, lote_id) if self.chk_gen_verts.isChecked() else 0
        area_ha, area_m2 = 0.0, 0.0
        if self.chk_clip.isChecked():
            buffers = [g.buffer(dist, 16) if side in ("BOTH", "INTERNAL", "EXTERNAL") else (g.singleSidedBuffer(dist, 16, Qgis.BufferSide.Left) if side == "LEFT" else g.singleSidedBuffer(dist, 16, Qgis.BufferSide.Right)) for g in geoms_base]
            merged_buf = QgsGeometry.unaryUnion([b for b in buffers if b and not b.isEmpty()])
            final_geom = merged_buf.intersection(perim_geom) if side == "INTERNAL" else (merged_buf.difference(perim_geom) if side == "EXTERNAL" else merged_buf)
            if final_geom and not final_geom.isEmpty():
                out_lyr = self._find_layer_by_name(lyr_name)
                if not out_lyr:
                    out_lyr = QgsVectorLayer(f"MultiPolygon?crs={crs_auth}", lyr_name, "memory")
                    out_lyr.dataProvider().addAttributes([QgsField("tipo_faixa", QMetaType.Type.QString), QgsField("largura_m", QMetaType.Type.Double), QgsField("lado", QMetaType.Type.QString), QgsField("area_m2", QMetaType.Type.Double), QgsField("area_ha", QMetaType.Type.Double), QgsField("lote_id", QMetaType.Type.QString)])
                    out_lyr.updateFields()
                    out_lyr.renderer().setSymbol(QgsFillSymbol.createSimple({"color": f"{hex_color}55", "outline_color": hex_color, "outline_width": "0.6"}))
                    QgsProject.instance().addMapLayer(out_lyr); self._elevar_acima_fundo_2_5(out_lyr)
                area_m2, area_ha = round(final_geom.area(), 2), round(final_geom.area() / 10000.0, 4)
                fo = QgsFeature(out_lyr.fields()); fo.setGeometry(final_geom); fo.setAttributes([preset_lbl, round(dist, 2), side, area_m2, area_ha, lote_id])
                out_lyr.dataProvider().addFeatures([fo]); out_lyr.updateExtents()
        self.iface.mapCanvas().refresh()
        self.lbl_resumo.setText(f"Concluído! {qtd_v} vértice(s) na tabela | Área: {area_ha:.4f} ha")