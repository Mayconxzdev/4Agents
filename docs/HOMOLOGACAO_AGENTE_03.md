# Homologação — Agente 03 (Gestão Documental, Formulários, Processos, Dados e Indicadores)

Este documento registra a conclusão profissional do **Agente 03 do Portal SGI**, incluindo a avaliação comparativa de ferramentas open source, as capacidades implementadas e as evidências reais de validação com planilhas desconhecidas, formulários alimentando indicadores, troca de revisão com atualização seletiva e execução pela interface Windows.

## 1. Avaliação Comparativa de Ferramentas Open Source (Arquitetura Local-First)

Para atender computadores Windows corporativos com ou sem GPU e manter o instalador enxuto, avaliamos comparativamente as ferramentas mais recentes de leitura documental, OCR, busca e ETL/BI:

| Camada | Alternativas Avaliadas | Escolha Adotada no Portal SGI e Justificativa |
| :--- | :--- | :--- |
| **Parsing de Layout / PDF / Office** | `Docling`, `PyMuPDF`, `pdfplumber`, `pypdf` + `python-docx` + `openpyxl` + `python-pptx` | Núcleo nativo leve com **`pypdf` + `pypdfium2` + `python-docx` + `openpyxl` + `python-pptx` + parser próprio (`sgi/document_extractor.py`)** para extração de seções, listas, pares chave-valor e tabelas sem impor gigabytes de PyTorch/modelos de layout; arquitetura preparada para plugar parsers externos opcionais. |
| **OCR e Visão** | `RapidOCR (ONNX PP-OCRv4)`, `Tesseract/tesserocr`, Modelos de Visão Locais (Ollama) | **`pypdfium2` + `Tesseract/tesserocr` offline (`sgi/indexing.py`)** complementado por modelo de visão local loopback (Ollama) quando disponível no hardware, sem envio remoto de documentos privados. |
| **Pesquisa e Ranqueamento** | `SQLite FTS5 (BM25)` vs servidores externos (`Elasticsearch`, `Qdrant`) | **Busca híbrida local embarcada**: `SQLite FTS5` (tokenização `unicode61 remove_diacritics 2`, BM25, isolado por `company_id` e `scope_id`) + cobertura lexical multi-termo + reranking semântico local opcional (`sgi/semantic.py`), em um único arquivo SQLite portátil. |
| **ETL, Qualidade de Dados e BI** | `DuckDB`, `Polars`, `pandas`, Engine `Decimal` dedicada | Engine determinística própria baseada em **`Decimal` + `openpyxl` + `csv` (`sgi/analytics.py`, `sgi/data_intelligence.py`)**: garante exatidão financeira/métrica sem erro de ponto flutuante, detecção de cabeçalhos deslocados, rastreabilidade célula-a-célula (`B5`, `A4`), validação dimensional de unidades e trava explícita de ambiguidade — sem exigir DuckDB/Polars binários ou conhecimento de SQL pelo usuário. |
| **Gráficos e Entregáveis** | `matplotlib` vs `Pillow` + `openpyxl.chart` + `python-docx` | **`Pillow` (`sgi/data_visuals.py`) + gráficos nativos do Excel (`openpyxl.chart`) + relatórios Word embutidos (`sgi/data_exports.py`)**: gera dashboards PNG limpos e arquivos 100% editáveis em qualquer PC Windows sem Office instalado. |

## 2. Capacidades Concluídas no Agente 03

1. **Gestão Documental Completa (`sgi/native_service.py`, `sgi/data_intelligence.py`, `sgi/search.py`):**
   - **Importação individual e em lote** (`import_files`) com classificação documental automática (`classify_document`), deduplicação por `SHA-256` e detecção de quase-duplicidades por 3-gramas textuais (`find_document_duplicates`).
   - **Busca híbrida e consulta fundamentada** (`hybrid_search_documents`, `build_grounded_qa`): combina SQLite FTS5 BM25 isolado por estabelecimento (`scope_id`), fallback multi-termo para perguntas em linguagem natural e reranking semântico local opcional (`hibrida_fts5_semantica` / `lexical_fts5`), citando documento, localização e `SHA-256` sem inventar respostas ausentes e respeitando estritamente os documentos vinculados ao trabalho.
   - **Comparação de revisões e documentos** (`compare_documents`, `compare_company_documents`) e **preenchimento automático de modelos DOCX** (`autofill_docx_template`, capacidade `preencher_modelo`) substituindo marcadores `{{chave}}` e `[CHAVE]` sem inventar dados faltantes.
