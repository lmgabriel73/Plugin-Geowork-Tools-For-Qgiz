import re
import sqlite3
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QComboBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QPushButton, QFrame,
    QAbstractItemView, QSpinBox, QApplication
)
from qgis.core import Qgis, QgsProject, edit
from ..styles.theme import DARK_SLATE_QSS
from ...core.controle_vertices import (
    CAMADA_VERTICES,
    campo_codigo_na_camada,
    ler_codigo_vertice,
    listar_vertices,
    obter_caminho_banco,
)

class ZeroPadSpinBox(QSpinBox):
    def textFromValue(self, val):
        return f"{val:04d}"

class DialogControleVertices(QDialog):
    COR_TIPO = {"M": "#F87171", "P": "#38BDF8", "V": "#FACC15"}
    PAT_BY_TYPE = re.compile(r"^[A-Z]{4}-(M|P|V)-\d{4,}$")
    PAT_GLOBAL = re.compile(r"^Vertice-(M|P|V)-\d{4,}$")

    def _lista_credenciados(self):
        import re
        proj = QgsProject.instance()
        salvos = proj.readListEntry("geowork", "credenciados_sigef", ["KLKM"])[0] or ["KLKM"]
        encontrados = []
        for item in salvos:
            c = re.sub(r"[^A-Z0-9]", "", str(item).strip().upper())
            if c and c not in encontrados:
                encontrados.append(c)
        for row in listar_vertices():
            cod = (row.get("codigo") or "").strip().upper()
            m = re.match(r"^([A-Z0-9]+)-(?:M|P|V)-\d+$", cod)
            if m and m.group(1) not in encontrados:
                encontrados.append(m.group(1))
        return encontrados or ["KLKM"]

    def _cred_atual(self):
        import re
        w = self.ed_cred
        raw = w.currentText() if hasattr(w, "currentText") else w.text()
        return re.sub(r"[^A-Z0-9]", "", str(raw or "").strip().upper()) or "KLKM"

    def _spinboxes_seq(self):
        import re as _re
        mapa = {}
        for tp in ("M", "P", "V"):
            for cand in (f"spn_{tp.lower()}", f"spn_seq_{tp.lower()}", f"sb_{tp.lower()}", f"spin_{tp.lower()}"):
                w = getattr(self, cand, None)
                if w is not None and hasattr(w, "value"):
                    mapa[tp] = w
                    break
        if len(mapa) < 3:
            achados = []
            for nome, val in vars(self).items():
                if hasattr(val, "value") and hasattr(val, "setValue") and _re.search(r"(?:^|_)(?:m|p|v)(?:$|_)", nome.lower()):
                    achados.append((nome, val))
            for tp in ("M", "P", "V"):
                if tp not in mapa:
                    for nome, val in achados:
                        if _re.search(rf"(?:^|_){tp.lower()}(?:$|_)", nome.lower()):
                            mapa[tp] = val
                            break
        return mapa

    def _carregar_seq_cred(self, *_args):
        if hasattr(self, "_load_cred_seq"):
            try:
                self._load_cred_seq()
                return
            except Exception:
                pass
        cred = self._cred_atual()
        proj = QgsProject.instance()
        for tp, spn in self._spinboxes_seq().items():
            val = int(proj.readNumEntry("geowork", f"seq_ini_{cred}_{tp}", 1)[0])
            spn.setValue(max(1, val))

    def _salvar_cred_e_seq(self):
        cred = self._cred_atual()
        proj = QgsProject.instance()
        lista = self._lista_credenciados()
        if cred not in lista:
            lista.append(cred)
        proj.writeEntry("geowork", "credenciados_sigef", lista)
        for tp, spn in self._spinboxes_seq().items():
            proj.writeEntry("geowork", f"seq_ini_{cred}_{tp}", int(spn.value()))
        if hasattr(self.ed_cred, "addItems"):
            self.ed_cred.blockSignals(True)
            self.ed_cred.clear()
            self.ed_cred.addItems(lista)
            self.ed_cred.setCurrentText(cred)
            self.ed_cred.blockSignals(False)

    def _remover_cred_atual(self):
        cred = self._cred_atual()
        proj = QgsProject.instance()
        lista = [c for c in self._lista_credenciados() if c != cred] or ["KLKM"]
        proj.writeEntry("geowork", "credenciados_sigef", lista)
        if hasattr(self.ed_cred, "addItems"):
            self.ed_cred.blockSignals(True)
            self.ed_cred.clear()
            self.ed_cred.addItems(lista)
            self.ed_cred.setCurrentText(lista[0])
            self.ed_cred.blockSignals(False)
        self._carregar_seq_cred()

    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self._all_rows = []
        self.setWindowTitle("6.7 Controlador de Vértices (Banco SQLite)")
        self.setMinimumSize(920, 600)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()
        self._load_cred_seq()
        self._refresh()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(8)
        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("6.7 CONTROLADOR CENTRAL DE VÉRTICES E SEQUÊNCIAS SIGEF (SQLITE)")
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
        self.ed_busca.setPlaceholderText("Buscar código (KLKM, CDTR, CCVW...) ou confrontante...")
        self.ed_busca.textChanged.connect(self._apply_filter)
        stats.addWidget(self.ed_busca, 1)
        self.cmb_tipo = QComboBox()
        self.cmb_tipo.addItems(["Todos", "M", "P", "V"])
        self.cmb_tipo.currentTextChanged.connect(self._apply_filter)
        stats.addWidget(self.cmb_tipo)
        main.addLayout(stats)

        seq_row = QHBoxLayout()
        seq_row.addWidget(QLabel("Credenciado SIGEF:"))
        self.ed_cred = QComboBox()
        self.ed_cred.setEditable(True)
        self.ed_cred.setMinimumWidth(110)
        self.ed_cred.addItems(self._lista_credenciados())
        self.ed_cred.currentTextChanged.connect(self._carregar_seq_cred)
        self.ed_cred.setCurrentText(QgsProject.instance().readEntry("geowork", "rt_cred", "KLKM")[0] or "KLKM")
        self.ed_cred.lineEdit().setMaxLength(4)
        self.ed_cred.setFixedWidth(74)
        self.ed_cred.lineEdit().textEdited.connect(lambda t_in: (self.ed_cred.lineEdit().setText(t_in.upper()), self._load_cred_seq()))
        seq_row.addWidget(self.ed_cred)
        self.spn_m = ZeroPadSpinBox()
        self.spn_p = ZeroPadSpinBox()
        self.spn_v = ZeroPadSpinBox()
        for rot, spn in [("Próx. M:", self.spn_m), ("P:", self.spn_p), ("V:", self.spn_v)]:
            spn.setRange(1, 999999)
            spn.setValue(1)
            spn.setFixedWidth(76)
            seq_row.addWidget(QLabel(rot))
            seq_row.addWidget(spn)
        btn_save_seq = QPushButton("Salvar Sequência Inicial")
        btn_save_seq.setObjectName("BtnSuccess")
        btn_save_seq.clicked.connect(lambda: (self._salvar_cred_e_seq(), self._save_cred_seq()))
        seq_row.addWidget(btn_save_seq)
        btn_zero_all = QPushButton("Zerar Banco Completo")
        btn_zero_all.setObjectName("BtnDanger")
        btn_zero_all.clicked.connect(self._zero_all)
        seq_row.addWidget(btn_zero_all)
        main.addLayout(seq_row)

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

        self.tbl = QTableWidget(0, 7)
        self.tbl.setHorizontalHeaderLabels(
            ["Código", "Tipo", "Numeração", "Este / Lon", "Norte / Lat", "Altitude", "Confrontante"]
        )
        self.tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl.setAlternatingRowColors(True)
        self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl.cellDoubleClicked.connect(self._focus_vertex)
        main.addWidget(self.tbl, 1)

        footer = QHBoxLayout()
        footer.addStretch()
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        main.addLayout(footer)

    def _cred_clean(self):
        return re.sub(r"[^A-Z0-9]", "", self._cred_atual().strip().upper()) or "KLKM"

    def _notify_1_4(self):
        for w in QApplication.topLevelWidgets():
            if w is not self and w.isVisible() and w.__class__.__name__ == "DialogCodificarVertices":
                if hasattr(w, "_load_next_from_db"):
                    w._load_next_from_db()

    def _load_cred_seq(self):
        cred = self._cred_clean()
        proj = QgsProject.instance()
        max_num = {"M": 0, "P": 0, "V": 0}
        pat_c = re.compile(rf"^{re.escape(cred)}-(M|P|V)-(\d+)$")
        for row in listar_vertices():
            m = pat_c.match((row["codigo"] or "").strip().upper())
            if m:
                tp, num = m.group(1), int(m.group(2))
                if num > max_num[tp]:
                    max_num[tp] = num
        for tp, spn in self._spinboxes_seq().items():
            cfg = proj.readNumEntry("geowork", f"seq_ini_{cred}_{tp}", 1)[0]
            spn.setValue(max(1, int(cfg), max_num[tp] + 1))

    def _save_cred_seq(self):
        cred = self._cred_clean()
        proj = QgsProject.instance()
        proj.writeEntry("geowork", "rt_cred", cred)
        proj.writeEntry("geowork", f"seq_ini_{cred}_M", self.spn_m.value())
        proj.writeEntry("geowork", f"seq_ini_{cred}_P", self.spn_p.value())
        proj.writeEntry("geowork", f"seq_ini_{cred}_V", self.spn_v.value())
        self._notify_1_4()
        self.iface.messageBar().pushMessage(
            "GeoWork 6.7",
            f"Sequência inicial salva para {cred}: M={self.spn_m.value():04d} | P={self.spn_p.value():04d} | V={self.spn_v.value():04d}",
            level=Qgis.Success,
            duration=4,
        )

    def _zero_all(self):
        with sqlite3.connect(obter_caminho_banco()) as con:
            tbls = [
                r[0]
                for r in con.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                ).fetchall()
            ]
            for tbl in tbls:
                con.execute(f'DELETE FROM "{tbl}"')
            con.commit()
        cred = self._cred_clean()
        proj = QgsProject.instance()
        for tp, spn in self._spinboxes_seq().items():
            proj.writeEntry("geowork", f"seq_ini_{cred}_{tp}", 1)
            spn.setValue(1)
        self._refresh()
        self._notify_1_4()
        self.iface.messageBar().pushMessage(
            "GeoWork 6.7", "Banco SQLite e sequências iniciais zerados.", level=Qgis.Success, duration=4
        )

    def _tipo_real(self, item):
        cod = (item["codigo"] or "").strip().upper()
        m = re.search(r"-(M|P|V)-\d+$", cod)
        if m:
            return m.group(1)
        raw = item["tipo"] if "tipo" in item.keys() else ""
        tp = (raw or "").strip().upper()
        return tp if tp in ("M", "P", "V") else ""

    def _detect_mode(self, codigo):
        if self.PAT_BY_TYPE.match(codigo):
            return "BY_TYPE", "Por tipo (CRED)"
        if self.PAT_GLOBAL.match(codigo):
            return "GLOBAL", "Padrão (Vertice)"
        return "OTHER", "Outro"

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
