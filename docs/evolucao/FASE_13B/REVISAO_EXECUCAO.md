# Revisão de Execução — Missão 13B (Discovery Lab, skills, MCP e evolução tecnológica)

**Base:** `Prompt_13B.md` + `docs/evolucao/PLANO_14_MISSOES.md`
**Pré-requisito:** 13A integrada; interfaces registradas em `docs/evolucao/FASE_13A/`.

## 1. Estado de partida

- `sgi/ecosystem_catalog.py`: `schema_version`, `provenance`, `source_sha256`; parser do envelope oficial v0.1 corrigido, busca por termo; preço e licença desconhecidos tratados como tal. Seeds offline não são prova de disponibilidade. Skills locais limitadas e com hash.
- `sgi/ecosystem_metadata.py`: ranking lexical, filtros, shortlist sem descrições/schemas, hash canônico, cache TTL 3600 s, contagem local de lacunas sem texto do pedido. Cache não é autoridade de autorização.
- `sgi/discovery_lab.py` (2137 linhas): inventário de ambiente, compatibilidade gate, benchmarking isolado em sandbox, comparação multi-tamanho de modelos, registro de ecossistema versionado com update/rollback seguro. Hash de qualificação vincula identidade/versão/metadados; aprovação e habilitação distintas; revogação/quarentena/disable, snapshots, bloqueios que sobrevivem rollback. Corrigida alegação `sandbox_isolated` (benchmark Python no processo = False). Provisionamento não executa instalador.
- `sgi/ecosystem_runtime.py`: bridge restrito a componentes empacotados; checagem viva antes/depois, reconstrução do registry e worker, bloqueio de atualização durante trabalhos ativos. Lacunas registradas por ID de capacidade.
- `sgi/native_service.py`: serviço nativo com `benchmark_cloud` delegando para `cloud_hybrid.benchmark_cloud_agents`; registro de candidatos com benchmark.
- `sgi/mcp_guard.py`: cliente experimental MCP (2026-07-28 JSON/HTTP loopback), pin de descrição/schema, entrada/saída restritas, limites, timeout e revalidação. Somente dados sintéticos; não é um runtime remoto completo.
- `sgi/native_ecosystem_ui.py`: busca pública consentida e assíncrona, qualificar/habilitar/desabilitar/quarentena/revogar, status, lacunas e auditoria.
- `sgi/ecosystem_integrity.py`: capacidade local `integridade_documental`, SHA-256 em blocos, até 30 arquivos, 100 MB por arquivo, caminho de acervo e escopo validados, cancelamento e resultado revisável. Não ativada automaticamente no bootstrap. Benchmark de três casos.
- Testes existentes: `tests/test_m13b_governance.py`, `tests/test_m13b_mcp.py` (23 testes focados + 39 bateria ampliada).

## 2. Escopo da missão 13B

Transformar o registro de capacidades em ecossistema extensível de descoberta, qualificação, ativação e desativação:

1. Inventariar skills e MCPs já instalados (caminhos `.agents/skills`, configuração real de cada agente).
2. Consultar catálogos oficiais (skills.sh, registry.modelcontextprotocol.io, GitHub, PyPI, npm, etc.) sem tornar qualquer um obrigatório no runtime.
3. Comparação reproduzível entre o mecanismo atual e pelo menos duas alternativas materialmente diferentes.
4. Qualificação e ativação/desativação de componentes com quarentena, rollback e versionamento.
5. MCP loopback restrito, sem execução de dados privados nem OAuth/stdio/SSE.

## 3. Implementação

- `ecosystem_catalog.py`: catálogo com proveniência e hash; busca por termo; preço/licença desconhecidos tratados como tal.
- `discovery_lab.py`: compatibilidade gate, benchmark isolado, registro versionado, snapshots e rollback.
- `ecosystem_runtime.py`: bridge restrito, checagem viva, bloqueio durante trabalhos ativos.
- `mcp_guard.py`: cliente MCP experimental loopback com pin e limites.
- `ecosystem_integrity.py`: integridade documental com SHA-256 em blocos.
- `native_ecosystem_ui.py`: UI de qualificar/habilitar/desabilitar/quarentena/revogar.

## 4. Critérios de aceite (classificados com evidência)

| Critério | Status | Evidência |
|---|---|---|
| Preservar 13A, interfaces, baseline, regressão | aprovado | relatório 13A, logs de regressão |
| Descoberta real de skill e ferramenta | aprovado (metadados) | `descoberta-publica.json`, `skills.log`, ADR |
| Qualificação e uso de novo componente | aprovado | `test_m13b_governance.py`, `test_m13b_mcp.py` |
| Quarentena, versão e rollback | aprovado | testes M13B; retorno 39/39 e regressão 347 passed |
| Alteração hash, licença, duplicatas, injeção, offline | aprovado | testes de escopo M13B e preexistentes |
| MCP | aprovado (integração sintética local restrita) | `test_m13b_mcp.py`; não compatibilidade integral |
| Sandbox OS para terceiros / permissões novas | bloqueado | ambiente isolado e autenticação não qualificados |
| Cobertura ampla de fontes / SBOM/CVE de candidatos | não executado integralmente | ADR; sem novas dependências |
| Seleção semântica / atualização autônoma por lacuna | parcial | lexical, cache e IDs registrados; não consulta automática externa |
| Interface desktop | aprovado (fluxo sintético) | screenshots e `desktop.json`; UIA externa não executada |
| Revisão independente | não concluída | Codex read-only, sem parecer verificável |
| Produto comercial e instalador | não executado | homologação externa e rebuild pendentes |
| Regressão completa sem falhas introduzidas | aprovado | 347 passed, 1 skipped, 2 warnings |

## 5. Bloqueios externos

- **npx skills find**: pacote `skills@1.10.1` não instalável via npx sem confirmação; consultas obrigatórias da missão não executáveis via CLI. Documentado como bloqueio, não como falha de código.
- **Sandbox de terceiros**: ambiente isolado e autenticação não qualificados; terceiros não executados.
- **OAuth externos**: não disponíveis no ambiente.

## 6. Evidências

- `tests/test_m13b_governance.py`, `tests/test_m13b_mcp.py`
- `docs/evolucao/FASE_13B/evidencias/`
- `sgi/discovery_lab.py`, `sgi/ecosystem_catalog.py`, `sgi/mcp_guard.py`, `sgi/ecosystem_integrity.py`

## 7. Próximo ponto de retomada

Qualificar MCP autenticado/externo com conta autorizada e custo comprovado; recuperar cache corrompido; teste multi-instância; busca semântica opcional; validação ampliada de seleção. Não avançar alegando missão encerrada.
