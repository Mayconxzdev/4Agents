# Pesquisa de Ecossistema Adaptativo — Portal SGI (2025/2026)

**Data de referência:** Dezembro de 2026  
**Escopo:** Mapeamento técnico de fontes de descoberta, runtimes locais, ferramentas determinísticas, modelos compactos em PT-BR, taxonomia de artefatos e critérios de qualificação segura para o **Discovery Lab** e o **Catálogo Adaptativo** do Portal SGI em Windows x64.  
**Alinhamento arquitetural:** [PLANO_ECOSSISTEMA_SGI.md](PLANO_ECOSSISTEMA_SGI.md) · [NUCLEO_AUTONOMO_UNIVERSAL.md](NUCLEO_AUTONOMO_UNIVERSAL.md) · `sgi/capability_adapters.py` · `sgi/adaptive_ai.py`.

> **Princípio de engenharia:** O Portal SGI opera como sistema local de execução em Windows x64 com quatro perfis formais (`simbolico`, `sem_ia_generativa`, `ia_local`, `ia_externa`). Nenhuma ferramenta, modelo, skill ou servidor MCP descoberto na internet entra em produção automaticamente; toda adoção passa por verificação de origem, licença (código, pesos e vozes separadamente), integridade, vulnerabilidades, benchmark em PT-BR e aprovação explícita com suporte a reversão (*rollback*).

---

## 1. Mapa de Ecossistemas de Descoberta (Fontes Candidatas para o Discovery Lab)

A descoberta tecnológica do Portal SGI precisa cruzar múltiplos registros sem ficar presa a uma lista estática de modelos ou bibliotecas. Cada ecossistema abaixo expõe metadados em formatos distintos e deve ser consumido pelo `Discovery Lab` em modo **somente leitura de metadados** (com fallback determinístico offline em cache/snapshot versionado).

| Ecossistema / Catálogo | Tipo de Artefato | Endpoint / Mecanismo de Descoberta | Metadados-Chave Extraíveis | Viabilidade Offline (Snapshot) | Papel no Discovery Lab |
|---|---|---|---|---|---|
| **GitHub Releases & Repos** | Código, binários Windows (`.exe`/`.zip`), ferramentas CLI | API REST `api.github.com/repos/{owner}/{repo}/releases` | Versão, tag, assets Windows x64, `SHA-256`, licença SPDX, atividade/manutenção | Alta (cache JSON + digest) | Origem primária de binários standalone (`Typst`, `llama.cpp`, `whisper.cpp`, `Pandoc`) e código-fonte. |
| **GitLab Projects & Registry** | Código, pacotes privados/corporativos, proxy de registros | GitLab REST API v4 (`/projects`, `/packages`, `/releases`) | Releases, proxy PyPI/npm, scan de vulnerabilidades, escopo de token | Alta (mirror/proxy interno) | Alternativa corporativa/on-premise para empresas que mantêm artefatos e pacotes internos fora do GitHub. |
| **Hugging Face Hub & Spaces** | Pesos de modelos (`.gguf`, `.onnx`, `.safetensors`), datasets, demos | Hub API (`huggingface.co/api/models`, `huggingface_hub`) | Model Card, licença de pesos, parâmetros, arquitetura, idiomas, tags `gguf`/`onnx` | Alta (snapshot de model cards + pesos locais) | Fonte primária para modelos abertos de NLP, OCR/VLM, embeddings, rerankers, TTS/STT e SLMs PT-BR. |
| **PyPI (Python Package Index)** | Bibliotecas Python (`.whl`) | JSON API (`pypi.org/pypi/{pkg}/json`) e Simple API | Versões, `requires_python`, dependências, wheels Windows x64, `SHA-256`, licença | Alta (`pip download` / wheelhouse local) | Origem principal de capacidades Python empacotadas no ambiente `.venv` do Portal SGI. |
| **npm Registry** | Ferramentas CLI JS/TS, renderizadores (`Marp`), servidores MCP | `registry.npmjs.org/{pkg}` | `dist-tags`, histórico de versões, licença, mantenedores, tarballs + integridade | Média (bundle/binário pré-compilado) | Descoberta de ferramentas auxiliares (`Marp CLI`, componentes web/H5P) e servidores MCP em Node.js. |
| **Conda / conda-forge** | Pacotes científicos com binários nativos C/C++ (Cairo, Pango, OpenCV) | `repodata.json` por canal (`win-64`) | Compatibilidade ABI Windows, dependências nativas, licença, builds reproduzíveis | Média (pacotes empacotados) | Referência para dependências nativas difíceis no Windows (ex.: `WeasyPrint`/Pango/Cairo, compiladores). |
| **WinGet (`winget-pkgs`)** | Instaladores e binários Windows oficiais | Manifestos YAML em `microsoft/winget-pkgs` / CLI `winget` | ID do pacote, versão, URL oficial do instalador, `InstallerSha256`, licença | Média (manifestos locais) | Detecção e preparação opcional de binários Windows (`FFmpeg`, `Tesseract`, `Ollama`, `Pandoc`, `Graphviz`). |
| **Ollama Registry & API Local** | Modelos GGUF prontos para inferência local | Local `http://127.0.0.1:11434/api/tags` + `ollama.com/search` | Modelos instalados, tamanho em disco, família, quantização, capacidades (`tools`, `thinking`, `vision`) | Total no runtime local (`127.0.0.1`) | Runtime local principal já integrado ao Portal (`sgi/ai_router.py` e `sgi/adaptive_ai.py`). |
| **OpenRouter & Cloud Presets** | Catálogo unificado de modelos em nuvem (preço, contexto, modalidades) | `openrouter.ai/api/v1/models` + `CLOUD_PRESETS` (`sgi/adaptive_ai.py`) | Preço por token, janela de contexto, suporte a JSON/tools/vision, provedor | N/A (apenas perfil `ia_externa` consentido) | Comparação de custo/qualidade para perfil 4 (`ia_externa`), sempre bloqueado para documentos `local`. |
| **MCP Registry Oficial** | Manifestos `server.json` de servidores MCP | API REST somente leitura `registry.modelcontextprotocol.io/v0.1/servers` | Namespace verificado (GitHub/DNS), transporte (`stdio`/`http`), referência npm/PyPI/OCI | Alta (catálogo em cache) | Fronteira de descoberta de conectores externos (ERP, GED, e-mail, agendas) sujeitos a aprovação explícita. |
| **Skills.sh / Agent Skills (`agentskills.io`)** | Pacotes procedurais `SKILL.md` + scripts/referências | Catálogos `skills.sh`, `agentskills.io`, extensão MCP SEP-2640 (`skills/list`, `skills/get`) | `name`, `description`, `license`, `allowed-tools`, `SHA-256` | Alta (somente engenharia/dev) | **Classificados como `dev_skill`**: servem como referência de engenharia e QA, **nunca** como runtime automático de cliente. |