2. **Formulários Dinâmicos Integrados a Indicadores (`sgi/form_engine.py`, `sgi/native_review.py`):**
   - Novo tipo de campo **`calculated`** com parser AST seguro (suportando `+`, `-`, `*`, `/` apenas sobre campos numéricos/calculados anteriores, sem `eval()`), além de regras `min_value`, `max_value`, `pattern` e visibilidade condicional.
   - **Reimportação e Exportação (`export_form_submissions_file`, `import_form_submissions`):** exporta respostas para `.xlsx`/`.csv`, valida planilhas reimportadas e deduplica registros já armazenados.
   - **Alimentação Automática de Indicadores (`bind_form_indicator`, `_sync_form_indicator`):** toda submissão preenchida pela aplicação ou reimportada via planilha recalcula automaticamente o `Indicator` e os `Measurement` mensais (`soma`, `média`, `contagem`, `percentual`, variação MoM % e status frente à meta), registrando a linhagem no Evidence Graph (`form_indicator:{id}`).
3. **Auditoria de Dados Tabulares e Cruzamento Multi-Fonte (`sgi/analytics.py`, `sgi/data_intelligence.py`, `sgi/autonomy.py`):**
   - Detecção automática de **cabeçalhos deslocados** (`auto_detect_header=True`), múltiplas abas, formatos CSV/XLSX, tipos de colunas, **unidades detectadas**, **conflitos de unidades na mesma coluna**, células faltantes, linhas duplicadas exatas e **registros contraditórios** (ex.: mesma chave com valores divergentes) com coordenadas físicas exatas (`C8`, `D9`, etc.).
   - **Descoberta de relacionamentos e cardinalidade** (`1:1`, `1:N`, `N:1`, `M:N`): bloqueia automaticamente cruzamentos ambíguos com múltiplas chaves candidatas ou unidades incompatíveis (`R$` vs `kg`), solicitando apenas a confirmação objetiva via lacunas guiadas (`missing_questions`).
   - **Cálculos verificáveis com linhagem celular (`cruzamento_dados`):** soma/subtração/razão/percentual com conversão dimensional explícita (ex.: `t` <-> `kg`), variação MoM %, metas, tendência e registro de linhas, colunas e células físicas das fontes A e B, além de atualização seletiva no Evidence Graph (`replace_document` + `replay_affected`).
4. **Dashboards e Exportadores Editáveis (`sgi/data_visuals.py`, `sgi/data_exports.py`, `sgi/native_exports.py`):**
   - Geração automática de `dashboard-bi.png`, `relatorio-bi.docx`, `cruzamento-dados.xlsx` (4 abas + gráfico nativo + linhagem celular), `dashboard-cruzamento.png`, `qualidade-dados.png`, `relatorio-cruzamento.docx`, `consulta-documental.xlsx/.docx` e modelos preenchidos `.docx`.

## 3. Evidências de Homologação e Interface Windows

Executados na suíte `tests/test_agent03_data_forms_suite.py` (em modo estritamente simbólico/offline, com rede bloqueada):

- **Planilhas sujas desconhecidas:** cabeçalho na linha 4, unidades `kg`/`t`/`min` na mesma coluna, célula vazia em `C8`, linha duplicada em `[5, 6]` e registro contraditório `L-04` em `D9`/`E9` detectados com coordenadas físicas exatas.
- **Cruzamento multi-fonte (`producao_mensal.xlsx` deslocada × `refugo_mensal.csv` `;`):** conversão segura `t`/`kg`, cálculo percentual (`2,0%`, `3,0%`, `2,0%`) idêntico ao cálculo `Decimal` independente, trava de soma entre `R$` e `kg` e trava de múltiplas chaves candidatas.
- **Formulário -> Indicador -> UI Windows:** formulário derivado do documento real, preenchido com campo `calculated` (`98%` e `96%` em jan/2026 = média `97,0%`) e reimportado via XLSX (`90,0%` em fev/2026), atualizando o `Indicator` e exibido no card **Indicadores e medições (BI)** na tela **Revisão e acervo** do PySide6.
- **Alteração de revisão e atualização seletiva:** substituição da revisão de `lotes_recebidos.xlsx` (`replace_document`) invalidou apenas `bi_auto`/`cruzamento_dados` (preservando `preencher_modelo` válido), e `replay_affected` recalculou apenas os dependentes (`0,90` -> `0,96`).
- **Leitores independentes & Smoke test:** todos os `.xlsx`, `.docx` e `.png` abertos e validados com `openpyxl`, `python-docx` e `Pillow`; `native_main.py --smoke` finalizado com `exit=0`.
