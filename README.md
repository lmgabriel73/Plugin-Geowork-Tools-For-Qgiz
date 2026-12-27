# GeoWork Tools for QGIS

Plugin para georreferenciamento de imóveis rurais, geração de prancha técnica ABNT e entrega digital.

## Pastas principais
- **Código-fonte principal:** `C:\geowork_tools_qgis`
- **Perfil ativo do QGIS:** `%APPDATA%\QGIS\QGIS3\profiles\default\python\plugins\geowork_tools_qgis`
- **Backups compactados:** `C:\Backups_GeoWork`
- **Entrada e registro de ferramentas:** `geowork_plugin.py`
- **Diálogos por etapa:** `ui\dialogs\`

## Camadas padrão do projeto
- `PERIMETRO_IMOVEL` (polígono do imóvel)
- `LIMITES_IMOVEL` (linhas de divisa com campos `classe`, `subtipo` e `confrontante`)
- `VERTICES_IMOVEL` (pontos com código do vértice, cota e confrontante)

## Módulos registrados (Etapas 5 e 6)

### Etapa 5 — Prancha Técnica e Tabelas (ABNT)
Layout padrão: `PRANCHA_ABNT_INCRA`.
- `5.1` `dialog_5_1_configurar_prancha_abnt.py` — Folha A0 a A4, margens (25 mm esquerda / 10 mm demais) e carimbo
- `5.2` `dialog_5_2_viewport_malha_norte.py` — Enquadramento automático em escala redonda, malha UTM e convergência meridiana
- `5.3` `dialog_5_3_planta_situacao.py` — Planta de situação/localização ampliada na coluna lateral direita
- `5.4` `dialog_5_4_tabela_analitica_prancha.py` — Tabela analítica de vértices, coordenadas E/N, azimutes e distâncias
- `5.5` `dialog_5_5_quadro_confrontantes_legenda.py` — Quadro resumo de confrontantes e legenda filtrada pelo mapa principal
- `5.6` `dialog_5_6_notas_exportar_pdf.py` — Notas técnicas automáticas e exportação em PDF (300 DPI)

### Etapa 6 — Peças Técnicas e Entrega Digital
- `6.1` `dialog_6_1_exportar_planilha_sigef.py` — Planilha SIGEF (`.ods` / `.csv`) em SIRGAS 2000 (`EPSG:4674`)
- `6.2` `dialog_6_2_memorial_descritivo.py` — Memorial descritivo (`.docx` / `.rtf` / `.txt`)
- `6.3` `dialog_6_3_monografia_marcos.py` — Monografia de marcos M / P / N (`.html` imprimível)
- `6.4` `dialog_6_4_exportar_kmz.py` — Exportação Google Earth (`.kmz` / `.kml`) em WGS84 (`EPSG:4326`)
- `6.5` `dialog_6_5_exportar_geojson_txt_csv.py` — Exportação GeoJSON (`EPSG:4326`) ou listagem TXT/CSV
- `6.6` `dialog_6_6_exportar_dxf_ctb.py` — Exportação CAD (`.dxf` R12) por layers (`GW_*`) e cores ACI

## Rotina de manutenção
1. Edite sempre os arquivos dentro de `C:\geowork_tools_qgis`.
2. Dê duplo clique em `salvar_e_sincronizar_geowork.bat` para espelhar no perfil do QGIS, gerar `.zip` datado e registrar commit Git.
3. Recarregue o plugin no QGIS.

### Atualização — Controlador de Vértices (6.7) e Fluxo SIGEF (1.4)
- **1.4 (`ui/dialogs/dialog_1_4_codificar_vertices.py`):** separa a sequência de coleta (`Vertice-M/P/V-0001+` em `VERTICES_IMOVEL`) da codificação oficial SIGEF (`CRED-M/P/V-0001+` em `VERTICES_IMOVEL_PADRAOINCRA`), preservando simbologia, rótulos e histórico no SQLite.
- **6.7 (`ui/dialogs/dialog_controle_vertices.py` + `core/controle_vertices.py`):** controlador interativo conectado ao banco SQLite (`dados/controle_vertices.db`) com filtros por tipo e numeração, contadores dinâmicos, zoom por duplo clique e renomeação sincronizada com a camada.

### Novidades — Versão v1.0.0
Veja o histórico em [CHANGELOG.md](CHANGELOG.md).

- **1.3 (ui/dialogs/dialog_1_3_vertice_manual.py):** captura contínua no mapa, destravamento após inserção e seletor de códigos com leitura do banco SQLite e das camadas de vértices.
- **1.4 e 6.7 (ui/dialogs/dialog_1_4_codificar_vertices.py e ui/dialogs/dialog_controle_vertices.py):** múltiplos credenciados SIGEF em seletor editável com sequências M, P e V independentes.
- **2.2 (ui/dialogs/dialog_2_2_feicoes_internas.py):** rótulos por expressão em duas linhas com medidas (m²/ha e m/km) reaplicados após a criação das camadas.
- **2.3 (ui/dialogs/dialog_2_3_desmembrar_gleba.py):** detecção dinâmica de camadas PERIMETRO_* e ordenação acima do mapa de fundo.
- **2.5 (ui/dialogs/dialog_2_5_offset_faixa.py):** preenchimento de ordem sequencial, categoria V no renderizador categorizado e visibilidade recursiva na árvore de camadas.

### Novidades — Versão v1.0.0
Veja o histórico em [CHANGELOG.md](CHANGELOG.md).