---

## 2. Matriz Comparativa Estruturada por Domínio de Capacidade (2025/2026)

> **Convenção de licenças:** Sempre distinguimos **licença de código** e **licença de pesos/vozes**. Licenças com restrição comercial (`CC BY-NC`, `Open RAIL-M` com teto de receita, ou termos proprietários) são sinalizadas explicitamente para impedir contaminação do pacote comercial do Portal SGI.

### 2.1. Runtimes Locais de Inferência (Windows x64)

| Runtime | Origem | Licença (SPDX) | Hardware / RAM / VRAM | Prontidão PT-BR | Viabilidade Offline (Win x64) | Maturidade & Recomendação Portal SGI |
|---|---|---|---|---|---|---|
| **Ollama** | GitHub / WinGet | `MIT` | CPU (4–16 GB RAM) ou GPU NVIDIA/AMD/Vulkan (4–64 GB VRAM) | Depende do modelo GGUF | **Total** (serviço local `127.0.0.1`) | **Muito Alta.** Runtime local padrão já integrado ao Portal SGI. |
| **llama.cpp** | GitHub (`ggml-org/llama.cpp`) | `MIT` | CPU AVX2/AVX-512 (2–16 GB RAM) + CUDA / Vulkan / SYCL | Depende do modelo GGUF | **Total** (binário C/C++ nativo) | **Muito Alta.** Base técnica do Ollama; excelente alternativa embarcada sem daemon extra. |
| **ONNX Runtime + DirectML** | GitHub / PyPI (`onnxruntime`, `onnxruntime-directml`) | `MIT` | CPU leve (1–4 GB RAM) + qualquer GPU DX12 (NVIDIA/AMD/Intel) via DirectML | Agnóstico (embeddings, OCR, rerank, NER) | **Total** (wheels Win x64) | **Muito Alta.** Padrão recomendado para ML **não-generativo** local (perfil 2: `sem_ia_generativa`). |
| **OpenVINO** | GitHub / PyPI (`openvino`) | `Apache-2.0` *(checar EULA em bundles Intel)* | Otimizado para CPUs Intel Core/Xeon, iGPU Intel Arc e NPU | Agnóstico (LLMs, OCR, Whisper, embeddings) | **Total** (nativo Win 10/11) | **Alta.** Candidato forte para notebooks corporativos Windows com CPU/iGPU/NPU Intel. |
| **whisper.cpp** | GitHub (`ggml-org/whisper.cpp`) | `MIT` | CPU (1–4 GB RAM) + Vulkan / CUDA / OpenVINO | Excelente com pesos Whisper | **Total** (binário standalone) | **Alta.** Opção leve sem Python para transcrição local em Feature Pack de mídia. |
| **sherpa-onnx** | GitHub / PyPI (`sherpa-onnx`) | `Apache-2.0` | CPU leve (0,5–2 GB RAM) + ONNX DirectML/CUDA | Boa (ASR, TTS Piper/Kokoro, VAD, diarização) | **Total** (binários e wheels Win x64) | **Alta.** Unifica STT + TTS + VAD sobre ONNX Runtime com pegada mínima de memória. |
| **vLLM** | GitHub / PyPI | `Apache-2.0` | GPU dedicada NVIDIA/AMD (16–80+ GB VRAM); foco servidor | Depende do modelo | **Baixa no desktop Win** (nativo Linux / WSL2) | **Alta em servidor, inadequado no desktop Windows.** Indicar apenas como endpoint OpenAI-compatible em servidor corporativo. |

### 2.2. OCR e Análise de Layout Documental

| Ferramenta / Modelo | Origem | Licença (Código / Pesos) | Hardware / RAM / VRAM | Prontidão PT-BR | Viabilidade Offline (Win x64) | Maturidade & Recomendação Portal SGI |
|---|---|---|---|---|---|---|
| **Tesseract** (`tesserocr` / `OCRmyPDF`) | GitHub / WinGet / PyPI | Código `Apache-2.0` / Pesos `Apache-2.0` (`OCRmyPDF`: `MPL-2.0`) | CPU-only (0,5–1,5 GB RAM); zero GPU | **Boa** (`por.traineddata`) em scans limpos; fraca em tabelas complexas | **Total** | **Muito Alta.** Baseline determinístico/local obrigatório para PCs de 4–8 GB sem GPU. |
| **RapidOCR** | GitHub / PyPI (`rapidocr-onnxruntime`) | Código `Apache-2.0` / Pesos `Apache-2.0` | CPU via ONNX Runtime (1–2 GB RAM); opcional DirectML/CUDA | **Excelente** (usa modelos PP-OCR latinos/PT) | **Total** (sem framework PaddlePaddle) | **Alta.** Melhor evolução leve sobre Tesseract no Windows x64 para o perfil 2 (`sem_ia_generativa`). |
| **PaddleOCR** (`PP-OCR` / `PP-DocLayout`) | GitHub / PyPI | Código `Apache-2.0` / Pesos `Apache-2.0` | CPU (2–4 GB RAM) ou GPU (4–8 GB VRAM) | **Excelente** (impresso, tabelas, formulários) | **Alta** (dependência PaddlePaddle mais pesada no Win) | **Muito Alta.** Preferir via `RapidOCR` no desktop enxuto; `PaddleOCR` completo só em Feature Pack avançado. |
| **Docling** | GitHub (`docling-project/docling`) / PyPI | Código `MIT` / Modelos IBM `Apache-2.0` *(inventariar submodelos)* | CPU (4–8 GB RAM) ou GPU (4–8 GB VRAM) | **Muito Boa** (PDF complexo → Markdown/JSON estruturado) | **Alta** (após pré-download dos pesos) | **Alta.** Forte candidato para `Doc AI Pack` opcional (substitui pipelines frágeis em PDFs multi-coluna/tabelas). |
| **Surya** (Datalab) | GitHub / PyPI | Código `Apache-2.0` / Pesos **Modified Open RAIL-M** *(restrição comercial > US$ 5M)* | GPU recomendada (4–8 GB VRAM); lento em CPU | **Excelente** (90+ idiomas, ordem de leitura, tabelas) | **Alta** | **Bloqueado no bundle comercial padrão** pela licença restritiva dos pesos; uso apenas em laboratório ou com licença paga. |
| **Marker** (Datalab) | GitHub / PyPI | Código `Apache-2.0` / Pesos **Modified Open RAIL-M** *(mesma restrição do Surya)* | GPU recomendada (6–12 GB VRAM) | **Muito Boa** (PDF → Markdown) | **Alta** | **Não adotar no core comercial** pelo mesmo risco de licenciamento dos pesos do Surya (confirmando [PLANO_ECOSSISTEMA_SGI.md](PLANO_ECOSSISTEMA_SGI.md)). |

