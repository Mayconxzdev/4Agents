# Portal SGI — Plano Técnico Mestre de Arquitetura Autônoma e Homologação

**Base congelada no repositório:** `Mayconxzdev/4Agents` · `main` · commit `f4c888c`

**Plano aprovado com complementações em:** 1º de dezembro de 2026

> **Definição definitiva do produto:** O Portal SGI não é um chatbot nem uma coleção de quatro fluxos fixos por setor ou modelo. É um **sistema operacional local de execução de consultoria e capacitação**, onde qualquer pedido é convertido em um contrato de objetivo (`GoalSpec`), executado sobre um **registro dinâmico de capacidades**, sustentado por um **grafo de evidências por afirmação/célula**, usando os quatro domínios (Qualidade, Segurança/NRs, Documentos/Dados e Capacitação) como visões integradas — com **operação determinística útil mesmo sem IA** e com IA local ou em nuvem atuando como acelerador opcional e auditado.

---

## 1. Diagnóstico Verificado no Código Atual (Ponto de Partida)

O diagnóstico abaixo descreve o código no commit de referência. A situação de cada capacidade nas versões seguintes deve ser registrada com a revisão do código e a evidência que a sustenta.

O repositório já conta com avanços concretos importantes:
- Aplicação desktop nativa Windows x64 em `PySide6` (`native_main.py`, `native_review_ui.py`), sem servidor web obrigatório nem senha própria, com fila persistente, pausa/retomada, isolamento por empresa e backup com integridade (`sgi/native_service.py`).
- Roteamento e descoberta universal de IA (`sgi/ai_router.py`, `sgi/adaptive_ai.py`): hardware detection, auto-saneamento de modelos locais no Ollama, catálogo ao vivo (`ollama.com/search`), múltiplos provedores em nuvem e servidores OpenAI-compatible/Anthropic/Responses com streaming e bloqueio de envio externo para arquivos marcados como `local`.
- Pesquisa pública com proteção SSRF e cache MTE com `sha256` (`sgi/official_nr.py`, `sgi/site_render.py`), ingestão tabular em Markdown, cruzamento básico e pacote de 8 artefatos de curso (`sgi/course_builder.py`, `sgi/export_theme.py`).

**Porém, a auditoria direta do código confirma as travas estruturais que ainda impedem o salto para o ecossistema autônomo completo:**
1. **Dependência obrigatória de IA nos pontos de entrada:**
   - Em [native_service.py](../sgi/native_service.py), `create_job` bloqueia `form`/`procedure` quando `ai=False` e rejeita `treinamento` se `'curso'` não estiver no plano.
   - Em [autonomy.py](../sgi/autonomy.py), `processos`, `analise`, `nc_5w2h`, `formulario`, `procedimento` e `curso` ainda dependem de `if ai:` para entrar no plano.
2. **Orquestração estática em `TOOL_METADATA`:** `autonomy.py` ainda parte das 4 categorias rígidas (`qualidade`, `seguranca`, `dados`, `treinamento`) e `native_service.py` (linha 491) ainda pré-seleciona uma lista fixa inicial de chaves MTE (`mte_catalogo`, `mte_nr1`, `mte_nr12`, `mte_nr4`, `mte_nr33`, `mte_nr35`) em vez de resolver dinamicamente pelo registro de capacidades e fatos da empresa.
3. **Ausência de grafo de dependência por afirmação e invalidação seletiva:** ainda não existe grafo de linhagem célula-a-célula / requisito-a-evidência capaz de invalidar seletivamente apenas os itens afetados quando um procedimento muda de revisão ou uma portaria entra em vigor.
4. **Regressões e limites históricos documentados:** em homologações anteriores, Vent Rio interrompeu por condição inválida em formulário, procedimentos citaram norma sem respaldo suficiente e não há ainda bateria cega em empresas inéditas de outros segmentos (serviços, comércio multi-filial).

| Evidência de partida | Resultado observado | Limite da evidência |
|---|---|---|
| Homologação histórica v1.0 | Execução com Ollama local e fontes públicas, saída de curso e smoke do executável. | A aprovação daquele relatório vale para os cenários registrados. [Relatório v1.0](RELATORIO_V10_HOMOLOGACAO.md) |
| Rodada integrada Vent Rio | Pausou após 12 de 15 etapas. O formulário referenciou uma opção anterior inexistente. Houve procedimento retido por citação sem respaldo. | As fontes públicas foram consultadas e os insumos internos eram simulados. |
| Rodada integrada Vesper | Pausada após 6 de 15 etapas para priorizar a outra execução no mesmo computador. | Os resultados parciais comprovam apenas as etapas alcançadas. Os insumos internos eram simulados. |
| Núcleo persistente | O executor registra resultados por etapa, preserva checkpoints de curso e já é usado pelo serviço nativo. | O grafo de dependências entre versões de artefatos e a retomada seletiva continuam como requisitos próprios. [Executor](../sgi/job_runner.py) · [Serviço](../sgi/native_service.py) |

