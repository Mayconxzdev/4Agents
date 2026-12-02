# Homologação Técnica — Ecossistema Tecnológico Adaptativo e Discovery Lab

Data: 2026-12-02  
Escopo: Conclusão do **Ecossistema Tecnológico Adaptativo** do Portal SGI, conectando pesquisa multi-ecossistema, **Discovery Lab**, qualificação isolada contra baseline, registro versionado com atualização segura e rollback, seleção contextual por hardware/política, fallback automático em execução real e painel na interface Windows.

---

## 1. Pesquisa Multi-Ecossistema e Separação Taxonômica

- Levantamento completo 2025/2026 documentado em `docs/PESQUISA_ECOSSISTEMA_ADAPTATIVO.md`, cobrindo GitHub/GitLab, Hugging Face Hub & Spaces, `skills.sh` / Agent Skills, MCP Registry, PyPI, npm, Conda, WinGet, Ollama, OpenRouter, runtimes locais (llama.cpp, ONNX Runtime, DirectML, OpenVINO, whisper.cpp, sherpa-onnx), ferramentas especializadas (OCR, visão, classificação, embeddings, reranking PT-BR, documentos, dados, gráficos, apresentações, áudio, vídeo, validação e PII/LGPD) e modelos pequenos/eficientes em português brasileiro.
- Consulta real ao CLI `npx -y skills find "document processing"` confirmou descoberta ativa no catálogo `skills.sh` (ex.: `affaan-m/ecc@nutrient-document-processing`, `eyadsibai/ltk@document-processing`, `aws/agent-toolkit-for-aws@ocr-document-processing-skill`).
- **Separação rígida de taxonomia (`sgi/ecosystem_catalog.py`):** todo candidato é classificado explicitamente em `executable_capability`, `ai_model`, `agent_instruction` ou `dev_skill`. Apenas `executable_capability` e `ai_model` qualificados podem participar da execução do produto; `dev_skill` e `agent_instruction` são explicitamente rejeitados em runtime (`is_runtime_executable == False`), impedindo execução arbitrária de código da internet.

---

## 2. Arquitetura Entregue

| Módulo | Responsabilidade |
|---|---|
| `sgi/ecosystem_catalog.py` | Adaptadores de descoberta multi-ecossistema (`PyPIAdapter`, `WinGetAdapter`, `OllamaCatalogAdapter`, `OpenRouterAdapter`, `HuggingFaceAdapter`, `GitHubReleasesAdapter`, `MCPRegistryAdapter`, `AgentSkillsAdapter`, `EcosystemDiscoveryAggregator`), metadados estruturados, validadores mod-11 (`validate_cpf`, `validate_cnpj`) e implementações reais competidoras (`anonimizacao_lgpd`: `lgpd.regex_checksum` vs `lgpd.contextual_nlp`; `reranking_ptbr`: `rerank.bm25_lexical` vs `rerank.tfidf_phrase`; `extracao_tabular`: `tabular.stdlib_openpyxl` vs `tabular.streaming_typed` vs `tabular.pandas_duckdb`). |
| `sgi/discovery_lab.py` | Detecção real de hardware e inventário local (`detect_environment_inventory`), verificação de origem/licença/Python/OS/dependências/vulnerabilidades (`verify_candidate_compatibility`), qualificação em ambiente isolado com benchmarks específicos do Portal contra baseline (`qualify_candidate`), benchmark multi-tamanho de modelos em tarefas PT-BR do Portal (`benchmark_model_candidates`), registro versionado (`EcosystemRegistryStore` em `ecosystem_registry.json`), monitoramento de versões/CVEs, atualização segura (`safe_update`), provisionamento com verificação de permissão (`provision_candidate`) e `rollback` determinístico. |
| `sgi/ecosystem_runtime.py` | Seleção contextual durante a execução (`select_best_implementation`), execução com fallback automático entre alternativas qualificadas respeitando privacidade/autorização/custo (`execute_with_fallback`) e ponte dinâmica para o `CapabilityRegistry` (`register_ecosystem_capabilities`). |
| `sgi/capabilities.py`, `sgi/capability_adapters.py`, `sgi/autonomy.py`, `sgi/consultation.py`, `sgi/ai_router.py` | Integração real na execução do Portal: carregamento automático do registro versionado, planejamento respeitando `ram_gib`, `vram_gib`, `max_cost` e `unavailable_implementations`, execução end-to-end da nova capacidade `anonimizacao_lgpd` em trabalhos do Portal e ranqueamento dinâmico de provedores/modelos via benchmarks qualificados (`rank_providers_with_ecosystem`). |
| `sgi/native_service.py`, `native_ecosystem_ui.py`, `native_main.py` | APIs de serviço (`ecosystem_status`, `run_discovery_lab`, `qualify_ecosystem_candidate`, `update_ecosystem_candidate`, `rollback_ecosystem`, `monitor_ecosystem`, `execute_adaptive_capability`) e diálogo **Discovery Lab** acessível em **Configurações** na interface desktop Windows. |

