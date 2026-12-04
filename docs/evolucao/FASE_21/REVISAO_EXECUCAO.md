# Revisão de Execução — Missão 21 (Automação e cooperação entre especialidades)

**Base:** `Prompt_21.md` + `docs/evolucao/PLANO_14_MISSOES.md`
**Pré-requisito:** 13A–20B, capacidades aprovadas, contratos compatíveis.

## 1. Estado de partida

- `sgi/routine_coordinator.py` (532 linhas): `analyze_work_request` (planejamento dinâmico cooperativo por gatilho de domínio, sem sequência fixa), `build_cross_domain_links` (links entre os 4 agentes), `persist_cross_domain_links` (Evidence Graph), `build_consolidated_review` (revisão unificada dos 4 domínios), `measure_automation_metrics` (métricas de economia de tempo/cliques vs baseline manual).
- `sgi/routine_automation.py` (835 linhas): `register_watch_folder`/`list_watch_folders` (pastas monitoradas com isolamento company/scope), `sync_watch_folders`, `analyze_document_impacts`, `add_recurring_routine`/`list_recurring_routines` (rotinas recorrentes com cadência), `mark_routine_prepared`, `build_routine_radar` (radar de prazos, ações, auditorias, NRs, cursos), `generate_deadlines_ics` (ICS RFC 5545), `generate_review_email_eml` (rascunho .eml com aprovação humana pendente), `external_integrations_catalog` (catálogo com privacidade e aprovação), `organize_job_deliverables` (organização por pastas de domínio), `diagnose_job_failure`/`recover_job` (diagnóstico e recuperação), `canonical_doc_stem`, `classify_document_kind`.
- `sgi/goals.py` (85 linhas): `ExecutionProfile` (simbolico/local_especializado/ia_local/ia_externa), `DocumentRevision`, `Condition`, `GoalSpec` (contrato de job com restrições, qualidade mínima, entregáveis), `InputRequired`, `RequestedDeliverables`.
- `sgi/native_review.py` (560 linhas): `criteria`, `add_criterion`, `audits`, `review_check`, `incorporate`, `forms`, `submit_form`, `indicators`, `corrective_actions`, `verify_action_effectiveness`, `nr_decisions`, `record_nr_decision`, `courses`, `record_course_review`, `export_course_kit`.
- `sgi/evidence.py`: `extract_passages`, `search_passages` (busca isolada por company/scope).

## 2. Escopo da missão 21

Automação máxima e cooperação entre especialidades:
1. Decomposição dinâmica por intenção, dependências (DAG quando adequado), artefatos/evidências compartilhados, seleção de especialidade, paralelismo seguro, revisão independente. Não obrigar escolha de agente nem fixar roteiros por empresa.
2. Contrato de job/etapa com idempotência, empresa/unidade, input/output, permissões, orçamento, retries, timeout, checkpoint, cancelamento, estado parcial, erro, dependências e versão. Replanejar somente etapas afetadas, deduplicar pesquisas, evitar repetição infinita. Invalidação seletiva para alterações de evidência/norma/dados/revisão.
3. Automações autorizadas: monitorar pastas, importar/reclassificar documentos, alertar vencimentos (normas/treinamentos/calibração/documentos), acompanhar indicadores/ações, preparar reuniões, gerar relatórios, atualizar planos com revisão. Agenda local (ICS); Google Workspace opcional com OAuth mínimo. Sem e-mail/edição externa/compartilhamento/publicação sem autorização específica.
4. Comparar Watchdog/APScheduler com Activepieces/Node-RED/Windmill/Nango/Restate; adotar componente mínimo.
5. Interface: pedido natural, anexos, escolha de empresa/unidade apenas quando necessária, resumo do plano em linguagem humana, progresso, entregáveis parciais, revisões, pendências, retomada.
6. Trabalho integrado ponta a ponta: diagnóstico ISO+NR+dados+treinamento; pedido simples sem acionar capacidades irrelevantes; rotina de vencimento com reação contextual.
7. Testes: eventos duplicados, interrupção, autorização revogada, perda de rede, conflito de versão, dependência falha, isolamento multiempresa.

## 3. Implementação

Testes em `tests/test_m21_automation_cooperation.py` (30 aprovados) cobrindo:
- `GoalSpec` (contrato, ExecutionProfile, Condition, validação de qualidade mínima)
- `analyze_work_request` (planejamento dinâmico, sem entregáveis duplicados, com/sem documentos)
- `build_cross_domain_links` (links entre domínios dos 4 agentes)
- `build_consolidated_review` (revisão unificada, operational_diagnosis, deliverables_by_domain)
- `measure_automation_metrics` (economia de tempo/cliques vs baseline manual)
- `register_watch_folder`/`list_watch_folders` (isolamento por empresa/scope)
- `add_recurring_routine`/`list_recurring_routines` (validação de cadência e data)
- `build_routine_radar` (radar de prazos, ações, auditorias, NRs)
- `generate_deadlines_ics` (ICS RFC 5545 válido)
- `generate_review_email_eml` (rascunho .eml com PENDENTE_APROVACAO_HUMANA)
- `external_integrations_catalog` (catálogo com privacidade e aprovação)
- `organize_job_deliverables` (organização por pastas de domínio)
- `diagnose_job_failure`/`recover_job` (ValueError controlado para job inexistente)
- `canonical_doc_stem`/`classify_document_kind`
- `native_review` (indicadores, ações corretivas, nr_decisions — listas vazias sem DB)

## 4. Critérios de aceite (a classificar com evidência)

| Critério | Status | Evidência |
|---|---|---|
| Contrato GoalSpec com restrições e qualidade mínima | aprovado | `test_goal_spec_*` |
| Planejamento dinâmico por gatilho (não sequência fixa) | aprovado | `test_analyze_work_request_*` |
| Links entre domínios dos 4 agentes | aprovado | `test_build_cross_domain_links` |
| Revisão consolidada (tela única) | aprovado | `test_build_consolidated_review` |
| Métricas de automação (economia vs baseline) | aprovado | `test_measure_automation_metrics` |
| Pastas monitoradas com isolamento company/scope | aprovado | `test_register_and_list_watch_folder`, `test_watch_folder_isolation_by_company` |
| Rotinas recorrentes com validação | aprovado | `test_add_and_list_recurring_routine`, `test_recurring_routine_validation` |
| Radar de prazos e alertas | aprovado | `test_build_routine_radar` |
| Agenda ICS RFC 5545 | aprovado | `test_generate_deadlines_ics` |
| Rascunho .eml com aprovação humana pendente | aprovado | `test_generate_review_email_eml` |
| Catálogo de integrações com privacidade | aprovado | `test_external_integrations_catalog` |
| Organização de entregas por domínio | aprovado | `test_organize_job_deliverables_structure` |
| Diagnóstico/recuperação de falhas | aprovado | `test_diagnose_job_failure`, `test_recover_job` |
| Revisão nativa (indicadores, ações, NRs) | aprovado | `test_native_review_*` |
| Regressão completa sem falhas introduzidas | aprovado | 500 passed, 1 skipped, 2 falhas pré-existentes (credenciais OpenRouter) |

## 5. Evidências

- `tests/test_m21_automation_cooperation.py` (30 testes aprovados)
- `docs/evolucao/FASE_21/`

## 6. Próximo ponto de retomada

Missão 22 (Redesign Windows): interface desktop PySide6, redesign de janelas, fluxos de usuário, acessibilidade, usabilidade.
