import math
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox,
    QLabel, QLineEdit, QComboBox, QPushButton, QCheckBox, QFrame, QMessageBox
)
from qgis.core import (
    Qgis, QgsProject, QgsCoordinateReferenceSystem, QgsCoordinateTransform,
    QgsSnappingConfig, QgsTolerance, QgsUnitTypes
)
from ..styles.theme import DARK_SLATE_QSS

SIRGAS_ZONES = [
    ("SIRGAS 2000 / UTM zone 22S (EPSG:31982) • MC -51° [SP/PR/SC/RS]", 31982, -51),
    ("SIRGAS 2000 / UTM zone 23S (EPSG:31983) • MC -45° [SP/MG/RJ/GO]", 31983, -45),
    ("SIRGAS 2000 / UTM zone 18S (EPSG:31978) • MC -75°", 31978, -75),
    ("SIRGAS 2000 / UTM zone 19S (EPSG:31979) • MC -69°", 31979, -69),
    ("SIRGAS 2000 / UTM zone 20S (EPSG:31980) • MC -63°", 31980, -63),
    ("SIRGAS 2000 / UTM zone 21S (EPSG:31981) • MC -57°", 31981, -57),
    ("SIRGAS 2000 / UTM zone 24S (EPSG:31984) • MC -39°", 31984, -39),
    ("SIRGAS 2000 / UTM zone 25S (EPSG:31985) • MC -33°", 31985, -33),
    ("SIRGAS 2000 / UTM zone 22N (EPSG:31976) • MC -51°", 31976, -51),
]