### 1.1. Rastreabilidade dos cinco áudios

A matriz usa as descrições recuperadas no material que consolidou o escopo original. Os áudios originais não estavam disponíveis para transcrição ou conferência literal. A profissional deve confirmar a prioridade dos formatos opcionais e validar o resultado de cada trabalho no aceite.

| Origem | Pedido recuperado | Prova pela aplicação instalada | Situação no ponto de partida |
|---|---|---|---|
| Áudio 1 | Organizar quatro pacotes especializados. | Rodar um trabalho por domínio e pedidos compostos com dependências diferentes. Confirmar os dados reutilizados e retomar uma falha sem refazer os resultados válidos. | Fila integrada e passagem de contexto implementadas. Cooperatividade dinâmica e homologação integral pendentes. |
| Áudio 2 | Executar atividades de gestão, diagnóstico, implantação, auditoria, documentação e indicadores. | Rastrear um achado até a evidência e a edição autorizada. Emitir ação e acompanhar a eficácia por um indicador recalculado de forma independente. | Há diagnóstico, matriz, auditoria e cálculos. Avaliação da amplitude profissional e caminhos sem IA pendentes. |
| Áudio 3 | Investigar NRs, requisitos e documentos pertinentes à empresa. | Investigar uma unidade inédita com fato confirmado, ausência de evidência e mudança de vigência. Mostrar as fontes, exceções e decisões profissionais necessárias. | Coleta oficial e matriz de investigação implementadas. Regras temporais completas e aceite técnico pendentes. |
| Áudio 4 | Consultar, gerar, preencher e acompanhar documentos e informações. | Importar uma revisão e uma planilha desconhecida. Publicar formulário válido, reimportar registros e demonstrar o impacto no indicador e nos materiais dependentes. | Acervo, formulários e análise tabular implementados em parte. Regressão de condições e invalidação seletiva pendentes. |
| Áudio 5 | Usar normas ou conteúdo programático para produzir materiais de capacitação. O resumo recuperado menciona vídeos e divulgação como possibilidades. | Executar cursos de 2 h e 8 h, conferir apostila, slides, prática, avaliação e gabarito e realizar aula-piloto. Confirmar a prioridade de mídia e divulgação com a profissional. | Há geração e exportação de curso por IA. Composição sem LLM, revisão pedagógica e mídia opcional ainda exigem comprovação. |

GoalSpec, grafo de evidências, perfis de execução, descoberta tecnológica e distribuição modular pertencem às complementações aprovadas. Sua aceitação usa os critérios deste plano.

---

## 2. Quatro Perfis Formais de Execução (O que significa "Sem IA")

Para garantir degradação digna em qualquer PC Windows (sem GPU, sem Office, sem internet ou sem modelo baixado), o `ExecutionPolicy` passa a operar com **quatro perfis explícitos**:

| Perfil | O que pode usar | O que NÃO usa | Comportamento real esperado |
|---|---|---|---|
| **1. Estritamente Simbólico** | Leitores digitais (`pypdf`, `docx`, `xlsx`), SQLite FTS5, análise tabular, expressões, compilador de formulários, regras declarativas, composição por acervo aprovado | LLM, embeddings aprendidos, OCR com modelos, classificadores ML | Executa os fluxos estruturados que têm insumos suficientes. PDF puramente escaneado ou tema inédito sem fonte gera pendência explícita e preserva resultados independentes. |
| **2. Sem IA Generativa (processamento especializado local)** | Tudo acima + OCR local (Tesseract/OCRmyPDF ou RapidOCR após benchmark), análise de layout, embeddings/rerank local leve | LLM / geração livre de texto | Pesquisa em scans, correspondência semântica e análise quantitativa. A qualidade da extração e das correspondências é verificada antes de usá-las como evidência. |
| **3. IA Generativa Local Opcional** | Modelos locais autorizados (Ollama, `llama.cpp`, Foundry Local, LM Studio) escolhidos por benchmark de tarefa e perfil de RAM/GPU/NPU | Envio externo de dados do trabalho ao modelo | Interpretação de linguagem natural, rascunhos de procedimentos, diagnósticos e autoria assistida com inferência local. |
| **4. IA Generativa Externa Consentida** | Provedores aprovados por política empresarial (LGPD / classificação de dados) | Destinos não consentidos ou dados `local`/`restricted` | Ativado somente com consentimento explícito; **fallback nunca pode violar a política de privacidade** (se modelo A falhar, nunca envia para provedor não autorizado). |

---

## 3. Arquitetura Kernel Orientada a Objetivos, Capacidades e Provas

