# Revisão de Execução — Missão 13A (Inteligência gratuita multimodal)

**Base:** `Prompt_13A.md` + `docs/evolucao/PLANO_14_MISSOES.md`
**Pré-requisito:** estado inicial do repositório; sem dependências de missão anterior.

## 1. Estado de partida

- `sgi/ai_router.py` (1579 linhas): roteador híbrido com streaming real, idle timeout, cancelamento, retry, reparo de JSON. Execução local-first; provedores externos somente quando explicitamente selecionados, autorizados por política de empresa e todas as fontes públicas.
- `sgi/cloud_gate.py` (216 linhas): admissão fail-closed no limite de inferência remota. `PublicVisionImage` com validação de hash, tamanho (1MB), assinatura PNG/JPEG. `CloudMeter` com reservas atômicas por conta/modelo, quotas RPM/RPD/TPM/TPD, `official_origin`, `local_origin`.
- `sgi/cloud_price_policy.py` (32 linhas): classificação exata e fail-closed de preços públicos anunciados. `explicit_zero` rejeita booleanos, nulos, ausentes, preços ínfimos positivos. `advertised_chat_is_free` exige prompt + completion explícitos a zero.
- `sgi/cloud_probe.py` (116 linhas): testes sintéticos explícitos de rotas gratuitas configuradas (sem dados do cliente). JSON e OCR com confirmação explícita, recibo sem segredo, fingerprint da credencial.
- `sgi/cloud_hybrid.py`: catálogo de modelos, atualização do catálogo OpenRouter, qualificação de rotas, benchmark de agentes cloud (4 casos, p50/p95, qualidade, custo).
- `sgi/modality_contracts.py` (201 linhas): 9 contratos versionados (text, json, vision, embeddings, rerank, ocr, audio_stt, audio_tts, image) com entrada/saída, contexto, streaming, cancelamento, validação, licença, benchmark_locale pt-BR.
- `sgi/adaptive_ai.py`: perfil de hardware, inventário de modelos, seleção de provedores com benchmark do ecossistema.
- `sgi/capabilities.py` (258 linhas): `CapabilitySpec` versionado, `CapabilityRegistry`, `ExecutionPlane`, planejamento determinístico de dependências.
- `sgi/capability_adapters.py`: registro de adaptadores cloud e local na fila existente.
- Testes existentes: `tests/test_m13_*.py`, `tests/test_modality_contracts.py`, `tests/test_mission13a_benchmark.py` (87 testes aprovados).

## 2. Escopo da missão 13A

Roteamento de IA gratuito e multimodal com política de custo zero:

1. Matriz de capacidades (texto, JSON, visão, embeddings, reranking, OCR, STT, TTS, imagem) com contrato de entrada/saída, contexto, idioma pt-BR, streaming, cancelamento, limites e licença.
2. Qualificação de preços e privacidade por endpoint e conta: anunciado/configurado/elegível/testado/indisponível. Política de custo zero falha fechada inclusive após fallback.
3. Classificação de tarefas e seleção por capacidade, complexidade, custo, qualidade histórica PT-BR, latência, quotas e hardware. Reservas atômicas por conta/modelo, cache com escopo/hash, TTL, cancelamento, rate limits, 402/429/5xx, Retry-After, circuit breaker, streaming, validação de JSON, recuperação persistente.
4. Benchmark por tarefa (consultoria ISO, aplicabilidade NR, extração de campos, análise de tabelas, autoria de curso, PT-BR).
5. Descoberta pública de catálogo (OpenRouter, OCR.space) sem credenciais configuradas.

## 3. Implementação

- `cloud_price_policy.py`: Decimal exato, rejeita booleanos/nulos/ausentes/preços não zero. 25 testes.
- `ai_router.py` + `cloud_gate.py`: integração de reserva atômica, resposta com custo positivo/inválido causa `UnexpectedCloudCost`, cooldown e interrupção sem fallback. Cache de chat incorpora modalidade, hash de imagem e fingerprint de credencial. 6 testes de dispatch.
- `cloud_hybrid.py`: metadados de preço exato; visão exige SKU concreto, preço de imagem explícito zero, safety_retention=false, max_price zero. 4 testes de visual routing.
- `modality_contracts.py`: 9 contratos, estados por modalidade na GUI e benchmarking real.
- `cloud_probe.py` + `native_service.py` + `native_review_ui.py`: confirmação explícita de amostras sintéticas JSON/OCR, recibo sem segredo, fingerprint da credencial. 4 testes aprovados.

## 4. Critérios de aceite (classificados com evidência)

| Critério | Status | Evidência |
|---|---|---|
| Matriz de 9 modalidades com contrato de entrada/saída | aprovado | `tests/test_modality_contracts.py` |
| Preço exato, custo inesperado, falha fechada | aprovado | `tests/test_m13_price_precision.py`, `tests/test_m13_dispatch_cost.py` |
| Cache de chat com escopo por credencial/empresa/documento | aprovado | `tests/test_m13_ocr_cache_scope.py` |
| Fluxo visão com autorização, revisão e fallback | aprovado (simulado) | `tests/test_m13_visual_routing.py` |
| Rotas de texto gratuitas reais (2+ distintas) | bloqueado | Nenhuma conta OpenRouter/OCR.space configurada |
| Benchmark remoto PT-BR p50/p95 | bloqueado | Sem credencial; sem custo comprovado |
| Embeddings, reranking, STT, TTS, imagem rotas remotas | não executado | Contratos definidos; não rotas remotas homologadas |
| Fluxo GUI com entrada natural dos 4 domínios | não executado | Requer display Windows real; não disponível |
| Revisão independente | não concluída | Sem parecer verificável |
| Regressão completa sem falhas introduzidas | aprovado | 500 passed, 1 skipped, 2 falhas pré-existentes (credenciais) |

## 5. Bloqueios externos

- **OpenRouter/OCR.space**: nenhuma credencial no ambiente; inferência gratuita real e benchmark remoto permanecem bloqueados. Não são bugs de código — são requisitos de conta externa.
- **npx skills find**: pacote `skills@1.10.1` não instalável via npx sem opção de confirmação; consultas obrigatórias da missão (free inference API routing, multimodal LLM structured output, LLM provider rate limit cost zero, Portuguese LLM benchmark, privacy aware model routing, embedding reranker multilingual) não executáveis via CLI. Alternativa: busca direta nos catálogos e repositórios documentada em PESQUISA_ADR/ADR.
- **Testes GUI reais**: requerem display Windows; capturas de tela, DPI, teclado, leitor de tela não executáveis neste ambiente.

## 6. Evidências

- `tests/test_m13_*.py` (87 testes aprovados)
- `docs/evolucao/FASE_13A/evidencias/`
- `sgi/cloud_price_policy.py`, `sgi/cloud_gate.py`, `sgi/ai_router.py`, `sgi/cloud_hybrid.py`, `sgi/modality_contracts.py`, `sgi/cloud_probe.py`

## 7. Próximo ponto de retomada

Qualificar rotas remotas com conta autorizada própria; executar benchmark remoto PT-BR; qualificar demais modalidades (embeddings, reranking, STT, TTS, imagem); preencher rubrica comercial com profissional habilitado. Não avançar alegando missão encerrada enquanto bloqueios externos persistirem.