class DialogConfigurarProjeto(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("1.1 Configurar Projeto e Fuso SIRGAS 2000")
        self.setMinimumWidth(620)
        self.setStyleSheet(DARK_SLATE_QSS + " QLineEdit:disabled, QComboBox:disabled, QCheckBox:disabled { color: #64748B; background-color: #0B0E14; border-color: #1E293B; }")
        self._build_ui()
        self._load_from_project()
    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(10)

        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("1.1 CONFIGURAR PROJETO E FUSO SIRGAS 2000")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        self.lbl_status = QLabel("Definição oficial do SRC (INCRA/SIGEF), metadados do imóvel e estrutura de camadas.")
        self.lbl_status.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t)
        hlay.addWidget(self.lbl_status)
        main.addWidget(hdr)

        grp_crs = QGroupBox("Sistema de Referência e Fuso UTM (SIRGAS 2000)")
        lay_crs = QVBoxLayout(grp_crs)
        row_crs = QHBoxLayout()
        self.cmb_zone = QComboBox()
        for label, epsg, mc in SIRGAS_ZONES:
            self.cmb_zone.addItem(label, (epsg, mc))
        self.cmb_zone.currentIndexChanged.connect(self._update_crs_info)

        self.btn_detect = QPushButton("Detectar Fuso pelo Mapa")
        self.btn_detect.setObjectName("BtnPrimary")
        self.btn_detect.setCursor(Qt.PointingHandCursor)
        self.btn_detect.clicked.connect(self._detect_zone_from_canvas)
        row_crs.addWidget(self.cmb_zone, 1)
        row_crs.addWidget(self.btn_detect)
        lay_crs.addLayout(row_crs)

        self.lbl_crs_detail = QLabel("")
        self.lbl_crs_detail.setStyleSheet("color: #38BDF8; font-weight: bold; font-size: 11px;")
        lay_crs.addWidget(self.lbl_crs_detail)
        main.addWidget(grp_crs)

        grp_imovel = QGroupBox("Identificação do Imóvel Rural (Carimbo ABNT / Memorial)")
        form_im = QFormLayout(grp_imovel)
        self.ed_denominacao = QLineEdit()
        self.ed_municipio = QLineEdit()
        self.ed_matricula = QLineEdit()
        self.ed_incra = QLineEdit()
        self.ed_nirf = QLineEdit()
        self.ed_car = QLineEdit()
        self.ed_proprietario = QLineEdit()

        form_im.addRow("Denominação:", self.ed_denominacao)
        form_im.addRow("Município / UF:", self.ed_municipio)
        form_im.addRow("Matrícula / CRI:", self.ed_matricula)
        form_im.addRow("Código INCRA/SNCR:", self.ed_incra)
        form_im.addRow("NIRF / CIB:", self.ed_nirf)
        form_im.addRow("Recibo CAR:", self.ed_car)
        form_im.addRow("Proprietário(s):", self.ed_proprietario)
        main.addWidget(grp_imovel)
        grp_rt = QGroupBox("Responsável Técnico (RT)")
        form_rt = QFormLayout(grp_rt)
        self.ed_rt_nome = QLineEdit()
        self.ed_rt_titulo = QLineEdit()
        self.ed_rt_crea = QLineEdit()
        self.ed_rt_cred = QLineEdit()
        self.ed_rt_art = QLineEdit()

        form_rt.addRow("Profissional:", self.ed_rt_nome)
        form_rt.addRow("Formação / Título:", self.ed_rt_titulo)
        form_rt.addRow("Registro CREA/CFT:", self.ed_rt_crea)
        form_rt.addRow("Credenc. INCRA:", self.ed_rt_cred)
        form_rt.addRow("ART / TRT:", self.ed_rt_art)
        main.addWidget(grp_rt)

        grp_auto = QGroupBox("Estrutura de Trabalho e Precisão Topológica")
        lay_auto = QVBoxLayout(grp_auto)
        self.chk_groups = QCheckBox("Criar hierarquia padrão: GEOWORK - PROJETO INCRA (01 a 04)")
        self.chk_groups.setChecked(True)
        self.chk_snapping = QCheckBox("Ativar Aderência (Snapping 10 px) e unidades em Metros / Hectares")
        self.chk_snapping.setChecked(True)
        lay_auto.addWidget(self.chk_groups)
        lay_auto.addWidget(self.chk_snapping)
        main.addWidget(grp_auto)

        footer = QHBoxLayout()
        self.btn_edit = QPushButton("Editar Dados")
        self.btn_edit.setObjectName("BtnPrimary")
        self.btn_edit.setCursor(Qt.PointingHandCursor)
        self.btn_edit.clicked.connect(lambda: self._set_locked(False))
        footer.addWidget(self.btn_edit)
        footer.addStretch()

        self.btn_save = QPushButton("Aplicar e Salvar no Projeto (Concluir)")
        self.btn_save.setObjectName("BtnSuccess")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.clicked.connect(self._apply_and_save)

        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.clicked.connect(self.reject)

        footer.addWidget(self.btn_save)
        footer.addWidget(btn_close)
        main.addLayout(footer)
        self._update_crs_info()
    def _set_locked(self, locked):
        widgets = [
            self.cmb_zone, self.btn_detect, self.chk_groups, self.chk_snapping,
            self.ed_denominacao, self.ed_municipio, self.ed_matricula, self.ed_incra,
            self.ed_nirf, self.ed_car, self.ed_proprietario,
            self.ed_rt_nome, self.ed_rt_titulo, self.ed_rt_crea, self.ed_rt_cred, self.ed_rt_art
        ]
        for w in widgets:
            w.setEnabled(not locked)
        self.btn_save.setEnabled(not locked)
        self.btn_edit.setEnabled(locked)
        if locked:
            self.lbl_status.setText("Dados salvos e travados. Clique em 'Editar Dados' para alterar.")
            self.lbl_status.setStyleSheet("font-size: 11px; color: #22C55E; font-weight: bold;")
        else:
            self.lbl_status.setText("Modo de edição habilitado. Altere os campos e clique em Salvar.")
            self.lbl_status.setStyleSheet("font-size: 11px; color: #F59E0B; font-weight: bold;")

    def _update_crs_info(self):
        data = self.cmb_zone.currentData()
        if data:
            epsg, mc = data
            self.lbl_crs_detail.setText(f"SRC Ativo: EPSG:{epsg}  |  Meridiano Central: {mc}° WGr  |  Datum: SIRGAS 2000")

    def _detect_zone_from_canvas(self):
        proj = QgsProject.instance()
        extent = self.iface.mapCanvas().extent()
        crs_src = proj.crs()
        if extent.isEmpty() or not crs_src.isValid():
            QMessageBox.information(self, "Detectar Fuso", "Carregue uma camada ou navegue até a área antes de detectar.")
            return
        tr = QgsCoordinateTransform(crs_src, QgsCoordinateReferenceSystem("EPSG:4326"), proj)
        center = tr.transform(extent.center())
        lon, lat = center.x(), center.y()
        zone = int(math.floor((lon + 180.0) / 6.0)) + 1
        epsg = (31960 + zone) if lat < 0 else (31954 + zone)
        for i in range(self.cmb_zone.count()):
            if self.cmb_zone.itemData(i)[0] == epsg:
                self.cmb_zone.setCurrentIndex(i)
                return

    def _load_from_project(self):
        proj = QgsProject.instance()
        is_saved = proj.readBoolEntry("geowork", "configurado", False)[0]
        epsg = proj.readNumEntry("geowork", "epsg", 31982)[0]
        for i in range(self.cmb_zone.count()):
            if self.cmb_zone.itemData(i)[0] == epsg:
                self.cmb_zone.setCurrentIndex(i)
                break
        fields = {
            "denominacao": self.ed_denominacao, "municipio": self.ed_municipio,
            "matricula": self.ed_matricula, "incra": self.ed_incra,
            "nirf": self.ed_nirf, "car": self.ed_car, "proprietario": self.ed_proprietario,
            "rt_nome": self.ed_rt_nome, "rt_titulo": self.ed_rt_titulo,
            "rt_crea": self.ed_rt_crea, "rt_cred": self.ed_rt_cred, "rt_art": self.ed_rt_art,
        }
        for key, widget in fields.items():
            widget.setText(proj.readEntry("geowork", key, "")[0])
        self._set_locked(is_saved)

    def _apply_and_save(self):
        proj = QgsProject.instance()
        epsg, mc = self.cmb_zone.currentData()
        proj.setCrs(QgsCoordinateReferenceSystem(f"EPSG:{epsg}"))
        proj.setDistanceUnits(QgsUnitTypes.DistanceMeters)
        proj.setAreaUnits(QgsUnitTypes.AreaHectares)
        proj.writeEntryBool("geowork", "configurado", True)
        proj.writeEntry("geowork", "epsg", epsg)
        proj.writeEntry("geowork", "meridiano_central", mc)
        fields = {
            "denominacao": self.ed_denominacao.text().strip(), "municipio": self.ed_municipio.text().strip(),
            "matricula": self.ed_matricula.text().strip(), "incra": self.ed_incra.text().strip(),
            "nirf": self.ed_nirf.text().strip(), "car": self.ed_car.text().strip(),
            "proprietario": self.ed_proprietario.text().strip(), "rt_nome": self.ed_rt_nome.text().strip(),
            "rt_titulo": self.ed_rt_titulo.text().strip(), "rt_crea": self.ed_rt_crea.text().strip(),
            "rt_cred": self.ed_rt_cred.text().strip(), "rt_art": self.ed_rt_art.text().strip(),
        }
        for k, v in fields.items():
            proj.writeEntry("geowork", k, v)
        if self.chk_groups.isChecked():
            root = proj.layerTreeRoot()
            main_grp = root.findGroup("GEOWORK - PROJETO INCRA") or root.insertGroup(0, "GEOWORK - PROJETO INCRA")
            for sub in ["01_VERTICES_E_PERIMETRO", "02_FEICOES_INTERNAS", "03_CONFRONTANTES_E_LIMITES", "04_BASE_E_APOIO"]:
                if not main_grp.findGroup(sub):
                    main_grp.addGroup(sub)
        if self.chk_snapping.isChecked():
            snap = proj.snappingConfig()
            snap.setEnabled(True)
            snap.setMode(QgsSnappingConfig.AllLayers)
            snap.setTypeFlag(Qgis.SnappingTypes(Qgis.SnappingType.Vertex | Qgis.SnappingType.Segment))
            snap.setTolerance(10.0)
            snap.setUnits(QgsTolerance.Pixels)
            proj.setSnappingConfig(snap)
        self._set_locked(True)
        self.iface.mapCanvas().refresh()
        self.iface.messageBar().pushMessage("GeoWork 1.1", f"Projeto salvo e travado (EPSG:{epsg}).", level=Qgis.Success, duration=4)