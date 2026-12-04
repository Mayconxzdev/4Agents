# Missão 13A — relatório de execução (03/12/2026)

Status: **PARCIAL — não homologada comercialmente**. Workspace SERVIDOR, C:\Users\Projeto3\Desktop\Gui, main, HEAD c8fbf67740531dc1b9f6b6f328e016ef152c7a2f. Trabalho local não commitado; nenhum push, deploy, publicação ou compra. Alterações preexistentes em cloud_gate.py, contratos, script de benchmark e testes M13A preservadas. Clone de revisão separado C:\repos\4Agents-m13a-review para baseline. Não é um novo branch.

## Baseline e evidências
- Python 3.12.10, PySide6 6.12.0, HTTPX 0.28.1, Pydantic 2.14.4, Pillow 12.3.0, SQLAlchemy 2.1.9, pytest 9.2.0.
- Baseline completo: 271 passed, 3 skipped, 2 warnings, 264.88s. Focado: 21 passed, 2 skipped. Regressão após implementação: 326 passed, 1 skipped, 2 warnings, 274.27s. Logs em evidencias/.
- Instalador v2.0.0 113137030 bytes, SHA256 B1E6F5211692F3C302651C2E7C089CD5E1DD21B89C98E3797A74A4D755526B10, histórico, não reconstruído.
- Descoberta pública OpenRouter 03/12/2026 19:11:56Z: 468 linhas, 12 SKUs anunciados gratuitos incluindo roteador, 6 consultas de endpoints HTTP 200, catálogo 1200.8 ms. SHA256 do relatório descoberta-publica.json: A1081E40F2072AAB4CEE6C3FF9BD9E24C8EFEBD29C5AC6E8B3ED2DE724FA6946. Zero inferências autenticadas. Consulta pública separada de /endpoints/zdr: HTTP 200, 1058 registros, nenhum correspondente aos cinco SKUs concretos de visão gratuita anunciados. Não confundir descoberta com elegibilidade.
- Nenhuma credencial externa localizada nas variáveis verificadas ou na base/cofre configurado. Não se buscou chaves em arquivos privados. Não se enviou material de empresas reais. Nenhum gasto realizado nesta execução; não se demonstrou faturamento em conta remota.
- Desktop: Qt plataforma Windows, janela visível e QTest, não offscreen. Script homologar_missao_13a_desktop.py, exit 0, pedido único sintético com quatro domínios, 7 resultados, indicador total 20, pacote ZIP validado, revisão pendente. Evidências em evidencias/desktop. Sem automação UIA externa e sem homologação visual integral de páginas/slides/áudio.

## Mudanças e decisão arquitetural
- cloud_price_policy.py: Decimal exato, rejeita booleanos, nulos, ausentes, preços ínfimos positivos e campos de preço não zero. Filtro integrado ao catálogo oficial. 25 testes.
- ai_router.py e cloud_gate.py: integração da reserva atômica existente por conta/modelo; resposta com custo positivo ou inválido causa UnexpectedCloudCost, cooldown e interrupção sem fallback; ausência de usage.cost é desconhecida, não comprovação de zero. cost_usd legado é teto, cost_reported_usd é observação. Cache de chat incorpora modalidade, hash de imagem e fingerprint de credencial; cancelamento/consentimento rechecados antes de retorno/persistência. 6 testes de dispatch. OCR legado preservado; revisão adicional de cache OCR pendente.
- cloud_hybrid.py: metadados de preço exato; visão exige SKU concreto, preço de imagem explícito zero, endpoint/tag permitido com safety_retention=false, prazo de validade 12h, max_price zero e restrições no transporte. Sem inferência real de visão; metadados sujeitos a mudança. Não declarar ZDR absoluto no texto.
- cloud_vision.py: valida hash original, limite de tamanho 15MB/20MP, rejeita animação, orientação EXIF e remoção de metadados, redução 1280 px e JPEG de até 1MB; prompt mínimo; resultado tipado e revisão humana. capability_adapters.py registra cloud e local na fila existente. OCR Tesseract local é fallback parcial, não descrição visual comprovada. 4 testes, transporte de nuvem simulado.
- modality_contracts.py, homologar_missao_13a.py e testes preexistentes utilizados: contratos de nove modalidades, descoberta real e corpus de benchmark. Integração completa de estados por modalidade na GUI e benchmarking real pendentes.
- cloud_probe.py, native_service.py, native_review_ui.py: confirmação explícita de amostras sintéticas JSON/OCR, execução assíncrona, recibo sem segredo ou resposta bruta em SQLite, fingerprint da credencial, exclusão de simulados por padrão na leitura. Quatro testes aprovados. Não constitui prova de quota/preço comercial.
- Não instalar outro gateway, servidor, modelos pesados ou dependências. Reutilizar HTTPX/SQLite/Capability Registry/fila/Evidence Graph. Sem alterações globais de skills.

