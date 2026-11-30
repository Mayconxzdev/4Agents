# Relatório de Homologação Real — Portal SGI v1.0

- **Data/Hora (UTC):** 2026-11-30 (Multiagente concluído às `22:59:00Z`; Capacitação concluída às `23:39:47Z`)
- **Ambiente:** Python 3.12.10 em `Windows-2025Server-10.0.26100-SP0` (CPU-only no Ollama local, `size_vram=0`)
- **Ollama local (`127.0.0.1:11434`):** Online — modelos: `translategemma:4b, translategemma:12b, nomic-embed-text:latest, qwen3:4b, all-minilm:latest`
- **Resultado geral (homologação real sem mocks):** **APROVADO**

## Resumo das Evidências de Build, Smoke e Testes

- **Build Windows (`scripts/build_windows.ps1`):** `PortalSGI.exe` compilado em `.release/PortalSGI/PortalSGI.exe` (`18.300.656` bytes, exit=0, PyInstaller 6.22.3 + PySide6 6.12.0).
- **Smoke Test isolado (`PortalSGI.exe --data-dir <temp> --smoke <png>`):** `exit=0`, PNG gerado com `64.447` bytes (> 20 KB).
- **Suíte automatizada (`.venv\Scripts\python.exe -m pytest -q`):** **130 passed**, 0 failed, 2 warnings em `102.90 s` (incluindo `test_live_ollama_streaming_when_available` contra Ollama local real).

## Ajustes Reais de Produção Revelados pela Homologação (Zero Mocks)

Durante a execução real em CPU (`qwen3:4b`, `size_vram=0`), a homologação sem mocks identificou e permitiu corrigir 3 problemas reais de produção antes do fechamento:

1. **Prefill em CPU (`sgi/consultation.py:call_model` e `sgi/ai_router.py`):** `num_ctx=16384` alocava ~5,3 GB de KV-cache em CPU e levava >45 s antes do primeiro token. Ajustado `DRAFTING_PROFILE`/`ANALYSIS_PROFILE` para `num_ctx=8192` (com suporte a `opts['num_ctx']` em `profile_for_schema`) e `read=180.0s` em `call_model` para provedores Ollama locais, preservando `DEFAULT_TIMEOUT.read == 45.0` no roteador.
2. **Reparo de citações de fontes no Desktop (`sgi/ai_router.py`):** `ValueError("Modelo citou fonte inexistente")` não acionava o reparo de JSON no modo desktop (`native_context=True`). Incluído reparo listando explicitamente os `allowed_ids` disponíveis para `native_context=True`, mantendo intacto o contrato estrito de 1 chamada dos testes v0.4.
3. **Prevenção de repetição em cursos (`sgi/ai_router.py:_ollama_call`):** incluído `repeat_penalty: 1.1` nas opções do Ollama local após `vesper:curso` atingir `num_predict=6500` na rodada anterior.

## Escopo e Regras Aplicadas

- Bases SQLite temporárias isoladas por empresa (`tempfile.TemporaryDirectory`), sem reutilizar dados locais de desenvolvimento.
- Zero mocks: todas as chamadas ao Ollama local (`127.0.0.1:11434`), sites empresariais (`vesper.ind.br` e `ventrio.ind.br`) e portal oficial MTE (`gov.br`) foram executadas em rede real.
- Todos os arquivos exportados via `export_job_to_folder` (`.docx`, `.xlsx`, `.pptx`, `.pdf`) foram abertos e validados estruturalmente com `python-docx`, `openpyxl`, `python-pptx` e `pypdf`.

---

## Empresa 1: Vesper Indústria e Comércio Ltda

- **Site oficial consultado:** https://vesper.ind.br
- **IA local utilizada:** `qwen3:4b`
- **Status consolidado:** **APROVADO**

### 1. Cadastro Estruturado e Importação Real
- Empresa cadastrada (`id=1`), CNAE principal `2829199 - Fabricação de outras máquinas e equipamentos de uso geral`, 2 CNAEs secundários, UF `SP`, quadro `85`, tempo `0.12 s`.
- Documentos reais importados e indexados: `vesper_indicadores.xlsx` (id=1), `vesper_manual_operacional.docx` (id=2).

### 2. Trabalho Multiagente Cooperativo (Qualidade + SST/NRs + Dados/BI + Síntese Executiva)
- **Status:** `aguardando revisão` (10/10 etapas) em **869.08 s**
- **Etapas planejadas e executadas:** `pesquisa_empresa, normas_fontes, diagnostico, processos, auditoria, nc_5w2h, nrs, perfil_dados, bi_auto, sintese_executiva`
- **Pesquisa real de site:** 2 captura(s) pública(s)
- **Pesquisa real MTE (`gov.br`):** 75 captura(s) oficial(is)
- **JobContext cooperativo:** `sintese_executiva` consumiu `pesquisa_empresa, normas_fontes, diagnostico, processos, auditoria, nc_5w2h, nrs, perfil_dados, bi_auto` (5993 chars); `nc_5w2h` consumiu `diagnostico, processos, auditoria, nrs`; `nrs` consumiu `pesquisa_empresa, normas_fontes, diagnostico, processos`.
- **Quality warnings registrados:** 1
- **Planilhas obrigatórias no ZIP:** `matriz-nrs.xlsx, checklist-auditoria.xlsx, plano-5w2h.xlsx, painel-bi.xlsx` (ausentes: `nenhuma`)
- **Validação estrutural (`export_job_to_folder`):** 30/30 arquivos DOCX/XLSX/PPTX/PDF abertos com sucesso (ZIP CRC OK: `True`).

