import sqlite3
import re
import math
import json
from datetime import datetime
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox,
    QLabel, QLineEdit, QSpinBox, QComboBox, QPushButton, QFrame,
    QTableWidget, QTableWidgetItem, QHeaderView, QWidget, QApplication
)
from qgis.core import QgsProject, QgsVectorLayer, QgsFeature, QgsGeometry, edit
from ..styles.theme import DARK_SLATE_QSS
from ...core.controle_vertices import (
    CAMADA_VERTICES,
    campo_codigo_na_camada,
    ler_codigo_vertice,
    listar_vertices,
    obter_caminho_banco,
    sincronizar_de_camada,
)

class ZeroPadSpinBox(QSpinBox):
    def textFromValue(self, val):
        return f"{val:04d}"

class DialogCodificarVertices(QDialog):
    def _lista_credenciados_1_4(self):
        import re as _re
        proj = QgsProject.instance()
        salvos = proj.readListEntry("geowork", "credenciados_sigef", ["KLKM"])[0] or ["KLKM"]
        encontrados = []
        for item in salvos:
            c = _re.sub(r"[^A-Z0-9]", "", str(item).strip().upper())
            if c and c not in encontrados:
                encontrados.append(c)
        try:
            from ...core.controle_vertices import listar_vertices
            for row in listar_vertices():
                cod = (row.get("codigo") or "").strip().upper()
                m = _re.match(r"^([A-Z0-9]+)-(?:M|P|V)-\d+$", cod)
                if m and m.group(1) not in encontrados:
                    encontrados.append(m.group(1))
        except Exception:
            pass
        rt = _re.sub(r"[^A-Z0-9]", "", str(proj.readEntry("geowork", "rt_cred", "KLKM")[0] or "").strip().upper())
        if rt and rt not in encontrados:
            encontrados.append(rt)
        return encontrados or ["KLKM"]

    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("1.4 Codificar e Validar Vértices (M/P/V)")
        self.setMinimumSize(780, 560)
        self.setStyleSheet(
            DARK_SLATE_QSS + " QLineEdit:disabled { color: #64748B; background-color: #0B0E14; }"
        )
        self._build_ui()
        self._on_mode_changed()
        self._validate_and_refresh()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)

        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("1.4 CODIFICAR E VALIDAR VÉRTICES NO PADRÃO INCRA / SIGEF")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Gera códigos oficiais (CRED-M-0001 / P / V) ou sequência simples e sincroniza o SQLite.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t)
        hlay.addWidget(s)
        main.addWidget(hdr)

        grp_cfg = QGroupBox("Parâmetros de Codificação INCRA")
        grid = QGridLayout(grp_cfg)

        cred_saved = QgsProject.instance().readEntry("geowork", "rt_cred", "KLKM")[0] or "KLKM"
        self.ed_cred = QComboBox()
        self.ed_cred.setEditable(True)
        self.ed_cred.setMinimumWidth(110)
        self.ed_cred.addItems(self._lista_credenciados_1_4())
        self.ed_cred.setCurrentText(QgsProject.instance().readEntry("geowork", "rt_cred", "KLKM")[0] or "KLKM")
        self.ed_cred.lineEdit().setMaxLength(4)
        self.ed_cred.lineEdit().setMaxLength(4)
        self.ed_cred.setFixedWidth(90)
        self.ed_cred.lineEdit().textEdited.connect(lambda t_in: (self.ed_cred.setCurrentText(t_in.upper()), self._load_next_from_db()))

        self.box_mpv = QWidget()
        mpv_lay = QHBoxLayout(self.box_mpv)
        mpv_lay.setContentsMargins(0, 0, 0, 0)
        mpv_lay.setSpacing(6)
        self.spn_ini_m = QLineEdit("0001")
        self.spn_ini_p = QLineEdit("0001")
        self.spn_ini_v = QLineEdit("0001")
        for lbl_t, ed in [("Próx. M:", self.spn_ini_m), ("P:", self.spn_ini_p), ("V:", self.spn_ini_v)]:
            ed.setReadOnly(True)
            ed.setAlignment(Qt.AlignCenter)
            ed.setFixedWidth(74)
            ed.setStyleSheet("background-color: #0B0E14; color: #38BDF8; font-weight: bold;")
            mpv_lay.addWidget(QLabel(lbl_t))
            mpv_lay.addWidget(ed)
        mpv_lay.addStretch()

        self.cmb_mode = QComboBox()
        self.cmb_mode.addItem("Sequência independente por tipo (CRED-M-0001, P-0001, V-0001)", "BY_TYPE")
        self.cmb_mode.addItem("Sequência padrão (Vertice-M-0001, Vertice-P-0001, Vertice-V-0001)", "GLOBAL")
        saved_mode = QgsProject.instance().readEntry("geowork", "coding_mode", "BY_TYPE")[0]
        idx_m = self.cmb_mode.findData(saved_mode)
        if idx_m >= 0:
            self.cmb_mode.setCurrentIndex(idx_m)
        self.cmb_mode.currentIndexChanged.connect(self._on_mode_changed)

        self.ed_global_seq = QLineEdit("Vertice-M-0001")
        self.ed_global_seq.setReadOnly(True)
        self.ed_global_seq.setFixedWidth(210)
        self.ed_global_seq.setStyleSheet("background-color: #0B0E14; color: #38BDF8; font-weight: bold;")

        btn_apply = QPushButton("Aplicar Codificação nos Vértices")
        btn_apply.setObjectName("BtnPrimary")
        btn_apply.setCursor(Qt.PointingHandCursor)
        btn_apply.clicked.connect(self._apply_coding)

        grid.addWidget(QLabel("Código Credenciado:"), 0, 0)
        grid.addWidget(self.ed_cred, 0, 1)
        grid.addWidget(self.box_mpv, 0, 2, 1, 3)
        grid.addWidget(QLabel("Numeração:"), 1, 0)
        grid.addWidget(self.cmb_mode, 1, 1, 1, 2)
        grid.addWidget(self.ed_global_seq, 1, 3)
        grid.addWidget(btn_apply, 1, 4)
        main.addWidget(grp_cfg)

        grp_tbl = QGroupBox("Diagnóstico e Validação SIGEF (M / P / V)")
        tlay = QVBoxLayout(grp_tbl)
        self.lbl_summary = QLabel("Analisando camada VERTICES_IMOVEL...")
        self.lbl_summary.setStyleSheet("font-size: 11.5px; font-weight: bold; color: #38BDF8;")
        tlay.addWidget(self.lbl_summary)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Ordem", "Código Atual", "Tipo", "Este E (X)", "Norte N (Y)", "Status SIGEF"])
        hdr_v = self.table.horizontalHeader()
        hdr_v.setSectionResizeMode(QHeaderView.Interactive)
        hdr_v.setStretchLastSection(True)
        for idx, w in enumerate([55, 130, 50, 115, 120, 250]):
            self.table.setColumnWidth(idx, w)
        self.table.setStyleSheet(
            "QTableWidget { background-color: #0F131A; color: #E2E8F0; gridline-color: #2A3446; } "
            "QHeaderView::section { background-color: #1B222E; color: #38BDF8; padding: 4px; border: 1px solid #2A3446; }"
        )
        tlay.addWidget(self.table)
        main.addWidget(grp_tbl, 1)

        footer = QHBoxLayout()
        self.btn_undo = QPushButton("Reverter para Códigos Anteriores")
        self.btn_undo.setObjectName("BtnDanger")
        self.btn_undo.setCursor(Qt.PointingHandCursor)
        self.btn_undo.clicked.connect(self._revert_coding)
        footer.addWidget(self.btn_undo)
        footer.addStretch()

        btn_all = QPushButton("Marcar / Desmarcar Todos")
        btn_all.setCursor(Qt.PointingHandCursor)
        btn_all.clicked.connect(self._toggle_all_checks)
        footer.addWidget(btn_all)
        btn_close = QPushButton("Fechar / Concluir")
        btn_close.setObjectName("BtnSuccess")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.clicked.connect(self.accept)
        footer.addWidget(btn_close)
        main.addLayout(footer)

    def _on_mode_changed(self):
        is_by_type = self.cmb_mode.currentData() == "BY_TYPE"
        self.ed_cred.setEnabled(is_by_type)
        self.box_mpv.setVisible(is_by_type)
        self.ed_global_seq.setVisible(not is_by_type)
        if is_by_type:
            self._load_next_from_db()
        else:
            self.ed_global_seq.setText("Vertice-M/P/V-0001+")

    def _get_layer(self):
        layers = QgsProject.instance().mapLayersByName(CAMADA_VERTICES)
        for lyr in layers:
            if lyr.featureCount() > 0:
                return lyr
        return layers[0] if layers else None

    def _notify_open_tools(self):
        for w in QApplication.topLevelWidgets():
            if w is not self and w.isVisible() and w.__class__.__name__ == "DialogControleVertices":
                if hasattr(w, "_refresh"):
                    try:
                        w._refresh()
                    except RecursionError:
                        pass

    def _on_vertex_type_changed(self, fid, novo_tipo):
        vl = self._get_layer()
        if not vl:
            return
        idx_tip = vl.fields().indexOf("tipo")
        if idx_tip < 0:
            return
        with edit(vl):
            vl.changeAttributeValue(fid, idx_tip, novo_tipo)
        self._apply_coding()
        self._notify_open_tools()

    def _reset_cred_counters(self):
        cred = re.sub(r"[^A-Z0-9]", "", self.ed_cred.currentText().strip().upper()) or "KLKM"
        db_path = obter_caminho_banco()
        with sqlite3.connect(db_path) as con:
            tbls = [
                r[0]
                for r in con.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                ).fetchall()
            ]
            for tbl in tbls:
                cols = [c[1] for c in con.execute(f'PRAGMA table_info("{tbl}")').fetchall()]
                cod_col = next((c for c in cols if c.lower() in ("codigo", "vertice", "nome", "ponto")), None)
                con.execute(f'DELETE FROM "{tbl}"')
            con.commit()
        self.spn_ini_m.setValue(1)
        self.spn_ini_p.setValue(1)
        self.spn_ini_v.setValue(1)
        self._notify_open_tools()

    def _load_next_from_db(self):
        cred = re.sub(r"[^A-Z0-9]", "", self.ed_cred.currentText().strip().upper()) or "KLKM"
        proj = QgsProject.instance()
        max_num = {"M": 0, "P": 0, "V": 0}
        pat_cred = re.compile(rf"^{re.escape(cred)}-(M|P|V)-(\d+)$")
        for row in listar_vertices():
            cod = (row.get("codigo") or "").strip().upper()
            m = pat_cred.match(cod)
            if m:
                tp, num = m.group(1), int(m.group(2))
                if num > max_num[tp]:
                    max_num[tp] = num
        for tp, ed in [("M", self.spn_ini_m), ("P", self.spn_ini_p), ("V", self.spn_ini_v)]:
            cfg = int(proj.readNumEntry("geowork", f"seq_ini_{cred}_{tp}", 1)[0])
            nxt = max(1, cfg, max_num[tp] + 1)
            ed.setText(f"{nxt:04d}")

    def _toggle_all_checks(self):
        any_unchecked = any(
            self.table.item(r, 0) and self.table.item(r, 0).checkState() != Qt.Checked
            for r in range(self.table.rowCount())
        )
        state = Qt.Checked if any_unchecked else Qt.Unchecked
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            if it:
                it.setCheckState(state)

    def _checked_fids(self):
        fids = set()
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            if it and it.checkState() == Qt.Checked:
                fid = it.data(Qt.UserRole)
                if fid is not None:
                    fids.add(int(fid))
        return fids

    def _next_global_counters(self):
        max_num = {"M": 0, "P": 0, "V": 0}
        pat_g = re.compile(r"^Vertice-(M|P|V)-(\d+)$")
        for row in listar_vertices():
            m = pat_g.match((row.get("codigo") or "").strip())
            if m:
                tp, num = m.group(1), int(m.group(2))
                if num > max_num[tp]:
                    max_num[tp] = num
        return {k: v + 1 for k, v in max_num.items()}

    def _build_padrao_incra_layer(self, src_vl, selected_feats, cred, counters):
        proj = QgsProject.instance()
        for old in proj.mapLayersByName("VERTICES_IMOVEL_PADRAOINCRA"):
            proj.removeMapLayer(old.id())
        vl_incra = QgsVectorLayer("Point", "VERTICES_IMOVEL_PADRAOINCRA", "memory")
        vl_incra.setCrs(src_vl.crs())
        pr = vl_incra.dataProvider()
        src_fields = [f for f in src_vl.fields()]
        pr.addAttributes(src_fields)
        vl_incra.updateFields()

        dst_fields = vl_incra.fields()
        idx_ord = dst_fields.indexOf("ordem")
        cod_field = campo_codigo_na_camada(vl_incra)
        idx_cod = dst_fields.indexOf(cod_field) if cod_field else -1
        idx_tip = dst_fields.indexOf("tipo")
        src_tip = src_vl.fields().indexOf("tipo")

        novas = []
        for ordem_i, ft in enumerate(selected_feats, start=1):
            t = ((ft[src_tip] if src_tip >= 0 else "P") or "P").strip().upper()
            if t not in ("M", "P", "V"):
                t = "P"
            new_cod = f"{cred}-{t}-{counters[t]:04d}"
            counters[t] += 1
            nf = QgsFeature(dst_fields)
            g = ft.geometry()
            if g and not g.isEmpty():
                if g.isMultipart():
                    pts = g.asMultiPoint()
                    if pts:
                        nf.setGeometry(QgsGeometry.fromPointXY(pts[0]))
                else:
                    nf.setGeometry(QgsGeometry.fromPointXY(g.asPoint()))
            for fld in src_fields:
                name = fld.name()
                if name in dst_fields.names() and name in src_vl.fields().names():
                    nf.setAttribute(name, ft[name])
            if idx_ord >= 0:
                nf.setAttribute(idx_ord, int(ordem_i))
            if idx_cod >= 0:
                nf.setAttribute(idx_cod, str(new_cod))
            if idx_tip >= 0:
                nf.setAttribute(idx_tip, str(t))
            novas.append(nf)

        vl_incra.startEditing()
        ok = vl_incra.addFeatures(novas)
        vl_incra.commitChanges()
        vl_incra.updateExtents()
        if not ok or vl_incra.featureCount() == 0:
            self.iface.messageBar().pushWarning(
                "GeoWork 1.4",
                f"Falha ao gravar feições em VERTICES_IMOVEL_PADRAOINCRA (recebidas: {len(selected_feats)}, gravadas: {vl_incra.featureCount()}).",
            )
        else:
            if src_vl.renderer():
                vl_incra.setRenderer(src_vl.renderer().clone())
            if src_vl.labeling():
                vl_incra.setLabeling(src_vl.labeling().clone())
                vl_incra.setLabelsEnabled(src_vl.labelsEnabled())
            vl_incra.triggerRepaint()
        node = proj.layerTreeRoot().findLayer(src_vl.id())
        parent_grp = node.parent() if (node and node.parent()) else proj.layerTreeRoot()
        proj.addMapLayer(vl_incra, False)
        new_node = parent_grp.insertLayer(0, vl_incra)
        if new_node:
            new_node.setItemVisibilityChecked(True)
        if node:
            node.setItemVisibilityChecked(False)
        return vl_incra

    def _apply_coding(self):
        vl = self._get_layer()
        if not vl:
            return
        idx_ord = vl.fields().indexOf("ordem")
        cod_field = campo_codigo_na_camada(vl)
        idx_cod = vl.fields().indexOf(cod_field) if cod_field else -1
        idx_tip = vl.fields().indexOf("tipo")
        feats = sorted(vl.getFeatures(), key=lambda f: (f["ordem"] if idx_ord >= 0 else None) or f.id())
        snap = {
            str(ft.id()): [
                ft["ordem"] if idx_ord >= 0 else None,
                ler_codigo_vertice(ft),
                ft["tipo"] if idx_tip >= 0 else "P",
            ]
            for ft in feats
        }
        vl.setCustomProperty("geowork_backup_codes", json.dumps(snap))
        mode = self.cmb_mode.currentData()
        QgsProject.instance().writeEntry("geowork", "coding_mode", mode)
        by_type = mode == "BY_TYPE"
        cred = re.sub(r"[^A-Z0-9]", "", self.ed_cred.currentText().strip().upper()) or "KLKM"
        counters = (
            {"M": int(self.spn_ini_m.text() or 1), "P": int(self.spn_ini_p.text() or 1), "V": int(self.spn_ini_v.text() or 1)}
            if by_type
            else self._next_global_counters()
        )
        checked = self._checked_fids()
        alvo_feats = [ft for ft in feats if not checked or ft.id() in checked]
        if by_type:
            vl_incra = self._build_padrao_incra_layer(vl, alvo_feats, cred, counters)
            sincronizar_de_camada(vl_incra)
            vl_incra.triggerRepaint()
        else:
            with edit(vl):
                for idx, ft in enumerate(alvo_feats, start=1):
                    t = ((ft["tipo"] if idx_tip >= 0 else "P") or "P").strip().upper()
                    if t not in ("M", "P", "V"):
                        t = "P"
                    new_cod = f"Vertice-{t}-{counters[t]:04d}"
                    counters[t] += 1
                    if idx_ord >= 0:
                        vl.changeAttributeValue(ft.id(), idx_ord, idx)
                    if idx_cod >= 0:
                        vl.changeAttributeValue(ft.id(), idx_cod, new_cod)
                    if idx_tip >= 0:
                        vl.changeAttributeValue(ft.id(), idx_tip, t)
            sincronizar_de_camada(vl)
        self._notify_open_tools()
        vl.triggerRepaint()
        self.iface.mapCanvas().refreshAllLayers()
        self._validate_and_refresh(manual=True)

    def _validate_and_refresh(self, manual=False):
        by_type_now = self.cmb_mode.currentData() == "BY_TYPE"
        incra_ls = QgsProject.instance().mapLayersByName("VERTICES_IMOVEL_PADRAOINCRA") if by_type_now else []
        vl = incra_ls[0] if (incra_ls and incra_ls[0].featureCount() > 0) else self._get_layer()
        if not vl:
            return
        names = vl.fields().names()
        idx_ord = vl.fields().indexOf("ordem")
        idx_tip = vl.fields().indexOf("tipo")
        feats = sorted(vl.getFeatures(), key=lambda f: (f["ordem"] if idx_ord >= 0 else None) or f.id())
        self.table.setRowCount(len(feats))
        seen = {}
        for ft in feats:
            c = ler_codigo_vertice(ft)
            seen[c] = seen.get(c, 0) + 1
        by_type = self.cmb_mode.currentData() == "BY_TYPE"
        pat = re.compile(r"^[A-Z]{4}-(M|P|V)-\d{4,}$")
        errs, prev = 0, None
        for r, ft in enumerate(feats):
            cod = ler_codigo_vertice(ft)
            t = ((ft["tipo"] if idx_tip >= 0 else "") or "").strip().upper()
            g = ft.geometry() if ft.hasGeometry() else None
            pt = (g.asMultiPoint()[0] if g.isMultipart() else g.asPoint()) if (g and not g.isEmpty()) else None
            ev = float((ft["coord_e"] if "coord_e" in names else (pt.x() if pt else 0.0)) or 0.0)
            nv = float((ft["coord_n"] if "coord_n" in names else (pt.y() if pt else 0.0)) or 0.0)
            iss = []
            if not pat.match(cod):
                iss.append("Fora do padrão SIGEF (AAAA-M/P/V-0001+)")
            if seen.get(cod, 0) > 1:
                iss.append("Código duplicado")
            if t not in ("M", "P", "V"):
                iss.append("Tipo inválido")
            if prev and math.hypot(ev - prev[0], nv - prev[1]) < 0.01:
                iss.append("Sobreposto (<1cm)")
            prev = (ev, nv)
            if iss:
                errs += 1
            ok_lbl = "OK • Padrão INCRA/SIGEF"
            ord_val = (ft["ordem"] if idx_ord >= 0 else None) or (r + 1)
            for c, val in enumerate([ord_val, cod, t, f"{ev:.4f}", f"{nv:.4f}", ok_lbl if not iss else "ALERTA: " + " | ".join(iss)]):
                if c == 2:
                    cmb_t = QComboBox()
                    cmb_t.addItems(["M", "P", "V"])
                    cmb_t.setCurrentText(t if t in ("M", "P", "V") else "P")
                    cmb_t.currentTextChanged.connect(
                        lambda novo_t, fid=ft.id(): self._on_vertex_type_changed(fid, novo_t)
                    )
                    self.table.setCellWidget(r, 2, cmb_t)
                    continue
                it = QTableWidgetItem(str(val))
                if c == 0:
                    it.setData(Qt.UserRole, int(ft.id()))
                    it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                    it.setCheckState(Qt.Checked)
                if c == 5:
                    it.setForeground(Qt.red if iss else Qt.green)
                self.table.setItem(r, c, it)
        cnt_t = {"M": 0, "P": 0, "V": 0}
        for ft in feats:
            tp = ((ft["tipo"] if idx_tip >= 0 else "") or "").strip().upper()
            if tp in cnt_t:
                cnt_t[tp] += 1
        self.ed_global_seq.setText(f"Camada: M={cnt_t['M']:04d} | P={cnt_t['P']:04d} | V={cnt_t['V']:04d}")
        stamp = f" [{datetime.now().strftime('%H:%M:%S')}]" if manual else ""
        self.lbl_summary.setText(f"{'APROVADO' if errs == 0 else 'ATENÇÃO'}{stamp} • {len(feats)} vértices ({errs} alertas).")

    def _revert_coding(self):
        vl = self._get_layer()
        if not vl:
            return
        idx_ord = vl.fields().indexOf("ordem")
        cod_field = campo_codigo_na_camada(vl)
        idx_cod = vl.fields().indexOf(cod_field) if cod_field else -1
        idx_tip = vl.fields().indexOf("tipo")
        raw = vl.customProperty("geowork_backup_codes", "")
        with edit(vl):
            if raw:
                snap = json.loads(raw)
                for fid_s, vals in snap.items():
                    fid = int(fid_s)
                    if idx_ord >= 0:
                        vl.changeAttributeValue(fid, idx_ord, vals[0])
                    if idx_cod >= 0:
                        vl.changeAttributeValue(fid, idx_cod, vals[1])
                    if idx_tip >= 0:
                        vl.changeAttributeValue(fid, idx_tip, vals[2])
                vl.removeCustomProperty("geowork_backup_codes")
            else:
                feats = sorted(vl.getFeatures(), key=lambda f: (f["ordem"] if idx_ord >= 0 else None) or f.id())
                for idx, ft in enumerate(feats, start=1):
                    t = ((ft["tipo"] if idx_tip >= 0 else "P") or "P").strip().upper()
                    if t not in ("M", "P", "V"):
                        t = "P"
                    if idx_ord >= 0:
                        vl.changeAttributeValue(ft.id(), idx_ord, idx)
                    if idx_cod >= 0:
                        vl.changeAttributeValue(ft.id(), idx_cod, f"{t}-{idx:04d}")
                    if idx_tip >= 0:
                        vl.changeAttributeValue(ft.id(), idx_tip, t)
        sincronizar_de_camada(vl)
        self._notify_open_tools()
        vl.triggerRepaint()
        self.iface.mapCanvas().refreshAllLayers()
        self._validate_and_refresh(manual=True)
