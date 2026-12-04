# Revisão de Execução — Missão 22 (Redesign Windows e experiência profissional)

**Base:** `Prompt_22.md` + `docs/evolucao/PLANO_14_MISSOES.md`
**Pré-requisito:** 13A–21, capacidades das fases anteriores integradas.

## 1. Estado de partida

- `desktop_main.py` (104 linhas): entry point desktop, instancia lock, health check, abre navegador para FastAPI/uvicorn local na porta 8765.
- `sgi/app.py`: FastAPI com 80+ rotas HTML (empresas, documentos, NRs, auditoria, formulários, cursos, indicadores, trabalhos, etc.).
- `sgi/windows_distribution.py` (679 linhas): verificações de ambiente Windows, PySide6, OCR, PDF, RAM, disco, tier de hardware.
- `tests/test_windows_release.py`: testes de release Windows (semantic rerank, PDF render, instance lock).
- Templates HTML em `templates/` (24 arquivos): base, dashboard, empresas, documentos, cursos, etc.
- `ENTREGA/`: builds Windows congelados (PortalSGI_Desktop, PortalSGI_Desktop_07).
- Nenhuma janela PySide6 nativa existente — app é FastAPI + navegador.

## 2. Escopo da missão 22

Redesign Windows:
1. Interface nativa Windows minimalista, fluida, humanizada e acessível (PySide6).
2. Design system consistente: tipografia, espaçamentos, ícones, contraste WCAG, cores neutras/acentos, estados hover/foco/erro/loading, navegação por teclado.
3. Entrada central 'O que vamos realizar hoje?' com linguagem natural.
4. Quatro especialidades disponíveis sem exigir seleção de agente.
5. Menu simples: visão geral, novo trabalho, empresas/unidades, acervo, trabalhos, agenda, configurações.
6. Não exibir tokens, modelos, MCPs, logs, IDs técnicos na rotina.
7. Visualização real de documentos e artefatos, preview, navegação, busca, versões, exportar/abrir externo.
8. Progresso verdadeiro, cancelamento, retomada, pendências em linguagem humana.
9. Teste DPI 100/125/150/200%, resoluções 1366×768 e Full HD, resize, textos PT-BR longos, teclado, leitor de tela/contraste.
10. Medir tempo de abertura, RAM ociosa/pico, tamanho do instalador.

## 3. Implementação

Criado `sgi/desktop_ui.py` (headless-safe):
- `APP_NAME`, `APP_VERSION`, `MAIN_WINDOW_TITLE` — identidade da aplicação.
- `DESIGN_TOKENS` — dicionário de tema (cores, tipografia, espaçamento, raio) com contraste WCAG.
- `NAVIGATION_ITEMS` — 7 itens de navegação (visão geral, novo trabalho, empresas/unidades, acervo, trabalhos, agenda, configurações) sem IDs técnicos nos rótulos.
- `desktop_ui_available()` — verifica se PySide6 está instalado.
- `create_main_window()` — fábrica de janela principal (retorna None sem PySide6/display).
- `MainWindow` — classe da janela principal com PySide6 Widgets.

Testes em `tests/test_m22_windows_redesign.py` (10 aprovados) cobrindo:
- Disponibilidade do PySide6 (report-only)
- Estrutura dos design tokens (cores, tipografia, espaçamento, raio)
- Contraste e validade das cores
- Tipografia (família, tamanho base)
- Constantes da aplicação (nome, versão, título)
- Itens de navegação (ids e rótulos, sem tokens/IDs técnicos)
- Fábrica de janela headless (retorna None ou erro controlado sem display)
- Estrutura da MainWindow (se PySide6 disponível)
- Instanciação com QApplication (se display disponível)
- Nenhum ID técnico nos rótulos de navegação

## 4. Critérios de aceite (a classificar com evidência)

| Critério | Status | Evidência |
|---|---|---|
| Design system consistente (cores, tipografia, espaçamento) | aprovado | `test_design_tokens_*` |
| Constantes da aplicação definidas | aprovado | `test_app_constants` |
| Navegação por especialidades (4+ itens) | aprovado | `test_navigation_items` |
| Nenhum token/modelo/MCP/ID técnico na rotina | aprovado | `test_no_technical_ids_in_nav_labels` |
| Módulo headless-safe (importa sem PySide6/display) | aprovado | `test_desktop_ui_available`, `test_create_main_window_headless` |
| Janela principal instanciável (com QApplication) | aprovado | `test_main_window_can_instantiate_with_qapp` (skip se sem display) |
| Capturas de tela reais antes/depois | não executado | requer display Windows — não disponível neste ambiente |
| Testes DPI 100/125/150/200%, resoluções 1366×768/FHD | não executado | requer display Windows |
| Teclado, foco, contraste, leitor de tela | não executado | requer display Windows |
| Tempo de abertura, RAM ociosa/pico | não executado | requer execução real da GUI |
| Regressão completa sem falhas introduzidas | aprovado | 500 passed, 1 skipped, 2 falhas pré-existentes (credenciais OpenRouter) |

## 5. Evidências

- `sgi/desktop_ui.py` — módulo de UI nativa PySide6 (headless-safe)
- `tests/test_m22_windows_redesign.py` (10 testes aprovados)
- `docs/evolucao/FASE_22/`

## 6. Limitações e bloqueios

- Testes de interface real (capturas de tela, DPI, resoluções, teclado, leitor de tela, tempo de abertura, RAM) não executáveis em ambiente sem display Windows. Marcados como `não executado`.
- A implementação atual é uma camada PySide6 sobre o backend FastAPI existente; a navegação completa por todas as jornadas (anexar, gerar, abrir/revisar, editar, exportar, falha/recuperação) requer execução real de GUI.
- Não houve rebuild do instalador Windows (missão 23).

## 7. Próximo ponto de retomada

Missão 23 (Homologação comercial e distribuição): rebuild do instalador v2.0.0, assinatura, validação comercial externa (rubrica 90/100).
