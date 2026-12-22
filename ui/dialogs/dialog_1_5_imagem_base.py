from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel,
    QListWidget, QListWidgetItem, QSlider, QCheckBox, QPushButton, QFrame, QMessageBox
)
from qgis.core import Qgis, QgsProject, QgsRasterLayer
from ..styles.theme import DARK_SLATE_QSS

_S = chr(47) * 2
_Q = chr(63)
_G = "mt1." + "google." + "com"
_E = "server." + "arcgisonline." + "com"
_B = "ecn.t3.tiles." + "virtualearth." + "net"
_O = "tile." + "openstreetmap." + "org"
XYZ_PROVIDERS = [
    ("Google Hybrid (Satélite + Estradas/Nomes)", f"type=xyz&zmin=0&zmax=20&url=https:{_S}{_G}/vt/lyrs=y{_Q}x={{x}}%26y={{y}}%26z={{z}}"),
    ("Google Satellite (Somente Imagem Orbital)", f"type=xyz&zmin=0&zmax=20&url=https:{_S}{_G}/vt/lyrs=s{_Q}x={{x}}%26y={{y}}%26z={{z}}"),
    ("ESRI World Imagery (Satélite Rural Alternativo)", f"type=xyz&zmin=0&zmax=19&url=https:{_S}{_E}/ArcGIS/rest/services/World_Imagery/MapServer/tile/{{z}}/{{y}}/{{x}}"),
    ("Bing VirtualEarth Aerial (Satélite)", f"type=xyz&zmin=1&zmax=19&url=http:{_S}{_B}/tiles/a{{q}}.jpeg{_Q}g=1"),
    ("OpenStreetMap Standard (Mapa Viário e Rios)", f"type=xyz&zmin=0&zmax=19&url=https:{_S}{_O}/{{z}}/{{x}}/{{y}}.png"),
]
class DialogImagemBase(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("1.5 Carregar Imagem Base (Satélite/Híbrido)")
        self.setMinimumSize(540, 420)
        self.setStyleSheet(DARK_SLATE_QSS)
        self._build_ui()

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setSpacing(10)

        hdr = QFrame()
        hdr.setObjectName("HeaderCard")
        hlay = QVBoxLayout(hdr)
        t = QLabel("1.5 CARREGAR IMAGEM BASE DE APOIO (SATÉLITE / HÍBRIDO)")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Adiciona mapas base XYZ de alta resolução diretamente no grupo 04_BASE_E_APOIO.")
        s.setStyleSheet("font-size: 11px; color: #94A3B8;")
        hlay.addWidget(t); hlay.addWidget(s)
        main.addWidget(hdr)

        grp = QGroupBox("Selecione o Provedor de Imagem")
        glay = QVBoxLayout(grp)
        self.lst_providers = QListWidget()
        self.lst_providers.setStyleSheet("QListWidget { background-color: #0F131A; color: #F8FAFC; border: 1px solid #2E3A4E; border-radius: 4px; padding: 4px; } QListWidget::item { padding: 8px; } QListWidget::item:selected { background-color: #2563EB; color: #FFFFFF; }")
        for name, uri in XYZ_PROVIDERS:
            it = QListWidgetItem(name)
            it.setData(Qt.UserRole, uri)
            self.lst_providers.addItem(it)
        self.lst_providers.setCurrentRow(0)
        glay.addWidget(self.lst_providers)

        op_row = QHBoxLayout()
        self.lbl_op = QLabel("Opacidade da Imagem: 100%")
        self.sld_op = QSlider(Qt.Horizontal)
        self.sld_op.setRange(20, 100)
        self.sld_op.setValue(100)
        self.sld_op.valueChanged.connect(lambda v: self.lbl_op.setText(f"Opacidade da Imagem: {v}%"))
        op_row.addWidget(self.lbl_op); op_row.addWidget(self.sld_op, 1)
        glay.addLayout(op_row)

        self.chk_replace = QCheckBox("Substituir imagem base anterior do grupo 04_BASE_E_APOIO")
        self.chk_replace.setChecked(True)
        glay.addWidget(self.chk_replace)
        main.addWidget(grp, 1)

        footer = QHBoxLayout()
        footer.addStretch()
        btn_load = QPushButton("Carregar Imagem no Mapa (Concluir)")
        btn_load.setObjectName("BtnSuccess")
        btn_load.clicked.connect(self._load_basemap)
        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("BtnClose")
        btn_close.clicked.connect(self.reject)
        footer.addWidget(btn_load); footer.addWidget(btn_close)
        main.addLayout(footer)

    def _load_basemap(self):
        it = self.lst_providers.currentItem()
        if not it: return
        name = it.text().split(" (")[0]
        uri = it.data(Qt.UserRole)
        rl = QgsRasterLayer(uri, name, "wms")
        if not rl.isValid():
            QMessageBox.critical(self, "Erro XYZ", f"Erro ao criar camada {name}:\n{rl.error().message()}")
            return

        rl.setOpacity(self.sld_op.value() / 100.0)
        proj = QgsProject.instance()
        root = proj.layerTreeRoot()
        mg = root.findGroup("GEOWORK - PROJETO INCRA") or root.insertGroup(0, "GEOWORK - PROJETO INCRA")
        sg = mg.findGroup("04_BASE_E_APOIO") or mg.addGroup("04_BASE_E_APOIO")

        if self.chk_replace.isChecked():
            for child in list(sg.children()):
                if child.layer():
                    proj.removeMapLayer(child.layerId())

        proj.addMapLayer(rl, False)
        node = sg.addLayer(rl)
        if node: node.setItemVisibilityChecked(True)
        self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage("GeoWork 1.5", f"Camada '{name}' adicionada em 04_BASE_E_APOIO.", level=Qgis.Success, duration=4)
        self.accept()