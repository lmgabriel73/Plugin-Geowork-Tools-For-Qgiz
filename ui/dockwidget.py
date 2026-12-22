from qgis.PyQt.QtCore import Qt, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QDockWidget, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QScrollArea, QFrame
)
from .styles.theme import DARK_SLATE_QSS

WORKFLOW_STAGES = [
    ("ETAPA 1 • PREPARAÇÃO E VÉRTICES", "#38BDF8", [
        ("1.1", "1.1 Configurar Projeto e Fuso SIRGAS 2000"),
        ("1.2", "1.2 Importar Coordenadas (TXT/CSV)"),
        ("1.3", "1.3 Inserir/Editar Vértice Manualmente"),
        ("1.4", "1.4 Codificar e Validar Vértices (M/P/V)"),
        ("1.5", "1.5 Carregar Imagem Base (Satélite/Híbrido)"),
    ]),
    ("ETAPA 2 • VETORIZAÇÃO DO IMÓVEL E FEIÇÕES", "#10B981", [
        ("2.1", "2.1 Ligar Perímetro (Sentido Horário)"),
        ("2.2", "2.2 Vetorizar Feições Internas (APP, RL, Rios, Estradas)"),
        ("2.3", "2.3 Desmembrar/Dividir Gleba"),
        ("2.4", "2.4 Unificar/Remembrar Parcelas"),
        ("2.5", "2.5 Criar Offset"),
        ("2.6", "2.6 Importar/Converter Vetor Externo (DXF/SHP)"),
        ("2.7", "2.7 Calcular Área, Perímetro e Azimutes"),
    ]),
    ("ETAPA 3 • AUDITORIA TOPOLÓGICA E SIGEF", "#F59E0B", [
        ("3.1", "3.1 Auditoria Completa INCRA/SIGEF"),
        ("3.2", "3.2 Verificar Sobreposição e Lacunas"),
        ("3.3", "3.3 Vértices Duplicados, Colineares e Órfãos"),
        ("3.4", "3.4 Auditoria de Precisão SIGEF (M/P/V)"),
        ("3.5", "3.5 Conferência Cruzada (SIGEF/CAR/Vizinhos)"),
        ("3.6", "3.6 Autocorreção Topológica em 1 Clique"),
    ]),
    ("ETAPA 4 • CONFRONTANTES, LIMITES E ROTULAGEM", "#A855F7", [
        ("4.1", "4.1 Gestor de Confrontantes e Limites (LA/LN)"),
        ("4.2", "4.2 Auto-Detecção Inteligente de Confrontantes"),
        ("4.3", "4.3 Mapa Temático de Limites (ABNT/INCRA)"),
        ("4.4", "4.4 Rotular Vértices, Azimutes e Distâncias"),
        ("4.5", "4.5 Linhas de Chamada e Rótulos Externos"),
    ]),
    ("ETAPA 5 • PRANCHA TÉCNICA E TABELAS (ABNT)", "#EC4899", [
        ("5.1", "5.1 Configurar Prancha ABNT (A0 a A4), Margens e Carimbo"),
        ("5.2", "5.2 Viewport (Auto-Fit Escala), Malha UTM e Norte (Conv. Meridiana)"),
        ("5.3", "5.3 Inserir Planta de Situação/Localização"),
        ("5.4", "5.4 Gerar Tabela Analítica (Coordenadas, Azimutes e Distâncias)"),
        ("5.5", "5.5 Gerar Quadro de Confrontantes e Legenda Filtrada"),
        ("5.6", "5.6 Notas Técnicas Automáticas e Exportar Prancha (PDF)"),
    ]),
    ("ETAPA 6 • PEÇAS TÉCNICAS E ENTREGA DIGITAL", "#22C55E", [
        ("6.1", "6.1 Exportar Planilha SIGEF (.ODS/.CSV)"),
        ("6.2", "6.2 Gerar Memorial Descritivo (.DOCX/.RTF/.TXT)"),
        ("6.3", "6.3 Gerar Monografia de Marcos (M/P/V)"),
        ("6.4", "6.4 Exportar Google Earth (.KMZ/.KML)"),
        ("6.5", "6.5 Exportar GeoJSON / Listagem TXT-CSV"),
        ("6.6", "6.6 Exportar CAD (.DXF) Padronizado por Layers e Cores CTB"),
    ]),
]