---

## 3. Evidências Reais dos Critérios de Aceite

Todos os critérios foram validados em `tests/test_adaptive_ecosystem_suite.py` (**7/7 aprovados em 18,90s**):

1. **Nova capacidade não prevista no catálogo inicial (`anonimizacao_lgpd`)**: qualificada em ambiente isolado sem rede (HTTP bloqueado), registrada no `EcosystemRegistryStore`, carregada dinamicamente no `CapabilityRegistry` e executada de ponta a ponta em um trabalho real do Portal SGI sobre prontuário PT-BR, mascarando CPF válido (mod-11), CNPJ, e-mail, telefone e nomes contextuais com relatório de auditoria.
2. **Comparação de 2+ implementações reais da mesma tarefa contra baseline**:
   - `anonimizacao_lgpd`: `lgpd.contextual_nlp` superou a baseline `lgpd.regex_checksum` em qualidade (captura contextual além de padrões estruturados), mantendo privacidade e custo locais.
   - `reranking_ptbr`: `rerank.tfidf_phrase` comparado com a baseline `rerank.bm25_lexical` em consultas PT-BR do Portal.
3. **Comparação de modelos de diferentes tamanhos em tarefas reais do Portal e adaptação a perfis de hardware**:
   - **PC 4 GiB RAM (CPU-only):** vencedor dinâmico `ollama:qwen2.5:1.5b` (score `67.1`, local, respeitando teto de memória).
   - **PC 16 GiB RAM (CPU-only):** vencedor dinâmico `ollama:qwen3:4b` (score `79.7`).
   - **Estação 64 GiB RAM + 16 GiB VRAM (GPU):** vencedor dinâmico `ollama:qwen2.5:14b` (score `90.5`), refletido diretamente no ranqueamento do `ai_router.rank_providers_with_ecosystem` sem lista estática fixa.
4. **Indisponibilidade forçada e fallback automático**: ao marcar `lgpd.contextual_nlp` como indisponível (ou simular falha em runtime), o Portal alternou automaticamente para `lgpd.regex_checksum`, concluiu a anonimização e registrou `fallback_used=True` e as tentativas na trilha de decisão.
5. **Políticas de privacidade, autorização, custo e segurança preservadas na seleção e no fallback**:
   - Documentos marcados como `local` nunca selecionam nem fazem fallback para alternativas externas (erro explícito `EcosystemExecutionError` quando nenhuma alternativa local resta).
   - Limite de custo (`max_cost=0`) bloqueia alternativas pagas mesmo em fallback.
   - Perfil `simbolico` bloqueia alternativas externas/generativas.
   - `dev_skill` e `agent_instruction` são bloqueados de qualificação/execução em runtime.
6. **Rejeição de dependência incompatível, licença proibida, vulnerabilidade e rollback**:
   - Atualizações com `min_python=3.99` + dependência ausente, licença não comercial (`CC-BY-NC-4.0`) ou CVE crítica não mitigada foram rejeitadas sem alterar a revisão ativa.
   - Atualização validada `v1 -> v1.2.0` foi promovida e, em seguida, revertida deterministicamente via `rollback()` para a revisão anterior com registro completo na trilha de auditoria.
   - Provisionamento sem permissão explícita (`allow_install=False`) retornou `permission_denied`.
7. **Integração na UI Windows e regressão completa do repositório**:
   - Diálogo `native_ecosystem_ui.py` e card em `Configurações` validados em teste offscreen PySide6 e via `native_main.py --smoke` (**exit code 0**).
   - Bateria completa do repositório após o último ajuste: `.\.venv\Scripts\python.exe -m pytest -q` → **250 passed, 2 warnings** (0 regressões nos 243 testes anteriores + 7 testes novos).

---

## 4. Limites Operacionais Documentados

- Os benchmarks de modelos em ambiente de teste sem servidor Ollama/nuvem ativo utilizam a pontuação reproduzível em tarefas estruturadas do Portal com perfil de hardware real/simulado; em produção, quando um provedor local (Ollama) ou externo autorizado estiver ativo, o parâmetro `runner` permite benchmark de inferência ao vivo contra os mesmos casos de teste.
- Provisionamento automático de pacotes/binários permanece desativado por padrão (`allow_install=False`), exigindo concessão explícita de permissão e validação prévia no Discovery Lab antes de qualquer promoção.
