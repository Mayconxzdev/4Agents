# Revisão de execução — Missão 13B (03/12/2026)

**Estado: integração parcial validada, não homologada comercialmente.** Workspace real C:\Users\Projeto3\Desktop\Gui, SERVIDOR, main, HEAD c8fbf67740531dc1b9f6b6f328e016ef152c7a2f. Alterações locais 13A preservadas; não houve commit, push, deploy, instalação de terceiros ou cobrança. Instalador congelado não foi reconstruído. Pré-requisito 13A: interfaces registradas em docs/evolucao/FASE_13A; homologação multicloud pendente.

## Diagnóstico e mudanças
- Baseline focado fresco: 23 passed (30,38 s); baseline completo da 13A registrado 326 passed, 1 skipped, não reexecutado integralmente antes da edição.
- sgi/ecosystem_catalog.py: schema_version, provenance, source_sha256; parser do envelope oficial v0.1 corrigido, busca por termo; preço e licença desconhecidos tratados como tal. Seeds offline não são prova de disponibilidade. Skills locais limitadas e com hash.
- sgi/ecosystem_metadata.py: ranking lexical, filtros, shortlist sem descrições/schemas, hash canônico, cache TTL 3600 s, contagem local de lacunas sem texto do pedido. Cache não é autoridade de autorização.
- sgi/discovery_lab.py: hash da qualificação vincula identidade/versão/metadados; aprovação e habilitação distintas; revogação/quarentena/disable, snapshots, bloqueios que sobrevivem rollback; refresh do disco, lock compartilhado no processo, JSON inválido não sobrescrito. Corrigida alegação sandbox_isolated (benchmark Python no processo = False). Provisionamento não executa instalador.
- sgi/ecosystem_runtime.py e sgi/native_service.py: bridge restrito a componentes empacotados; checagem viva antes/depois, reconstrução do registry e worker, bloqueio de atualização durante trabalhos ativos. Lacunas registradas por ID de capacidade. Serviço não aceita scripts/callables/suites externas pela interface.
- sgi/ecosystem_integrity.py: nova capacidade local integridade_documental, SHA-256 em blocos, até 30 arquivos, 100 MB por arquivo, caminho de acervo e escopo validados, cancelamento e resultado revisável; não ativada automaticamente no bootstrap. Benchmark de três casos. Não é verificação jurídica de autenticidade.
- sgi/mcp_guard.py: cliente experimental MCP 2026-07-28 JSON/HTTP loopback, pin de descrição/schema, entrada/saída restritas, limites, timeout e revalidação. Somente dados sintéticos; não é um runtime remoto completo.
- native_ecosystem_ui.py: busca pública consentida e assíncrona, qualificar/habilitar/desabilitar/quarentena/revogar, status, lacunas e auditoria. Captura original revelou cortes; corrigidos cabeçalhos, dimensões de coluna e tooltips; repetido fluxo Windows.
- tests/test_m13b_governance.py, tests/test_m13b_mcp.py; scripts/homologar_missao_13b.py.
- Pesquisa e ADR em PESQUISA_ADR.md; reprodução e extensão em GUIA_EXTENSAO.md.