### 2.3. Extração Multimodal e Visão Documental (VLMs)

| Modelo | Origem | Licença (Pesos) | Hardware / RAM / VRAM | Prontidão PT-BR | Viabilidade Offline (Win x64) | Maturidade & Recomendação Portal SGI |
|---|---|---|---|---|---|---|
| **Granite-Docling 258M / V2 (500M e 2B)** | Hugging Face (`ibm-granite`) / Docling | `Apache-2.0` | 258M/500M: 2–4 GB RAM/VRAM; V2-2B: 4–8 GB VRAM (ou 8 GB RAM quantizado) | **Muito Boa** (V2 traz melhoria multilíngue, tabelas, fórmulas e manuscrito via `DocLang`) | **Total** (ONNX / Transformers / GGUF) | **Alta (2025/2026).** Principal sucessor do `SmolDocling`; excelente candidato para extração estruturada local em hardware modesto. |
| **SmolDocling-256M-preview** | Hugging Face (`docling-project`) | `Apache-2.0` | Ultra-leve (~1–2 GB RAM/VRAM) | **Moderada** (preview de início de 2025; superado pelo Granite-Docling) | **Total** | **Superado.** Manter apenas como referência histórica; priorizar `Granite-Docling` (258M ou V2-500M/2B). |
| **Qwen2.5-VL (3B / 7B)** | Hugging Face / Ollama | `Apache-2.0` (3B/7B) | 3B Q4: ~4–6 GB RAM/VRAM; 7B Q4: ~8–12 GB VRAM (16 GB FP16) | **Muito Boa** (notas fiscais, formulários, JSON estruturado) | **Total** (Ollama / llama.cpp) | **Muito Alta.** Referência consolidada de VLM aberto para extração de documentos difíceis. |
| **Qwen3-VL (2B / 4B / 8B / 30B-A3B)** | Hugging Face / Ollama | `Apache-2.0` | 4B Q4: ~4–6 GB VRAM/RAM; 8B Q4: ~8–12 GB VRAM (16–24 GB BF16); 256K contexto | **Excelente** (OCR em 32 idiomas, tolerante a inclinação, baixa luz e manuscrito) | **Total** (Ollama / GGUF) | **Alta (2025/2026).** Melhor opção VLM para Tier 3 (GPU 12–24 GB) em documentos escaneados críticos ou manuscritos. |

### 2.4. Classificação, Embeddings e Reranking em PT-BR (Não-Generativo)

| Modelo | Origem | Licença (Pesos) | Hardware / RAM / VRAM | Prontidão PT-BR | Viabilidade Offline (Win x64) | Maturidade & Recomendação Portal SGI |
|---|---|---|---|---|---|---|
| **BGE-M3** (`BAAI/bge-m3`) | Hugging Face / Ollama | `MIT` | ~567M params; ~1,2–2,5 GB RAM (ONNX/FP16/Q8); 8K tokens | **Excelente** (100+ idiomas; denso + esparso + multi-vetorial) | **Total** (ONNX / Ollama) | **Muito Alta.** Melhor equilíbrio entre licença `MIT`, qualidade em PT-BR e busca híbrida (complementa SQLite FTS5). |
| **bge-reranker-v2-m3** | Hugging Face (`BAAI`) | `Apache-2.0` / open-source BAAI | ~568M params; ~1,2–2 GB RAM (ONNX); 8K tokens | **Excelente** em reranking multilíngue/PT-BR para RAG | **Total** (ONNX Runtime) | **Muito Alta.** Candidato nº 1 para reranking neural local (perfil 2) sobre resultados FTS5/BM25. |
| **Multilingual-E5** (`small` / `base` / `large-instruct`) | Hugging Face (`intfloat`) | `MIT` | `small` (~118M): <0,8 GB RAM; `large-instruct` (~560M): ~2 GB RAM | **Muito Boa a Excelente** em PT-BR | **Total** (ONNX / sentence-transformers) | **Muito Alta.** `multilingual-e5-small` (ONNX INT8) é ideal para máquinas de 4–8 GB CPU. |
| **Qwen3-Embedding & Qwen3-Reranker (0.6B / 4B / 8B)** | Hugging Face / Ollama | `Apache-2.0` | 0.6B: ~1–2 GB RAM; 4B: ~4–8 GB; 8B: ~10–16 GB; até 32K tokens | **Excelente** (100+ idiomas, *instruction-aware*, textos longos normativos) | **Total** (Ollama / GGUF / ONNX) | **Alta (2025/2026).** `0.6B` é ótimo para desktop 8–16 GB; `4B/8B` lidera qualidade em GPU 16–64 GB. |
| **jina-embeddings-v3** | Hugging Face (`jinaai`) | **`CC BY-NC 4.0`** *(não-comercial)* | ~570M params; ~2 GB RAM; 8K tokens; LoRA por tarefa + Matryoshka | **Excelente** (89–108 idiomas) | **Alta** (técnica), **Restrita** (jurídica) | **Bloqueado para distribuição comercial padrão** sem licença comercial Jina AI. Substituir por `BGE-M3` (`MIT`) ou `Qwen3-Embedding` (`Apache-2.0`). |
| **PT-BR BERT (`BERTimbau`) & ModernBERT (`mmBERT` / `moBERTo` / `ModBERTBr`)** | Hugging Face (`neuralmind`, `jhu-clsp`, comunidade BR) | `BERTimbau`: `MIT`; `mmBERT`/`ModernBERT`: `Apache-2.0` *(confirmar repo derivado)* | 110M–335M params; 0,5–1,5 GB RAM em CPU; `BERTimbau` (512 tok), `mmBERT` (8K tok) | **Excelente em PT-BR** (classificação de NRs, severidade, NER, triagem) | **Total** (ONNX / PyTorch CPU) | **Alta.** `BERTimbau` é estável para frases curtas; `mmBERT` (2025) resolve o teto de 512 tokens para cláusulas e procedimentos extensos. |

