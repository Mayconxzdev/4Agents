# Arquitetura e Plano Definitivo do Ecossistema Portal SGI

**Versão de referência:** v1.0+ (em evolução a partir da base entregue no repositório) · **Atualizado em:** 1º de dezembro de 2026

> **Princípio central:** O Portal SGI não é um chatbot genérico nem um fluxo engessado para uma única empresa ou um único modelo de IA. É uma **estação de trabalho autônoma e plugável** onde quatro agentes cooperam sobre uma base única de evidências, funcionando **integralmente sem IA generativa** (em PC comum Windows sem GPU, sem Office e sem internet) e ganhando velocidade, síntese e autoria quando há IA local ou em nuvem disponível.

---

## 1. Diagnóstico do Estado Atual e Travas a Eliminar

A base atual já possui interface Windows nativa (`PySide6`, sem navegador e sem login), fila persistente, isolamento por empresa, roteamento universal de IA (`ai_router.py` + `adaptive_ai.py` com descoberta dinâmica sem listas fixas, catálogo Ollama ao vivo e suporte a OpenAI/Gemini/Anthropic/Groq/OpenRouter/servidores locais), pesquisa empresarial e MTE (`official_nr.py`), indexação Markdown/visão e geração dos 8 artefatos de curso.

Entretanto, para atingir **autonomia total sem depender de IA** e **qualquer segmento empresarial**, restam travas estruturais no núcleo atual:
1. **Planejador e serviço ainda bloqueiam entregas sem IA:** em [autonomy.py](file:///c:/Users/Projeto3/Desktop/Gui/sgi/autonomy.py) e [native_service.py](file:///c:/Users/Projeto3/Desktop/Gui/sgi/native_service.py), quando não há IA configurada, o sistema ainda omite ou trava mapeamento de processos, ações 5W2H, criação de formulários e composição de cursos.
2. **Orquestração baseada em lista fixa de etapas:** os agentes ainda seguem um roteiro pré-codificado por categoria (`qualidade`, `seguranca`, `dados`, `treinamento`), em vez de resolver dinamicamente quais capacidades disponíveis atendem ao pedido e aos dados reais da empresa.
3. **Ausência de grafo de invalidação cruzada e multi-norma:** hoje uma evidência não propaga revisão automaticamente entre agentes (ex.: alteração de um procedimento ainda não invalida seletivamente apenas o formulário, indicador e módulo de curso que dependeram daquela revisão).
4. **Capacidades analíticas, visuais e normativas ainda presas a código Python:** cruzamentos multiplanilha pesados, diagramas de processo (fluxogramas reais em SVG/PNG), controle de validade de documentos e regras normativas por território/setor precisam migrar para motores dedicados e pacotes declarativos.

---

## 2. Salto Arquitetural: Núcleo Desacoplado em 3 Pilares (Zero Hardcode)

Em vez de reescrever os agentes num framework pesado externo ou acoplar o produto a um único provedor, o executor local passa a ser composto por **três camadas universais**:

### 2.1. Registro Dinâmico de Capacidades (*Capability Registry* + Padrão MCP)
Cada capacidade do Portal (leitura de PDF, OCR, DuckDB, busca MTE, geração de fluxograma, motor 5W2H, formulários, composição modular de curso, chamada de IA local/nuvem, conector externo) registra um **contrato declarativo**:
- **Entradas aceitas e saídas produzidas** (esquemas tipados);
- **Pré-requisitos reais:** exige IA? exige rede? exige GPU/VRAM estimada? licença redistribuível?;
- **Modo de degradação:** qual alternativa determinística local assume quando não houver IA ou internet;
- **Auto-teste na abertura:** verificação rápida com entrada mínima para confirmar se a ferramenta está saudável naquela máquina.

Inspirado no padrão **MCP (`fastmcp` / `mcp-agent`)**, o Coordenador não carrega nomes rígidos: ele consulta o registro, monta o grafo de execução viável para o computador e os arquivos atuais e explica com clareza o que rodou no modo determinístico versus o que pede confirmação humana ou IA.

### 2.2. Grafo de Evidências, Multi-Norma e Invalidação Cruzada
Toda afirmação, cálculo, requisito, formulário ou aula guarda **linhagem completa**:
`empresa -> unidade -> documento -> revisão -> página/célula/trecho -> critério/regra -> conclusão -> responsável`.

- **Mapeamento multi-framework:** uma única evidência validada (ex.: registro de treinamento operacional ou calibração de equipamento) pode sustentar simultaneamente **ISO 9001**, **ISO 45001** e **NRs aplicáveis**, sem obrigar o consultor a anexar ou avaliar o mesmo registro múltiplas vezes.
- **Invalidação cirúrgica:** ao subir a revisão `rev 2` de um procedimento ou atualizar uma NR, o grafo marca como **"revisão pendente"** exclusivamente os checklists, formulários, indicadores e unidades didáticas ligados à `rev 1`, preservando intacto tudo o que não foi afetado.

### 2.3. Pacotes Normativos e Setoriais Declarativos (*Rule Packs*)
Regras de aplicabilidade (NRs brasileiras, normas ISO autorizadas, requisitos sanitários, regras estaduais ou de outros países) saem de dicionários hardcoded no Python e passam a viver em **pacotes versionados (JSON/YAML + esquema)**:
- Assunto, território, edição/portaria vigente, fontes oficiais e licença;
- Condições de aplicabilidade (CNAE, porte, máquinas, agentes, altura, espaço confinado, filiais);
- Exceções, documentos exigidos, perguntas de campo e critérios de lacuna (`aplicável`, `inaplicável com justificativa`, `pendente de confirmação`).

---

## 3. Referências de Mercado e Projetos Open-Source (Benchmarking)

O desenho do Portal SGI combina os melhores padrões comprovados em plataformas comerciais e projetos open-source auditáveis no GitHub:

| Referência / Projeto | Categoria | Ideia-chave incorporada ao Portal SGI |
|---|---|---|
| **Qualio** *(eQMS)* & **`dearauditor-qms-baseline` / `unidoc/isms`** *(GitHub)* | Gestão da Qualidade / ISO | Ciclo fechado **Achado -> Causa Raiz -> 5W2H -> Eficácia -> Retreinamento automático** quando um procedimento muda; trilha imutável de revisões. |
| **SafetyCulture (iAuditor)** & **`SafetyMP/Autonomous-EHS-Management` / `Vigilo-EHS`** *(GitHub)* | Inspeção e SST / EHS | Checklists condicionais onde qualquer item "Não Conforme" abre automaticamente uma ação corretiva com evidência, prazo e responsável, além de registros ocupacionais padronizados. |
| **`intuitem/ciso-assistant-community`** & **Eramba** *(GitHub)* | GRC Multi-Norma | Matriz unificada onde um controle/evidência atende múltiplos referenciais ao mesmo tempo e destaca lacunas por maturidade. |
| **`paperless-ngx/paperless-ngx`** *(GitHub)* | Gestão Documental | Caixa de entrada automática (pasta monitorada / arrastar e soltar), classificação automática e controle proativo de **vencimentos** (ASOs, laudos, NRs, calibrações, certificados). |
| **`evidence-dev/evidence`** *(GitHub)* | BI Auditável | Relatórios analíticos reproduzíveis onde cada KPI exposto no painel executivo é rastreável à consulta e às linhas de origem. |

---

## 4. Como os Quatro Agentes Cooperam (Com e Sem IA Generativa)

| Agente | Trabalho real **100% sem IA generativa** | Potencialização **com IA (local ou nuvem)** | Passagem de resultado (Handoff) |
|---|---|---|---|
| **01. Gestão e Qualidade** | Cruza critérios autorizados cadastrados com evidências indexadas (FTS5), monta matriz de requisitos, gera roteiro/checklist de auditoria, estrutura mapa de processos a partir de entradas/saídas/donos confirmados e organiza achados, 5 Porquês e planos 5W2H estruturados. | Redige diagnósticos contextualizados, propõe mapeamento inicial de processos e POPs a partir do acervo da empresa e sintetiza relatórios executivos (com `quality_gate` bloqueante contra alucinações). | Cada achado aponta critério, edição e documento. Procedimento aprovado envia controles e registros ao Agente 03; não conformidades disparam investigação SST (02) e necessidade de treino (04). |
| **02. Segurança e NRs** | Aplica pacotes declarativos de NRs por CNAE, Grau de Risco (NR-04), quadro de funcionários (SESMT/CIPA), equipamentos e exposições informadas; consulta cópia local/MTE com hash SHA-256; gera perguntas de inspeção, lista de documentos faltantes e ações preliminares. | Interpreta textos extensos de portarias/documentos internos, identifica riscos candidatos em relatos livres e redige roteiros de visita técnica específicos por setor. | Marca cada item como `aplicável`, `inaplicável` ou `pendente de verificação`; treinamentos obrigatórios identificados (ex.: NR-10, NR-12, NR-35) seguem direto como demanda para o Agente 04. |
| **03. Documentos, Formulários e BI** | Ingere PDF, Word, Excel, CSV, PPTX e imagens; preserva tabelas em Markdown; valida esquemas condicionais (impedindo referência a campo inexistente); calcula KPIs, variações MoM, desvios de meta e cruzamentos multiplanilha via DuckDB/Polars com linhagem célula-a-célula. | Interpreta cabeçalhos ambíguos, sugere indicadores relevantes a partir das colunas disponíveis, descreve imagens sem OCR via visão local e gera rascunhos de novos formulários. | Formulários exportados (DOCX ou HTML offline) recebem respostas de campo, alimentam automaticamente os indicadores e geram novas evidências auditáveis para os Agentes 01 e 02. |
| **04. Capacitação e Treinamentos** | Compõe cursos completos (apostila, slides, plano de aula, caderno de exercícios, avaliação, gabarito e divulgação) combinando **blocos de acervo didático autorizado** mapeados por objetivo e carga horária — apontando com precisão qualquer objetivo sem conteúdo aprovado. | Pesquisa/redige apostilas extensas, estudos de caso contextualizados para a empresa e questões inéditas por estágios com checkpoint (`Outline -> Unit_i`). | Cada objetivo tem vínculo 1:1 com conteúdo, prática e questão no gabarito; mudanças em procedimentos ou NRs marcam automaticamente os módulos afetados para atualização. |

Cada agente pode rodar isolado ou em cadeia completa. Se um procedimento for rejeitado na revisão humana, os indicadores independentes seguem normalmente, enquanto o formulário e o treinamento ligados àquele procedimento ficam marcados como pendentes com o motivo explícito.

---

## 5. Ecossistema Tecnológico Open-Source por Camada

Critério de entrada: toda biblioteca nova precisa comprovar ganho real, rodar em Windows x64 sem exigir instalação técnica do cliente, funcionar no empacotamento (`PyInstaller`/`Inno Setup`) e ter licença compatível com distribuição comercial.

| Camada | Núcleo base (atual e expandido) | Projetos Open-Source candidatos para integração | Papel no funcionamento offline / com IA |
|---|---|---|---|
| **Ingestão, Parsing e OCR** | `pypdf`, `python-docx`, `python-pptx`, `openpyxl`, `pypdfium2`, `tesserocr`, `SQLite FTS5` | **`docling-project/docling`** *(MIT)*, **`datalab-to/marker`**, **`RapidAI/RapidOCR`** *(Apache 2.0, ONNX em CPU)*, **`sqlite-vec`** | RapidOCR/Docling eliminam a dependência de Tesseract instalado manualmente no Windows e recuperam tabelas complexas em CPU; `sqlite-vec` unifica busca lexical + vetorial no mesmo `.sqlite3`. |
| **Dados, Cruzamentos e BI** | Motor próprio (`analytics.py`), `OpenPyXL` (`painel-bi.xlsx`) | **`duckdb/duckdb`** *(MIT)*, **`pola-rs/polars`** *(MIT)*, padrão **`evidence-dev/evidence`** | DuckDB executa SQL analítico direto sobre múltiplas planilhas `.xlsx`/`.csv` e arquivos grandes com baixíssima memória e linhagem exata de linhas/colunas. |
| **Diagramas e Documentos** | `export_theme.py`, `python-docx`, `python-pptx`, `ReportLab` | **`mingrammer/diagrams`** + **`Graphviz`**, **`@mermaid-js/mermaid-cli`**, **`Typst`** *(Apache 2.0)*, **`Marp`**, **`docxtpl`**, **`LibreOffice`** *(validação visual)* | Fluxogramas reais de processos (SIPOC, BPMN simplificado, Ishikawa) gerados em SVG/PNG e embutidos nos relatórios; Typst entrega apostilas/relatórios PDF com diagramação editorial instantânea em Windows. |
| **Formulários e Campo** | `form_engine.py`, `native_exports.py` | Padrão **`formbricks/formbricks`** / JSON Schema condicional | Formulários preenchíveis no app, em DOCX e em HTML offline auto-contido (para tablets/campo sem internet) com reimportação validada. |
| **Capacitação e Multimídia** | `course_builder.py` (8 artefatos com checkpoints) | **`tunapanda/h5p-standalone`**, **`FFmpeg`**, **`hexgrad/kokoro`** *(82M)* / **`rhasspy/piper`**, **`SYSTRAN/faster-whisper`** | H5P entrega atividades interativas offline; Piper/Kokoro + FFmpeg geram vídeo-aulas narradas dos slides com legenda; `faster-whisper` transcreve áudios de visitas técnicas e reuniões do consultor em texto indexado. |
| **Execução de IA (Universal)** | `ai_router.py` + `adaptive_ai.py` (Ollama + OpenAI/Gemini/Anthropic/compatíveis) | **Ollama**, **`llama.cpp`** server, **LM Studio**, **vLLM**, **Foundry Local** | Descoberta dinâmica de hardware (RAM + GPU/VRAM) e catálogos ao vivo; funciona com qualquer modelo novo ou servidor compatível sem listas fixas. |

---

## 6. Skills de Engenharia e Automação Mapeadas (`skills.sh`)

Para apoiar o desenvolvimento e revisão das próximas etapas do ecossistema, foram verificadas no registro aberto (`npx skills find` / `skills.sh`):
- **Documentação Office & PDF (`anthropics/skills`):** `pptx` (~268,1K installs), `pdf` (~241,6K installs), `docx` (229,8K installs), `xlsx` (209,8K installs), `doc-coauthoring` (108,5K installs).
- **Diagramas e Fluxogramas:** `spillwavesolutions/design-doc-mermaid@design-doc-mermaid` (112,8K installs).
- **Conversão para Markdown:** `firecrawl/anydoc@convert-documents-to-markdown` (14,4K installs).
- **Gestão da Qualidade e Regulatório:** `alirezarezvani/claude-skills@ra-qm-skills` (1,7K installs).

---

## 7. Implantação por Marcos e Critérios Objetivos de Avanço

| Marco | Escopo técnico | Critério de verificação real (sem mocks) |
|---|---|---|
| **M1. Execução Plena Sem IA (Núcleo Determinístico)** | Criar *Capability Registry*; remover bloqueio sem IA em `autonomy.py` e `native_service.py` para processos, 5W2H, formulários e composição modular de cursos; validar referências condicionais antes de salvar formulários. | Em máquina limpa sem rede, sem chave de API e sem Ollama, o consultor anexa documentos autorizados e conclui trabalho completo dos 4 agentes com entrega útil e lista exata de lacunas. |
| **M2. Grafo de Evidências e Invalidação** | Persistir linhagem por afirmação/célula/revisão; implementar mapeamento multi-norma (ISO + NRs) e reabertura seletiva na troca de revisão; integrar controle de vencimentos de documentos. | Trocar um procedimento de `rev 1` para `rev 2` e comprovar que apenas o formulário, indicador e módulo de curso ligados a ele ficam marcados para revisão, preservando o restante. |
| **M3. Dados, Diagramas e Qualidade Visual** | Integrar piloto DuckDB (cruzamento multiplanilha + Pareto + metas), `RapidOCR` embutido (zero instalação manual de Tesseract), geração de fluxogramas (`Graphviz`/`Mermaid`) e melhoria editorial DOCX/PPTX/PDF (`Typst`/validação visual). | Cruzar duas planilhas inéditas com colunas variadas e recalcular célula a célula; abrir relatório com fluxograma embutido e PDF de apostila sem cortes visuais em leitor independente. |
| **M4. Pacotes Normativos Declarativos e Curso Extenso** | Migrar regras de NRs/setores para pacotes declarativos versionados; habilitar composição de curso 8 h por acervo aprovado (sem IA) e por autoria assistida (com IA + checkpoints) + piloto opcional `faster-whisper` / `H5P` / `Piper`+`FFmpeg`. | Aplicar o motor em empresa de serviços e comércio multi-filial sem alterar código; concluir curso de 8 h com todos os 8 artefatos revisados por instrutor. |
| **M5. Homologação Adversa, Instalador Multi-Ambiente e Aceite** | Gerar instalador único (`Inno Setup`) com componentes offline verificados; executar bateria em empresas inéditas, hardware variado e dados adversos; validar os 15 critérios finais com o cliente. | 100% dos fluxos executados pelo `.exe` instalado em conta comum do Windows, com backup restaurado, isolamento comprovado e aceite formal do consultor/cliente. |

---

## 8. Matriz de Generalização, Dados Adversos e Aceite (0–15)

### 8.1. Generalização por Empresas e Hardware
- **Regressão industrial:** **Vesper** (`vesper.ind.br`) e **Vent Rio** (`ventrio.ind.br`) permanecem como linha de base contínua (inclusive para prevenir falhas históricas como condição inválida em formulário ou citação sem lastro).
- **Novos perfis obrigatórios antes do aceite final:** (1) prestadora de serviços sem fábrica; (2) comércio com múltiplas filiais e centros de distribuição; (3) **piloto em empresa inédita** escolhida pelo consultor com documentos reais autorizados.
- **Perfis de computador:** Windows x64 de entrada (8 GB RAM, sem GPU dedicada, sem Office, sem permissão de administrador), máquina intermediária (16 GB RAM) e máquina com GPU dedicada / nuvem. Medir picos de RAM, disco temporário e tempo por trabalho.

### 8.2. Testes com Dados Adversos (Anti-Silêncio)
- PDF 100% escaneado sem OCR disponível; planilha com cabeçalho na linha 4, células vazias, fórmulas sem cache, unidades incompatíveis (`%` vs absoluto) ou linhas duplicadas; documento de outra empresa misturado; procedimento revogado; site dinâmico indisponível.
- **Comportamento exigido:** o sistema nunca inventa números ou normas; entrega o que é determinístico e exibe perguntas objetivas apenas para o que muda uma decisão.

### 8.3. Piloto Integrado de Ponta a Ponta (Prova de Cooperação)
Em uma empresa inédita: abrir um achado de auditoria -> vincular ao critério autorizado -> verificar impacto ocupacional (Agente 02) -> emitir plano 5W2H -> gerar e preencher o formulário de verificação -> conferir o recálculo automático no indicador (`painel-bi.xlsx`) -> gerar a orientação/treinamento da equipe -> subir nova revisão do procedimento e confirmar a invalidação seletiva dos itens dependentes.
