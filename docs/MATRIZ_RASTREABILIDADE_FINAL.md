# Matriz de Rastreabilidade Final — Portal SGI v2.0.0

Este documento rastreia os requisitos capturados diretamente nos **cinco áudios originais**, no plano mestre [`PLANO_ECOSSISTEMA_SGI.md`](PLANO_ECOSSISTEMA_SGI.md) e nas etapas de entrega até os módulos, fluxos de tela, entregáveis e evidências executadas na versão **2.0.0**.

> **Separação entre validação técnica e aceite comercial:** Os testes automatizados e simulações cegas comprovam funcionamento técnico sem dependência de empresas fixas. A aprovação comercial final cabe exclusivamente à contratante após validação com seus clientes reais (como Vesper e Vent Rio) e na estação de trabalho definitiva.

---

## 1. Rastreabilidade Direta dos Áudios Originais

| Origem (Áudio) | Pedido / Requisito Literal Identificado | Domínio / Implementação no Sistema | Fluxo na Interface | Entregáveis Associados | Evidência de Homologação |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Áudio 0 — Abertura** | Sistema de consultoria dividido em 4 pacotes/especialidades para atender empresas diferentes com apoio de agentes dedicados. | Núcleo autônomo (`sgi/autonomous.py`), contrato de metas (`sgi/goals.py`), registro de capacidades (`sgi/capability_registry.py`) e coordenador cooperativo (`sgi/routine_coordinator.py`). | Abas `Visão geral`, `Novo trabalho` e `Rotina e Automação`. | Pacote integrado interdisciplinar (PDF, PPTX, HTML, SVG, XLSX, DOCX). | `tests/test_phase1_contracts.py`, `tests/test_routine_cooperation_suite.py` e `tests/test_final_homologation_blind_battery.py`. |
| **Áudio 1 — Pacote 1 (Gestão / ISO)** | Montar especialistas por normas de gestão (**ISO 9001, ISO 14001, ISO 45001, 80079-34**) para diagnóstico, criação documental, auditorias, ferramentas da qualidade, indicadores e etapas de implantação. | Agente 01 (`sgi/quality_engineering.py`, `sgi/agent_01_quality.py`, `sgi/iso_criteria.py`): contexto, diagnóstico, requisitos, matrizes, SIPOC, BPMN/fluxogramas, SPC/Cpk, FMEA (AP), 5W2H, CAPA 8D e auditoria assistida. | `Empresas`, `Novo trabalho` (Gestão/Qualidade) e `Revisão e acervo`. | Relatórios técnicos PDF, diagramas SVG/Mermaid, matrizes XLSX/DOCX, planos de auditoria e 5W2H/8D. | `tests/test_agent01_quality_suite.py`, `docs/HOMOLOGACAO_AGENTE_01.md` e bateria cega industrial/serviços/logística. |
| **Áudio 2 — Pacote 3 (GED / Dados / Relatórios)** | Gestão Eletrônica de Documentos (GED) construída sobre os pacotes anteriores, visualizador, preenchimento de formulários, gráficos, indicadores e geração de relatórios. | Agente 03 (`sgi/data_intelligence.py`, `sgi/form_engine.py`, `sgi/ocr_pipeline.py`, `sgi/indexing.py`, `sgi/editorial_design.py`): importação unitária/lote, OCR, extração tabular, busca híbrida FTS5/vetorial, formulários condicionais/fórmulas e painéis. | `Revisão e acervo`, busca global (`Ctrl+K`) e exportação adaptativa. | Formulários operacionais PDF, dashboards HTML/SVG, planilhas tratadas XLSX (`safe_excel_value`) e relatórios executivos. | `tests/test_agent03_data_forms_suite.py`, `docs/HOMOLOGACAO_AGENTE_03.md` e validação matemática em `Decimal` na empresa de Tecnologia. |
| **Áudio 3 — Pacote 2 (SST / NRs)** | Conferência das **Normas Regulamentadoras NR-1 a NR-38** do MTE conforme perfil, **CNAE**, ramo e condições reais da empresa, identificando documentação mínima obrigatória. | Agente 02 (`sgi/official_nr.py`, `sgi/nr_rule_packs.py`, `sgi/nr_investigation.py`, `sgi/norms.py`): discovery oficial MTE, vigência/portarias, Rule Packs versionados, SESMT/CIPA, investigação por estabelecimento/unidade, atividades e exposições. | Seleção de empresa + `Unidades` (`estabelecimento`/`unidade`) + `Novo trabalho`. | Matriz de enquadramento NR-01 a NR-38 por estabelecimento, justificativas de aplicabilidade, lacunas e documentos mínimos. | `tests/test_agent02_sst_suite.py`, `docs/HOMOLOGACAO_AGENTE_02.md` e bateria cega em Metalurgia, Varejo Multiunidade, Serviços, Construção e Agricultura. |
| **Áudio 4 — Pacote 4 (Capacitação e Cursos)** | Fornecer norma autorizada, tema ou ementa e gerar o curso completo com **apostila**, **apresentação** *"e, se for possível, até vídeo e material de divulgação"*. | Agente 04 (`sgi/course_builder.py`, `sgi/course_pedagogy.py`, `sgi/editorial_design.py`, `sgi/export_pptx.py`): pesquisa/validação de fontes, `TimeBudget`, `LearningGraph`, roteiro didático, apostila PDF, slides PPTX com notas do instrutor, avaliações e roteiro audiovisual. | `Novo trabalho` (Capacitação) e exportação editorial (`Apostila` + `PPTX`). | Apostilas PDF (2h e 8h), apresentações PPTX 16:9, banco de questões com gabarito e revisão de consistência cruzada. | `tests/test_agent04_courses_suite.py`, `docs/HOMOLOGACAO_AGENTE_04.md` e auditoria pedagógica/visual 2h e 8h na bateria final. |