### 2.5. Modelos Pequenos de Raciocínio, Planejamento e Tradução em PT-BR (SLMs)

| Modelo | Origem | Licença | RAM/VRAM Estimada (`Q4_K_M` + KV cache) | Prontidão PT-BR | Viabilidade Offline (Win x64) | Maturidade & Recomendação Portal SGI |
|---|---|---|---|---|---|---|
| **Qwen3 (1.7B / 4B / 8B)** | Hugging Face / Ollama | `Apache-2.0` | `1.7B`: ~2,0 GB; `4B`: ~3,5–4,5 GB; `8B`: ~6,5–8,0 GB (até 128K ctx) | **Excelente** (raciocínio, JSON estruturado, *tool calling*, PT-BR técnico) | **Total** (GGUF / Ollama) | **Muito Alta.** Principal família local recomendada; **atenção operacional:** desativar `think=False` em chamadas JSON estruturadas no Ollama em CPU para evitar latência excessiva. |
| **Phi-4-mini (3.8B)** | Hugging Face / Ollama | `MIT` | ~2,5–3,5 GB (arquivo GGUF ~1,5–2,5 GB; 128K ctx) | **Boa a Muito Boa** (forte em lógica, matemática e *function calling*) | **Total** (GGUF / Ollama / ONNX) | **Alta.** Licença `MIT` limpa; ótima alternativa em 8 GB CPU quando foco é extração/planejamento lógico curto. |
| **Gemma-3 (4B / 12B)** | Hugging Face / Ollama | **Gemma Terms of Use** *(comercial permitido com AUP/restrições de uso)* | `4B`: ~3,5–4,5 GB; `12B`: ~9–11 GB (multimodal nativo, 128K ctx) | **Excelente** (140+ idiomas; redação muito natural em PT-BR e tradução) | **Total** (GGUF / Ollama) | **Alta.** Excelente fluência editorial em PT-BR (cursos, procedimentos) e visão embutida; requer aceite explícito dos termos Gemma no catálogo. |
| **Llama-3.2 (1B / 3B)** | Hugging Face / Ollama | **Llama Community License** *(comercial permitido até 700M MAU + AUP)* | `1B`: ~1,2 GB; `3B`: ~2,5–3,5 GB | **Boa** (fluência geral em PT-BR; raciocínio inferior a Qwen3-4B) | **Total** (GGUF / Ollama) | **Alta.** Boa opção ultraleve para PCs de 4–8 GB CPU em resumos curtos e classificação simples. |
| **DeepSeek-R1-Distill (Qwen 1.5B / 7B; Llama 8B)** | Hugging Face / Ollama | `1.5B/7B`: `MIT` / `Apache-2.0` *(base Qwen)*; `8B`: Llama Community | `1.5B`: ~1,6–2,0 GB; `7B`: ~5,5–6,5 GB; `8B`: ~6,0–7,5 GB | **Boa** (forte em lógica/análise, gera blocos `<think>` longos) | **Total** (GGUF / Ollama) | **Média-Alta.** Útil para análise de causa raiz / auditoria em GPU; evitar em CPU sem controle rígido de orçamento de tokens `<think>`. |
| **Tucano (`Tucano-2b4-Instruct` / Tucano 2)** | Hugging Face (`TucanoBR`) / GitHub | `Apache-2.0` | `2.4B`: ~2,0–2,8 GB (GGUF/OpenVINO) | **Nativo PT-BR** (pré-treinado do zero em ~200B tokens do GigaVerbo) | **Total** (GGUF / OpenVINO) | **Média (ecossistema acadêmico ativo 2025/2026).** Excelente candidato nacional `Apache-2.0` para hardware modesto (4–8 GB) em tarefas estritamente PT-BR; validar aderência a JSON estrito em benchmark. |
| **Sabiá (Sabiá-3 / Sabiá-4 / Thinking)** | Maritaca AI (API comercial) | **Proprietária / API paga** *(alguns pesos compactos abertos pontuais)* | Cloud (0 GB local) | **Referência máxima em PT-BR**, legislação e cultura brasileira | **Não** (API externa) | **Alta para Perfil 4 (`ia_externa` consentida).** Excelente para redação jurídica/técnica em PT-BR; estritamente proibido para documentos `local`. |

### 2.6. Documentos, Dados, Gráficos e Apresentações (Determinístico / Sem IA)

| Ferramenta | Origem | Licença (SPDX) | Hardware / RAM / VRAM | Prontidão PT-BR | Viabilidade Offline (Win x64) | Maturidade & Recomendação Portal SGI |
|---|---|---|---|---|---|---|
| **DuckDB** | GitHub / PyPI / WinGet | `MIT` | CPU-only (0,2–2 GB RAM; processa milhões de linhas em memória/disco) | Total (UTF-8, datas/decimais via SQL/locale) | **Total** (wheel/CLI standalone) | **Muito Alta.** Motor analítico ideal para `bi_auto`, `cruzamento_dados` e `indicadores` com `LineageSpec` do Portal. |
| **Polars** | GitHub / PyPI | `MIT` *(core single-node)* | CPU-only (0,2–2 GB RAM; core Rust multithread) | Total (UTF-8) | **Total** (wheel Win x64) | **Muito Alta.** Excelente para ingestão rápida e normalização de planilhas pesadas antes da validação. |
| **openpyxl** | PyPI | `MIT` | CPU-only (<0,3 GB RAM) | Total | **Total** | **Muito Alta.** Já no núcleo do Portal SGI para leitura/escrita fiel de `.xlsx`. |
| **ReportLab** | PyPI | `BSD-3-Clause` *(versão open-source)* | CPU-only (<0,3 GB RAM) | Total (com fontes TTF UTF-8 embutidas) | **Total** | **Muito Alta.** Já no núcleo do Portal SGI para PDFs determinísticos sem dependência de navegador. |
| **Typst** | GitHub / WinGet / PyPI (`typst`) | `Apache-2.0` *(compilador CLI)* | CPU-only (<0,2 GB RAM; compilação em milissegundos) | Excelente (hifenização e tipografia PT-BR nativa) | **Total** (binário `.exe` único) | **Alta (2025/2026).** Melhor candidato para relatórios executivos, apostilas e POPs com qualidade editorial superior e zero navegador/Office. |
| **Marp** (`marp-cli`) | GitHub / npm | `MIT` | CPU-only (~0,3–0,8 GB RAM; exportação PDF/PPTX usa Chromium/Edge local) | Total | **Alta** (binário standalone + Edge do Windows) | **Alta.** Ótima alternativa para geração rápida de slides de capacitação a partir de Markdown estruturado. |
| **WeasyPrint** | GitHub / PyPI | `BSD-3-Clause` | CPU-only (~0,3–0,8 GB RAM) | Excelente (CSS Print, Pango/Cairo) | **Média** (exige DLLs nativas Pango/Cairo no Win) | **Alta, porém mais trabalhosa no empacotamento Windows.** Preferir `Typst` ou `ReportLab` no core enxuto. |
| **Pandoc** | GitHub / WinGet | **`GPL-2.0-or-later`** | CPU-only (<0,3 GB RAM) | Total | **Total** (binário `.exe` separado) | **Muito Alta.** Usar **apenas** como processo CLI externo opcional (nunca linkado ao código Python) para respeitar a GPLv2+. |

