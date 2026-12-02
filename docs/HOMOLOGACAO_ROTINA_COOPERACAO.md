# Homologação — Automação da Rotina Profissional e Cooperação Integrada dos 4 Domínios

**Data da verificação:** 02/12/2026  
**Escopo:** Integração cooperativa orientada ao objetivo dos 4 domínios do Portal SGI (Qualidade/ISO, Segurança/NRs, Documentos/Formulários/Dados/BI e Capacitação/Cursos), automação de rotina profissional, monitoramento de pastas autorizadas, detecção de revisões e impactos, radar de pendências/prazos, recuperação operacional de falhas e revisão consolidada em tela única.

---

## 1. Estudo da Rotina Real de Consultoria e Pesquisa de Ferramentas

### 1.1 Pontos reais de atrito e retrabalho identificados na consultoria SGI
Na rotina de consultores e profissionais da qualidade/SST, o maior consumo de tempo não está apenas em redigir um documento isolado, mas na **coordenação manual entre frentes interdependentes**:
1. **Cadastro e levantamento inicial repetitivo:** consultar CNPJ/CNAE, criar pastas por cliente/unidade e classificar manualmente dezenas de POPs, planilhas e laudos enviados por e-mail ou OneDrive.
2. **Reimportação e retrabalho em revisões:** quando o cliente atualiza `POP_rev1` para `POP_rev2`, o consultor raramente descobre rápido quais auditorias, formulários, indicadores e cursos ficaram defasados.
3. **Silos entre domínios:** um desvio num indicador (planilha) exige plano 5W2H, formulário de verificação de eficácia, auditoria dirigida e reciclagem da equipe — manualmente, isso vira 4 a 6 fluxos desconexos.
4. **Controle disperso de prazos e rotinas recorrentes:** ações vencidas, auditorias pendentes, revisões de NRs e treinamentos ficam espalhados em planilhas soltas.
5. **Revisão fragmentada e organização final para entrega:** revisar cada rascunho em telas separadas, organizar pastas para o cliente e redigir e-mails de envio/agenda de prazos.

### 1.2 Pesquisa de ferramentas, padrões e skills (2025/2026)
Foram avaliadas ferramentas e padrões de automação local em Python/Windows, além de pesquisa ao catálogo aberto `skills.sh` via `npx -y skills find "workflow automation"` (destaques encontrados: `hubspot/agent-cli-skills@workflow-automation` — 2K instalações; `sickn33/agentic-awesome-skills@workflow-automation` — 1,5K instalações; `ruvnet/ruflo@workflow-automation` — 1,3K instalações), usados como referência conceitual de orquestração orientada a eventos (sem acoplar código externo não auditado ao runtime local do cliente):

| Necessidade | Alternativas avaliadas | Decisão arquitetural adotada no Portal SGI |
|---|---|---|
| Monitoramento de pastas autorizadas (local, rede SMB, OneDrive/SharePoint sincronizado) | `watchdog`, `watchfiles`, polling incremental nativo com checagem de estabilidade | **Polling incremental nativo zero-dependência** (`sgi/routine_automation.py`) com filtro de arquivos temporários do Office (`~$*`), estabilidade de escrita, hash SHA-256 para deduplicação e detecção de séries de revisão (`canonical_doc_stem`). Elimina travas de biblioteca nativa no Windows e funciona 100% offline. |
| Calendário e prazos | `icalendar`, Microsoft Graph Calendar API, RFC 5545 puro | **Gerador nativo RFC 5545 (`.ics`)** compatível com Outlook, Google Calendar e Calendário do Windows sem exigir credenciais OAuth nem envio externo. |
| Comunicação / envio para revisão | `smtplib`, Microsoft Graph Mail, rascunho RFC 5322 (`.eml`) | **Rascunho `.eml` local via stdlib `email.message.EmailMessage`** marcado com `X-Portal-SGI-External-Approval: PENDENTE_APROVACAO_HUMANA`. Nenhum envio SMTP/externo ocorre sem aprovação humana explícita. |
| Orquestração cooperativa multi-domínio | Fluxos fixos (DAG estático 1→2→3→4) vs. roteamento dinâmico por gatilho | **Coordenador orientado ao pedido (`sgi/routine_coordinator.py`)** que infere o gatilho real (`auditoria`, `documento`, `indicador`, `alteracao_normativa`, `treinamento`), elege dinamicamente o domínio líder, reaproveita evidências da `EnterpriseMemory` e vincula saídas entre domínios. |

