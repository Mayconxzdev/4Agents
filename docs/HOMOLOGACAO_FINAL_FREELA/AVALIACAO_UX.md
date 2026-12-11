# Avaliação de interface

Foi usada a janela Windows do PySide6 com fila e base SQLite reais. Reproduza com python -m scripts.homologar_gui_pedido_unico_4_agentes --out <pasta-qa-nova> e QT_QPA_PLATFORM=windows. Isso não corresponde ao pacote congelado, que não abriu neste computador.

| Jornada | Observação |
|---|---|
| Base 2.3.2, 100% | Pedido natural acionado pela Home; 10 resultados, pacote profissional com 23 entradas, pré-aceite bloqueado. |
| Código revisado, 125% | Pedido natural acionado pela Home; 11 resultados, incluindo roteiro de inspeção, pacote profissional com 24 entradas, pré-aceite bloqueado. A ação de voltar e as pendências estavam legíveis; havia rolagem, sem corte dos controles visíveis. |
| Pedido de taxa, 1365×900 | Na janela PySide6 do código, o botão de coordenação foi acionado com pedido natural e CSV sintético; fila e SQLite reais, perfil simbólico/offline. Produziu `5/30 = 16,6667%` em 2026-01 e `3/10 = 30%` em 2026-02, com origem nas colunas A–C e linhas correspondentes. Gerou ZIP profissional íntegro de seis arquivos. O trabalho ficou “Aguardando revisão”, sem aprovação comercial. Captura e relatório sanitizado estão em [evidências](evidencias/taxa-natural-gui/); a captura atual mostra o rótulo “Concluído” após a correção. Preparação da empresa/CSV e exportação foram feitas pelo serviço; não é jornada completa de iniciante nem execução do EXE empacotado. |

“Resultados legados” aparecia em trabalhos recém-criados que ainda exigiam conferência. O texto passou a explicar diretamente o que fazer. A revisão consolidada avisa quando parte do acervo ficou fora da seleção automática. O relatório executivo passa a usar títulos em português para a síntese, entregas, observações, pendências e próximos passos.

Os ensaios programáticos criaram empresa e importaram arquivos via serviço; acionaram o botão visível da Home e usaram o serviço para exportar. A captura da taxa veio de `QWidget.grab()` na janela Qt real; a captura de tela nativa do ambiente falhou com `GetCursorPos` (`0x80070005`) e `CreateForMonitor` (`0x80070057`), portanto não é apresentada como captura do sistema operacional. Não demonstram primeiro cadastro, importação e exportação integralmente por cliques no pacote. Acessibilidade por teclado, janela pequena, 150% e assistente inicial não foram homologados por essa evidência.