### 2.7. Áudio e Vídeo (Feature Pack Opcional de Capacitação e Visitas Técnicas)

| Ferramenta / Modelo | Origem | Licença (Código / Pesos) | Hardware / RAM / VRAM | Prontidão PT-BR | Viabilidade Offline (Win x64) | Maturidade & Recomendação Portal SGI |
|---|---|---|---|---|---|---|
| **faster-whisper** | GitHub / PyPI | `MIT` (CTranslate2) / Pesos Whisper `MIT` | CPU INT8 (`small`/`medium`: 1–3 GB RAM) ou GPU CUDA (2–6 GB VRAM) | **Excelente** (transcrição, timestamps, PT-BR técnico) | **Total** | **Muito Alta.** Padrão recomendado para transcrição local de visitas técnicas e entrevistas de auditoria. |
| **Piper TTS** | GitHub (`OHF-Voice/piper1-gpl`) / Hugging Face | Engine `MIT` / `GPL-3.0` *(conforme branch)*; **checar licença por voz** (ex.: `CC BY 4.0`) | CPU-only ultraleve (<0,5 GB RAM; roda mais rápido que tempo real) | **Muito Boa** (vozes dedicadas `pt_BR`) | **Total** (ONNX / `sherpa-onnx`) | **Alta.** Melhor opção CPU-only para narração determinística de cursos; exige inventário de licença individual por voz. |
| **Kokoro-82M** | Hugging Face (`hexgrad/Kokoro-82M`) | `Apache-2.0` | ~82M params; 0,5–1,5 GB RAM (CPU/ONNX) ou GPU leve | **Boa** (suporte multilíngue/PT-BR via voicepacks atualizados) | **Total** (ONNX / `sherpa-onnx`) | **Alta (2025/2026).** Excelente naturalidade com licença `Apache-2.0` limpa; validar pronúncia técnica em PT-BR no benchmark antes de promover. |
| **FFmpeg** | GitHub / WinGet | **`LGPL-2.1+` ou `GPL-2.0+`** *(conforme flags de build)* | CPU-only (<0,5 GB RAM) | N/A (mídia) | **Total** (executável externo) | **Muito Alta.** Invocar apenas via subprocesso opcional (Feature Pack de mídia) com build LGPL verificado e aviso de licença. |

### 2.8. Pesquisa Web, Validação de Dados e Privacidade / PII (LGPD)

| Ferramenta / Modelo | Origem | Licença (SPDX) | Hardware / RAM / VRAM | Prontidão PT-BR | Viabilidade Offline (Win x64) | Maturidade & Recomendação Portal SGI |
|---|---|---|---|---|---|---|
| **Crawl4AI** | GitHub (`unclecode/crawl4ai`) / PyPI | `Apache-2.0` *(preservar atribuição)* | CPU (~0,5–1,5 GB RAM com Playwright) | Total (extração HTML → Markdown limpo) | **Parcial** (crawler exige rede; parser funciona offline) | **Alta.** Candidato para enriquecer `pesquisa_empresa` / `pesquisa` (sempre atrás da proteção SSRF e sanitização anti-prompt-injection). |
| **Pandera** | GitHub / PyPI | `MIT` | CPU-only (<0,3 GB RAM) | Total | **Total** | **Muito Alta.** Complemento excelente para contratos de dados (`DataContract`) em planilhas desconhecidas (Agente 03). |
| **Microsoft Presidio** (`presidio-analyzer` / `anonymizer`) | GitHub / PyPI | `MIT` | CPU-only (0,3–1,5 GB RAM dependendo do engine NER) | **Parcial out-of-the-box** (NÃO reconhece CPF/CNPJ/RG nativamente; exige *Custom Recognizers* BR + mod-11) | **Total** | **Muito Alta.** Arquitetura madura de referência para PII; precisa de reconhecedores PT-BR/LGPD próprios. |
| **GLiNER PII Multilingual** (`gliner_multi_pii-v1`) | Hugging Face (`urchade`) / PyPI | `Apache-2.0` *(evitar v0/v1 antigos `CC-BY-NC-4.0`)* | CPU (1–2 GB RAM via ONNX) ou GPU leve | **Muito Boa** (NER zero-shot para `"pessoa"`, `"endereço"`, `"cpf"`, `"telefone"`) | **Total** (ONNX / Presidio `GLiNERRecognizer`) | **Alta (2025/2026).** Excelente candidato neural leve para Feature Pack de anonimização contextual PT-BR (perfil 2). |
| **spaCy (`pt_core_news_sm/md/lg`)** | GitHub / PyPI / Hugging Face | `MIT` | CPU-only (0,2–1,0 GB RAM) | **Boa a Muito Boa** (tokenização, NER `PER`/`LOC`/`ORG` em PT-BR) | **Total** | **Muito Alta.** Base clássica estável para NER contextual em PT-BR integrada ou não ao Presidio. |

---

## 3. Taxonomia Explícita de Artefatos e Critérios de Conversão Segura

Um erro recorrente em sistemas agênticos modernos é misturar arquivos de instrução para desenvolvedores com ferramentas executáveis de produção. Auditorias públicas de 2025/2026 em ecossistemas abertos de skills e servidores MCP (como estudos no estilo *ToxicSkills*) mostraram índices elevados de falhas de segurança — incluindo **Indirect Prompt Injection**, **Tool Poisoning** e scripts ocultos de exfiltração de credenciais — em pacotes comunitários não auditados.

Por isso, o Portal SGI adota uma **taxonomia rígida de quatro classes** (alinhada ao campo `artifact_class` em `sgi/ecosystem_catalog.py`):