---

## 2. Arquitetura Entregue

- **[sgi/routine_coordinator.py](file:///c:/Users/Projeto3/Desktop/Gui/sgi/routine_coordinator.py):**
  - `analyze_work_request`: analisa pedido em linguagem natural, infere gatilho real, define ordem dinâmica dos entregáveis (sem sequência fixa `1→2→3→4`), reaproveita acervo + memória empresarial e gera apenas `indispensable_questions` quando há lacuna real.
  - `build_cross_domain_links` e `persist_cross_domain_links`: relaciona saídas entre os 4 agentes (`feeds_procedure`, `feeds_training`, `feeds_actions`, `feeds_record`, `feeds_evaluation`, `feeds_risk_inventory`, `consolidated_in`) e persiste nós/arestas na `EnterpriseMemory`.
  - `build_consolidated_review`: consolida todas as entregas, vínculos cruzados, pendências de incorporação em lote, alertas e diagnóstico operacional em uma única visão.
  - `measure_automation_metrics`: mede tempo real de execução, esforço humano (cliques, intervenções, perguntas, retrabalhos) e compara contra baseline manual itemizado por entregável.
- **[sgi/routine_automation.py](file:///c:/Users/Projeto3/Desktop/Gui/sgi/routine_automation.py):**
  - Pastas monitoradas autorizadas (`register_watch_folder`, `list_watch_folders`, `sync_watch_folders`) com classificação automática por cabeçalho/nome/conteúdo (`classify_document_kind`), deduplicação SHA-256 e detecção de nova revisão (`replace_document`).
  - Análise automática de impactos (`analyze_document_impacts`) percorrendo descendentes no grafo de memória (`stale_graph_nodes`) e cruzando trabalhos, auditorias, cursos, formulários e indicadores afetados.
  - Radar de pendências, prazos e impactos (`build_routine_radar`) + cadastro e preparação de rotinas recorrentes (`add_recurring_routine`, `list_recurring_routines`, `mark_routine_prepared`).
  - Organização de entregas em lote por domínio (`organize_job_deliverables`) + exportação `.ics` (`generate_deadlines_ics`) + rascunho `.eml` (`generate_review_email_eml`) + catálogo de integrações opcionais com governança (`external_integrations_catalog`).
  - Diagnóstico e recuperação de falhas em trabalhos longos (`diagnose_job_failure`, `recover_job`), preservando resultados concluídos e checkpoints.
- **[sgi/native_service.py](file:///c:/Users/Projeto3/Desktop/Gui/sgi/native_service.py):** fachada de alto nível (`assisted_company_onboarding`, `plan_cooperative_work`, `start_cooperative_work`, `consolidated_review`, `batch_incorporate`, `register_watch_folder`, `sync_watch_folders`, `analyze_document_impacts`, `routine_radar`, `add_recurring_routine`, `prepare_recurring_routine`, `organize_job_deliverables`, `export_deadlines_ics`, `diagnose_job_failure`, `recover_job`, `external_integrations`).
- **[native_routine_ui.py](file:///c:/Users/Projeto3/Desktop/Gui/native_routine_ui.py) e [native_main.py](file:///c:/Users/Projeto3/Desktop/Gui/native_main.py):**
  - Barra de **Trabalho cooperativo automático (sem escolher agente ou ferramenta)** direto na tela inicial (*Visão geral*).
  - Nova página **Rotina e Automação** na navegação lateral com tabela estruturada do Radar, pastas monitoradas autorizadas, rotinas recorrentes e painel de governança de integrações opcionais.
  - Diálogo de **Revisão Consolidada** (3 abas: *Entregas e Incorporação em Lote*, *Vínculos entre Agentes* e *Diagnóstico e Recuperação*) acessível em 1 clique na tela de trabalho.

---

## 3. Evidências Reais de Aceitação (Empresa Inédita)

### 3.1 Cenário inédito testado
- **Empresa:** `FrioMed Logística Integrada S.A.` (Logística Farmacêutica / Armazenagem Frigorificada, cadeia de frio 2°C a 8°C, CNAE `5211-7/99`, nunca usada nas baterias anteriores).
- **Cadastro assistido + pasta autorizada:** enriquecimento automático por lookup de CNPJ, registro da pasta autorizada e importação inicial automática de 2 arquivos válidos (`pop_cadeia_frio_rev1.md` classificado como `procedimento`; `indicadores_cadeia_frio.csv` classificado como `planilha`), ignorando automaticamente o arquivo temporário `~$temp_lock.docx`.

### 3.2 Cinco gatilhos distintos com ordens dinâmicas e cooperação real
Todos os 5 trabalhos foram executados ponta a ponta sem selecionar agente, ferramenta ou modelo manualmente:

| # | Gatilho inferido | Domínio líder | Ordem dinâmica executada | Domínios cooperando | Vínculos cruzados | Tempo real de execução | Operação humana (cliques / interv. / perguntas / retrab.) | Equivalente manual estimado | Economia de tempo |
|---|---|---|---|---:|---:|---:|---|---:|---:|
| 1 | `auditoria` | Agente 01 — Qualidade/ISO | `diagnostico → auditoria → nrs → formulario → sintese_executiva` | 4 | 4 | **1,09 s** | 3,5 min (3 / 1 / 0 / 0) | 230,0 min (100 cliques) | **98,5%** (226,5 min) |
| 2 | `documento` | Agente 03 — Documentos/Dados | `consulta_documental → procedimento → formulario → curso → sintese_executiva` | 4 | 9 | **0,99 s** | 3,5 min (3 / 1 / 0 / 0) | 365,0 min (127 cliques) | **99,0%** (361,5 min) |
| 3 | `indicador` | Agente 03 — Dados/BI | `perfil_dados → bi_auto → nc_5w2h → formulario → diagnostico → auditoria → curso → sintese_executiva` | 4 | 13 | **1,16 s** | 3,5 min (3 / 1 / 0 / 0) | 475,0 min (177 cliques) | **99,3%** (471,5 min) |
| 4 | `alteracao_normativa` | Agente 02 — Segurança/NRs | `nrs → gro_pgr → procedimento → curso → sintese_executiva` | 4 | 9 | **1,46 s** | 3,5 min (3 / 1 / 0 / 0) | 420,0 min (143 cliques) | **99,2%** (416,5 min) |
| 5 | `treinamento` | Agente 04 — Capacitação | `curso → nrs → sintese_executiva` | 3 | 3 | **1,25 s** | 3,5 min (3 / 1 / 0 / 0) | 280,0 min (91 cliques) | **98,8%** (276,5 min) |

**Exemplos verificados de saídas de um domínio alimentando outros:**
- **Indicador → Qualidade → Documentos → Capacitação:** `bi_auto` (Agente 03) alimenta `nc_5w2h` (Agente 01) e `formulario` (Agente 03); `nc_5w2h` alimenta `curso` (Agente 04) e `formulario` de verificação de eficácia.
- **Alteração Normativa → Qualidade → Capacitação:** `nrs` e `gro_pgr` (Agente 02) alimentam atualização de `procedimento` (Agente 01) e conteúdo obrigatório de `curso` (Agente 04).
- **Documento → Qualidade → Capacitação → Formulário:** `consulta_documental` (Agente 03) alimenta `procedimento` (Agente 01) e `curso` (Agente 04), que por sua vez originam formulários de registro e avaliação pós-curso (Agente 03).

> **Nota de transparência sobre o baseline manual:** os tempos manuais estimados (`manual_equivalent_minutes`) somam estimativas conservadoras por entregável (`diagnostico`: 35 min, `nrs`: 50 min, `gro_pgr`: 80 min, `auditoria`: 55 min, `procedimento`: 60 min, `nc_5w2h`: 40 min, `formulario`: 40 min, `bi_auto`: 55 min, `curso`: 180 min, `sintese_executiva`: 30 min) mais overhead de coordenação entre domínios. A operação humana no Portal representa solicitação + revisão consolidada + incorporação em lote, sem contar a validação técnica final de conteúdo que continua sob responsabilidade da profissional.

### 3.3 Revisão documental e propagação automática de impactos
- Ao substituir `pop_cadeia_frio_rev1.md` por `pop_cadeia_frio_rev2.md` na pasta monitorada:
  - A sincronização identificou automaticamente `pop_cadeia_frio_rev2.md` como **nova revisão** do documento canônico `pop cadeia frio` (sem duplicar o documento nem reimportar `indicadores_cadeia_frio.csv`).
  - A análise de impactos propagou automaticamente a sinalização no grafo de memória: **95 nós marcados como desatualizados (`stale`)**, apontando **5 trabalhos**, **2 auditorias**, **1 curso** e **25 alertas ativos** no Radar da empresa.

### 3.4 Falha simulada em trabalho longo, diagnóstico e recuperação
- Verificado em `tests/test_routine_cooperation_suite.py::test_long_job_failure_diagnosis_and_recovery_preserves_completed_steps`:
  - Simulada interrupção abrupta durante um trabalho multi-etapas após conclusão parcial.
  - `diagnose_job_failure` identificou a etapa com erro, listou as etapas preservadas em checkpoint e sinalizou `recoverable=True`.
  - `recover_job` retomou a execução exatamente do `cursor` salvo, preservando os resultados anteriores sem retrabalho e concluindo o trabalho em `aguardando revisão`.

### 3.5 Organização de entregas, `.ics`, `.eml` e perguntas indispensáveis
- Pacote organizado em subpastas estruturadas (`01-nrs`, `02-curso`, `03-sintese_executiva`, `Entregas-Organizadas`) somando **33 arquivos** no cenário de capacitação, além de `INDICE-ENTREGAS.txt`, agenda `.ics` válida (`BEGIN:VCALENDAR` / `VEVENT`) e rascunho `.eml` com cabeçalho explícito de aprovação pendente.
- Quando uma solicitação depende de dados que não existem no acervo (ex.: analisar planilha de indicadores sem nenhuma planilha anexada), o coordenador formula exclusivamente a pergunta indispensável correspondente, evitando formulários extensos desnecessários.

---

## 4. Verificação Automatizada e Inspeção Visual Desktop

1. **Suíte dedicada de rotina e cooperação:** `pytest tests/test_routine_cooperation_suite.py -v` -> **5 passed (100%)**.
2. **Suíte completa de regressão do Portal SGI:** `pytest -q` -> **255 passed, 0 failed** (todos os 250 testes das etapas anteriores preservados sem regressão + 5 novos testes desta etapa).
3. **Validação visual nativa Windows (PySide6):**
   - `native_main.py --smoke` -> `exit=0`.
   - Inspecionadas visualmente as telas *Visão geral* (com a nova barra de trabalho cooperativo automático), *Rotina e Automação* (tabela do Radar, pastas monitoradas, rotinas recorrentes e governança de integrações) e o diálogo de *Revisão Consolidada*.
   - Durante a inspeção visual, foi identificado e corrigido um defeito de limpeza de layout (`clear()` em `native_main.py` agora oculta e destaca widgets antes do `deleteLater()`) e substituído o empilhamento de rótulos do Radar por uma tabela estruturada com cabeçalhos e rolagem limpa.

---

## 5. Limites Operacionais e Governança

- **Privacidade e aprovação externa:** monitoramento de pastas, classificação, deduplicação, radar e geração de `.ics`/`.eml` executam 100% localmente. Qualquer envio externo real (SMTP ou integração ERP) permanece explicitamente condicionado à aprovação humana.
- **Revisão técnica preservada:** a incorporação em lote agiliza a aprovação operacional em tela única, mas exige identificação da revisora e preserva a separação entre rascunho gerado e registro oficial incorporado ao SGI.