## Evidências e métricas
23/23 focado pós primeira mudança, 23/23 pós ativação, 39/39 bateria ampliada (42,61 s); regressão 347 passed, 1 skipped, 2 warnings, 283,04 s. Ruff E9,F63,F7,F82 aprovado. A primeira regressão falhou na coleta de log .txt UTF-16; preservada como regressao-coleta-falhou.log, logs renomeados e segunda execução excluiu só pasta de evidências. Não houve remoção de testes funcionais.
Descoberta oficial real: 10 registros/versionamentos de MCP, 1368,34 ms; primeira chamada de serviço 2124,63 ms, cache 7,94 ms. 32 entradas integrais = 27631 bytes JSON; shortlist quatro = 1417 bytes, redução 94,87%. Mediana seleção 1,462 ms e p95 1,515 ms em 100 repetições; não equivale a tokens de um tokenizer. Primeiro resultado correto para integridade documental. Nenhum servidor público encontrado foi invocado.
Windows Qt plataforma windows, janela visível, QtTest cliques reais inclusive diálogo de confirmação; dois ciclos desktop aprovados, último após ajuste visual. Estado antes: não habilitado; após qualificação: approved; após confirmação: enabled. Pedido natural e arquivo sintético; SHA-256 esperado=observado 4a17b915a3a74ce784abe68a7d1d5762486135cef222392d0322e20b9f10be77. Export ZIP íntegro com relatório DOCX e rastreabilidade. A tela mostra BI pendente por ausência de planilha, resultado de integridade aprovado; não declarar goal_met total. Não houve inspeção visual página por página dos DOCX (não renderizados); capturas 03 e 05 efetivamente inspecionadas. Não houve UIA externa/pywinauto/FlaUI. 
## Critérios
| Critério | Estado | Evidência |
|---|---|---|
| Preservar 13A, interfaces, baseline, regressão | aprovado | relatório anterior, logs |
| Descoberta real de skill e ferramenta | aprovado para metadados | skills.log, descoberta-publica.json, ADR |
| Qualificação e uso novo componente | aprovado | GUI Windows, teste fila/ZIP |
| Quarentena, versão e rollback | aprovado em testes | test_m13b_governance.py; retorno 39/39 e regressão |
| Alteração hash, licença, duplicatas, injeção, offline | aprovado em testes de escopo | testes M13B e preexistentes; não prova segurança absoluta |
| Contexto e latência | aprovado para bytes e consulta lexical | descoberta-publica.json; tokens exatos não medidos |
| Separação skills/runtime | aprovado em testes | taxonomia + bloqueio de promoção externa; não instalar terceiros |
| MCP | aprovado em integração sintética local restrita | test_m13b_mcp.py; não compatibilidade integral |
| Sandbox OS para terceiros / permissões novas | bloqueado | ambiente isolado e autenticação não qualificados; terceiros não executados |
| Cobertura ampla de fontes / SBOM/CVE de candidatos | não executado integralmente | ADR; sem novas dependências |
| Seleção semântica / atualização autônoma por lacuna | parcial | lexical, cache e IDs registrados; não consulta automática externa, sem embeddings |
| Interface desktop | aprovado no fluxo sintético | screenshots e desktop.json; inspeção externa UIA não executada |
| Revisão independente | tentativa separada via Codex; conferir revisao-codex.log e adendo | não declarar aprovação sem parecer |
| Produto comercial e instalador | não executado | homologação externa e rebuild pendentes |

## Riscos e continuidade
Registro JSON tem lock no processo, não lock interprocesso; evitar duas instâncias gravando a mesma base. Hash de metadados não autentica código de pacote nem resiste a administrador capaz de reescrever registro e hashes. API legada de entry points aprovados administrativamente continua em processo; não autorizar código desconhecido. MCP loopback pin não comprova identidade criptográfica do processo servidor, não executa dados privados nem OAuth/stdio/SSE. Catálogo tem resposta pública não autenticada, não garantia de segurança/custo e não análise de dependências de terceiros. Cache offline/indisponível não deve ser confundido com disponibilidade. Sem pontuação comercial inventada.
Ponto de retomada: revisão de segurança e isolamento de processo real, pin de artefato instalado e permissões por contrato, qualificação MCP autenticado/externo com conta autorizada e custo comprovado, recuperação de cache corrompido, teste multi-instância, busca semântica opcional e validação ampliada de seleção. Não avançar alegando missão encerrada. Mantém objetivos 0–4 e revisão profissional; ver adendo matriz. 

## Adendo revisao independente
Codex CLI executado com stdin fechado, sandbox read-only e sessao efemera. Servico retornou limite de uso atingido; nenhum parecer emitido. Classificacao: bloqueado, nao aprovado. Inventario de metadados local salvo em evidencias/inventario.json (nao e SBOM).
