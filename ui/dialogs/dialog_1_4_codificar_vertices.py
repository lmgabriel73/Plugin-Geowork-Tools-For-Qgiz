import re, math, json
from datetime import datetime
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox,
    QLabel, QLineEdit, QSpinBox, QComboBox, QPushButton, QFrame,
    QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox, QWidget
)
from qgis.core import Qgis, QgsProject, edit
from ..styles.theme import DARK_SLATE_QSS

class ZeroPadSpinBox(QSpinBox):
    def textFromValue(self, val):
        return f"{val:04d}"

class DialogCodificarVertices(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("1.4 Codificar e Validar Vértices (M/P/V)")
        self.setMinimumSize(780, 560)
        self.setStyleSheet(DARK_SLATE_QSS + " QLineEdit:disabled { color: #64748B; background-color: #0B0E14; }")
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
        s = QLabel("Gera códigos oficiais (CRED-M-0001 / P / V) ou sequência simples (P-0001) e audita duplicidades.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t); hlay.addWidget(s)
        main.addWidget(hdr)

        grp_cfg = QGroupBox("Parâmetros de Codificação INCRA")
        grid = QGridLayout(grp_cfg)

        cred_saved = QgsProject.instance().readEntry("geowork", "rt_cred", "KLKM")[0] or "KLKM"
        self.ed_cred = QLineEdit(cred_saved.upper())
        self.ed_cred.setMaxLength(4)
        self.ed_cred.setFixedWidth(90)
        self.ed_cred.textEdited.connect(lambda txt: self.ed_cred.setText(txt.upper()))

        self.box_mpv = QWidget()
        mpv_lay = QHBoxLayout(self.box_mpv)
        mpv_lay.setContentsMargins(0, 0, 0, 0)
        mpv_lay.setSpacing(6)
        self.ed_cnt_m, self.ed_cnt_p, self.ed_cnt_v = QLineEdit("0000"), QLineEdit("0000"), QLineEdit("0000")
        for lbl_t, ed in [("M:", self.ed_cnt_m), ("P:", self.ed_cnt_p), ("V:", self.ed_cnt_v)]:
            ed.setReadOnly(True)
            ed.setAlignment(Qt.AlignCenter)
            ed.setFixedWidth(64)
            ed.setStyleSheet("background-color: #0B0E14; color: #38BDF8; font-weight: bold;")
            mpv_lay.addWidget(QLabel(lbl_t))
            mpv_lay.addWidget(ed)
        mpv_lay.addStretch()

        self.cmb_mode = QComboBox()
        self.cmb_mode.addItem("Sequência independente por tipo (CRED-M-0001, P-0001, V-0001)", "BY_TYPE")
        self.cmb_mode.addItem("Sequência padrão (Vertice-M-0001, Vertice-P-0001, Vertice-V-0001)", "GLOBAL")
        saved_mode = QgsProject.instance().readEntry("geowork", "coding_mode", "BY_TYPE")[0]
        idx_m = self.cmb_mode.findData(saved_mode)
        if idx_m >= 0: self.cmb_mode.setCurrentIndex(idx_m)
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
        self.table.setStyleSheet("QTableWidget { background-color: #0F131A; color: #E2E8F0; gridline-color: #2A3446; } QHeaderView::section { background-color: #1B222E; color: #38BDF8; padding: 4px; border: 1px solid #2A3446; }")
        tlay.addWidget(self.table)
        main.addWidget(grp_tbl, 1)

        footer = QHBoxLayout()
        self.btn_undo = QPushButton("Reverter para Códigos Anteriores")
        self.btn_undo.setObjectName("BtnDanger")
        self.btn_undo.setCursor(Qt.PointingHandCursor)
        self.btn_undo.clicked.connect(self._revert_coding)
        footer.addWidget(self.btn_undo)
        footer.addStretch()

        btn_close = QPushButton("Fechar / Concluir")
        btn_close.setObjectName("BtnSuccess")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.clicked.connect(self.accept)
        footer.addWidget(btn_close)
        main.addLayout(footer)

    def _on_mode_changed(self):
        is_by_type = (self.cmb_mode.currentData() == "BY_TYPE")
        self.ed_cred.setEnabled(is_by_type)
        self.box_mpv.setVisible(is_by_type)
        self.ed_global_seq.setVisible(not is_by_type)
        if not is_by_type:
            self.ed_global_seq.setText(f"M-{self.ed_cnt_m.text()}; P-{self.ed_cnt_p.text()}; V-{self.ed_cnt_v.text()}")

    def _get_layer(self):
        layers = QgsProject.instance().mapLayersByName("VERTICES_IMOVEL")
        return layers[0] if layers else None

    def _apply_coding(self):
        vl = self._get_layer()
        if not vl:
            return
        idx_ord = vl.fields().indexOf("ordem")
        idx_cod = vl.fields().indexOf("codigo")
        idx_tip = vl.fields().indexOf("tipo")
        feats = sorted(vl.getFeatures(), key=lambda f: f["ordem"] or f.id())
        snap = {str(ft.id()): [ft["ordem"], ft["codigo"], ft["tipo"]] for ft in feats}
        vl.setCustomProperty("geowork_backup_codes", json.dumps(snap))

        mode = self.cmb_mode.currentData()
        QgsProject.instance().writeEntry("geowork", "coding_mode", mode)
        by_type = (mode == "BY_TYPE")
        cred = re.sub(r"[^A-Z0-9]", "", self.ed_cred.text().strip().upper()) or "KLKM"
        counters = {"M": 1, "P": 1, "V": 1}
        g_cnt = 1

        with edit(vl):
            for idx, ft in enumerate(feats, start=1):
                t = (ft["tipo"] or "P").strip().upper()
                if t not in ("M", "P", "V"): t = "P"
                if by_type:
                    new_cod = f"{cred}-{t}-{counters[t]:04d}"
                else:
                    new_cod = f"Vertice-{t}-{counters[t]:04d}"
                counters[t] += 1
                if idx_ord >= 0: vl.changeAttributeValue(ft.id(), idx_ord, idx)
                if idx_cod >= 0: vl.changeAttributeValue(ft.id(), idx_cod, new_cod)
                if idx_tip >= 0: vl.changeAttributeValue(ft.id(), idx_tip, t)
        vl.triggerRepaint(); self.iface.mapCanvas().refreshAllLayers()
        self._validate_and_refresh(manual=True)

    def _validate_and_refresh(self, manual=False):
        vl = self._get_layer()
        if not vl:
            return
        feats = sorted(vl.getFeatures(), key=lambda f: f["ordem"] or f.id())
        self.table.setRowCount(len(feats))
        seen = {}
        for ft in feats:
            c = (ft["codigo"] or "").strip()
            seen[c] = seen.get(c, 0) + 1
        pat = re.compile(r"^[A-Z]{4}-(M|P|V)-\d{4}$")
        errs, prev = 0, None
        for r, ft in enumerate(feats):
            cod = (ft["codigo"] or "").strip()
            t = (ft["tipo"] or "").strip().upper()
            ev, nv = ft["coord_e"] or 0.0, ft["coord_n"] or 0.0
            iss = []
            if not pat.match(cod): iss.append("Fora do padrão SIGEF (exige 4 letras maiúsculas, ex: KLKM)")
            if seen.get(cod, 0) > 1: iss.append("Código duplicado")
            if t not in ("M", "P", "V"): iss.append("Tipo inválido")
            if prev and math.hypot(ev - prev[0], nv - prev[1]) < 0.01: iss.append("Sobreposto (<1cm)")
            prev = (ev, nv)
            if iss: errs += 1
            ok_lbl = "OK • Padrão INCRA/SIGEF"
            for c, val in enumerate([ft["ordem"] or (r+1), cod, t, f"{ev:.4f}", f"{nv:.4f}", ok_lbl if not iss else "ALERTA: " + " | ".join(iss)]):
                it = QTableWidgetItem(str(val))
                if c == 5: it.setForeground(Qt.red if iss else Qt.green)
                self.table.setItem(r, c, it)
        cnt_t = {"M": 0, "P": 0, "V": 0}
        for ft in feats:
            tp = (ft["tipo"] or "").strip().upper()
            if tp in cnt_t: cnt_t[tp] += 1
        self.ed_cnt_m.setText(f"{cnt_t['M']:04d}")
        self.ed_cnt_p.setText(f"{cnt_t['P']:04d}")
        self.ed_cnt_v.setText(f"{cnt_t['V']:04d}")
        self.ed_global_seq.setText(f"M-{cnt_t['M']:04d}; P-{cnt_t['P']:04d}; V-{cnt_t['V']:04d}")
        stamp = f" [{datetime.now().strftime('%H:%M:%S')}]" if manual else ""
        self.lbl_summary.setText(f"{'APROVADO' if errs==0 else 'ATENÇÃO'}{stamp} • {len(feats)} vértices ({errs} alertas).")

    def _revert_coding(self):
        vl = self._get_layer()
        if not vl:
            return
        idx_ord = vl.fields().indexOf("ordem")
        idx_cod = vl.fields().indexOf("codigo")
        idx_tip = vl.fields().indexOf("tipo")
        raw = vl.customProperty("geowork_backup_codes", "")
        with edit(vl):
            if raw:
                snap = json.loads(raw)
                for fid_s, vals in snap.items():
                    fid = int(fid_s)
                    if idx_ord >= 0: vl.changeAttributeValue(fid, idx_ord, vals[0])
                    if idx_cod >= 0: vl.changeAttributeValue(fid, idx_cod, vals[1])
                    if idx_tip >= 0: vl.changeAttributeValue(fid, idx_tip, vals[2])
                vl.removeCustomProperty("geowork_backup_codes")
            else:
                feats = sorted(vl.getFeatures(), key=lambda f: f["ordem"] or f.id())
                for idx, ft in enumerate(feats, start=1):
                    t = (ft["tipo"] or "P").strip().upper()
                    if t not in ("M", "P", "V"): t = "P"
                    if idx_ord >= 0: vl.changeAttributeValue(ft.id(), idx_ord, idx)
                    if idx_cod >= 0: vl.changeAttributeValue(ft.id(), idx_cod, f"{t}-{idx:04d}")
                    if idx_tip >= 0: vl.changeAttributeValue(ft.id(), idx_tip, t)
        vl.triggerRepaint(); self.iface.mapCanvas().refreshAllLayers()
        self._validate_and_refresh(manual=True)