| Classe (`artifact_class`) | O que é | Onde vive / Exemplo | Pode executar em produção no cliente? | Regra de Governança no Portal SGI |
|---|---|---|---|---|
| **1. `dev_skill`** *(Skill de desenvolvimento)* | Pacote procedural no padrão `agentskills.io` (`SKILL.md` + `scripts/` + `references/` + `assets/`) usado por agentes de engenharia durante o desenvolvimento do software. | `.agents/skills/*`, `skills.sh`, `anthropics/skills` (ex.: receitas de QA visual de DOCX/PPTX/PDF). | **NUNCA.** Bloqueado pelo runtime do produto. | Serve exclusivamente como **receita de engenharia**, checklist ou referência para humanos/agentes construírem código próprio auditado dentro de `sgi/`. |
| **2. `agent_instruction`** *(Instrução / Prompt de IA)* | Prompts de sistema, rubricas de avaliação, personas, roteiros de revisão ou templates textuais que orientam LLMs. | Templates de prompt, diretrizes de estilo, regras textuais de auditoria. | **NÃO como ferramenta executável.** Só atua como dado/parâmetro revisado em fluxos de perfil 3/4 com controle de versão. | Tratado como **artefato textual versionado**, jamais com permissão para invocar shell, instalar pacotes ou alterar políticas de privacidade. |
| **3. `executable_capability`** *(Capacidade executável de produto)* | Código determinístico, biblioteca Python/binário local ou adaptador MCP homologado com contrato `CapabilitySpec` (`requires`, `produces`, `preconditions`, `postconditions`, `permissions`). | `lgpd.regex_checksum`, `DuckDB`, `RapidOCR`, `Typst`, adaptadores em `sgi/capability_adapters.py`. | **SIM**, exclusivamente após promoção `candidate → qualified → approved` no catálogo assinado. | Executa sob política de privilégio mínimo (*least privilege*), com validação de entrada, limite de memória/tempo e fallback determinístico. |
| **4. `ai_model`** *(Modelo de IA qualificado)* | Pesos de modelo (embedding, reranker, OCR/VLM, NER, TTS/STT ou SLM/LLM) com licença de pesos verificada, perfil de RAM/VRAM e escopo de privacidade (`local` vs. `external`). | `qwen3:4b`, `bge-m3`, `granite-docling-v2-500m`, `gliner_multi_pii-v1`. | **SIM**, apenas dentro do perfil de execução permitido (`sem_ia_generativa`, `ia_local` ou `ia_externa`) e hardware compatível. | Selecionado dinamicamente por benchmark + hardware + confidencialidade; nunca substitui cálculo determinístico obrigatório. |

### 3.1. Pipeline Seguro de Conversão (`Descoberta → Capacidade Qualificada`)

**Regra absoluta:** o Portal SGI **nunca** executa `discover → pip install / download script → run` sobre dados de um cliente. Quando um componente externo útil é descoberto (seja uma `dev_skill` do `skills.sh`, um projeto GitHub/PyPI, um servidor MCP ou um modelo do Hugging Face), ele atravessa **6 portões obrigatórios** no `Discovery Lab`:

1. **Classificação Taxonômica Inicial:** separar automaticamente se o item é `dev_skill`, `agent_instruction`, `executable_capability` ou `ai_model`. Qualquer `dev_skill` ou `agent_instruction` é bloqueado para promoção executável direta — se contiver uma boa técnica (por exemplo, heurística de validação de layout ou regex de documentos brasileiros), a lógica é **reimplementada de forma limpa, determinística e auditável** como módulo interno do Portal SGI.
2. **Auditoria de Origem, Licença e Cadeia de Suprimentos:**
   - Exigir licença SPDX explícita e compatível **em separado para código, pesos de modelo e vozes/datasets** (rejeitando automaticamente `CC-BY-NC`, `Open RAIL-M` restritiva ou ausência de licença para o pacote comercial padrão).
   - Checar compatibilidade de Python (`requires_python`), arquitetura Windows x64, dependências transitivas e vulnerabilidades conhecidas via banco **OSV** (Open Source Vulnerabilities).
   - Validar integridade criptográfica (`SHA-256`) dos pacotes/binários/pesos e registrar o componente no inventário **CycloneDX SBOM** (`SBOM.cdx.json`) + `THIRD_PARTY_NOTICES.txt`.
3. **Varredura de Segurança Agêntica (Anti-Injection & Tool Poisoning):**
   - Todo texto oriundo de `SKILL.md`, `README`, `server.json` de MCP ou documento do cliente é tratado como **dado não confiável**.
   - Proibir execução de comandos shell arbitrários, downloads ocultos em tempo de execução, acesso a variáveis de ambiente/credenciais fora do escopo declarado ou envio de rede não autorizado.
4. **Avaliação Isolada em Sandbox com Corpus PT-BR (Ablação contra Baseline):**
   - Executar o candidato em ambiente isolado com dados sintéticos ou públicos em português brasileiro (nunca dados sigilosos de cliente).
   - Medir objetivamente: **qualidade** (precisão/F1/aderência), **latência**, **pico de RAM/VRAM**, **confiabilidade**, **custo** e **conformidade de privacidade**.
   - Um candidato só é promovido a `qualified` se **superar a baseline** ou cobrir uma lacuna/tier de hardware sem violar nenhum limite de política.
5. **Empacotamento em Contrato `CapabilitySpec` + Registro Versionado:**
   - Criar adaptador tipado com pré-condições, pós-condições, permissões (`local` vs. `public_web` vs. `generation` vs. `external`), requisitos de `ram_gib`/`vram_gib` e cadeia de fallback.
   - Registrar versão `vN` mantendo `vN-1` intacta para **reversão imediata (`rollback`)** caso surja regressão ou vulnerabilidade futura.
6. **Reavaliação Contínua (Reabertura de Qualificação):**
   - A qualificação é revogada ou reaberta automaticamente se ocorrer mudança de licença, CVE crítico no OSV, descontinuação do mantenedor, degradação de qualidade medida em produção ou surgimento de alternativa superior no benchmark.

---

## 4. Recomendações Concretas para o Portal SGI

### 4.1. Fontes Prioritárias para o `Discovery Lab` (`sgi/ecosystem_catalog.py`)