| Arquivo extraído (principais) | Tamanho (bytes) | Validação | Detalhe |
| --- | ---: | :---: | --- |
| `relatorio-geral.docx` | 93472 | OK | paragrafos=3027, tabelas=6 |
| `checklist-auditoria.xlsx` | 6153 | OK | abas=1 (Checklist), linhas_nao_vazias=19 |
| `plano-5w2h.xlsx` | 6307 | OK | abas=2 (Plano 5W2H, Linhagem), linhas_nao_vazias=7 |
| `matriz-nrs.xlsx` | 9650 | OK | abas=1 (Investigação NR), linhas_nao_vazias=37 |
| `estatisticas.xlsx` | 8532 | OK | abas=1 (Estatísticas), linhas_nao_vazias=85 |
| `painel-bi.xlsx` | 16947 | OK | abas=3 (Resumo Executivo, Séries Mensais, Linhagem), linhas_nao_vazias=117 |
| 10x `relatorio.docx` por etapa + 14x `serie-XX.xlsx` | — | OK | 24/24 abertos com sucesso |

### 3. Trabalho de Capacitação (Agente 04)
- **Status:** `aguardando revisão` (2/2 etapas) em **832.95 s**
- **Etapas:** `pesquisa_empresa, curso`
- **Streaming sem `ReadTimeout`:** OK
- **Metadados do gerador de curso:** estágios=`3` (Outline + 2 Unidades com checkpoints), modelo=`qwen3:4b`, `num_ctx=8192`, unidades retomadas de checkpoint=`0`
- **8 artefatos obrigatórios do curso:** **8/8 presentes** (ausentes: `nenhum`)
- **Validação estrutural (`export_job_to_folder`):** **11/11 arquivos abertos com sucesso** (ZIP CRC OK: `True`).

| Arquivo extraído | Tamanho (bytes) | Validação | Detalhe |
| --- | ---: | :---: | --- |
| `relatorio-geral.docx` | 47234 | OK | paragrafos=61, tabelas=5 |
| `01-pesquisa_empresa/relatorio.docx` | 42210 | OK | paragrafos=24, tabelas=5 |
| `02-curso/relatorio.docx` | 45784 | OK | paragrafos=44, tabelas=5 |
| `plano-de-aula.docx` | 44211 | OK | paragrafos=21, tabelas=10 |
| `apostila.docx` | 44896 | OK | paragrafos=78, tabelas=11 |
| `apostila.pdf` | 17375 | OK | paginas=7, chars=16814 |
| `slides.pptx` | 39261 | OK | slides=7 |
| `caderno-exercicios.docx` | 42994 | OK | paragrafos=19, tabelas=10 |
| `avaliacao.docx` | 42436 | OK | paragrafos=20, tabelas=13 |
| `gabarito.docx` | 43785 | OK | paragrafos=25, tabelas=12 |
| `divulgacao.pdf` | 5086 | OK | paginas=2, chars=2707 |

---

## Empresa 2: Vent Rio Ventilação Industrial Ltda

- **Site oficial consultado:** https://www.ventrio.ind.br
- **IA local utilizada:** `qwen3:4b`
- **Status consolidado:** **APROVADO**

### 1. Cadastro Estruturado e Importação Real
- Empresa cadastrada (`id=1`), CNAE principal `2823200 - Fabricação de máquinas e aparelhos de refrigeração e ventilação para uso industrial e comercial`, 2 CNAEs secundários, UF `RJ`, quadro `60`, tempo `0.12 s`.
- Documentos reais importados e indexados: `vent-rio_indicadores.xlsx` (id=1), `vent-rio_manual_operacional.docx` (id=2).

