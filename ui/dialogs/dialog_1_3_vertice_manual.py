from qgis.PyQt.QtCore import Qt, QVariant
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox,
    QLabel, QLineEdit, QComboBox, QDoubleSpinBox, QPushButton, QFrame,
    QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox, QAbstractItemView, QStyledItemDelegate, QCompleter
)
from qgis.core import (
    Qgis, QgsProject, QgsVectorLayer, QgsFeature, QgsGeometry,
    QgsPointXY, QgsField, QgsCategorizedSymbolRenderer,
    QgsRendererCategory, QgsMarkerSymbol, QgsPalLayerSettings,
    QgsTextFormat, QgsVectorLayerSimpleLabeling
)
from qgis.gui import QgsMapToolEmitPoint
from ..styles.theme import DARK_SLATE_QSS

class ConfrontanteDelegate(QStyledItemDelegate):
    def __init__(self, table, parent=None):
        super().__init__(parent)
        self.table = table

    def createEditor(self, parent, option, index):
        ed = QLineEdit(parent)
        names = sorted({self.table.item(r, 6).text().strip().upper()
                        for r in range(self.table.rowCount())
                        if r != index.row() and self.table.item(r, 6) and self.table.item(r, 6).text().strip()})
        comp = QCompleter(names, ed)
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        comp.setCompletionMode(QCompleter.PopupCompletion)
        ed.setCompleter(comp)
        def on_edit(txt):
            up = txt.upper()
            pos = ed.cursorPosition()
            ed.blockSignals(True)
            ed.setText(up)
            ed.setCursorPosition(pos)
            ed.blockSignals(False)
            if up:
                comp.setCompletionPrefix(up)
                comp.complete()
        ed.textEdited.connect(on_edit)
        return ed