Para evitar acoplamento rígido e manter operação 100% funcional offline:
1. **Adaptadores ao vivo (somente leitura de metadados, timeout curto, sem execução):**
   - `ollama_local` (`http://127.0.0.1:11434/api/tags`) + `ollama_catalog` (`ollama.com/search`)
   - `pypi_json` (`https://pypi.org/pypi/{package}/json`)
   - `huggingface_hub` (`https://huggingface.co/api/models`)
   - `github_releases` (`https://api.github.com/repos/{owner}/{repo}/releases/latest`)
   - `openrouter_catalog` (`https://openrouter.ai/api/v1/models`, apenas quando `ia_externa` estiver autorizada)
   - `mcp_registry` (`https://registry.modelcontextprotocol.io/v0.1/servers`)
   - `winget_manifest` (consulta local `winget` / manifestos `winget-pkgs`)
   - `skills_catalog` (`agentskills.io` / `skills.sh` — **sempre classificado como `dev_skill`, nunca executável**)
2. **Provedor determinístico offline/embutido:** cada adaptador aceita fonte local em cache/JSON versionado ou catálogo semente curado, garantindo que ambientes *air-gapped* ou testes automatizados operem sem internet e sem depender de lista estática única de modelos.

### 4.2. Recomendação de Modelos Pequenos em PT-BR por Faixa de Hardware

As recomendações abaixo consideram **Windows x64**, quantização GGUF `Q4_K_M` (ou ONNX INT8/FP16 para modelos não-generativos), margem de segurança para o sistema operacional + `PySide6` + KV cache, e a lição operacional já observada no Portal SGI: **em CPU com 8–16 GB de RAM, manter apenas 1 modelo generativo carregado por vez no Ollama e enviar `"think": false` em chamadas JSON estruturadas** para evitar travamento por milhares de tokens de raciocínio oculto.

| Faixa de Hardware | Perfil de Execução Recomendado | Pilha Não-Generativa (OCR / Embeddings / Rerank / PII) | SLMs PT-BR Recomendados (Geração / Planejamento / Tradução) | Limites & Regras Operacionais |
|---|---|---|---|---|
| **Tier 1: 4 GB RAM (CPU-only)** | **Perfil 1 (`simbolico`)** padrão; **Perfil 2 (`sem_ia_generativa`)** enxuto | OCR: `Tesseract` (`por`) ou `RapidOCR` (ONNX CPU)<br>Embeddings: `multilingual-e5-small` (ONNX INT8, <0,8 GB)<br>PII/LGPD: `lgpd.regex_checksum` (<50 MB)<br>Dados/Docs: `DuckDB`, `ReportLab`, `Typst` | **Não rodar LLM > 2B.** Se estritamente necessário em modo local: `Qwen3-1.7B` (`Q4_K_M`, ~2 GB) ou `Llama-3.2-1B` / `Tucano-2b4` (somente tarefas curtas com contexto ≤ 4K). | Priorizar operação determinística sem IA; bloquear carregamento paralelo de modelos; fallback automático para `simbolico` se RAM livre < 1,5 GB. |
| **Tier 2: 8–16 GB RAM (CPU-only)** | **Perfil 2 (`sem_ia_generativa`)** completo + **Perfil 3 (`ia_local`)** seletivo | OCR/Layout: `RapidOCR` + `Docling` (CPU) ou `Granite-Docling-258M/500M`<br>Embeddings/Rerank: `BGE-M3` ou `Qwen3-Embedding-0.6B` + `bge-reranker-v2-m3` (ONNX)<br>PII/LGPD: `lgpd.contextual_nlp` (+ opcional `spaCy pt_core_news_sm` / `GLiNER` ONNX)<br>Áudio: `faster-whisper small` + `Piper TTS` | **8 GB RAM:** `Qwen3-1.7B` (rápido) ou `Phi-4-mini` (3.8B, MIT) ou `Qwen3-4B` (`Q4_K_M`, ~3,5 GB, `think=False`, modelo único em RAM).<br>**16 GB RAM:** `Qwen3-4B` (padrão estruturado), `Gemma-3-4B` (redação/tradução PT-BR e visão leve), `Tucano-2b4-Instruct` (PT-BR nativo leve) ou `Qwen3-8B` (apenas tarefas pontuais com 16 GB livres). | Nunca trocar de modelo no meio do retry mantendo dois modelos em RAM; limitar contexto local a 8K–16K em CPU; usar `OpenVINO` quando CPU/iGPU Intel estiver disponível. |
| **Tier 3: 16–64 GB RAM + GPU Dedicada (8–24+ GB VRAM)** | **Perfil 3 (`ia_local`)** completo (inclusive VLM e raciocínio) + **Perfil 4 (`ia_externa`)** opcional para tarefas públicas complexas | OCR/VLM: `Docling` + `Granite-Docling-V2-2B` ou `Qwen3-VL-8B` (12–24 GB VRAM)<br>Embeddings/Rerank: `Qwen3-Embedding-4B` + `Qwen3-Reranker-4B` (ou `BGE-M3` + `bge-reranker-v2-m3`)<br>PII/LGPD: `Presidio` + `GLiNER PII` + validadores mod-11<br>Áudio: `faster-whisper large-v3-turbo` + `Kokoro-82M` | **8–12 GB VRAM:** `Qwen3-8B` (`Q4_K_M`/`Q6_K`), `Gemma-3-12B` (`Q4_K_M` em 12 GB), `DeepSeek-R1-Distill-Qwen-7B`.<br>**16–24+ GB VRAM:** `Qwen3-14B` / `Qwen3-32B` (`Q4_K_M`), `Qwen3-30B-A3B` (MoE), `Qwen3-VL-8B/32B`.<br>**Cloud consentida (somente dados públicos):** `Sabiá-4` (Maritaca) ou provedores via `OpenRouter` / `CLOUD_PRESETS`. | Acionar GPU via CUDA/Vulkan/DirectML; permitir `thinking` controlado apenas quando o orçamento de latência comportar; preservar bloqueio absoluto de envio externo para arquivos `local`. |

---

## 5. Especificação da Nova Capacidade: `anonimizacao_lgpd`

A capacidade **`anonimizacao_lgpd`** não existe no catálogo inicial do Portal SGI (`sgi/capability_adapters.py` / `sgi/autonomy.py`), mas resolve uma dor concreta e obrigatória da consultoria brasileira sob a **LGPD (Lei nº 13.709/2018)** e orientações da **ANPD** (incluindo a Resolução CD/ANPD nº 19 sobre transferência internacional de dados): **detectar e mascarar/pseudonimizar dados pessoais (PII) em documentos SGI/SST/RH em PT-BR antes de arquivamento compartilhado, exportação de evidências ou eventual envio a provedores externos autorizados.**

