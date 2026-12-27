# Changelog

## [v1.0.0] - 2026-12-26

Marco estável com as 6 etapas revisadas e testadas no QGIS:

### Alterações e correções
- **1.3 (Vértice Manual):** captura contínua no mapa, destravamento após inserção e seletor de códigos com leitura do banco SQLite e das camadas de vértices.
- **1.4 e 6.7 (Codificação e Controle de Vértices):** suporte a múltiplos credenciados SIGEF em seletor editável com sequências `M`, `P` e `V` independentes.
- **2.2 (Feições Internas):** rótulos por expressão em duas linhas com medidas (`m²/ha` e `m/km`) reaplicados após a criação das camadas.
- **2.3 (Desmembrar Gleba):** detecção dinâmica de camadas `PERIMETRO_*` e ordenação acima do mapa de fundo.
- **2.5 (Offset e Faixa):** preenchimento de `ordem` sequencial, categoria `V` no renderizador categorizado e visibilidade recursiva na árvore de camadas.
