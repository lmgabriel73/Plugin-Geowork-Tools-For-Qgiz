import os
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import QAction
from qgis.core import Qgis
from .ui.dockwidget import GeoWorkDockWidget
from .ui.dialogs.dialog_1_1_projeto import DialogConfigurarProjeto
from .ui.dialogs.dialog_1_2_importar_coords import DialogImportarCoordenadas
from .ui.dialogs.dialog_1_3_vertice_manual import DialogVerticeManual
from .ui.dialogs.dialog_1_4_codificar_vertices import DialogCodificarVertices
from .ui.dialogs.dialog_1_5_imagem_base import DialogImagemBase
from .ui.dialogs.dialog_2_1_ligar_perimetro import DialogLigarPerimetro
from .ui.dialogs.dialog_2_2_feicoes_internas import DialogFeicoesInternas
from .ui.dialogs.dialog_2_3_desmembrar_gleba import DialogDesmembrarGleba
from .ui.dialogs.dialog_2_4_unificar_parcelas import DialogUnificarParcelas
from .ui.dialogs.dialog_2_5_offset_faixa import DialogOffsetFaixa
from .ui.dialogs.dialog_2_6_importar_vetor import DialogImportarVetor
from .ui.dialogs.dialog_2_7_calcular_area_azimutes import DialogCalcularAreaAzimutes
from .ui.dialogs.dialog_3_1_auditoria_completa import DialogAuditoriaCompleta
from .ui.dialogs.dialog_3_2_sobreposicao_lacunas import DialogSobreposicaoLacunas
from .ui.dialogs.dialog_3_3_vertices_duplicados_orfaos import DialogVerticesDuplicadosOrfaos
from .ui.dialogs.dialog_3_4_auditoria_precisao_sigef import DialogAuditoriaPrecisaoSigef
from .ui.dialogs.dialog_3_5_conferencia_cruzada import DialogConferenciaCruzada
from .ui.dialogs.dialog_3_6_autocorrecao_topologica import DialogAutocorrecaoTopologica
from .ui.dialogs.dialog_4_1_gestor_confrontantes import DialogGestorConfrontantes
from .ui.dialogs.dialog_4_2_autodetectar_confrontantes import DialogAutoDetectarConfrontantes
from .ui.dialogs.dialog_4_3_mapa_tematico_limites import DialogMapaTematicoLimites
from .ui.dialogs.dialog_4_4_rotular_vertices_az_dist import DialogRotularVerticesAzDist
from .ui.dialogs.dialog_4_5_linhas_chamada_rotulos_externos import DialogLinhasChamadaRotulosExternos
from .ui.dialogs.dialog_5_1_configurar_prancha_abnt import DialogConfigurarPranchaABNT
from .ui.dialogs.dialog_5_2_viewport_malha_norte import DialogViewportMalhaNorte
from .ui.dialogs.dialog_5_3_planta_situacao import DialogPlantaSituacao
from .ui.dialogs.dialog_5_4_tabela_analitica_prancha import DialogTabelaAnaliticaPrancha
from .ui.dialogs.dialog_5_5_quadro_confrontantes_legenda import DialogQuadroConfrontantesLegenda
from .ui.dialogs.dialog_5_6_notas_exportar_pdf import DialogNotasExportarPDF
from .ui.dialogs.dialog_6_1_exportar_planilha_sigef import DialogExportarPlanilhaSIGEF
from .ui.dialogs.dialog_6_2_memorial_descritivo import DialogMemorialDescritivo
from .ui.dialogs.dialog_6_3_monografia_marcos import DialogMonografiaMarcos
from .ui.dialogs.dialog_6_4_exportar_kmz import DialogExportarKMZ
from .ui.dialogs.dialog_6_5_exportar_geojson_txt_csv import DialogExportarGeoJSONTxtCsv
from .ui.dialogs.dialog_6_6_exportar_dxf_ctb import DialogExportarDXFCTB

class GeoWorkToolsPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.dock_widget = None
        self.action = None

    def initGui(self):
        self.action = QAction("GeoWork Tools Suite", self.iface.mainWindow())
        self.action.setCheckable(True)
        self.action.triggered.connect(self.toggle_dock)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToMenu("&GeoWork Tools Suite", self.action)

        self.dock_widget = GeoWorkDockWidget(self.iface.mainWindow())
        self.dock_widget.tool_triggered.connect(self.dispatch_tool)
        self.dock_widget.visibilityChanged.connect(self.action.setChecked)
        self.iface.addDockWidget(Qt.RightDockWidgetArea, self.dock_widget)
        self.dock_widget.show()
        self.action.setChecked(True)

    def unload(self):
        if self.dock_widget:
            self.iface.removeDockWidget(self.dock_widget)
            self.dock_widget.deleteLater()
            self.dock_widget = None
        if self.action:
            self.iface.removePluginMenu("&GeoWork Tools Suite", self.action)
            self.iface.removeToolBarIcon(self.action)
            self.action = None

    def toggle_dock(self, checked):
        if self.dock_widget:
            self.dock_widget.setVisible(checked)

    def dispatch_tool(self, code, label):
        if self.dock_widget:
            self.dock_widget.status_lbl.setText(f"Selecionado: {label}")
        dialogs = {
            "1.1": DialogConfigurarProjeto,
            "1.2": DialogImportarCoordenadas,
            "1.4": DialogCodificarVertices,
            "1.5": DialogImagemBase,
            "2.1": DialogLigarPerimetro,
            "2.2": DialogFeicoesInternas,
            "2.4": DialogUnificarParcelas,
            "2.5": DialogOffsetFaixa,
            "2.6": DialogImportarVetor,
            "2.7": DialogCalcularAreaAzimutes,
            "3.1": DialogAuditoriaCompleta,
            "3.2": DialogSobreposicaoLacunas,
            "3.3": DialogVerticesDuplicadosOrfaos,
            "3.4": DialogAuditoriaPrecisaoSigef,
            "3.5": DialogConferenciaCruzada,
            "3.6": DialogAutocorrecaoTopologica,
            "4.1": DialogGestorConfrontantes,
            "4.2": DialogAutoDetectarConfrontantes,
            "4.3": DialogMapaTematicoLimites,
            "4.4": DialogRotularVerticesAzDist,
            "4.5": DialogLinhasChamadaRotulosExternos,
            "5.1": DialogConfigurarPranchaABNT,
            "5.2": DialogViewportMalhaNorte,
            "5.3": DialogPlantaSituacao,
            "5.4": DialogTabelaAnaliticaPrancha,
            "5.5": DialogQuadroConfrontantesLegenda,
            "5.6": DialogNotasExportarPDF,
            "6.1": DialogExportarPlanilhaSIGEF,
            "6.2": DialogMemorialDescritivo,
            "6.3": DialogMonografiaMarcos,
            "6.4": DialogExportarKMZ,
            "6.5": DialogExportarGeoJSONTxtCsv,
            "6.6": DialogExportarDXFCTB,
            "2.3": DialogDesmembrarGleba,
            "1.3": DialogVerticeManual,
        }
        if code == "6.7":
            try:
                from .ui.dialogs.dialog_controle_vertices import DialogControleVertices
            except ImportError as exc:
                self.iface.messageBar().pushMessage(
                    "GeoWork Tools Suite",
                    f"Controlador 6.7 indisponível: {exc}",
                    level=Qgis.Warning,
                    duration=5,
                )
                return
            DialogControleVertices(self.iface, self.iface.mainWindow()).exec_()
            return
        if code == "2.5":
            if not getattr(self, "_dlg_2_5", None):
                self._dlg_2_5 = DialogOffsetFaixa(self.iface, self.iface.mainWindow())
            self._dlg_2_5._populate_layers()
            self._dlg_2_5._populate_vertices()
            self._dlg_2_5.show()
            self._dlg_2_5.raise_()
            return
        if code == "2.3":
            self._dlg_2_3 = DialogDesmembrarGleba(self.iface, self.iface.mainWindow())
            self._dlg_2_3.show()
            return
        if code == "1.3":
            self._dlg_1_3 = DialogVerticeManual(self.iface, self.iface.mainWindow())
            self._dlg_1_3.show()
            return
        dlg_cls = dialogs.get(code)
        if dlg_cls:
            dlg_cls(self.iface, self.iface.mainWindow()).exec_()
            return
        self.iface.messageBar().pushMessage("GeoWork Tools Suite", f"Módulo [{label}] aguardando implementação.", level=Qgis.Info, duration=4)