---

## 2. Rastreabilidade Arquitetural e Operacional (Etapas Transversais)

| Pilar (`PLANO_ECOSSISTEMA_SGI.md`) | Capacidade Implementada | Módulos Principais | Evidência de Aceite Técnico |
| :--- | :--- | :--- | :--- |
| **Isolamento Multi-Empresa e Multi-Unidade** | Segregação estrita no banco SQLite (`company_id`, `scope_id`), detecção de CNPJ inválido (dígito verificador mod-11) e bloqueio de mistura entre Matriz/Filial/CD. | `sgi/models.py`, `sgi/enterprise_memory.py`, `sgi/native_service.py` | Verificado em `Rede Mercantil Sul Varejo Ltda` (Filial vs CD) e `Grupo Polar Refrigeração Ltda` (zero vazamentos). |
| **Perfis de Execução & Zero Alucinação** | `SYMBOLIC`, `LOCAL_AI`, `CLOUD_AI`, `AUTO`; perguntas indispensáveis quando faltam insumos; cálculo exato com `Decimal`; separação entre fato, inferência e lacuna. | `sgi/goals.py`, `sgi/deterministic_work.py`, `sgi/ai_router.py` | Bateria `test_final_homologation_blind_battery.py` rodando com rede HTTP bloqueada (`monkeypatch` em `httpx`). |
| **Privacidade, LGPD e Segurança** | Documentos `[local]` nunca enviados à nuvem; anonimização contextual de CPF/e-mail; neutralização de fórmulas CSV/Excel (`'=`); proteção Zip Slip na restauração; backups sem `.env`/chaves. | `sgi/agent_03` / `lgpd_contextual_nlp_execute`, `sgi/export_theme.py`, `sgi/windows_distribution.py` | `test_security_prompt_injection_lgpd_external_block_connectivity_and_restore` (`3 passed` na bateria final). |
| **Ecossistema Tecnológico Adaptativo** | Registro de capacidades, catálogo dinâmico, Discovery Lab e roteamento adaptativo por hardware/modelo local (`Ollama`) com fallback determinístico. | `sgi/capability_registry.py`, `sgi/ecosystem_catalog.py`, `sgi/discovery_lab.py`, `sgi/adaptive_ai.py` | `tests/test_adaptive_ecosystem_suite.py` e sonda controlada real com Ollama (`qwen3.5:4b` e `qwen3:4b`). |
| **Cooperação e Automação da Rotina** | Planejamento multidomínio por intenção ou alerta de indicador, pastas monitoradas autorizadas, radar de vencimentos com agenda `.ics` e revisão consolidada humana obrigatória. | `sgi/routine_coordinator.py`, `sgi/routine_automation.py`, `sgi/native_review.py` | `tests/test_routine_cooperation_suite.py` e telemetria real em `Clínica VidaPlena` e `FundiNorte`. |
| **Experiência Windows e Qualidade Editorial** | Aplicativo desktop PySide6 nativo sem Python/Office/Docker, busca `Ctrl+K`, atalhos `Ctrl+N`/`F1`, escala `115%` e Alto Contraste WCAG, instalador `Inno Setup`, snapshot automático em upgrade e rollback. | `native_main.py`, `native_ux_polish.py`, `sgi/editorial_design.py`, `sgi/editorial_qa.py`, `sgi/windows_distribution.py` | `verify_clean_windows_install.ps1` (limpo, upgrade `1.2.0 -> 2.0.0`, desinstalação silenciosa) e inspeção visual real dos PNGs. |

---

## 3. Itens Pendentes de Confirmação Comercial (Escopo da Contratante)

Os pontos abaixo dependem exclusivamente de validação comercial, jurídica ou fornecimento de acervos pela profissional/contratante, não sendo assumidos automaticamente pelo software:

1. **Texto normativo licenciado da ISO/IEC 80079-34 (Atmosferas Explosivas):** O sistema possui estrutura de critérios e metadados compatível, mas **não redistribui texto integral protegido por direitos autorais** da ABNT/ISO. Caso a consultora atue com clientes certificados nessa norma, deverá importar ou anexar os critérios autorizados da sua licença.
2. **Prioridade comercial de vídeo final e peças de divulgação (Áudio 4):** O áudio original pediu cursos com apostila e apresentação *"e, se for possível, até a construção já do vídeo e material de divulgação"*. O Portal SGI gera o plano pedagógico completo, apostila PDF, slides PPTX com notas de narração e estrutura de roteiro; a renderização de vídeo MP4 narrado/editado ou peças gráficas publicitárias externas não foi empacotada no instalador offline (`107,90 MB`) para manter leveza e ausência de dependências pesadas (`FFmpeg`/TTS pesado), cabendo à contratante confirmar se o formato atual (apostila + slides + roteiro + kit didático) encerra o escopo ou se deseja orçamento/módulo complementar.
3. **Homologação prática com dados reais da Vesper e Vent Rio:** Por sigilo e separação de ambientes, a homologação definitiva usou apenas perfis sintéticos inéditos. A validação final com documentos confidenciais reais dessas clientes deve ser conduzida diretamente pela consultora na sua máquina Windows.
4. **Parecer legal, certificação e assinatura técnica:** Todo documento, enquadramento de NR ou plano de ação gerado sai em modo de **revisão obrigatória**, cabendo à profissional habilitada assinar, datar e assumir responsabilidade técnica (ART/RT/SESMT).


## Adendo de rastreabilidade — Missão 13A (03/12/2026)

Preserva-se a matriz histórica. Este adendo registra exclusivamente evidências novas, não uma nova homologação comercial. Objetivos resumidos dos áudios 0–4 conforme missão; transcrições integrais não foram revalidadas nesta execução.

| Áudio | Requisito preservado | Evidência nova / pendência |
|---|---|---|
| 0 | Quatro especialidades cooperativas | Pedido único executado na GUI Windows offline, 4 domínios e 7 resultados; nuvem multicloud pendente. |
| 1 | Gestão e ISO 9001/14001/45001/80079-34 | Auditoria sintética exportada; sem redistribuição de normas, julgamento profissional preservado. Benchmark remoto pendente. |
| 2 | GED, formulários, indicadores e relatórios | Formulário e indicador (total 20) exportados; novos testes de visão, OCR parcial, escopo e cache. |
| 3 | SST/NRs | Resultado NR sintético exportado, revisão técnica obrigatória; sem validação comercial. |
| 4 | Curso, apostila, apresentação, vídeo e divulgação quando viável | Curso e pacote gerados pelo pipeline existente no teste Windows; não se declara homologação visual integral nem novas rotas STT/TTS/imagem. |

[Evidências da fase 13A](evolucao/FASE_13A/REVISAO_EXECUCAO_2026-12-03.md). Status geral: parcial, 326 testes aprovados/1 ignorado; sem credenciais externas, sem inferência remota autenticada. A versão congelada do instalador permanece inalterada.


## Adendo Missao 13B (03/12/2026)

Objetivos dos audios 0-4 mantidos, sem presumir transcricoes nao acessadas:
- 0: registro, coordenador e fila compartilhados preservados; extensao integrada.
- 1: capacidades de gestao e normas mantidas; verificacao SHA-256 apoia acervo, nao certifica conformidade.
- 2: nova capacidade integridade_documental, com revisao, hash e exportacao rastreavel.
- 3: SST/NRs mantidos; nenhuma conclusao normativa automatica nova.
- 4: cursos e exportacoes existentes preservados pela regressao; nenhuma nova homologacao de video/audio.

Evidencia: docs/evolucao/FASE_13B/REVISAO_EXECUCAO_2026-12-03.md. 347 testes aprovados, 1 ignorado; homologacao parcial, MCP externo/sandbox de terceiros pendentes.


## Adendo Missao 14 (04/12/2026)

| Audio | Requisito preservado | Evidencia nova / pendencia |
|---|---|---|
| 0 | Quatro especialidades integradas | Fila e coordenador compartilhados; worker e sub-tarefa do trabalho, nao uma segunda fila. |
| 2 | GED, formularios, indicadores e relatorios | Rasterizacao real de paginas de PDF com checksum, progresso e cancelamento; documento privado recusado. |
| 4 | Curso, apostila, apresentacao, video e divulgacao | Renderizacao de PDF habilitada como servico; video/audio continuam sem rota nova. |

Evidencia: docs/evolucao/FASE_14/README.md. Worker local separado homologado; hospedagem remota gratuita bloqueada por ausencia de conta autorizada e por limites verificados (Cloudflare Free: 10 ms de CPU; Render Free: 512 MB e hibernacao). Instalador congelado inalterado.