## Pesquisa e ADR
Pesquisa realizada em 03/12/2026. Links abaixo oficiais ou repositórios originais; versões, licenças individuais e scanner/SBOM integral de alternativas não foram homologados, pois não foram instaladas.
| Alternativa | Comparação e decisão |
|---|---|
| Roteador nativo HTTPX + SQLite | Selecionado: já integrado a escopo, fila, cancelamento e exportação; nenhuma infraestrutura adicional. Testes locais acima. |
| LiteLLM (https://github.com/BerriAI/litellm) | Muitos provedores, orçamento e proxy; adicionaria dependência e superfície de segurança; não substitui prova de custo/termos por conta. Não instalado. Revisão de advisories e incidente de cadeia de dependências em 2026. |
| Bifrost (https://github.com/maximhq/bifrost) | Gateway Go Apache-2.0, concorrência e fallback; exige processo/infra adicional e integração com política local. Não instalado. |
| any-llm (https://github.com/mozilla-ai/any-llm) | SDK Python Apache-2.0, abstração entre provedores; possível integração futura sem serviço separado, mas não comprova custo. Não instalado. |
| Portkey (https://github.com/Portkey-AI/gateway) | Gateway MIT; não necessário duplicar roteador. Não instalado. |

| Provedor | Estado/razão |
|---|---|
| OpenRouter | Descoberta pública real. Texto/JSON guardrails existentes; conta não configurada no ambiente. Visão: nenhum endpoint qualificado na consulta. https://openrouter.ai/pricing ; https://openrouter.ai/docs/api/reference/limits ; https://openrouter.ai/docs/guides/routing/provider-selection ; https://openrouter.ai/api/v1/endpoints/zdr |
| OCR.space | Preservado. Sem credencial; simulador apenas. https://ocr.space/ocrapi |
| Gemini | Free tier depende de projeto/conta; tratamento de dados difere; chave válida não prova plano. https://ai.google.dev/gemini-api/docs/pricing ; https://ai.google.dev/gemini-api/terms |
| Groq | Limites de plano e conta; sem prova de gratuidade da conta. https://console.groq.com/docs/rate-limits |
| Workers AI | Franquia no Free, excedente/planos pagos e modelos específicos; autorização e identificação do plano ausentes. https://developers.cloudflare.com/workers-ai/platform/pricing/ |
| HF/Cerebras/NVIDIA/SambaNova/Mistral/Cohere/Chutes/ModelScope | Candidatos não ativados, sem verificação completa por conta/modalidade; créditos de avaliação não equivalem a free recorrente. https://huggingface.co/docs/inference-providers/pricing |

Skills inventariadas no .agents/skills; lidas find-skills, differential-review, property-based-testing e aplicadas respectivamente na descoberta, revisão diferencial e testes negativos/limites. Seis buscas exatas da missão via npx --no-install skills find, exit 0. Referências: https://skills.sh/ ; https://github.com/vercel-labs/skills ; https://agentskills.io/specification ; https://registry.modelcontextprotocol.io/ ; https://github.com/modelcontextprotocol/ext-skills ; https://github.com/yusufkaraaslan/Skill_Seekers ; https://github.com/gengirish/skills-mcp ; https://github.com/getskill-agent/getskill-mcp ; https://github.com/satella-dev/skill-finder. Sem instalar scripts externos. Scanners de terceiros não disponíveis no PATH. Pesquisa e análise de licenças, SBOM e vulnerabilidades de todo catálogo: incompletas. Comparação de alternativas é documental, não benchmark de desempenho.

## Aceite
| Critério | Estado | Evidência/limite |
|---|---|---|
| Baseline, mudanças no workspace e regressão | aprovado | Logs 271 -> 326, zero falhas |
| Descoberta de catálogo público | aprovado | JSON datado e hash |
| Preço exato, custo inesperado, cache chat, quotas e cancelamento | aprovado nos testes | Fixtures e testes negativos; não extrato de cobrança real |
| Fluxo visão com autorização, revisão e fallback | aprovado em integração local/simulada | 4 testes; remoto bloqueado por política e ausência de credenciais |
| GUI com quatro domínios, sem seleção de modelo | aprovado no Windows offline | relatorio.json, ZIP, capturas; UIA externa não executada |
| Duas rotas independentes gratuitas e reais | bloqueado | Nenhuma conta configurada/qualificada |
| Benchmark remoto PT-BR, p50/p95, consumo real | bloqueado | Harness existente, sem credencial e sem custo comprovado |
| Embeddings, reranking, STT, TTS e imagem | não executado | Contratos definidos; não rotas remotas homologadas |
| Revisão independente | não concluída | Codex read-only iniciado, sem parecer verificável (stdin); revisão manual parcial |
| Renderização integral, novo instalador e rubrica comercial | não executado | Sem inspeção visual integral nem validação por profissional |
| Certificação comercial da fase | reprovada/incompleta | Critérios obrigatórios pendentes; nenhuma pontuação inventada |

## Reproduzir
No workspace:
```powershell
.\.venv\Scripts\python.exe -m pytest -q -o faulthandler_timeout=90
.\.venv\Scripts\python.exe scripts\homologar_missao_13a.py --output docs\evolucao\FASE_13A\evidencias\descoberta-publica.json
.\.venv\Scripts\python.exe scripts\homologar_missao_13a_desktop.py --output docs\evolucao\FASE_13A\evidencias\desktop
git diff --check
```
A inferência real exige configuração de conta própria e consentimento explícito por trabalho; não usar chaves de terceiros ou contornar quotas. Primeiro verificar plano/faturamento/termos do endpoint, executar prova sintética e benchmark, só então habilitar novas rotas; depois revisar cache OCR/privacidade e qualificar demais modalidades. Para rollback seletivo revisar git diff e restaurar exclusivamente alterações desta missão após preservar o trabalho preexistente; não usar reset destrutivo. Tabela synthetic_probe e campos de catálogo novos são aditivos; reabrir estado anterior requer ignorar campos novos, sem apagar acervo. Nenhum commit foi criado. Não avançar fase.
