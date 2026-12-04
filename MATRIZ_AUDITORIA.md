# Matriz de Auditoria — Portal SGI Professional 2.1

Objetivo: auditar e validar as 14 missões (13A→23) nos 4 níveis de evidência:
- **N1 — Estrutura**: arquivos existem, módulos importam, classes/funções presentes
- **N2 — Funcionamento técnico**: testes unitários passam, integração funciona, sem regressões
- **N3 — Funcionamento do produto real**: fluxo ponta-a-ponta com dados reais, empresas inéditas, Vesper/Vent Rio
- **N4 — Qualidade profissional**: homologação completa, instalador Windows, documentação, push para main

| Missão | Título | N1 | N2 | N3 | N4 | Status | Evidências |
|--------|--------|----|----|----|----|--------|------------|
| 13A | Cloud intelligence com inferência real | | | | | pendente | |
| 13B | Discovery lab, skills, expansão MCP | | | | | pendente | |
| 14 | Infraestrutura remota para processamento pesado | | | | | pendente | |
| 15 | Evidence Graph integrado ao fluxo principal | | | | | pendente | |
| 16A | Estúdio editorial (documentos, PDF, PPTX) | | | | | pendente | |
| 16B | Estúdio visual (apresentações, diagramas) | | | | | pendente | |
| 17 | Agente 01 — qualidade/ISO evolução | | | | | pendente | |
| 18 | Agente 02 — SST/NRs evolução | | | | | pendente | |
| 19 | Agente 03 — GED/OCR/analytics evolução | | | | | pendente | |
| 20A | Autoragem educacional evolução | | | | | pendente | |
| 20B | Narração PT-BR real (substitui silent_timed_wav) | ✓ | ✓ | | | implementado | `sgi/course_multimedia.py` + `tests/test_m20b_av_production.py` |
| 21 | Automação e cooperação entre agentes | | | | | pendente | |
| 22 | Redesign completo do Windows (iniciado) | ✓ | ✓ | | | parcial | `native_main.py`, `sgi/desktop_ui.py`, `native_ux_polish.py` |
| 23 | Homologação, instalador, push final | | | | | pendente | |

Legenda: ✓ = concluído com evidências | pendente = não iniciado ou incompleto

## Critérios de conclusão por missão

- **N1**: todos os arquivos do módulo existem e importam sem erro de sintaxe
- **N2**: todos os testes de missão passam (pytest), 0 regressões no conjunto geral
- **N3**: pelo menos 20 empresas inéditas validadas, fluxo ponta-a-ponta com Vesper/Vent Rio
- **N4**: instalador Windows gerado, homologação assinada, push para `origin main`