### 2. Trabalho Multiagente Cooperativo (Qualidade + SST/NRs + Dados/BI + Síntese Executiva)
- **Status:** `aguardando revisão` (10/10 etapas) em **1241.42 s**
- **Etapas planejadas e executadas:** `pesquisa_empresa, normas_fontes, diagnostico, processos, auditoria, nc_5w2h, nrs, perfil_dados, bi_auto, sintese_executiva`
- **Pesquisa real de site:** 2 captura(s) pública(s)
- **Pesquisa real MTE (`gov.br`):** 81 captura(s) oficial(is)
- **JobContext cooperativo:** `sintese_executiva` consumiu `pesquisa_empresa, normas_fontes, diagnostico, processos, auditoria, nc_5w2h, nrs, perfil_dados, bi_auto` (5993 chars); `nc_5w2h` consumiu `diagnostico, processos, auditoria, nrs`; `nrs` consumiu `pesquisa_empresa, normas_fontes, diagnostico, processos`.
- **Quality warnings registrados:** 1
- **Planilhas obrigatórias no ZIP:** `matriz-nrs.xlsx, checklist-auditoria.xlsx, plano-5w2h.xlsx, painel-bi.xlsx` (ausentes: `nenhuma`)
- **Validação estrutural (`export_job_to_folder`):** 30/30 arquivos DOCX/XLSX/PPTX/PDF abertos com sucesso (ZIP CRC OK: `True`).

| Arquivo extraído (principais) | Tamanho (bytes) | Validação | Detalhe |
| --- | ---: | :---: | --- |
| `relatorio-geral.docx` | 97672 | OK | paragrafos=3235, tabelas=6 |
| `checklist-auditoria.xlsx` | 6290 | OK | abas=1 (Checklist), linhas_nao_vazias=23 |
| `plano-5w2h.xlsx` | 6296 | OK | abas=2 (Plano 5W2H, Linhagem), linhas_nao_vazias=7 |
| `matriz-nrs.xlsx` | 9650 | OK | abas=1 (Investigação NR), linhas_nao_vazias=37 |
| `estatisticas.xlsx` | 8533 | OK | abas=1 (Estatísticas), linhas_nao_vazias=85 |
| `painel-bi.xlsx` | 16943 | OK | abas=3 (Resumo Executivo, Séries Mensais, Linhagem), linhas_nao_vazias=117 |
| 10x `relatorio.docx` por etapa + 14x `serie-XX.xlsx` | — | OK | 24/24 abertos com sucesso |

### 3. Trabalho de Capacitação (Agente 04)
- **Status:** `aguardando revisão` (2/2 etapas) em **1111.58 s**
- **Etapas:** `pesquisa_empresa, curso`
- **Streaming sem `ReadTimeout`:** OK
- **Metadados do gerador de curso:** estágios=`3` (Outline + 2 Unidades com checkpoints), modelo=`qwen3:4b`, `num_ctx=8192`, unidades retomadas de checkpoint=`0`
- **8 artefatos obrigatórios do curso:** **8/8 presentes** (ausentes: `nenhum`)
- **Validação estrutural (`export_job_to_folder`):** **11/11 arquivos abertos com sucesso** (ZIP CRC OK: `True`).

| Arquivo extraído | Tamanho (bytes) | Validação | Detalhe |
| --- | ---: | :---: | --- |
| `relatorio-geral.docx` | 46944 | OK | paragrafos=60, tabelas=5 |
| `01-pesquisa_empresa/relatorio.docx` | 42109 | OK | paragrafos=24, tabelas=5 |
| `02-curso/relatorio.docx` | 45653 | OK | paragrafos=43, tabelas=5 |
| `plano-de-aula.docx` | 44574 | OK | paragrafos=22, tabelas=10 |
| `apostila.docx` | 44832 | OK | paragrafos=57, tabelas=12 |
| `apostila.pdf` | 19045 | OK | paginas=8, chars=18983 |
| `slides.pptx` | 39105 | OK | slides=7 |
| `caderno-exercicios.docx` | 42975 | OK | paragrafos=20, tabelas=10 |
| `avaliacao.docx` | 42584 | OK | paragrafos=20, tabelas=13 |
| `gabarito.docx` | 43477 | OK | paragrafos=25, tabelas=12 |
| `divulgacao.pdf` | 4836 | OK | paginas=2, chars=2414 |

---

## Limitações e Ressalvas Conhecidas Nesta Máquina

- **Provedores em nuvem (Gemini, Groq, OpenAI, OpenRouter):** não possuem credenciais externas configuradas nesta máquina de homologação; toda a inferência desta bateria rodou em Ollama local (`127.0.0.1:11434`, `qwen3:4b` em CPU).
- **Latência em CPU local (`size_vram=0`):** trabalhos completos multiagente (10 etapas) levaram 14–21 min e cursos estruturados (Outline + 2 unidades) levaram 13–18 min em CPU; em máquinas com GPU ou provedor nuvem configurado pelo consultor, a latência tende a ser significativamente menor.
- **Aceite comercial / revisão técnica humana:** todos os documentos, planilhas, apresentações e cursos gerados são rascunhos técnicos com aviso de revisão profissional obrigatória; não substituem laudo, parecer jurídico ou certificação.
- **Conteúdo dinâmico (JS/SPA) nos sites públicos:** a captura pública registra HTML visível e metadados (e renderização opcional quando disponível), podendo requerer confirmação manual de escopo real com o cliente.