class DialogVerticeManual(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.editing_fid = None
        self.multi_delete_mode = False
        self.prev_tool = None
        self.click_tool = None
        self.setWindowTitle("1.3 Inserir / Editar Vértice Manualmente")
        self.setMinimumSize(780, 560)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()
        self._load_vertices()
        self._set_table_locked(self.table.rowCount() > 0)
    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)

        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("1.3 INSERIR / EDITAR VÉRTICE MANUALMENTE (UTM SIRGAS 2000)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Adicione pontos digitando coordenadas ou clicando no mapa, edite atributos ou remova vértices.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t)
        hlay.addWidget(s)
        main.addWidget(hdr)

        grp_form = QGroupBox("Dados do Vértice")
        grid = QGridLayout(grp_form)

        self.ed_codigo = QLineEdit()
        self.ed_codigo.setPlaceholderText("Ex: ABC-M-0001")
        self.cmb_tipo = QComboBox()
        self.cmb_tipo.addItems(["M", "P", "V"])

        self.spn_e = QDoubleSpinBox()
        self.spn_e.setRange(0.0, 9999999.999)
        self.spn_e.setDecimals(4)
        self.spn_n = QDoubleSpinBox()
        self.spn_n.setRange(0.0, 99999999.999)
        self.spn_n.setDecimals(4)
        self.spn_z = QDoubleSpinBox()
        self.spn_z.setRange(-500.0, 9000.0)
        self.spn_z.setDecimals(3)

        self.ed_conf = QComboBox()
        self.ed_conf.setEditable(True)
        self.ed_conf.setInsertPolicy(QComboBox.NoInsert)
        self.ed_conf.lineEdit().setPlaceholderText('Digite ou selecione o confrontante...')
        self.ed_conf.lineEdit().textEdited.connect(self._on_conf_typed)
        self.ed_conf.setPlaceholderText("Nome do confrontante / matrícula")

        grid.addWidget(QLabel("Código:"), 0, 0); grid.addWidget(self.ed_codigo, 0, 1)
        grid.addWidget(QLabel("Tipo (M/P/V):"), 0, 2); grid.addWidget(self.cmb_tipo, 0, 3)
        grid.addWidget(QLabel("Confrontante:"), 0, 4); grid.addWidget(self.ed_conf, 0, 5)
        grid.addWidget(QLabel("Este E (X):"), 1, 0); grid.addWidget(self.spn_e, 1, 1)
        grid.addWidget(QLabel("Norte N (Y):"), 1, 2); grid.addWidget(self.spn_n, 1, 3)
        grid.addWidget(QLabel("Altitude Z:"), 1, 4); grid.addWidget(self.spn_z, 1, 5)

        act_row = QHBoxLayout()
        btn_pick = QPushButton("Capturar Clique no Mapa")
        btn_pick.setObjectName("BtnPrimary")
        btn_pick.setCursor(Qt.PointingHandCursor)
        btn_pick.clicked.connect(self._start_map_pick)

        self.btn_save_v = QPushButton("Adicionar Vértice")
        self.btn_save_v.setObjectName("BtnSuccess")
        self.btn_save_v.setCursor(Qt.PointingHandCursor)
        self.btn_save_v.clicked.connect(self._save_vertex)

        btn_clear = QPushButton("Novo / Limpar Campos")
        btn_clear.setObjectName("BtnClose")
        btn_clear.setCursor(Qt.PointingHandCursor)
        btn_clear.clicked.connect(self._reset_form)

        act_row.addWidget(btn_pick)
        act_row.addStretch()
        act_row.addWidget(btn_clear)
        act_row.addWidget(self.btn_save_v)
        grid.addLayout(act_row, 2, 0, 1, 6)
        main.addWidget(grp_form)
        grp_tbl = QGroupBox("Vértices Cadastrados (VERTICES_IMOVEL)")
        tlay = QVBoxLayout(grp_tbl)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["Ordem", "Código", "Tipo", "Este (X)", "Norte (Y)", "Altitude (Z)", "Confrontante"])
        hdr_view = self.table.horizontalHeader()
        hdr_view.setSectionResizeMode(QHeaderView.Interactive)
        hdr_view.setStretchLastSection(True)
        for col_idx, w in enumerate([65, 110, 60, 115, 120, 95, 180]):
            self.table.setColumnWidth(col_idx, w)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.SelectedClicked | QAbstractItemView.AnyKeyPressed)
        self.table.setStyleSheet("QTableWidget { background-color: #0F131A; color: #E2E8F0; gridline-color: #2A3446; } QHeaderView::section { background-color: #1B222E; color: #38BDF8; padding: 4px; border: 1px solid #2A3446; }")
        self.table.itemSelectionChanged.connect(self._on_row_selected)
        self.table.itemChanged.connect(self._on_table_item_changed)
        self.table.setItemDelegateForColumn(6, ConfrontanteDelegate(self.table, self))
        tlay.addWidget(self.table)
        main.addWidget(grp_tbl, 1)

        footer = QHBoxLayout()
        self.btn_del = QPushButton("Excluir Selecionado")
        self.btn_del.setObjectName("BtnDanger")
        self.btn_del.setCursor(Qt.PointingHandCursor)
        self.btn_del.clicked.connect(self._toggle_or_delete_selected)
        footer.addWidget(self.btn_del)
        footer.addStretch()

        self.btn_tbl_edit = QPushButton("Editar")
        self.btn_tbl_edit.setObjectName("BtnPrimary")
        self.btn_tbl_edit.setCursor(Qt.PointingHandCursor)
        self.btn_tbl_edit.clicked.connect(lambda: self._set_table_locked(False))
        footer.addWidget(self.btn_tbl_edit)

        footer.addStretch()

        self.btn_tbl_save = QPushButton("Salvar")
        self.btn_tbl_save.setObjectName("BtnSuccess")
        self.btn_tbl_save.setCursor(Qt.PointingHandCursor)
        self.btn_tbl_save.clicked.connect(self._save_table_and_lock)
        footer.addWidget(self.btn_tbl_save)

        footer.addStretch()

        btn_close = QPushButton("Fechar / Concluir")
        btn_close.setObjectName("BtnClose")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.clicked.connect(self.accept)
        footer.addWidget(btn_close)
        main.addLayout(footer)

    def _get_or_create_layer(self):
        proj = QgsProject.instance()
        layers = proj.mapLayersByName("VERTICES_IMOVEL")
        if layers:
            return layers[0]
        authid = proj.crs().authid() or "EPSG:31982"
        vl = QgsVectorLayer(f"Point?crs={authid}", "VERTICES_IMOVEL", "memory")
        vl.dataProvider().addAttributes([
            QgsField("ordem", QVariant.Int), QgsField("codigo", QVariant.String),
            QgsField("tipo", QVariant.String), QgsField("coord_e", QVariant.Double),
            QgsField("coord_n", QVariant.Double), QgsField("altitude_z", QVariant.Double),
            QgsField("confrontante", QVariant.String)
        ])
        vl.updateFields()
        cats = [QgsRendererCategory(t, QgsMarkerSymbol.createSimple({"name": "circle", "color": c, "size": "3.2"}), l)
                for t, l, c in [("M", "Marco (M)", "#EF4444"), ("P", "Ponto (P)", "#38BDF8"), ("V", "Virtual (V)", "#FACC15")]]
        vl.setRenderer(QgsCategorizedSymbolRenderer("tipo", cats))
        pal = QgsPalLayerSettings()
        pal.fieldName = "codigo"; pal.enabled = True
        fmt = QgsTextFormat(); fmt.setSize(8.5); fmt.setColor(QColor("#F8FAFC"))
        pal.setFormat(fmt); vl.setLabeling(QgsVectorLayerSimpleLabeling(pal)); vl.setLabelsEnabled(True)
        proj.addMapLayer(vl, False)
        root = proj.layerTreeRoot()
        mg = root.findGroup("GEOWORK - PROJETO INCRA") or root.insertGroup(0, "GEOWORK - PROJETO INCRA")
        sg = mg.findGroup("01_VERTICES_E_PERIMETRO") or mg.addGroup("01_VERTICES_E_PERIMETRO")
        sg.addLayer(vl)
        return vl

    def _start_map_pick(self):
        canvas = self.iface.mapCanvas()
        self.prev_tool = canvas.mapTool()
        self.click_tool = QgsMapToolEmitPoint(canvas)
        self.click_tool.canvasClicked.connect(self._on_map_clicked)
        canvas.setMapTool(self.click_tool)
        self.iface.messageBar().pushMessage("GeoWork 1.3", "Clique no mapa para capturar o ponto...", level=Qgis.Info, duration=3)
        self.hide()

    def _on_map_clicked(self, pt, button):
        if self.click_tool:
            try:
                self.click_tool.canvasClicked.disconnect(self._on_map_clicked)
            except Exception:
                pass
        if self.prev_tool:
            self.iface.mapCanvas().setMapTool(self.prev_tool)
        self.spn_e.setValue(round(pt.x(), 4))
        self.spn_n.setValue(round(pt.y(), 4))
        self.show()
        self.raise_()
        self.activateWindow()
    def _cols(self, vl):
        names = vl.fields().names()
        def idx(cands):
            c = next((x for x in cands if x in names), None)
            return vl.fields().indexOf(c) if c else -1
        return {
            "ord": idx(["ordem", "seq", "numero"]),
            "cod": idx(["codigo", "vertice", "nome", "ponto"]),
            "tip": idx(["tipo", "tipo_vertice"]),
            "e": idx(["coord_e", "este", "x", "e"]),
            "n": idx(["coord_n", "norte", "y", "n"]),
            "z": idx(["altitude_z", "altitude", "z", "cota"]),
            "cf": idx(["confrontante", "obs", "observacao", "descricao"]),
        }

    def _load_vertices(self):
        vl = self._get_or_create_layer()
        cm = self._cols(vl)
        def _val(ft, k, default=""):
            i = cm[k]
            return ft[i] if i >= 0 else default
        feats = sorted(vl.getFeatures(), key=lambda f: int(_val(f, "ord", f.id()) or f.id()))
        self.table.blockSignals(True)
        self.table.setRowCount(len(feats))
        conf_set = set()
        for r, ft in enumerate(feats):
            g = ft.geometry() if ft.hasGeometry() else None
            pt = (next(iter(g.asMultiPoint()), None) if g.isMultipart() else g.asPoint()) if (g and not g.isEmpty()) else None
            ev = float(_val(ft, "e", pt.x() if pt else 0.0) or (pt.x() if pt else 0.0))
            nv = float(_val(ft, "n", pt.y() if pt else 0.0) or (pt.y() if pt else 0.0))
            zv = float(_val(ft, "z", 0.0) or 0.0)
            cf = str(_val(ft, "cf", "") or "").strip()
            if cf: conf_set.add(cf.upper())
            vals = [_val(ft, "ord", r + 1) or (r + 1), _val(ft, "cod", f"V-{ft.id()}"), _val(ft, "tip", "P"), f"{ev:.4f}", f"{nv:.4f}", f"{zv:.3f}", cf]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(str(val))
                if c == 0:
                    it.setData(Qt.UserRole, int(ft.id()))
                    if getattr(self, "multi_delete_mode", False):
                        it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable)
                        it.setCheckState(Qt.Unchecked)
                self.table.setItem(r, c, it)
        self.table.blockSignals(False)
        cur = self.ed_conf.currentText()
        self.ed_conf.clear()
        self.ed_conf.addItems(sorted(conf_set))
        self.ed_conf.setCurrentText(cur)
        self._reset_form(keep_table=True)

    def _reset_form(self, keep_table=False):
        self.editing_fid = None
        self.btn_save_v.setText("Adicionar Vértice")
        if not keep_table:
            self.table.clearSelection()
        nxt = self.table.rowCount() + 1
        prefix = "P-"
        if self.table.rowCount() > 0:
            last_cod = self.table.item(self.table.rowCount() - 1, 1).text()
            if "-" in last_cod:
                prefix = last_cod.rsplit("-", 1)[0] + "-"
            last_tipo = self.table.item(self.table.rowCount() - 1, 2).text().strip()
            if last_tipo in ("M", "P", "V"):
                self.cmb_tipo.setCurrentText(last_tipo)
        self.ed_codigo.setText(f"{prefix}{nxt:04d}")
        self.ed_conf.setCurrentText("")

    def _on_row_selected(self):
        if getattr(self, "multi_delete_mode", False):
            return
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        r = rows[0].row()
        self.editing_fid = self.table.item(r, 0).data(Qt.UserRole)
        self.ed_codigo.setText(self.table.item(r, 1).text())
        self.cmb_tipo.setCurrentText(self.table.item(r, 2).text())
        self.spn_e.setValue(float(self.table.item(r, 3).text()))
        self.spn_n.setValue(float(self.table.item(r, 4).text()))
        self.spn_z.setValue(float(self.table.item(r, 5).text()))
        self.ed_conf.setCurrentText(self.table.item(r, 6).text())
        self.btn_save_v.setText("Atualizar Vértice")
    def _save_vertex(self):
        vl = self._get_or_create_layer()
        pr = vl.dataProvider()
        cm = self._cols(vl)
        cod = self.ed_codigo.text().strip() or f"V-{self.table.rowCount()+1:04d}"
        tipo = self.cmb_tipo.currentText()
        e_v, n_v, z_v = round(self.spn_e.value(), 4), round(self.spn_n.value(), 4), round(self.spn_z.value(), 3)
        conf = self.ed_conf.currentText().strip().upper()
        geom = QgsGeometry.fromPointXY(QgsPointXY(e_v, n_v))
        target_fid = self.editing_fid
        if target_fid is not None:
            pr.changeGeometryValues({target_fid: geom})
            upd = {}
            for k, v in [("cod", cod), ("tip", tipo), ("e", e_v), ("n", n_v), ("z", z_v), ("cf", conf)]:
                if cm[k] >= 0: upd[cm[k]] = v
            if upd: pr.changeAttributeValues({target_fid: upd})
        else:
            ft = QgsFeature(vl.fields())
            ft.setGeometry(geom)
            for k, v in [("ord", self.table.rowCount() + 1), ("cod", cod), ("tip", tipo), ("e", e_v), ("n", n_v), ("z", z_v), ("cf", conf)]:
                if cm[k] >= 0: ft[cm[k]] = v
            ok, added = pr.addFeatures([ft])
            target_fid = added[0].id() if (ok and added) else None
        if conf and target_fid is not None and cm["cf"] >= 0:
            self._auto_fill_confrontante(vl, target_fid, conf)
        vl.updateExtents(); vl.reload(); vl.triggerRepaint(); self.iface.mapCanvas().refreshAllLayers()
        self._load_vertices()
        self._set_table_locked(self.table.rowCount() > 0)

    def _on_table_item_changed(self, item):
        if item.column() != 6: return
        txt = item.text().strip().upper()
        self.table.blockSignals(True); item.setText(txt); self.table.blockSignals(False)
        fid = int(self.table.item(item.row(), 0).data(Qt.UserRole))
        vl = self._get_or_create_layer()
        cm = self._cols(vl)
        if cm["cf"] >= 0:
            vl.dataProvider().changeAttributeValues({fid: {cm["cf"]: txt}})
            if txt:
                self._auto_fill_confrontante(vl, fid, txt)
                self._load_vertices()
        self._set_table_locked(self.table.rowCount() > 0)

    def _auto_fill_confrontante(self, vl, fid, conf_name):
        cm = self._cols(vl)
        if cm["cf"] < 0: return
        feats = sorted(vl.getFeatures(), key=lambda f: int((f[cm["ord"]] if cm["ord"] >= 0 else f.id()) or f.id()))
        idx_cur = next((i for i, f in enumerate(feats) if int(f.id()) == int(fid)), None)
        if idx_cur is None: return
        updates = {}
        for step in (-1, 1):
            j, between = idx_cur + step, []
            while 0 <= j < len(feats):
                val = str(feats[j][cm["cf"]] or "").strip().upper()
                if val == "":
                    between.append(int(feats[j].id())); j += step
                elif val == conf_name:
                    for b_fid in between: updates[b_fid] = {cm["cf"]: conf_name}
                    break
                else:
                    break
        if updates: vl.dataProvider().changeAttributeValues(updates)

    def _toggle_or_delete_selected(self):
        if not getattr(self, "multi_delete_mode", False):
            if self.table.rowCount() == 0: return
            self.multi_delete_mode = True
            self.btn_del.setText("Confirmar Exclusão (Marcados)")
            self._load_vertices()
            return
        del_ids = []
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            if it and it.checkState() == Qt.Checked:
                del_ids.append(int(it.data(Qt.UserRole)))
        self.multi_delete_mode = False
        self.btn_del.setText("Excluir Vértices (Seleção)")
        if del_ids:
            vl = self._get_or_create_layer()
            vl.removeSelection()
            if vl.isEditable(): vl.rollBack()
            src = vl.source()
            if ".gpkg" in src.lower():
                import sqlite3
                partes = src.split("|")
                gpkg_path = next(iter(partes), "")
                tbl_name = next((p.split("=")[1] for p in partes[1:] if p.startswith("layername=")), vl.name())
                conn = sqlite3.connect(gpkg_path)
                cur = conn.cursor()
                pk_col = "fid"
                cur.execute(f'PRAGMA table_info("{tbl_name}")')
                for col_info in cur.fetchall():
                    if col_info[5] == 1:
                        pk_col = col_info[1]
                        break
                q_marks = ",".join("?" for _ in del_ids)
                cur.execute(f'DELETE FROM "{tbl_name}" WHERE "{pk_col}" IN ({q_marks})', del_ids)
                conn.commit(); conn.close()
            else:
                vl.dataProvider().deleteFeatures(del_ids)
            vl.updateExtents(); vl.reload(); vl.triggerRepaint()
            self.iface.mapCanvas().refreshAllLayers()
            self.iface.messageBar().pushMessage("GeoWork 1.3", f"{len(del_ids)} vértice(s) excluído(s) com sucesso!", level=Qgis.Success, duration=3)
        self._load_vertices()
        self._set_table_locked(self.table.rowCount() > 0)

    def _set_table_locked(self, locked):
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers if locked else (QAbstractItemView.DoubleClicked | QAbstractItemView.SelectedClicked | QAbstractItemView.AnyKeyPressed))
        for w in (self.ed_codigo, self.cmb_tipo, self.ed_conf, self.spn_e, self.spn_n, self.spn_z, self.btn_save_v):
            w.setEnabled(not locked)
        self.btn_tbl_edit.setEnabled(locked)
        self.btn_tbl_save.setEnabled(not locked)

    def _save_table_and_lock(self):
        vl = self._get_or_create_layer()
        cm = self._cols(vl)
        updates = {}
        for r in range(self.table.rowCount()):
            fid = int(self.table.item(r, 0).data(Qt.UserRole))
            vals_map = {
                "ord": r + 1,
                "cod": self.table.item(r, 1).text().strip(),
                "tip": self.table.item(r, 2).text().strip().upper(),
                "e": float(self.table.item(r, 3).text().replace(",", ".")),
                "n": float(self.table.item(r, 4).text().replace(",", ".")),
                "z": float(self.table.item(r, 5).text().replace(",", ".")),
                "cf": self.table.item(r, 6).text().strip().upper(),
            }
            upd = {cm[k]: v for k, v in vals_map.items() if cm[k] >= 0}
            if upd: updates[fid] = upd
        if updates:
            vl.dataProvider().changeAttributeValues(updates)
            vl.updateExtents(); vl.reload(); vl.triggerRepaint(); self.iface.mapCanvas().refreshAllLayers()
        self._set_table_locked(True)
        self.iface.messageBar().pushMessage("GeoWork 1.3", "Alterações salvas e tabela travada!", level=Qgis.Success, duration=3)

    def _on_conf_typed(self, txt):
        le = self.ed_conf.lineEdit()
        up = txt.upper()
        pos = le.cursorPosition()
        le.blockSignals(True); le.setText(up); le.setCursorPosition(pos)
        if up and pos == len(up):
            names = sorted({self.table.item(r, 6).text().strip().upper()
                            for r in range(self.table.rowCount())
                            if self.table.item(r, 6) and self.table.item(r, 6).text().strip()})
            match = next((n for n in names if n.startswith(up) and n != up), None)
            if match:
                le.setText(match); le.setSelection(len(up), len(match) - len(up))
        le.blockSignals(False)
    def _save_vertex(self):
        vl = self._get_or_create_layer()
        pr = vl.dataProvider()
        cm = self._cols(vl)
        cod = self.ed_codigo.text().strip() or f"V-{self.table.rowCount()+1:04d}"
        tipo = self.cmb_tipo.currentText()
        e_v, n_v, z_v = round(self.spn_e.value(), 4), round(self.spn_n.value(), 4), round(self.spn_z.value(), 3)
        conf = self.ed_conf.currentText().strip().upper()
        geom = QgsGeometry.fromPointXY(QgsPointXY(e_v, n_v))
        target_fid = self.editing_fid
        if target_fid is not None:
            pr.changeGeometryValues({target_fid: geom})
            upd = {}
            for k, v in [("cod", cod), ("tip", tipo), ("e", e_v), ("n", n_v), ("z", z_v), ("cf", conf)]:
                if cm[k] >= 0: upd[cm[k]] = v
            if upd: pr.changeAttributeValues({target_fid: upd})
        else:
            ft = QgsFeature(vl.fields())
            ft.setGeometry(geom)
            for k, v in [("ord", self.table.rowCount() + 1), ("cod", cod), ("tip", tipo), ("e", e_v), ("n", n_v), ("z", z_v), ("cf", conf)]:
                if cm[k] >= 0: ft[cm[k]] = v
            ok, added = pr.addFeatures([ft])
            target_fid = added[0].id() if (ok and added) else None
        if conf and target_fid is not None and cm["cf"] >= 0:
            self._auto_fill_confrontante(vl, target_fid, conf)
        vl.updateExtents(); vl.reload(); vl.triggerRepaint(); self.iface.mapCanvas().refreshAllLayers()
        self._load_vertices()
        self._set_table_locked(self.table.rowCount() > 0)

    def _on_table_item_changed(self, item):
        if item.column() != 6: return
        txt = item.text().strip().upper()
        self.table.blockSignals(True); item.setText(txt); self.table.blockSignals(False)
        fid = int(self.table.item(item.row(), 0).data(Qt.UserRole))
        vl = self._get_or_create_layer()
        cm = self._cols(vl)
        if cm["cf"] >= 0:
            vl.dataProvider().changeAttributeValues({fid: {cm["cf"]: txt}})
            if txt:
                self._auto_fill_confrontante(vl, fid, txt)
                self._load_vertices()
        self._set_table_locked(self.table.rowCount() > 0)

    def _auto_fill_confrontante(self, vl, fid, conf_name):
        cm = self._cols(vl)
        if cm["cf"] < 0: return
        feats = sorted(vl.getFeatures(), key=lambda f: int((f[cm["ord"]] if cm["ord"] >= 0 else f.id()) or f.id()))
        idx_cur = next((i for i, f in enumerate(feats) if int(f.id()) == int(fid)), None)
        if idx_cur is None: return
        updates = {}
        for step in (-1, 1):
            j, between = idx_cur + step, []
            while 0 <= j < len(feats):
                val = str(feats[j][cm["cf"]] or "").strip().upper()
                if val == "":
                    between.append(int(feats[j].id())); j += step
                elif val == conf_name:
                    for b_fid in between: updates[b_fid] = {cm["cf"]: conf_name}
                    break
                else:
                    break
        if updates: vl.dataProvider().changeAttributeValues(updates)

    def _toggle_or_delete_selected(self):
        if not getattr(self, "multi_delete_mode", False):
            if self.table.rowCount() == 0: return
            self.multi_delete_mode = True
            self.btn_del.setText("Confirmar Exclusão (Marcados)")
            self._load_vertices()
            return
        del_ids = []
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            if it and it.checkState() == Qt.Checked:
                del_ids.append(int(it.data(Qt.UserRole)))
        self.multi_delete_mode = False
        self.btn_del.setText("Excluir Vértices (Seleção)")
        if del_ids:
            vl = self._get_or_create_layer()
            vl.removeSelection()
            if vl.isEditable(): vl.rollBack()
            src = vl.source()
            if ".gpkg" in src.lower():
                import sqlite3
                partes = src.split("|")
                gpkg_path = next(iter(partes), "")
                tbl_name = next((p.split("=")[1] for p in partes[1:] if p.startswith("layername=")), vl.name())
                conn = sqlite3.connect(gpkg_path)
                cur = conn.cursor()
                pk_col = "fid"
                cur.execute(f'PRAGMA table_info("{tbl_name}")')
                for col_info in cur.fetchall():
                    if col_info[5] == 1:
                        pk_col = col_info[1]
                        break
                q_marks = ",".join("?" for _ in del_ids)
                cur.execute(f'DELETE FROM "{tbl_name}" WHERE "{pk_col}" IN ({q_marks})', del_ids)
                conn.commit(); conn.close()
            else:
                vl.dataProvider().deleteFeatures(del_ids)
            vl.updateExtents(); vl.reload(); vl.triggerRepaint()
            self.iface.mapCanvas().refreshAllLayers()
            self.iface.messageBar().pushMessage("GeoWork 1.3", f"{len(del_ids)} vértice(s) excluído(s) com sucesso!", level=Qgis.Success, duration=3)
        self._load_vertices()
        self._set_table_locked(self.table.rowCount() > 0)

    def _set_table_locked(self, locked):
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers if locked else (QAbstractItemView.DoubleClicked | QAbstractItemView.SelectedClicked | QAbstractItemView.AnyKeyPressed))
        for w in (self.ed_codigo, self.cmb_tipo, self.ed_conf, self.spn_e, self.spn_n, self.spn_z, self.btn_save_v):
            w.setEnabled(not locked)
        self.btn_tbl_edit.setEnabled(locked)
        self.btn_tbl_save.setEnabled(not locked)

    def _save_table_and_lock(self):
        vl = self._get_or_create_layer()
        cm = self._cols(vl)
        updates = {}
        for r in range(self.table.rowCount()):
            fid = int(self.table.item(r, 0).data(Qt.UserRole))
            vals_map = {
                "ord": r + 1,
                "cod": self.table.item(r, 1).text().strip(),
                "tip": self.table.item(r, 2).text().strip().upper(),
                "e": float(self.table.item(r, 3).text().replace(",", ".")),
                "n": float(self.table.item(r, 4).text().replace(",", ".")),
                "z": float(self.table.item(r, 5).text().replace(",", ".")),
                "cf": self.table.item(r, 6).text().strip().upper(),
            }
            upd = {cm[k]: v for k, v in vals_map.items() if cm[k] >= 0}
            if upd: updates[fid] = upd
        if updates:
            vl.dataProvider().changeAttributeValues(updates)
            vl.updateExtents(); vl.reload(); vl.triggerRepaint(); self.iface.mapCanvas().refreshAllLayers()
        self._set_table_locked(True)
        self.iface.messageBar().pushMessage("GeoWork 1.3", "Alterações salvas e tabela travada!", level=Qgis.Success, duration=3)

    def _on_conf_typed(self, txt):
        le = self.ed_conf.lineEdit()
        up = txt.upper()
        pos = le.cursorPosition()
        le.blockSignals(True); le.setText(up); le.setCursorPosition(pos)
        if up and pos == len(up):
            names = sorted({self.table.item(r, 6).text().strip().upper()
                            for r in range(self.table.rowCount())
                            if self.table.item(r, 6) and self.table.item(r, 6).text().strip()})
            match = next((n for n in names if n.startswith(up) and n != up), None)
            if match:
                le.setText(match); le.setSelection(len(up), len(match) - len(up))
        le.blockSignals(False)