Em vez de reescrever a base atual ou acoplar o núcleo a um framework agêntico pesado, os quatro agentes tornam-se **visões de domínio** sobre um único kernel local:

```text
                PEDIDO DO CONSULTOR (livre ou guiado)
                                 │
                                 ▼
                    Goal Parser (simbólico / IA opcional)
                                 │
                                 ▼
                      GoalSpec estruturado
                                 │
               Context Resolver + Missing-Decision Detector
           (pergunta APENAS o que muda decisão ou cálculo)
                                 │
                                 ▼
                Capability Planner (pré/pós-condições + Policy)
             ┌───────────────────┼───────────────────┐
             ▼                   ▼                   ▼
    Capability Registry     Rule Packs        Evidence & Dependency
    (contratos versionados) (temporais)       Graph (linhagem)
             └───────────────────┼───────────────────┘
                                 ▼
                   Plan DAG + Executor Idempotente
                  (checkpoints, eventos, rollback)
                                 │
     Qualidade / SGI  ↔  Segurança / NRs  ↔  Documentos / BI
                  ↕            ↕            ↕
                  Capacitação / Curso (LearningGraph)
                                 │
                                 ▼
             Revisão Humana Consolidada + Entregáveis + SBOM
```

### 3.1. `GoalSpec` em vez de roteiro por palavra-chave
Todo atendimento gera o mesmo objeto tipado `GoalSpec` (seja via pedido em texto livre interpretado por IA/léxico, seja pelo painel guiado sem IA), declarando `company`, `units`, `deliverables`, `execution_policy` e `quality_gates`. Incluir o pedido original, referências selecionadas, período relevante e fatos cuja confirmação altera o resultado. Preservar as entregas explícitas quando houver classificação automática.

O coordenador deve abrir apenas as dependências exigidas pelo resultado pedido. Um curso pode iniciar a investigação de requisitos. Um indicador pode começar pelos dados e depois apoiar uma auditoria. O plano registra qual versão das entradas satisfez cada condição. Introduzir ciclos mediante um novo evento ou revisão, com limites de tentativas e uma nova decisão quando necessária. Um resultado retido continua disponível para revisão e fica fora das etapas que exigem aprovação. As etapas independentes seguem.

### 3.2. `Capability Registry` Executável (Contratos Versionados)

A implementação do núcleo Windows, a política de extensões e os ensaios de aceite estão descritos no [Núcleo autônomo do Portal SGI](NUCLEO_AUTONOMO_UNIVERSAL.md).
Cada ferramenta interna ou conector externo entra no runtime via manifesto declarativo (`requires`, `produces`, `preconditions`, `postconditions`, `network`, `learned_model`, `generative_model`, `min_ram_measured_mb`, `license/spdx`, `quality_benchmark`, `fallbacks`).
- O planejador busca capacidades por **pré-condição e pós-condição**, nunca por `if company == "Vesper"` ou `if tool == "X"`.
- **Aprendizagem operacional segura:** o Portal registra latência real, pico de RAM, taxa de sucesso e qualidade medida por hardware/perfil de documento para ajustar pesos de seleção no futuro — **nunca** modificando código em runtime.

### 3.3. Grafo de Evidências, Dependência Computacional e Event Log Imutável

A implementação da infraestrutura local, os caminhos pela interface e a homologação desta etapa ficam registrados na [documentação de memória empresarial e evidências](MEMORIA_E_EVIDENCIAS_SGI.md).
- **Linhagem por afirmação e célula:** cada conclusão, achado ou indicador guarda as linhas/páginas/revisões de origem (`xlsx!aba:linhas`, `doc_rev:página`, `rule_id:versão`, `capability:versão`).
- **Invalidação cirúrgica (BFS/DFS):** ao trocar `Procedimento Rev. 3 -> Rev. 4`, apenas o checklist, o indicador, o módulo de curso e a avaliação ligados à `Rev. 3` recebem status `"revisão necessária"`, mantendo intacto tudo que não foi afetado.
- **Journal de eventos idempotente:** `DocumentImported`, `GoalNormalized`, `CapabilitySelected`, `ClaimValidated`, `SourceSuperseded`, `DependentInvalidated`, `HumanApproved`, `ExportRendered` — com `idempotency_key` e checkpoints para retomada sem duplicar CAPAs ou revisões após queda.

### 3.4. Descoberta Segura: `Discovery Lab` vs. `Catálogo Assinado`
O ecossistema pode pesquisar ferramentas, modelos, skills (`skills.sh`) e servidores MCP (MCP Registry), mas **nunca** executa `discover -> pip install -> run` sobre dados do cliente:
- **Laboratório de Engenharia (dev/offline):** `Discovery Lab` coleta metadados, verifica licença (código + pesos de modelo separados!), escaneia vulnerabilidades, roda em sandbox com corpus SGI e compara ablação contra a baseline atual.
- **Catálogo Local Assinado (produção):** apenas pacotes qualificados e aprovados (`candidate -> qualified -> approved/signed`) ficam disponíveis ao planejador do cliente.
- **Regra de ouro sobre Skills (`SKILL.md`):** skills de desenvolvimento (como as de `anthropics/skills` para DOCX/PPTX/PDF/XLSX ou `design-doc-mermaid`) servem como receitas de engenharia e padrões de QA visual, não como runtime automático sem validação.

