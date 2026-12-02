# Homologação de Execução Autônoma Sem IA Generativa — Portal SGI

**Data:** 2 de dezembro de 2026 · **Perfis preservados:** `simbolico`, `local_especializado`, `ia_local` e `ia_externa`

## 1. Problema Auditado Antes desta Etapa
Na auditoria dos módulos `sgi/deterministic_work.py`, `sgi/course_builder.py`, `sgi/capability_adapters.py`, `sgi/consultation.py`, `sgi/native_service.py` e `native_main.py`:
- As capacidades `portal.<tool>.structured` para `processos`, `procedimento`, `formulario` e `nc_5w2h` exigiam `structured_inputs` (arquivo JSON técnico montado previamente pela consultora).
- A composição determinística de cursos (`compose_course_from_documents`) aceitava apenas arquivos `.txt`/`.md` contendo o manifesto fechado `portal-sgi-course-v1`, rejeitando PDFs, Word, Excel, CSV ou texto comuns.
- Na interface Windows, não havia mecanismo guiado simples para responder apenas as informações que não constavam nos documentos sem editar JSON.

## 2. Arquitetura Determinística Implementada (Zero LLM Escondido)

### 2.1. Extração Estrutural Multi-Formato (`sgi/document_extractor.py`)
Parser 100% determinístico para **PDF, DOCX, XLSX, CSV, Markdown e TXT** com rastreabilidade direta a `source_id`:
- Extração de seções hierárquicas (estilos de título Word, numeração de capítulos/itens, cabeçalhos Markdown/caixa alta), pares `Chave: Valor`, itens de checklist (`[ ]`, `☐`, perguntas, requisitos) e pares de avaliação (`Questão`/`Resposta`/`Justificativa`).
- Detecção automática de linha de cabeçalho deslocada em planilhas (`rows 0..7`) e classificação semântica determinística de tabelas (`process`, `event_log`, `finding_action`, `checklist_form`, `course_plan`, `generic`).
- **Mineração simbólica de processos (Directly-Follows Graph — DFG):** quando um log de atividades (`Protocolo/Caso`, `Etapa`, `Data Hora`, `Responsável`) é anexado em Excel/CSV, o motor ordena os casos cronologicamente e calcula transições reais `from_process -> to_process` e frequências sem dependência de LLM nem bibliotecas AGPL.

### 2.2. Derivação Automática dos Quatro Domínios (`sgi/deterministic_work.py` e `sgi/course_builder.py`)
Registradas no `CapabilityRegistry` (`sgi/capability_adapters.py`) como implementações **`portal.<tool>.derived`** (`quality=75`, sem permissão `'generation'`, preservando `structured` em `90` e `generation` em `80`):
- **`portal.processos.derived`:** extrai processos de tabelas SIPOC, logs DFG, seções operacionais de manuais e memória empresarial verificada (`enterprise_memory`), calculando relacionamentos reais entre entradas/saídas e transições DFG.
- **`portal.procedimento.derived`:** converte manuais, instruções e tabelas operacionais existentes (PDF, DOCX, MD, TXT) em estrutura `Procedure` editável com objetivo, escopo, responsabilidades, passos e registros vinculados a `source_ids`.
- **`portal.formulario.derived`:** constrói `FormDraft` validado (`validate_schema`) a partir de checklists em tabelas/documentos e resultados upstream (`nrs`, `matriz`, `procedimento`), inferindo tipos de campo (`yesno`, `date`, `number`, `choice`, `textarea`, `text`) com zero condição inválida.
- **`portal.nc_5w2h.derived`:** deriva achados e ações 5W2H a partir de planilhas de não conformidades, itens reprovados/pendentes de checklists, pendências documentais de NRs e lacunas do diagnóstico — nunca inventando datas, responsáveis ou custos.
- **`portal.curso.derived` (`compose_course_from_corpus`):** compõe cursos completos (os **8 artefatos editáveis**: `plano-de-aula.docx`, `apostila.docx`, `apostila.pdf`, `slides.pptx`, `caderno-exercicios.docx`, `avaliacao.docx`, `gabarito.docx`, `divulgacao.pdf`) a partir de múltiplos documentos comuns (PDF, DOCX, XLSX, CSV, TXT) e procedimentos anteriores, calculando a carga horária sustentada pelos insumos e recusando honestamente temas inéditos sem cobertura nas fontes.

### 2.3. Fluxo Guiado Simples na Aplicação Windows (`native_main.py`, `native_review_ui.py`, `sgi/native_service.py`)
- Cada etapa determinística registra apenas lacunas reais em `missing_questions` com justificativa explícita (por exemplo: *"Os documentos não informam o responsável de 2 processo(s)"* ou *"Prazo não informado nas fontes; o sistema não inventa datas"*).
- Na tela do trabalho, o botão **`Responder lacunas`** abre `guided_gaps_dialog` com campos simples em português (sem JSON) e chama `Service.apply_guided_answers(...)`, reexecutando seletivamente apenas as etapas pendentes ou afetadas e preservando todos os resultados já concluídos.

## 3. Evidências de Homologação Offline / Sem IA (`tests/test_offline_deterministic_autonomy.py`)
Executado com **toda chamada HTTP bloqueada** (`httpx.Client.send` bloqueado) e **nenhum provedor/modelo generativo configurado**, sobre empresas inéditas (fora de Vesper e Vent Rio) e documentos comuns nos cinco formatos:

1. **Cenário 1 — Empresa inédita (*Laboratório Horizonte Diagnósticos Ltda*) com DOCX + XLSX (cabeçalho deslocado na linha 3 + log DFG + NCs) + CSV + PDF + TXT em modo `simbolico`:**
   - Todos os 4 domínios concluíram com sucesso sem IA e sem JSON manual: `diagnostico`, `processos` (DFG + SIPOC com relacionamentos), `procedimento`, `auditoria`, `nrs`, `formulario`, `nc_5w2h` e `curso`.
   - Exportação validada com abertura real (`python-pptx` e `pypdf`): todos os 8 artefatos do curso + `plano-5w2h.xlsx`, `matriz-nrs.xlsx`, `checklist-auditoria.xlsx` e `formulario-preenchivel.docx`.
   - Lacunas solicitadas e justificadas automaticamente: `action_owner` (responsável ausente nas NCs), `action_due_date` (prazo ausente — nenhuma data inventada) e `procedure_code` (código documental ausente no cabeçalho).
   - Complementação guiada (`apply_guided_answers`) reexecutou seletivamente `nc_5w2h` e `procedimento`, propagando `POP-LAB-004`, responsável e prazo sem perder os demais artefatos.
2. **Cenário 2 — Independência de etapas (*Transportadora Rota Sul Ltda*):**
   - Pedido misto incluindo tema inédito de curso (`radiologia nuclear hospitalar`) sem sustentação nos anexos de frota.
   - `diagnostico`, `processos` e `formulario` concluíram normalmente (`aguardando revisão`), enquanto apenas `curso` permaneceu honestamente como `pendente de insumo` — sem inventar conteúdo e sem interromper as demais etapas.
3. **Interface Windows (`native_main.py --smoke`):** abertura nativa validada com `exit=0` (`56.374 bytes`).
4. **Suíte integral de regressão (`.venv\Scripts\python.exe -m pytest -q`):** **217 passed**, 0 falhas (`160,51 s`).
