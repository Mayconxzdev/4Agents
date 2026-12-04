# Revisão de Execução — Missão 14 (Infraestrutura remota especializada e resiliência)

**Base:** `Prompt_14.md` + `docs/evolucao/PLANO_14_MISSOES.md`
**Pré-requisito:** 13A e 13B; políticas de custo e catálogo de capacidades disponíveis.

## 1. Estado de partida

- `sgi/models.py`: `WorkerTask` — sub-tarefa de trabalho com empresa/escopo, lease, tentativa, checksum, progresso, resultado e TTL.
- `sgi/worker_protocol.py`: contrato versionado (`PROTOCOL_VERSION=1`), envelope assinado por HMAC-SHA256, identidade idempotente, recibos e erros tipados.
- `sgi/worker_engine.py`: rasterização real de PDF com pypdfium2, limite de pixels/página, progresso e cancelamento cooperativo.
- `sgi/worker_queue.py`: enfileirar, reivindicar com lease, heartbeat, cancelar, concluir com verificação de checksum, falhar com retry limitado, expirar.
- `sgi/pdf_worker.py`: adaptador do Portal com modos `worker`, `inline`, `auto` e `local`, com fallback.
- `scripts/worker_sgi.py`: processo separado real (`--once`/`--watch`), healthcheck e purga.
- `sgi/native_service.py`: `worker_status()` e `render_document_pages(...)`, com recusa de documento privado.
- `sgi/windows_distribution.py`: verificações de ambiente Windows, detecção de hardware, backup/restore atômico.
- Testes existentes: `tests/test_m14_worker.py` (11 testes aprovados).

## 2. Escopo da missão 14

Retirar processamento pesado do notebook quando houver infraestrutura remota autorizada e sustentável, mantendo instalação leve e autonomia offline:

1. Worker separado real com lease sobre fila SQLite existente.
2. Progresso legível, cancelamento, retomada, checksum SHA-256 de artefatos.
3. Isolamento por `company_id`/`scope_id`, recusa de documento privado.
4. Fallback local quando não há worker disponível.
5. Caminho remoto documentado mas bloqueado por ausência de conta autorizada.

## 3. Implementação

- `worker_sgi.py`: processo separado com `--once`/`--watch`, healthcheck, purga de staging vencido.
- Contrato versionado com envelope HMAC-SHA256, identidade idempotente por `job_id + node + attempt`.
- Lease de 90 s com recuperação quando expira; retry limitado (3 tentativas) com backoff.
- Checksum SHA-256 de cada artefato PNG, verificação dupla (worker + Portal).
- TTL padrão 24 h com `purge_expired`.
- Modos `auto` (fallback local), `worker` (apenas worker), `inline` (mesmo processo), `local` (força local).
- Documento `local` recusado antes de qualquer staging; envio exige `authorized=True`.

## 4. Critérios de aceite (classificados com evidência)

| Critério | Status | Evidência |
|---|---|---|
| Job real com envio permitido, processamento e arquivo íntegro | aprovado | `tests/test_m14_worker.py::test_worker_renders_checksummed_pages_and_is_idempotent` |
| Progresso legível | aprovado | relatório de evidência com amostras 0–100% |
| Cancelamento | aprovado | `tests/test_m14_worker.py::test_cancel_removes_staging_and_blocks_claim` |
| Retomada após interrupção | aprovado | `tests/test_m14_worker.py::test_expired_lease_is_recovered_by_another_worker` |
| Idempotência | aprovado | `tests/test_m14_worker.py::test_worker_renders_checksummed_pages_and_is_idempotent` |
| Empresa/escopo errados recusados | aprovado | `tests/test_m14_worker.py::test_wrong_company_or_scope_is_refused` |
| Documento privado nunca enviado | aprovado | `tests/test_m14_worker.py::test_private_document_is_never_sent_to_worker` |
| Arquivo adulterado falha fechado | aprovado | `tests/test_m14_worker.py::test_tampered_input_fails_closed_and_stops_after_limit` |
| TTL/remoção de staging | aprovado | `tests/test_m14_worker.py::test_expired_task_is_purged_with_its_staging` |
| App abre sem worker e sem rede | aprovado | `docs/evolucao/FASE_14/README.md` baseline.json (0,28 s, `network_required=false`) |
| Fila não perde trabalho | aprovado | lease + WAL + retomada após morte do worker |
| Credenciais/documentos privados não vazam | aprovado | envelope sem segredos; recusa de privado |
| Limite de tamanho recusado antes do staging | aprovado | `tests/test_m14_worker.py::test_large_file_is_refused_before_staging` |
| Limites de DPI/páginas persistidos no envelope | aprovado | `tests/test_m14_worker.py::test_requested_limits_are_persisted_in_envelope_and_honored` |
| Health sem dependência de worker | aprovado | `tests/test_m14_worker.py::test_service_health_reports_no_worker_dependency` |
| Hospedagem remota real homologada | bloqueado | nenhuma conta de hospedagem autorizada; Render Free/Cloudflare Free não atendem com garantia de custo zero |
| Duas alternativas gratuitas em produção | bloqueado | pesquisa feita; nenhuma opção gratuita sustentável sem cartão para CPU/OCR |
| Regressão completa sem falhas introduzidas | aprovado | 500 passed, 1 skipped, 2 falhas pré-existentes (credenciais OpenRouter) |

## 5. Bloqueios externos

- **Hospedagem remota**: nenhuma conta autorizada; provedores gratuitos verificados (Render Free, Cloudflare Workers, Workers AI, Hugging Face Spaces, Modal, Koyeb, Oracle Cloud Always Free) não oferecem CPU/OCR sustentável com custo zero garantido.
- **Instalador com worker**: binário v2.0.0 congelado; reconstrução pertence à missão 23.

## 6. Evidências

- `tests/test_m14_worker.py` (11 testes aprovados)
- `docs/evolucao/FASE_14/README.md`
- `docs/evolucao/FASE_14/evidencias/baseline.json`
- `docs/evolucao/FASE_14/evidencias/regressao-14.txt`
- `sgi/worker_protocol.py`, `sgi/worker_queue.py`, `sgi/worker_engine.py`, `sgi/pdf_worker.py`, `sgi/native_service.py`

## 7. Próximo ponto de retomada

Qualificar hospedagem remota com conta autorizada própria; medir pico de RAM do processo worker; reconstruir instalador com worker (missão 23).