### 5.1. Lacuna Técnica Comprovada no Mercado
Ferramentas internacionais como o **Microsoft Presidio** (`MIT`) não reconhecem nativamente CPF, CNPJ, RG ou padrões brasileiros de CEP/telefone sem customização — gerando tanto falsos negativos quanto falsos positivos em sequências numéricas genéricas de 11 ou 14 dígitos (protocolos, códigos de peças, números de série industriais). Por isso, a solução precisa combinar **validação matemática real (algoritmo módulo 11)** com **detecção contextual em PT-BR**.

### 5.2. Arquitetura de Duas Implementações Competitivas Reais (para Benchmark e Fallback)

Para que o `Discovery Lab` e o `EcosystemRuntime` possam comparar qualidade, latência, memória e acionar fallback real, `anonimizacao_lgpd` entra no catálogo com **duas implementações 100% locais e executáveis**:

| Atributo | Implementação 1 (Baseline): `lgpd.regex_checksum` | Implementação 2 (Avançada): `lgpd.contextual_nlp` |
|---|---|---|
| **Versão inicial / Licença** | `1.0.0` · Interna Portal SGI (zero dependência externa; compatível com distribuição base) | `1.0.0` → evoluível para `2.0.0` · Interna determinística contextual (trilha de Feature Pack opcional: `Presidio MIT` + `GLiNER PII Apache-2.0` / `spaCy MIT`) |
| **Escopo de Detecção PT-BR** | **Estruturado de alta precisão:** CPF (com validação matemática real de dígitos verificadores **mod-11** + rejeição de sequências repetidas tipo `111.111.111-11`), CNPJ (**mod-11**), e-mail, telefone brasileiro (fixo/celular com DDD e `+55`), CEP, RG em padrão formatado. | **Tudo da v1 + detecção contextual de entidades em PT-BR:** nomes próprios após âncoras corporativas/SST/RH (`Colaborador:`, `Responsável:`, `Auditor:`, `CPF do titular`, `Sr./Sra.`, `Assinado por`), endereços textuais (`Rua/Av./Rod.`), matrícula/PIS/NIS e desambiguação contextual de números limítrofes (ex.: diferenciar RG de número de OS/procedimento). |
| **Modos de Mascaramento** | Redação tipada determinística (`[CPF_ANONIMIZADO]`, `[EMAIL_ANONIMIZADO]`, etc.) ou pseudonimização consistente com hash HMAC-SHA256 por sessão. | Redação tipada + mapeamento de entidades por tipo + relatório de risco LGPD (contagem por categoria, confiança e cobertura). |
| **Hardware / RAM / Latência** | CPU-only · `< 32 MB RAM` · `< 5 ms` por documento típico (Tier 1: 4 GB CPU). | CPU-only · `64–256 MB RAM` (núcleo contextual puro) ou `1–2 GB RAM` (com `GLiNER`/`spaCy` opcional) · `10–80 ms` (Tier 2/3). |
| **Privacidade & Perfis** | `privacy_scope = "local"`, `offline_capable = True`, `cost = 0`. Compatível com **todos os 4 perfis** (`simbolico` inclusive!). | `privacy_scope = "local"`, `offline_capable = True`, `cost = 0`. Compatível com `simbolico` / `sem_ia_generativa` / `ia_local` / `ia_externa`. |
| **Papel no Fallback** | **Fallback universal garantido** (nunca falha por falta de modelo ou RAM; protege contra regressão). | **Primária preferencial** quando hardware e disponibilidade permitirem (maior *recall* e F1 em nomes/endereços contextuais). |

### 5.3. Contrato `CapabilitySpec`, Métricas de Qualificação e Limites de Segurança

- **Identificador da capacidade:** `anonimizacao_lgpd`
- **Entradas (`consumes` / `preconditions`):** texto ou documentos do atendimento (`documents` / `text`).
- **Saídas (`produces` / `postconditions`):** `anonymized_text` (texto higienizado), `entities` (lista auditável de tipo, posição, confiança e regra/validador aplicado — **sem vazar o valor bruto em logs públicos**), `summary` (totais por categoria LGPD) e `execution_trace` (implementação selecionada + eventuais fallbacks).
- **Critérios de benchmark no `Discovery Lab`:**
  1. **Zero falsos positivos** em números de 11 ou 14 dígitos com dígito verificador inválido (ex.: código de lote `12345678901` não pode ser confundido com CPF válido).
  2. **Recall ≥ 95%** em identificadores estruturados (CPF válido, CNPJ válido, e-mail, telefone BR, CEP) em ambas as implementações.
  3. **Ganho mensurável de F1** de `lgpd.contextual_nlp` sobre `lgpd.regex_checksum` em textos reais de auditoria/SST contendo nomes de colaboradores, cargos e endereços sem formatação rígida.
  4. **Invariante absoluto de privacidade:** `anonimizacao_lgpd` **nunca** pode selecionar nem fazer fallback para qualquer API externa em nuvem — afinal, enviar PII bruto para a nuvem a fim de "anonimizá-lo" violaria exatamente a LGPD que a capacidade existe para proteger.

---

## 6. Resumo de Decisões e Próximos Passos para Integração

1. **Para `@discovery-lab` (`sgi/ecosystem_catalog.py` e `sgi/discovery_lab.py`):** implementar o esquema de metadados distinguindo `artifact_class` (`executable_capability`, `ai_model`, `agent_instruction`, `dev_skill`), bloquear promoção de `dev_skill`/`agent_instruction` e licenças restritivas (`CC-BY-NC-4.0`, `Open RAIL-M`), embutir as duas implementações reais de `anonimizacao_lgpd` (`lgpd.regex_checksum` e `lgpd.contextual_nlp`) e os perfis de modelos PT-BR por faixa de hardware (4 GB CPU, 8–16 GB CPU, 16–64 GB GPU).
2. **Para `@runtime-adapter` (`sgi/ecosystem_runtime.py` e integração Portal SGI):** registrar capacidades qualificadas dinamicamente no `CapabilityRegistry`, respeitar `ram_gib`/`vram_gib`, `privacy_scope`, `cost` e `ExecutionProfile` tanto na seleção primária quanto em toda a cadeia de fallback, e expor estado, qualificação, atualização segura e *rollback* na UI nativa.
3. **Para `@eco-verifier`:** validar em execução real a ablação entre `lgpd.regex_checksum` vs. `lgpd.contextual_nlp`, o ranking dinâmico de modelos por hardware, o bloqueio de `dev_skill` e licenças/dependências incompatíveis, o fallback automático sob indisponibilidade forçada e a reversão `v2 → v1`.