A descoberta coleta metadados e versões em GitHub, GitLab, Skills.sh, MCP Registry, Hugging Face, PyPI, npm, Conda, WinGet e catálogos de runtimes e provedores conforme a capacidade buscada. Incluir documentação oficial, estudos e fluxos de soluções profissionais em SGI, EHS, GED, BI e LMS. Usar exemplos públicos ou autorizados em laboratório isolado. Tratar uma descoberta como candidata até registrar demonstração funcional, versão, integridade, manutenção, licença de código, pesos e dados, dependências transitivas, vulnerabilidades, suporte em Windows e custos de operação. Qualificar com corpus em português brasileiro e trabalho real do Portal.

Cada decisão de adoção guarda benchmark, hardware, cobertura, memória, tempo, qualidade, privacidade e versão. A ativação exige pacote verificável e autorizado. Durante a execução, o seletor compara capacidades qualificadas por tarefa, estima consumo e custo, limita tentativas e respeita as permissões originais mesmo na recuperação. O catálogo mantém a versão anterior para reversão. A qualificação é reaberta se houver mudança de licença, vulnerabilidade relevante, descontinuação, perda de qualidade ou melhora mensurável em uma alternativa. [MCP Registry](https://registry.modelcontextprotocol.io/) · [Model cards do Hugging Face](https://huggingface.co/docs/hub/model-cards) · [WinGet](https://learn.microsoft.com/en-us/windows/package-manager/winget/) · [OSV](https://osv.dev/docs/) · [CycloneDX](https://cyclonedx.org/specification/overview/)

### 3.5. Memória empresarial e automação autorizada

O Portal resolve primeiro empresa e unidade. Razão social, domínio institucional, identificador e fontes consultadas ajudam a distinguir homônimos. CNPJ e CNAE confirmados são fatores de pesquisa. A evidência de uma unidade define quais atividades e condições podem entrar no trabalho. Cada dado conserva a classificação de origem, data, revisão, autorização e confirmação. Divergências relevantes viram uma pergunta consolidada ao fim do diagnóstico inicial. [Implementação e homologação da pesquisa empresarial](PESQUISA_EMPRESARIAL_SGI.md)

Reutilizar cadastro, processos, documentos revisados, critérios autorizados, decisões aprovadas, curso anterior, modelo visual, indicadores e pendências dentro do escopo do atendimento. Na substituição de uma fonte, registrar a versão anterior e notificar só os trabalhos atingidos. Distinguir isolamento entre empresas, unidades e atendimentos. Uma aula já revisada pode servir de fonte para outro trabalho da mesma empresa quando o seu escopo ainda for válido.

Começar pela importação em lote de uma pasta escolhida, detecção de duplicatas, associação de revisões, vencimentos, coleta de respostas, atualização de indicadores e exportação organizada. Um monitor de pastas deve exigir autorização para cada caminho, registrar o que mudou e oferecer revisão consolidada. Compartilhamentos, e-mail, armazenamento em nuvem, agendas, sistemas empresariais e MCP passam por adaptadores com escopos próprios. Preferir APIs e dados estruturados. Publicação, envio, mudanças de estado externas e uso pago seguem a autorização do destino e do trabalho.

---

## 4. Evolução dos Quatro Domínios para Operação Profissional

### Agente 01 — Gestão, Qualidade e Sistemas Integrados (SGI)
- **Capacidades-alvo:** `process.sipoc.build`, `process.bpmn.build`, `risk.register.manage`, `risk.fmea.calculate`, `audit.program.plan`, `audit.sample.plan`, `audit.finding.classify`, `capa.5why.structure`, `capa.8d.structure`, `capa.5w2h.create`, `capa.effectiveness.verify`, `spc.control_chart.calculate`, `spc.capability.calculate`, `msa.grr.calculate`, `supplier.risk.score`, `change.impact.evaluate`, `management_review.pack`.
- **Determinismo obrigatório:** FMEA, SPC (cartas de controle/Cp/Cpk), MSA (GR&R), matriz 5W2H e amostragem são calculados/estruturados deterministicamente sem depender de LLM.
- **Proteção jurídica ISO:** conteúdo de normas ISO não pode ser submetido a mineração/IA ou embutido em motor de regras sem licença expressa; o sistema separa metadados públicos e `CriteriaPack` com flag explícita de autorização digital (`ai_allowed`, `automation_allowed`).
- **Propagação de impacto:** alteração de procedimento dispara análise automática de impacto sobre treinamentos, formulários, indicadores, riscos e auditorias.

### Agente 02 — Segurança, NRs e EHS Factual
- **Motor factual com Rule Packs temporais:** usa condições versionadas (`published_at`, `effective_from`, `effective_to`, `source_hash`, `retrieved_at`) para distinguir a publicação de uma portaria da data em que seus requisitos passam a vigorar.
- **Estados formais de saída:** `APLICÁVEL_CONFIRMADO`, `NÃO_APLICÁVEL_COM_JUSTIFICATIVA`, `POSSIVELMENTE_APLICÁVEL`, `INFORMAÇÃO_INSUFICIENTE`, `REQUER_AVALIAÇÃO_TÉCNICA`, `FONTE_DESATUALIZADA`.
- **Ciclo EHS completo (referência `SafetyMP/Autonomous-EHS-Management`, Apache-2.0):** GRO/PGR estruturado (inventário de riscos, perigo, fonte, GHE, controles, plano de ação), registro e investigação de incidentes → CAPA → verificação de eficácia → **fechamento humano obrigatório**, controle de vencimentos (`ehs.expiry.monitor`) e preparação estruturada de dados (sem envio automático a sistemas governamentais sem integração homologada).

### Agente 03 — Documentos, Dados, Formulários e Linhagem
- **Dispatcher documental adaptativo:** parser leve (`pypdf`/extrator nativo / `MarkItDown`) -> checagem de qualidade -> se insuficiente, aciona parser avançado (`Docling`, inventariando licença dos modelos) ou OCR (`Tesseract`/`OCRmyPDF` ou `RapidOCR` após benchmark em PT-BR Windows).
- **Motor de dados e BI (`DuckDB` + validação `Frictionless`/`Pandera`):** `DataContract` + `MetricSpec` + `LineageSpec` próprios do Portal (lembrando que o DuckDB executa o SQL analítico, enquanto o `LineageSpec` do Portal registra planilhas, abas, chaves de join e linhas de origem para recálculo independente).
- **Compilador estático de formulários (`JSON Schema` + `x-rules`):** antes de publicar qualquer formulário para PySide6/DOCX/HTML offline, valida existência de campos referenciados, compatibilidade de tipos, ausência de ciclos e ausência de campo obrigatório oculto — erradicando a classe de falha observada na Vent Rio.
- **Ingestão incremental:** pasta monitorada com deduplicação por hash, associação automática de revisões e abertura de revisão consolidada apenas do que mudou.

### Agente 04 — Capacitação, Design Instrucional e Multimídia Opcional
- **Dois modos explícitos:**
  - **Composição (sem IA generativa):** `CompetencyNeed -> LearningObjectives -> PrerequisiteGraph -> ContentCoverage -> TimeBudget -> AssessmentBlueprint -> CoursePackage` usando blocos de acervo autorizado; se faltar conteúdo para algum objetivo, entrega o restante e aponta exatamente a unidade pendente de autoria.
  - **Autoria Assistida (com IA autorizada):** redação em estágios com checkpoints (`Outline -> Unit_i`), marcada como `DRAFT_GENERATED` com fontes e revisão obrigatória.
- **Vínculo e carga horária reais:** cada objetivo amarra conteúdo, exemplo, atividade prática, questão e gabarito 1:1. `TimeBudget` soma exposição, leitura, prática, discussão, avaliação e pausas — validado contra aula-piloto de 2 h e 8 h.
- **Interoperabilidade e mídia (feature packs opcionais):** `H5P Standalone` (MIT), `QTI`, `xAPI/cmi5` e `SCORM` opcional; `Whisper`/`faster-whisper` para transcrição local de visitas técnicas e `Piper`/`Kokoro` + `FFmpeg` somente como pacote opcional com inventário explícito de licença por voz/modelo.

---

## 5. Matriz de Stack, Licenciamento e Segurança

### 5.1. Posição consolidada de componentes e licenças

A matriz preserva as opções de arquitetura aprovadas para avaliação. Os componentes identificados como candidatos exigem comprovação antes de compor um release. Confirmar licença, versão e condição de redistribuição nas fontes originais ao qualificar o pacote.

| Camada | Núcleo Padrão (Desktop Base) | Candidato / Extensão Qualificada | Regra de Licença e Distribuição |
|---|---|---|---|
| **Interface e Banco** | `PySide6` (desktop nativo) + `SQLite` + `FTS5` | Reranker ONNX leve (`multilingual-reranker-small` / `hs-rerank-1`) + RRF | Respeitar LGPLv3/GPL no `PySide6`; `sqlite-vec` apenas experimental (pré-v1). |
| **Dados e Qualidade** | Motor analítico Python + `Pydantic` / `JSON Schema` | **`DuckDB`** *(MIT)*, **`Polars`** *(MIT)*, **`Frictionless`** / **`Pandera`** *(MIT)* | Baixo risco; linhagem construída pelo Portal em `LineageSpec`. |
| **Parsing e OCR** | `pypdf`, `pypdfium2`, `python-docx`, `python-pptx`, `tesserocr` | **`MarkItDown`** *(MIT)*, **`Docling`** *(codebase MIT)*, **`RapidOCR`** *(Apache-2.0)*, **`OCRmyPDF`** *(MPL-2.0)*, `PP-OCRv6` / `LightOnOCR-3` *(PoC)* | **Não usar `Marker` no bundle comercial padrão** (pesos OpenRAIL com restrição comercial); inventariar licenças de modelos do Docling/RapidOCR. |
| **Diagramas e Exportação** | `export_theme.py`, `python-docx`, `python-pptx`, `ReportLab` | **`Graphviz`** *(diagramas de processo)*, **`Typst`** *(Apache-2.0)*, `Marp`, `ECharts` *(HTML opcional)* | QA visual obrigatório (renderizar e validar cortes/overflow antes de aprovar). |
| **Capacitação** | Compositor modular + 8 artefatos | **`H5P Standalone`** *(MIT)*, `QTI`/`xAPI`, `Whisper` / `Piper` + `FFmpeg` | Áudio/vídeo e vozes sempre em Feature Pack opcional com licença por modelo/voz. |
| **Regras, Planejamento e IA** | Planner DAG SGI + `ai_router.py` (Ollama / nuvem) | `Z3` *(MIT)*, `pySHACL` *(Apache-2.0)*, `OPA` *(Apache-2.0)*, `Pydantic AI` *(MIT)* **ou** `LangGraph` *(MIT)*, **MCP** *(fronteira externa)*, **Foundry Local** *(Windows)* | Escolher **um** framework após PoC se necessário; `Flowable` *(Apache-2.0)* apenas em edição servidor. |
| **Referências / Não embutir** | — | `SafetyMP` *(Apache-2.0)*, `UniDoc ISMS` *(Apache-2.0)*, `DearAuditor`, `Qualio`, `SoftExpert`, `Intelex`, `MasterControl` | `ERPNext`, `OCA`, `Paperless-ngx`, `Moodle`, `Open edX`, `PM4Py` e `n8n` (fair-code) ficam como **referência ou conector opcional separado**, nunca no núcleo distribuído. |

### 5.2. Segurança, Privacidade (LGPD) e Supply Chain
- **Anti-Prompt-Injection e Least Privilege:** todo texto extraído de PDF, planilha ou site web é tratado estritamente como **dado não confiável**, nunca instrução; capabilities declaram escopo de leitura/escrita, domínios permitidos e classificação máxima.
- **Política LGPD (Resolução CD/ANPD nº 19):** política declarativa por empresa (`personal_data: deny`, `anonymization_required`, provedores permitidos, auditoria de destino e versão de termos).
- **Distribuição Modular + SBOM:** instalador base enxuto (`Portal SGI Core`) + Feature Packs opcionais sob demanda (`OCR Pack`, `Data Advanced`, `Doc AI Pack`, `Local Model Runtime`, `Media/Learning Pack`), acompanhados de `sbom.spdx.json` / `SBOM.cdx.json` (`CycloneDX`/`Syft`), `THIRD_PARTY_NOTICES.txt`, `model_licenses/`, assinatura confiável e plano de rollback.

### 5.3. Experiência Windows, preparação de ambiente e operação

Preservar a interface nativa e o perfil Windows atual. O fluxo principal reúne empresa e unidade, pedido livre ou guiado, fontes, progresso compreensível, pendências, revisão, entregáveis e histórico. Concentrar parâmetros técnicos e diagnóstico em Configurações. Apresentar o que o Portal conseguiu executar, os efeitos de uma falha e a menor intervenção necessária. Verificar legibilidade, foco por teclado, escala, navegação e estados de espera, vazio, falta de insumo e erro em dimensões reais de janela.

No diagnóstico do ambiente, verificar arquitetura, versões de sistema, CPU, memória disponível, GPU/VRAM, NPU quando detectável, disco, rede, permissões, runtimes e modelos. Distinguir compatibilidade do instalador, disponibilidade de cada capacidade e desempenho observado. A rotina pode reparar falhas conhecidas dentro das permissões, manter o trabalho independente em andamento e recomendar um recurso opcional. Downloads relevantes, serviços pagos e alterações de sistema exigem a autorização aplicável e orçamento previsto.

Distribuir um núcleo para Windows x64 com dependências da aplicação empacotadas, sem Office, GPU dedicada, conta de IA ou terminal. Medir requisitos mínimos em máquina de entrada, intermediária e acelerada antes de prometer suporte. Verificar origem, integridade e licença do instalador e dos pacotes. Ensaiar atualização e restauração sobre cópia verificada de base antiga, preservando arquivos e credenciais conforme a política existente. Ensaiar reversão de versões compatíveis e recuperação dos dados quando uma migração impedir a reversão direta.

### 5.4. Verificação editorial, visual e de desempenho

Cada formato tem um verificador adequado. Reabrir PDFs, DOCX, XLSX e PPTX em leitor independente. Renderizar os materiais finais e verificar cortes, margens, contraste, legibilidade, ordem de leitura, tabelas e gráficos. A composição usa o propósito, o volume, a identidade visual, o público e os formatos solicitados. Confirmar que arquivos editáveis e versões de distribuição apresentam os mesmos cálculos, conteúdo e referências. Vídeo, narração, interatividade e formatos educacionais passam por prova de compatibilidade, acessibilidade e licença.

Registrar tempo total, tempo de intervenção humana, pico de memória e disco. Usar filas assíncronas, paralelismo limitado pelo hardware, cache por versão, deduplicação, processamento incremental e carga sob demanda. Limitar duração, memória, chamadas repetidas e volume de contexto por tarefa. Usar o caminho leve quando a comparação mostrar resultado equivalente e registrar o motivo da alternativa escolhida.

---

## 6. Execução por dependências e entregas verificáveis

As dez fases abaixo incorporam os marcos A–G. A ordem indica dependências de implementação. O grafo de cada atendimento continua sendo resolvido a partir do pedido. Uma fatia pode começar antes de encerrar a fase anterior se suas dependências específicas estiverem demonstradas.

| Fase | Entrega integrada | Critério de avanço |
|---|---|---|
| **1. Baseline e regressões** | Fixar `f4c888c`, dependências e ambiente reproduzível. Separar Vent Rio, Vesper e novos casos. Reproduzir a condição inválida de formulário e a citação sem evidência. | Registrar o erro inicial e testar a correção pelo executor. Confirmar regra legítima de condição e bloqueio de referência sem fonte. Comparar o comportamento de trabalhos existentes. |
| **2. Objetivos e capacidades** | Introduzir `GoalSpec`, `CapabilitySpec` e identidade versionada de entradas e saídas por cima do executor. Conectar pedido livre e opção guiada ao mesmo contrato. | Um pedido de setor desconhecido gera um plano auditável. Uma capacidade de implementação pode ser trocada pela compatível sem mudar o contrato do objetivo. Trabalho antigo abre e retoma. |
| **3. Operação sem dependência de LLM** | Integrar os quatro perfis à aplicação, à seleção de ferramentas e ao executor. Habilitar `process.map.structure`, `capa.5w2h.structure`, `form.schema.compose`, `procedure.template.compose` e `training.approved_content.compose` com insumos apropriados. | Rodar com rede desativada e sem modelos configurados. Os quatro domínios entregam o que é sustentado pelos insumos. Uma pendência de autoria, scan ou fonte deixa explícito o item afetado e preserva os resultados independentes. |
| **4. Grafo, evidências e recuperação** | Planejar por pré e pós-condições. Persistir vínculos por revisão, trecho e célula, eventos, checkpoints e decisões de replanejamento. | Trocar a ordem de entrada dos pedidos, interromper e retomar, forçar indisponibilidade de ferramenta e invalidar uma revisão. Reexecução idempotente, isolamento, fallback permitido e ausência de artefatos duplicados fazem parte da prova. |
| **5. Capacidades profissionais** | Ampliar os quatro motores. Qualidade cobre SIPOC/BPMN, auditoria, FMEA, 5 Porquês, Ishikawa, 8D, CAPA, 5W2H, SPC e MSA. NRs usa Rule Packs temporais e registros de inspeção, incidentes e GRO/PGR. Documentos integra parser, compilador de formulários, BI e linhagem. Capacitação integra `LearningGraph` e `TimeBudget`. | Para cada capacidade, confrontar cálculo, edição normativa ou cobertura pedagógica com referência independente. Testar entrada faltante, contraditória e fora do modelo. Comparar DuckDB, leitores de documentos e OCR com as ferramentas existentes antes de integrá-los. |
| **6. Automação da rotina** | Importação incremental, acervo, pesquisas de cadastro, monitoramento autorizado, vencimentos, revisão, preenchimento, reimportação e atualização de resultados dependentes. | A profissional faz um ciclo da pasta de entrada ao pacote final. Medir perguntas, cliques, tempo e retrabalho. Confirmar acesso restrito a fontes, unidades e integrações autorizadas. |
| **7. Descoberta e qualificação** | Implementar o laboratório e catálogo de capacidades. Descobrir modelos e ferramentas para classificação, extração, OCR, tradução, autoria, revisão, multimídia e outras tarefas, com seleção adaptativa por hardware e resultado. | Admitir candidato com ganho medido, recusar um candidato incompatível e recuperar versão anterior. Verificar a troca de modelo ou ferramenta sem relaxar confidencialidade, autorização e limites. |
| **8. Qualidade visual, editorial e pedagógica** | Padronizar estilos e adaptar a composição por documento e público. Renderizar formatos de entrega e testar curso completo em durações distintas. | Inspecionar arquivos finais e editáveis. Validar conteúdo, layout, fontes e consistência. Demonstrar cobertura, tempo e atividade em aula-piloto de 2 h e 8 h. |
| **9. Windows e distribuição** | Instalação nativa, diagnóstico, núcleo e pacotes opcionais, integridade, licenças, SBOM, atualização, backup e reversão. | Repetir instalação limpa, trabalho offline e atualização com conta comum em hardware medido. Restaurar base e verificar novamente o trabalho pela interface instalada. |
| **10. Homologação integrada e entrega comercial** | Executar a bateria completa em empresas e documentos novos, medir valor frente à rotina manual e entregar instalador, documentação, exportados e evidências. | Validar os quatro domínios isolados e em cooperação, os cinco pedidos recuperados e a atuação da profissional com dados públicos ou autorizados. Registrar o que foi aprovado, pendente e aceito comercialmente. |

Cada fatia inclui interface, serviço, processamento, artefato e teste desde o começo. Atualizar a evidência ao integrar, executar amostras e revisão técnica, corrigir a regressão e seguir para a próxima etapa dependente. Manter commits por entrega, sem dados privados, credenciais ou saídas temporárias.

---

## 7. Protocolo de Homologação, Ablação e Aceite Final

### 7.1. Ablação Obrigatória (Provar Ganho Real)
Toda nova ferramenta ou modelo precisa comprovar ganho em execução medida comparando cinco configurações:
- **A:** baseline congelada `f4c888c`. Os relatórios de versões anteriores ficam como histórico.
- **B:** novo kernel estritamente simbólico (sem ML);
- **C:** B + OCR/ML documental local;
- **D:** C + LLM local no hardware-alvo (8 GB CPU, 16 GB, GPU/NPU);
- **E:** C + LLM externo autorizado.

**Métricas obrigatórias:** taxa de conclusão de tarefa, taxa de afirmações sem evidência (meta `0`), cobertura de evidências, concordância de cálculo por método independente, validade de esquema de formulários, defeitos visuais em renderização (DOCX/PPTX/PDF), cobertura de objetivos pedagógicos, número de correções humanas necessárias, tempo total, pico de RAM/disco e economia de tempo frente ao processo manual.

### 7.2. Bateria Obrigatória de Aceite (Empresas Cegas + Dados Adversos)
O freelance só será considerado concluído quando passar integralmente em execução pela interface Windows instalada (sem Office, sem admin e em conta comum):
- **Empresas:** `Vesper` e `Vent Rio` (apenas regressão) + **prestadora de serviços sem fábrica** + **comércio com múltiplas filiais** + **empresa inédita escolhida após congelamento do release candidate**.
- **Modos:** offline total; estritamente simbólico; sem IA generativa; PC 8 GB CPU; PC 16 GB+; IA local; IA externa consentida com bloqueio a documentos `local`.
- **Cenários adversos:** PDF escaneado ilegível; planilha com cabeçalho deslocado, duplicatas e unidades conflitantes; norma com vigência futura/revogada; documento de outra empresa (isolamento); queda durante job e restauração de backup; tentativa de *prompt injection* dentro de PDF; curso de 2 h e curso de 8 h com revisão pedagógica e aula-piloto; troca de revisão de procedimento com invalidação seletiva dos dependentes.

### 7.3. Como registrar valor e estado de cada entrega

Para um mesmo pedido e insumos, medir o trabalho manual e o atendimento pelo Portal. Registrar tempo de espera e de operação humana, intervenções, cliques, informação já disponível que foi solicitada de novo, correções e retrabalho. Conferir a cobertura do pedido e a qualidade com os mesmos critérios. Preservar evidência proporcional de versões, perfil, entradas autorizadas, fontes, julgamentos humanos, medições e arquivos finais. Sinalizar as entradas simuladas e avaliar o cenário real em separado.

| Estado | Prova mínima |
|---|---|
| Planejada | Requisito, entradas, saídas e critério de aceite descritos. |
| Implementada | Código ou pacote versionado que executa a operação. |
| Integrada | Operação alcançável no produto, com persistência, resultado e tratamento de falha. |
| Testada | Teste reproduzível com resultado registrado, incluindo os limites do ambiente usado. |
| Homologada | Execução real pela interface instalada, conferência independente e inspeção dos materiais aplicáveis. |
| Aceita comercialmente | Profissional responsável confirma utilidade, cobertura e qualidade no atendimento acordado. |
