# Nuvem híbrida do Portal SGI

## Configuração e uso no Windows

1. Abra **Configurações → Assistente de configuração de IA → IA em Nuvem**. Na tabela, selecione OpenRouter e abra o site oficial. Crie uma chave da sua conta para usar a rota gratuita sem comprar créditos.
2. Mantenha `openrouter/free`, cole a chave e salve. O teste consulta metadados da conta. A primeira geração acontece em um trabalho autorizado. Para OCR, crie uma chave própria do plano Free do OCR.space e use **Configurar OCR gratuito**. O Portal guarda as chaves em entradas distintas no Cofre do Windows.
3. Em **Novo trabalho**, selecione o perfil que permite IA externa e confirme o envio. O pedido digitado precisa conter apenas informações públicas. No GED, marque como públicos somente os arquivos que podem ser enviados. Para escolher o OCR, inclua “OCR documental” no pedido e selecione PDFs ou imagens PNG/JPEG. A autorização é por trabalho.
4. Para trabalhar sem internet e sem um modelo generativo, use o perfil simbólico ou local especializado. O planejamento, a fila, as evidências, a revisão e a exportação continuam locais. OCR local usa Tesseract quando disponível.

As mesmas rotas podem ser configuradas por `OPENROUTER_API_KEY` ou `OCR_SPACE_API_KEY` na conta local do Windows. A primeira variável ativa a configuração automática do OpenRouter quando ainda não existe uma configuração para ele e a sessão não usa um carregamento explícito de provedores. Variáveis e chaves do cofre ficam fora dos backups do Portal. Uma chave antiga de OCR registrada em uma entrada genérica deve ser cadastrada novamente na entrada dedicada.

## O que o núcleo executa

| Capacidade | Rota elegível | Comportamento em falha |
| --- | --- | --- |
| Texto estruturado em português | OpenRouter com `openrouter/free` ou SKU explícito `:free`. Descoberta no catálogo público oficial, com entrada, saída e demais preços publicados iguais a zero. | Alterna entre modelos elegíveis e o roteador gratuito. Usa a rota local configurada se autorizada e disponível. O planejador pode refazer a etapa com uma capacidade determinística existente ou registrar pendência. |
| OCR para revisão | OCR.space Free, endpoint dedicado, chave própria, até 1 MB e três páginas por PDF. Vincula texto e página à revisão documental no Evidence Graph. | O planejador troca o adaptador remoto por Tesseract. Páginas locais sem texto aparecem no resultado parcial. |
| Interpretação, indicadores e materiais compostos | Capacidades existentes do Portal. Curso longo usa etapas e checkpoints da fila. | Preserva resultados aceitos e retoma etapas ou módulos pendentes, de acordo com o contrato de cada capacidade. |