class StageSection(QWidget):
    def __init__(self, title, color, tools, callback, parent=None):
        super().__init__(parent)
        self.title = title
        self.buttons = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 4)
        lay.setSpacing(3)

        self.hdr = QPushButton(f"▼  {title}")
        self.hdr.setObjectName("StageHeader")
        self.hdr.setCursor(Qt.PointingHandCursor)
        self.hdr.setStyleSheet(f"QPushButton#StageHeader {{ border-left: 4px solid {color}; }}")
        self.hdr.clicked.connect(lambda: self.set_expanded(not self.body.isVisible()))
        lay.addWidget(self.hdr)

        self.body = QWidget()
        blay = QVBoxLayout(self.body)
        blay.setContentsMargins(8, 2, 2, 4)
        blay.setSpacing(3)

        for code, label in tools:
            btn = QPushButton(label)
            btn.setObjectName("ToolButton")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, c=code, l=label: callback(c, l))
            blay.addWidget(btn)
            self.buttons.append((label, btn))
        lay.addWidget(self.body)

    def set_expanded(self, state):
        self.body.setVisible(state)
        self.hdr.setText(f"{'▼' if state else '▶'}  {self.title}")

    def filter_tools(self, text):
        q = text.strip().lower()
        any_vis = False
        for label, btn in self.buttons:
            vis = (not q) or (q in label.lower())
            btn.setVisible(vis)
            if vis:
                any_vis = True
        self.setVisible(any_vis)
        if q and any_vis:
            self.set_expanded(True)

class GeoWorkDockWidget(QDockWidget):
    tool_triggered = pyqtSignal(str, str)

    def __init__(self, parent=None):
        super().__init__("GeoWork Tools Suite • INCRA/SIGEF", parent)
        self.setObjectName("GeoWorkToolsDock")
        self.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.setStyleSheet(DARK_SLATE_QSS)

        root = QWidget()
        root.setObjectName("MainContainer")
        main = QVBoxLayout(root)
        main.setContentsMargins(8, 8, 8, 8)
        main.setSpacing(8)

        card = QFrame()
        card.setObjectName("HeaderCard")
        clay = QVBoxLayout(card)
        clay.setContentsMargins(10, 8, 10, 8)
        t = QLabel("GEOWORK TOOLS SUITE v2.0")
        t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38BDF8;")
        s = QLabel("Fluxo Integrado • INCRA / SIGEF / ABNT NBR 13.133")
        s.setStyleSheet("font-size: 10.5px; color: #94A3B8;")
        clay.addWidget(t)
        clay.addWidget(s)
        main.addWidget(card)

        srow = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filtrar ferramenta (ex: 1.1, SIGEF, DXF)...")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda txt: [sec.filter_tools(txt) for sec in self.sections])

        self._all_expanded = True
        self.btn_toggle_all = QPushButton("▼")
        self.btn_toggle_all.setObjectName("BtnClose")
        self.btn_toggle_all.setFixedSize(32, 28)
        self.btn_toggle_all.setStyleSheet("padding: 0px; font-weight: bold;")
        self.btn_toggle_all.setToolTip("Recolher / Expandir todas as etapas")
        self.btn_toggle_all.clicked.connect(self._toggle_all_sections)

        srow.addWidget(self.search)
        srow.addWidget(self.btn_toggle_all)
        main.addLayout(srow)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scont = QWidget()
        slay = QVBoxLayout(scont)
        slay.setContentsMargins(0, 0, 4, 0)
        slay.setSpacing(6)

        self.sections = []
        for title, color, tools in WORKFLOW_STAGES:
            sec = StageSection(title, color, tools, self.tool_triggered.emit)
            slay.addWidget(sec)
            self.sections.append(sec)

        slay.addStretch()
        scroll.setWidget(scont)
        main.addWidget(scroll)

        self.status_lbl = QLabel("Pronto • 35 ferramentas carregadas (Etapas 1 a 6)")
        self.status_lbl.setStyleSheet("font-size: 10.5px; color: #64748B;")
        main.addWidget(self.status_lbl)
        self.setWidget(root)

    def _toggle_all_sections(self):
        self._all_expanded = not self._all_expanded
        for sec in self.sections:
            sec.set_expanded(self._all_expanded)
        self.btn_toggle_all.setText("▼" if self._all_expanded else "▶")

    def _toggle_all_sections(self):
        self._all_expanded = not self._all_expanded
        for sec in self.sections:
            sec.set_expanded(self._all_expanded)
        self.btn_toggle_all.setText("▼" if self._all_expanded else "▶")
