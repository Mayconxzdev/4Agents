# Matriz de Auditoria — Portal SGI Professional 2.1

Objetivo: auditar e validar as 14 missões (13A→23) nos 4 níveis de evidência:
- **N1 — Estrutura**: arquivos existem, módulos importam, classes/funções presentes
- **N2 — Funcionamento técnico**: testes unitários passam, integração funciona, sem regressões
- **N3 — Funcionamento do produto real**: fluxo ponta-a-ponta com dados reais, empresas inéditas, Vesper/Vent Rio
- **N4 — Qualidade profissional**: homologação completa, instalador Windows, documentação, push para main

| Missão | Título | N1 | N2 | N3 | N4 | Status | Evidências |
|--------|--------|----|----|----|----|--------|------------|
| 13A | Cloud intelligence com inferência real | ✓ | ✓ | | | implementado (N1/N2) | `sgi/cloud_probe.py`, `sgi/cloud_gate.py`, `sgi/ai_router.py`, `tests/test_m13_cloud_probe.py` + 56 M13 testes |
| 13B | Discovery lab, skills, expansão MCP | ✓ | ✓ | | | implementado (N1/N2) | `sgi/discovery_lab.py`, `sgi/mcp_guard.py`, `sgi/capability_adapters.py`, `tests/test_m13b_governance.py` (11) + `tests/test_m13b_mcp.py` (10) |
| 14 | Infraestrutura remota para processamento pesado | ✓ | ✓ | | | implementado (N1/N2) | `sgi/worker_queue.py`, `sgi/worker_protocol.py`, `tests/test_m14_worker.py` (12 testes) |
| 15 | Evidence Graph integrado ao fluxo principal | ✓ | ✓ | | | implementado (N1/N2) | `sgi/research_professional.py`, `sgi/enterprise_research.py`, `sgi/enterprise_web.py`, `sgi/company_lookup.py`, `tests/test_m15_research_professional.py` (7) + `tests/test_enterprise_research.py` (11) |
| 16A | Estúdio editorial (documentos, PDF, PPTX) | ✓ | ✓ | | | implementado (N1/N2) | `sgi/editorial_design.py`, `sgi/editorial_qa.py`, `sgi/export_theme.py`, `tests/test_m16a_editorial_studio.py` (6) |
| 16B | Estúdio visual (apresentações, diagramas) | ✓ | ✓ | | | implementado (N1/N2) | `sgi/editorial_design.py`, `tests/test_m16b_visual_studio.py` (7) |
| 17 | Agente 01 — qualidade/ISO evolução | | | | | pendente | |
| 18 | Agente 02 — SST/NRs evolução | | | | | pendente | |
| 19 | Agente 03 — GED/OCR/analytics evolução | | | | | pendente | |
| 20A | Autoragem educacional evolução | | | | | pendente | |
| 20B | Narração PT-BR real (substitui silent_timed_wav) | ✓ | ✓ | | | implementado (N1/N2) | `sgi/course_multimedia.py` + `tests/test_m20b_av_production.py` (6 testes) |
| 21 | Automação e cooperação entre agentes | | | | | pendente | |
| 22 | Redesign completo do Windows (iniciado) | ✓ | ✓ | | | parcial (N1/N2) | `native_main.py`, `sgi/desktop_ui.py`, `native_ux_polish.py` |
| 23 | Homologação, instalador, push final | | | | | pendente | |

Legenda: ✓ = concluído com evidências | pendente = não iniciado ou incompleto

## Critérios de conclusão por missão

- **N1**: todos os arquivos do módulo existem e importam sem erro de sintaxe
- **N2**: todos os testes de missão passam (pytest), 0 regressões no conjunto geral
- **N3**: pelo menos 20 empresas inéditas validadas, fluxo ponta-a-ponta com Vesper/Vent Rio
- **N4**: instalador Windows gerado, homologação assinada, push para `origin main`

## Resultado da suíte completa (última execução)

501 passed, 1 skipped, 2 failed (ambos pré-existentes, relacionados a credenciais OpenRouter não configuradas — não são regressões):
- `test_phase1_router.py::test_compatible_sse_streaming_response_format_and_400_fallback` — `UnexpectedCloudCost` requer credenciais OpenRouter
- `test_v04.py::test_provider_fallback_and_drift` — retorna 200 em vez de 303, requer credenciais OpenRouter

## Commits pendentes para push

463804e, 3d18bb3, 93bf7c8, 983826c, c0e6bdf, 34a8cef, c2ac0d9, c3f5ed1 — autorizados para push em `origin main`
