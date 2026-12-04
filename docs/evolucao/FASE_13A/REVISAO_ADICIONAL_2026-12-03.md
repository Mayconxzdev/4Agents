# Missão 13A — complemento de execução (03/12/2026, rodada 2)

Status: **PARCIAL — não homologada comercialmente**. Workspace SERVIDOR, `C:\Users\Projeto3\Desktop\Gui`, `main`, HEAD `c8fbf67`. Trabalho não commitado; nenhum push, deploy ou compra. A rodada 1 está preservada em [REVISAO_EXECUCAO_2026-12-03](REVISAO_EXECUCAO_2026-12-03.md); este documento registra a auditoria e o fechamento de lacunas que não dependem de credencial externa.

## O que foi auditado antes de mudar

- Árvore: 15 arquivos modificados e 22 não rastreados herdados da rodada 1 + 13B, incluindo `sgi/ai_router.py`, `sgi/cloud_gate.py`, `sgi/cloud_hybrid.py`, `sgi/cloud_ocr.py`, `sgi/native_service.py`, `native_review_ui.py` e `docs/evolucao/`. Nada foi revertido.
- Ambiente: Python 3.12.10, pytest 9.2.0, PySide6 6.12.0. Nenhuma variável `OPENROUTER/GEMINI/GROQ/CLOUDFLARE/HF/OCR_SPACE/...` presente; nenhuma credencial na base local. `.agents/skills` do perfil tem 36 skills; `find-skills`, `differential-review` e `property-based-testing` já lidas na rodada 1. Nenhuma skill, MCP ou dependência instalada nesta rodada.
- Baseline completo (antes das mudanças desta rodada): **347 passed, 1 skipped, 2 warnings, 316,10 s**, exit 0.
- Foco 13A (antes das mudanças): **53 passed**. Depois das mudanças: **62 passed, 8,88 s** (`evidencias/testes-13a-rodada2.txt`).

## Mudanças desta rodada

1. **Cache de OCR escopado por credencial** — `sgi/cloud_ocr.py::cache_identity` inclui `credential_scope('ocr.space', key)` no schema do cache, fechando a assimetria com o cache de chat (que já usava fingerprint). Empresa, escopo e hash do documento continuam no escopo; TTL de 6 h e limite de 250 entradas preservados. Testes: `tests/test_m13_ocr_cache_scope.py` (4).
2. **Matriz de modalidades viva** — `sgi/cloud_hybrid.py::modality_status` compõe `sgi/modality_contracts.py` com o que a instalação observou: `anunciado` (catálogo), `configurado` (credencial utilizável), `elegível` (política de custo zero qualifica), `testado` (recibo de sonda sintética `live`) e `indisponível` (configurado sem qualificação, com motivo). Rota configurada não é anunciada como disponível. `Service.modality_matrix` expõe o resultado. Testes: `tests/test_m13_modality_status.py` (5).
3. **GUI** — a aba "IA em Nuvem" (`native_review_ui.py`) mostra a linha de estados das nove modalidades junto ao catálogo gratuito, com tooltip dos motivos; atualiza com `_populate_free_hub`. O script de homologação desktop passou a registrar `modality_states` no `relatorio.json` e a falhar se a matriz ficar em "carregando".

## Evidência GUI atualizada (`evidencias/desktop-2/`)

- `01-pedido.png`, `02-resultado.png` e `03-assistente.png` gerados com Qt na plataforma Windows real, janela visível, dados sintéticos, sem inferência externa.
- `03-assistente.png` (SHA-256 `2D376A3B...421FDE`) mostra a linha "Modalidades - texto: anunciado | JSON: anunciado | visão: anunciado | vetores: anunciado | reordenação: anunciado | OCR: anunciado | transcrição: anunciado | voz: anunciado | imagem: anunciado", consistente com a ausência de credenciais. Nenhum modelo precisa ser escolhido pela profissional.
- `relatorio.json` registra `model_selection_required: false`, `indicator_total: 20` e o texto da matriz.

## Revisão independente

Revisão adversarial read-only executada por agente distinto sobre o diff 13A, sem execução de testes. Vereditos: custo zero P1, cache P2, privacidade P2, quotas/cancelamento P2, visão atende com limite de prova, contratos P2, e o relatório superestimava três afirmações. Nenhum P0.

### Correções aplicadas nesta rodada

- **P1-1 — custo ausente passava como sucesso.** `sgi/ai_router.py` agora envia `stream_options={"include_usage": true}` nas rotas OpenRouter remotas em streaming e exige `usage.cost` explícito zero em qualquer resposta OpenRouter remota; ausência levanta `UnexpectedCloudCost` e suspende a rota. Testes: `tests/test_m13_dispatch_cost.py` (9 casos, incluindo stream com e sem custo).
- **P1-2 — benchmark persistia com custo desconhecido.** `scripts/homologar_missao_13a.py` marca a amostra como `cost_not_reported`, zera a pontuação, interrompe o ensaio, grava `cost_evidence` e só persiste/escreve rotas quando `_benchmark_cost_proven` confirma todas as amostras remotas bem-sucedidas com custo zero observado; o código de saída falha caso contrário. Testes: `tests/test_mission13a_benchmark.py` (inclui o caso positivo de custo zero observado).

### Pendências aceitas e documentadas (P2)

- `chat_eligible` ainda aceita preço ausente como zero; a proteção efetiva é o teto `max_price=0` no transporte OpenRouter.
- Cooldown é por provedor, breaker é por modelo; cache/breaker usam arquivo com `RLock` intra-processo.
- OCR com chave sintaticamente válida aparece como `eligible`; o plano real continua não comprovado até recibo `live`.
- Cache de OCR não relê o hash do arquivo no hit; a chave já inclui o SHA-256 registrado.
- `_confirm_public` só é instalado para `goal.version == 2`.
- Qualquer endpoint loopback é tratado como local; um proxy local para nuvem contornaria a política.
- `select_hybrid_providers` assume OpenRouter no catálogo.

Essas pendências não foram corrigidas nesta rodada para não ampliar a fase; ficam registradas com `path:line` no parecer e como risco residual.

## Pendências e bloqueios (inalterados)

- **Duas rotas de texto gratuitas reais**: bloqueado — nenhuma conta/chave autorizada disponível no ambiente; não se inventou credencial nem se contornou quota.
- **Benchmark remoto PT-BR (p50/p95, consumo real)**: bloqueado pela mesma causa; harness coberto por `tests/test_mission13a_benchmark.py`.
- **Embeddings, reranking, STT, TTS e imagem**: contratos e estados definidos; nenhuma rota remota homologada.
- **Renderização integral de páginas/slides/áudio, instalador novo e rubrica comercial**: não executados; o binário congelado v2.0.0 não inclui estas mudanças.

## Reproduzir

```powershell
.\.venv\Scripts\python.exe -m pytest -q -o faulthandler_timeout=90
.\.venv\Scripts\python.exe -m pytest -q tests\test_m13_cloud_probe.py tests\test_m13_dispatch_cost.py tests\test_m13_price_precision.py tests\test_m13_vision_workflow.py tests\test_m13_visual_routing.py tests\test_m13_ocr_cache_scope.py tests\test_m13_modality_status.py tests\test_mission13a_benchmark.py tests\test_modality_contracts.py
.\.venv\Scripts\python.exe scripts\homologar_missao_13a_desktop.py --output docs\evolucao\FASE_13A\evidencias\desktop-2
git diff --check
```