O roteador reavalia privacidade e custo antes de cada envio, inclusive ao repetir ou corrigir uma saída. Na fila, consulta novamente a classificação e a revisão documental, com isolamento da empresa e da unidade. A extração remota verifica o hash dos bytes que vai enviar. Dados da descrição interna da empresa, critérios privados, memória, respostas guiadas e resumos de outras etapas são tratados localmente. O roteador do OpenRouter usa `max_price` zero para entrada, saída, requisição e imagem, restringe a coleta e solicita rotas marcadas como ZDR. Essas condições filtram os upstreams. As regras de retenção e de segurança do próprio serviço continuam aplicáveis. [Seleção de provedores](https://openrouter.ai/docs/guides/routing/provider-selection) · [Política de dados do OpenRouter](https://openrouter.ai/docs/guides/privacy/data-collection)

As cotas ficam em SQLite na base local. Cada envio reserva capacidade antes da tentativa, mesmo se houver timeout. O Portal aplica 20 RPM e 50 requisições por dia no OpenRouter, com tetos adicionais conservadores de TPM e TPD. O OCR usa contagem por minuto, dia e mês. Os limites do provedor e o tráfego de outros aplicativos também podem afetar a disponibilidade. O Portal observa HTTP 402/429 e `Retry-After`, e para de repetir uma solicitação nessa rota enquanto a pausa estiver ativa. O uso calculado por reserva aparece separado dos tokens reportados na resposta. [Cotas do OpenRouter](https://openrouter.ai/docs/api/reference/limits) · [Limites da API gratuita de OCR](https://ocr.space/ocrapi)

O cache usa empresa, unidade, esquema, modelo elegível, pedido exato e conteúdo dos trechos. A leitura é revalidada pela autorização atual e pelo esquema. O OCR em lote usa uma chamada por arquivo dentro da mesma etapa e reaproveita os arquivos públicos já extraídos. A geração de cursos usa módulos com checkpoints, e a seleção de trechos reduz o contexto remoto. A distribuição Windows continua sem um serviço intermediário obrigatório.

## Alternativas avaliadas em 3 de dezembro de 2026

| Serviço | Regime e capacidade | Decisão |
| --- | --- | --- |
| OpenRouter | Franquia por SKU gratuito, roteamento por requisição, texto e disponibilidade anunciada de modelos multimodais. Licenças e termos variam pelo modelo e upstream. | Texto habilitado. Visão aparece como modalidade anunciada quando o catálogo a informa. [Modelos gratuitos](https://openrouter.ai/collections/free-models/) · [Free Router](https://openrouter.ai/openrouter/free) |
| OCR.space | Endpoint Free próprio, OCR em português. A política descreve exclusão do arquivo após o processamento e retenção de IP. | OCR habilitado para documentos públicos. [API](https://ocr.space/ocrapi) · [Privacidade](https://ocr.space/privacypolicy) |
| Gemini API | Franquia depende do modelo e projeto. Visão, texto, áudio e embeddings. Termos de tratamento diferem entre uso gratuito e faturado. | Metadados podem ser consultados. O endpoint compartilhado precisa de comprovação de custo por conta para ser usado automaticamente. [Preços](https://ai.google.dev/gemini-api/docs/pricing) · [Faturamento](https://ai.google.dev/gemini-api/docs/billing) · [Termos](https://ai.google.dev/gemini-api/terms) |
| Groq | Franquia por modelo, texto e transcrição Whisper. Contas podem usar faturamento e limites de gasto. | Metadados. A chave isolada não comprova que cada chamada ficará no plano gratuito. [Limites](https://console.groq.com/docs/rate-limits) · [Limites de gasto](https://console.groq.com/docs/spend-limits) |
| Cerebras e NVIDIA NIM | Cerebras oferece crédito promocional com condições para avaliação. NIM oferece APIs de experimentação e catálogo de texto, multimodal e embeddings. | Catálogo. As condições dos créditos e de uso comercial precisam ser qualificadas. [Cerebras](https://www.cerebras.ai/pricing) · [NVIDIA NIM](https://www.nvidia.com/en-us/data-center/products/ai-enterprise/get-started/) · [Termos de teste](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf) |
| Cloudflare Workers AI | Franquia em neurônios com excedente faturável em plano pago. Texto, visão, vetores, áudio e imagem. | Catálogo. A chave e o ID da conta não bastam para garantir que o plano não converterá uso em cobrança. [Preços](https://developers.cloudflare.com/workers-ai/platform/pricing/) · [Modelos](https://developers.cloudflare.com/workers-ai/models/) |
| Hugging Face Inference Providers | Créditos recorrentes conforme conta e roteamento entre provedores. Modelos para embeddings, classificação, imagem, áudio e texto. | Catálogo, model cards e metadados. Crédito, licença dos pesos e política do host são verificações distintas. [Preços](https://huggingface.co/docs/inference-providers/pricing) · [Tarefas](https://huggingface.co/tasks) |
| Mistral e Cohere | Mistral Experiment e planos comerciais, OCR de documentos, áudio e texto. Cohere oferece chaves de avaliação limitadas, embeddings e reranking. | Catálogo. O plano de avaliação e o preço da rota específica precisam autorizar a operação. [Mistral](https://docs.mistral.ai/inference/pricing) · [OCR Mistral](https://docs.mistral.ai/studio/document-processing/basic-ocr) · [Cohere](https://docs.cohere.com/docs/rate-limits) |
| SambaNova e Chutes | Ofertas dependem do plano. Chutes publica preços por modelo, inclusive para rotas com TEE. | Catálogo. As rotas diretas carecem de uma garantia de custo zero do mesmo nível das rotas habilitadas. [SambaNova Cloud](https://sambanova.ai/products/cloud) · [Preços da Chutes](https://www.chutes.ai/pricing) · [Privacidade da Chutes](https://www.chutes.ai/privacy) |

O catálogo ao vivo anunciou, entre outros, **LFM3 1.7B**, de porte leve com licença LFM 1.0, **Gemma 4 26B A4B**, com pesos Apache 2.0, e **Nemotron 3.5 Lightning**. O Portal usa capacidade publicada e histórico observado de latência para ordenar as rotas. A disponibilidade anunciada e a licença publicada são evidências diferentes de qualidade em português, uso profissional e acesso efetivo pela conta. [Model card do LFM3](https://huggingface.co/LiquidAI/LFM3-1.7B) · [Model card do Gemma 4](https://huggingface.co/google/gemma-4-26B-A4B-it) · [Catálogo oficial](https://openrouter.ai/api/v1/models)

Para especialidades, foram avaliados Docling e PaddleOCR para layout, tabelas e leitura documental, BGE-M3 e BGE reranker v2 m3 para busca semântica multilíngue, faster-whisper para transcrição e Piper para voz local. Workers AI e Hugging Face trazem opções para classificação, visão e imagem, com políticas e limites por conta. A distribuição atual executa as duas rotas da tabela anterior. Análise de layout por novo serviço, embeddings remotos, reranking remoto, áudio e geração de imagens ficaram como alternativas qualificáveis. [Docling](https://github.com/docling-project/docling) · [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) · [BGE-M3](https://huggingface.co/BAAI/bge-m3) · [BGE reranker](https://huggingface.co/BAAI/bge-reranker-v2-m3) · [faster-whisper](https://github.com/SYSTRAN/faster-whisper) · [Piper](https://github.com/OHF-Voice/piper1-gpl)

### Gateway e descoberta

| Alternativa | Avaliação para este Portal |
| --- | --- |
| LiteLLM SDK ou Proxy | Cobertura de protocolos, tracking, fallback e limites. Um proxy acrescentaria processo e administração de credenciais. O SDK ainda precisaria da mesma autorização de trabalho e da garantia de preço do upstream. [LiteLLM](https://github.com/BerriAI/litellm) |
| Bifrost ou Portkey | Gateways com roteamento e telemetria, úteis se houver operação centralizada. O serviço adicional precisaria ser homologado junto com a instalação desktop e a recuperação de trabalhos. [Bifrost](https://github.com/maximhq/bifrost) · [Portkey](https://github.com/Portkey-AI/gateway) |
| Mozilla any-llm | Opção de SDK leve para ampliar a interoperabilidade de texto. O benefício atual é menor porque as rotas habilitadas já têm adaptadores HTTP e limites de envio específicos. [any-llm](https://github.com/mozilla-ai/any-llm) |
| HTTPX, SQLite e Capability Registry existentes | Reuso do streaming, cancelamento, contexto vinculado à empresa e recuperação persistente, com controles no ponto de envio. Solução escolhida para esta etapa. |

O MCP Registry, o GitLab e os catálogos comunitários serviram para ampliar a descoberta. Os repositórios Free-LLM, free-ai-tools, free-llm-api-hub e free-llm-resources forneceram pistas, sem autoridade sobre preços ou autorização de envio. No `find-skills` foram pesquisados roteamento, Promptfoo, Workers AI, OCR e PySide6. Promptfoo apareceu como referência para avaliação, e as skills de OCR/PySide6 como pistas para testes. Nenhuma foi instalada no produto. [MCP Registry](https://registry.modelcontextprotocol.io/) · [GitLab OCR](https://gitlab.com/explore/projects/topics/ocr) · [free-llm-api-hub](https://github.com/pacocartones/free-llm-api-hub) · [skills.sh](https://skills.sh/) · [Promptfoo](https://github.com/promptfoo/promptfoo)

## Como repetir a homologação

```powershell
.\.venv\Scripts\python.exe scripts\homologar_nuvem_hibrida.py
.\.venv\Scripts\python.exe scripts\homologar_nuvem_hibrida.py --infer --output "$env:TEMP\sgi-nuvem.json"
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python.exe -m pytest -q
.\scripts\build_windows.ps1 -SkipPipInstall -Version 2.0.0-cloud-hybrid
```

O primeiro comando mede a descoberta pública. O segundo permite inferência real com exercícios públicos e sintéticos dos quatro domínios, usando as credenciais já configuradas. O relatório tem resultado por exercício, modelo executado quando reportado, latência, consumo reportado e qualidade aferida por rubrica preliminar de fonte e conteúdo. Use a mesma bateria para comparar ambiente local e nuvem. Para homologação profissional, complemente com avaliação dos materiais pelo especialista responsável.

### Evidências registradas

- **Descoberta pública real.** O catálogo oficial respondeu e retornou 12 SKUs qualificados pelo filtro de preço, incluindo o roteador gratuito. [Catálogo da API](https://openrouter.ai/api/v1/models)
- **Interface, fila e recuperação.** Pela interface Windows, um trabalho sem modelos generativos salvou e exportou auditoria, matriz de NRs, indicadores, formulário e apostila. Os testes da fila também cobriram retomada de curso a partir de checkpoint e preservação de resultados. O executável congelado abriu em base temporária e exibiu a tela inicial. O instalador v2.0.0 permanece como artefato da etapa anterior.
- **Cota, privacidade e degradação.** Respostas controladas HTTP 402, 429 e 503 verificaram o teto no corpo da requisição, a ausência de alternância para cobrança, o resfriamento e a seleção de alternativas. A fila executou OCR local real com Tesseract após falha simulada do transporte remoto e gravou o vínculo com a página. A revisão independente reclassificou um documento durante o lote e observou que apenas o primeiro documento foi enviado ao transporte de teste. A gravação, leitura e remoção de um valor sintético foram verificadas no Cofre do Windows.
- **Regressão.** A suíte registrou 273 aprovações e um teste opcional ignorado, que procura Ollama no endereço padrão. A rodada focada do assistente e da política de nuvem teve 25 aprovações. A rodada de trabalho composto e retomada teve quatro. O SHA-256 do executável Windows usado no teste de abertura foi `50b609f60c3169c003ca0529dc37bfee59be8fe79461584092930b933ba74206`.

### Inferência real de referência local

As duas configurações locais inicialmente salvas estavam com a conexão recusada. Em seguida, o Qwen3 0.6B foi executado em CPU com Ollama em um ambiente temporário, fora da instalação da profissional. O modelo passou nos quatro exercícios curtos da rubrica preliminar. [Modelo no catálogo oficial](https://ollama.com/library/qwen3:0.6b)

| Exercício | Resultado | Latência | Tokens reportados |
| --- | --- | ---: | ---: |
| Qualidade e controle documental | Aprovado | 8,12 s | 496 |
| SST e controles de segurança | Aprovado | 2,48 s | 432 |
| GED e interpretação do indicador | Aprovado | 2,41 s | 434 |
| Capacitação e preparação do treinamento | Aprovado | 2,62 s | 449 |
| **Total** | **4/4** | **3,91 s em média** | **1.811** |

Nenhuma credencial de inferência externa foi localizada na base e nas variáveis verificadas. A inferência autenticada, a recuperação entre serviços remotos em operação, a conferência em extrato do provedor e a comparação pareada de qualidade, latência e tokens ficaram pendentes. O resultado local mede exercícios sintéticos e serve como referência para essa futura comparação.


## Atualização da Missão 13A — 03/12/2026

No workspace, a política de preço usa Decimal exato e os resultados de chat distinguem teto de custo e custo reportado. Preço inesperado ou **custo não informado** interrompe a execução; não autoriza fallback faturável. No streaming OpenRouter o pedido inclui `stream_options.include_usage`; sem `usage.cost` explícito zero a rota é suspensa. O benchmark só grava rotas quando todas as amostras remotas bem-sucedidas comprovam custo zero observado. Visão remota requer SKU e endpoint concretos, preço de imagem explicitamente zero, retenção de segurança desabilitada, autorização vigente e dados públicos. Na descoberta desta rodada não houve endpoint de visão qualificado. A imagem é preparada com limites e sem metadados; OCR local é fallback parcial. O assistente dispõe de testes sintéticos de JSON e OCR com autorização explícita, sem envio automático de documentos. Não confundir recibo de teste, disponibilidade de catálogo e prova comercial da conta.

Ver [relatório da fase 13A](evolucao/FASE_13A/REVISAO_EXECUCAO_2026-12-03.md). Regressão local: 326 aprovados, 1 ignorado. Nenhuma credencial remota configurada no ambiente verificado, nenhuma inferência real, e nenhuma nova rota direta multicloud habilitada. A fase permanece parcial. O instalador v2.0.0 anterior não inclui essas alterações.
