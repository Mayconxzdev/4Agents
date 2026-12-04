# Missão 14 — Infraestrutura remota especializada e resiliência

Status: **em execução (03/12/2026)**. Workspace SERVIDOR, `C:\Users\Projeto3\Desktop\Gui`, `main`, HEAD `c8fbf67`. Nenhum push, deploy externo, compra ou cobrança. Trabalho herdado das fases 13A/13B preservado.

## 1. Diagnóstico medido antes de mudar

Comando: `.venv\Scripts\python.exe scripts\medir_baseline_14.py --output docs\evolucao\FASE_14\evidencias\baseline.json`

| Métrica | Valor | Observação |
|---|---|---|
| Abertura fria até janela visível | 0,28 s | `Service` novo em pasta temporária vazia, janela real do Windows |
| Import de `native_main` | 1,74 s | processo separado, sem rede |
| Pico de RAM do processo de medição | 188,1 MB | `K32GetProcessMemoryInfo`, janela aberta |
| Código-fonte Python (`sgi`, `scripts`, `tests`) | 7,5 MB | sem `.venv`, sem artefatos |
| `.venv` | 957,5 MB | ambiente de desenvolvimento, não vai ao instalador |
| Artefatos em `ENTREGA` | 1.553,0 MB | inclui o instalador congelado v2.0.0 e payloads |
| Rede obrigatória para abrir | não | `network_required: false` |
| Worker em execução na abertura | não | `worker_running: false` |

O perfil leve está dentro do esperado para PySide6; o peso real da entrega está no `ENTREGA`, não no código.

## 2. Classificação de dados e o que pode sair do PC

| Classe | Exemplos | Destino permitido |
|---|---|---|
| Pública/sintética | normas públicas, dados de teste | qualquer worker autorizado |
| Interna do cliente | relatórios sem dado pessoal | somente worker com contrato e autorização por trabalho |
| Privada/sensível | laudos, fichas, imagens de acidentes, dados de trabalhadores | **não sai do PC**; execução local obrigatória |
| Credencial | chaves, tokens | nunca sai, nunca em log, nunca em fixture |

Regra aplicada no código: o worker remoto só recebe pacote após autorização explícita e minimização; a rota local nunca exige autorização de envio porque não há envio. O acervo privado e o SQLite permanecem no PC; o worker não recebe banco nem acervo.

## 3. Pesquisa de infraestrutura (verificada em 03/12/2026)

| Opção | Limite gratuito verificado | Adequação a renderização/OCR pesado | Termos/risco |
|---|---|---|---|
| Cloudflare Workers | 100.000 req/dia, **10 ms de CPU por requisição**, 128 MB de RAM, 50 subrequests | Não: 10 ms de CPU não renderiza PDF nem roda OCR | Free não aceita CPU prolongada; Workflows/Containers são pagos |
| Cloudflare Workers AI | 10.000 Neurons/dia; vários modelos exigem plano pago | Só inferência, não renderização | Alguns modelos exigem cartão/plano pago |
| Render Free | 512 MB de RAM, US$ 0, serviço hiberna | Marginal: 512 MB pode rasterizar poucas páginas, mas hiberna e não é produtivo | Sem SLA; requer conta e deploy externo autorizado |
| Koyeb | Não há plano gratuito vigente; Pro US$ 29/mês + compute | Fora do custo zero | — |
| Modal | Starter US$ 0 + compute com **US$ 30/mês de crédito** | Crédito de teste, não gratuidade recorrente | Cartão/verificação; crédito não é franquia |
| Hugging Face Spaces | CPU Basic sem custo, mas criar Space Gradio/Docker exige plano pago; 2 Spaces ZeroGPU em conta gratuita | Não para CPU/OCR contínuo | Free hiberna; Docker/Gradio exigem PRO |
| Google Colab | Ambiente interativo, não infraestrutura de produção | Não | Proibido como backend produtivo |
| Oracle Cloud Always Free | Divulgado como 4 OCPU ARM/24 GB, mas a página retornou 403 nesta rodada | Não verificado nesta rodada | Exige cartão para verificação; não homologado |

Conclusão: **não existe, nas fontes verificadas, hospedagem gratuita sustentável e sem cartão para renderização/OCR de produção**. Crédito de teste não é gratuidade. A missão, portanto, entrega o protocolo de worker e um **worker local separado real**, com o caminho remoto documentado e explicitamente bloqueado por ausência de conta autorizada.

## 4. ADR-14 — worker separado sobre a fila existente

- **Decisão**: um processo Python separado (`scripts/worker_sgi.py`) consome a fila SQLite existente por *lease*, executa a capacidade `pdf_rasterize` (pypdfium2) e devolve o resultado ao mesmo banco, com checksum. O app abre e opera sem o worker e sem rede; se o worker não estiver disponível, a mesma capacidade roda em processo local (fallback).
- **Protocolo**: contrato versionado (`sgi/worker_protocol.py`), job idempotente por `job_id + node + attempt`, token de capacidade em HMAC-SHA256, prazo, progresso, cancelamento cooperativo, retries limitados com backoff, checksum SHA-256 do artefato, TTL de artefatos temporários e escopo por `company_id`/`scope_id`.
- **Transporte**: SQLite compartilhado no PC (sem broker, sem armazenamento central). O modo HTTP de loopback existe apenas para healthcheck/diagnóstico e não é obrigatório.
- **Alternativas descartadas**: broker externo (adiciona dependência e superfície), fila paralela (duplicaria a existente), serviço pago (custo não autorizado), crédito de teste como base (não é franquia).
- **Consequências**: ganho de isolamento de CPU/RAM do processo pesado; custo R$ 0; homologação remota permanece pendente até haver conta autorizada.

## 5. Implementação

### Arquivos

| Arquivo | Papel |
|---|---|
| `sgi/models.py` | `WorkerTask`: sub-tarefa do trabalho, com empresa/escopo, lease, tentativa, checksum, progresso, resultado e TTL |
| `sgi/worker_protocol.py` | Contrato versionado (`PROTOCOL_VERSION=1`), envelope assinado por HMAC-SHA256, identidade idempotente, recibos e erros tipados |
| `sgi/worker_engine.py` | Rasterização real de PDF com pypdfium2, limite de pixels/páginas, progresso e cancelamento cooperativo |
| `sgi/worker_queue.py` | Enfileirar, reivindicar com lease, heartbeat, cancelar, concluir com verificação de checksum, falhar com retry limitado, expirar |
| `sgi/pdf_worker.py` | Adaptador do Portal: modos `worker`, `inline`, `auto` e `local`, com fallback |
| `scripts/worker_sgi.py` | Processo separado real (`--once`/`--watch`), healthcheck e purga |
| `sgi/native_service.py` | `worker_status()` e `render_document_pages(...)`, com recusa de documento privado |
| `tests/test_m14_worker.py` | 11 testes: autorização, idempotência, checksum, empresa/escopo, cancelamento, lease expirado, TTL, privacidade, limite de tamanho |

### Fluxo

1. O Portal valida empresa, escopo, trabalho, classificação e autorização; copia o PDF para `worker/staging/<empresa>/<uuid>/input.pdf` e grava o SHA-256.
2. Um envelope JSON assinado é gravado na mesma pasta. Ele contém apenas identidade, limites e checksum — nunca o caminho do banco, do acervo ou credenciais.
3. O worker reivindica a tarefa em `BEGIN IMMEDIATE` com lease de 90 s. Worker que morre tem a tarefa recolocada na fila quando o lease expira.
4. Cada página renderizada atualiza o progresso no banco; o cancelamento é observado entre páginas.
5. Na conclusão, o worker confere cada PNG e grava o recibo. O Portal confere de novo o checksum antes de considerar concluído e remove a cópia de entrada.
6. Entradas expiradas (TTL padrão de 24 h, purga configurável) são apagadas com `purge_expired`.

### Segurança e privacidade

- Documento com confidencialidade `local` é recusado antes de qualquer cópia (`render_document_pages`).
- Envio exige `authorized=True`; o envelope HMAC impede que um arquivo plantado na pasta seja executado.
- Alteração da entrada após o enfileiramento falha com `checksum_mismatch`; após 3 tentativas a tarefa termina `failed` e a saída parcial é apagada.
- A pasta de staging é separada por empresa e o trabalho é validado contra `company_id`/`scope_id`; empresa ou escopo divergentes geram `PolicyRefusal`.
- Nenhuma cobrança: a capacidade é local. O caminho remoto reutiliza o mesmo contrato, mas não foi homologado.

## 6. Critérios de aceite

| Critério | Veredito | Evidência |
|---|---|---|
| Job real com envio permitido, processamento e arquivo íntegro | **aprovado** | `evidencias/worker/relatorio.json`: 6 páginas, worker separado, 6/6 SHA-256 conferidos |
| Progresso legível | **aprovado** | amostras 0, 1, 20, 35, 50, 65, 80, 95, 100% no mesmo relatório |
| Cancelamento | **aprovado** | `cancel.status=cancelled`, staging removido |
| Retomada após interrupção | **aprovado** | worker morto no meio; lease expirou; segundo worker concluiu (`resume_after_kill.status=done`) |
| Comparação com execução local | **aprovado** | local 562 ms × worker separado 547 ms para 6 páginas (mesmo notebook, dados sintéticos) |
| Idempotência | **aprovado** | segundo `enqueue` devolve a mesma tarefa; conclusão repetida não duplica |
| Empresa/escopo errados | **aprovado** | `PolicyRefusal` em `tests/test_m14_worker.py` e no relatório |
| Documento privado nunca enviado | **aprovado** | recusa antes do staging; teste dedicado |
| Arquivo adulterado | **aprovado** | 3 tentativas, `failed`, `checksum_mismatch`, saída parcial apagada |
| TTL/remoção | **aprovado** | `purge_expired` apaga staging e marca `expired` |
| App abre sem worker e sem rede | **aprovado** | `baseline.json` (0,28 s até a janela, `network_required=false`) e `health_before_worker` com 0 workers |
| Fila não perde trabalho | **aprovado** | lease + WAL + retomada após morte do worker |
| Credenciais/documentos privados não vazam | **aprovado** | envelope sem segredos; recusa de privado; staging por empresa |
| Medir pico de RAM do worker | **não executado** | só o pico do processo principal foi medido (188,1 MB); o worker roda em processo separado e o pico dele não foi amostrado |
| Hospedagem remota real homologada | **bloqueado** | nenhuma conta de hospedagem autorizada; Render Free (512 MB) e Cloudflare Free (10 ms de CPU) não atendem com garantia de custo zero |
| Duas alternativas gratuitas materialmente diferentes em produção | **bloqueado** | pesquisa feita, nenhuma opção gratuita sustentável e sem cartão para CPU/OCR |
| Instalador com o worker | **não executado** | binário v2.0.0 congelado; reconstrução pertence à missão 23 |

## 7. Matriz de implantação e operação

| Cenário | Como operar | Custo | Estado |
|---|---|---|---|
| Notebook sozinho (padrão) | `mode='auto'` cai para execução local se nenhum worker foi visto | R$ 0 | homologado |
| Worker local separado | `python scripts/worker_sgi.py --data-dir <base> --watch` | R$ 0 | homologado |
| Worker em outra máquina da mesma rede | não implementado; exigiria transporte autenticado e TLS, hoje só SQLite local | R$ 0 | não executado |
| Render/Koyeb/Cloudflare/Oracle | exigiria conta, cartão e deploy externo autorizado | US$ 0 a US$ 29+/mês | bloqueado |

### Runbook

```powershell
# Saúde, sem abrir a interface
.\\.venv\\Scripts\\python.exe scripts\\worker_sgi.py --data-dir C:\\Portal --once
# Operação contínua
.\\.venv\\Scripts\\python.exe scripts\\worker_sgi.py --data-dir C:\\Portal --watch --lease-seconds 90
# Limpeza de staging vencido
.\\.venv\\Scripts\\python.exe scripts\\worker_sgi.py --data-dir C:\\Portal --once --purge-days 0
```

### Rollback

- Remover o processo do worker não afeta a abertura: o Portal volta ao modo local.
- `worker_tasks` é tabela aditiva; não altera tabelas existentes. Reverter o código deixa a tabela órfã, sem perda de dados do cliente.
- Tarefas pendentes podem ser canceladas por `cancel_task` ou expiram pelo TTL.

### Riscos residuais

1. Cancelamento é cooperativo: um worker morto no meio de uma página pode deixar resíduo até a purga; o lease recupera a tarefa, mas o arquivo temporário depende do TTL.
2. O worker local confia no sistema de arquivos e no segredo HMAC do próprio PC; não há atestação remota.
3. Ainda não há worker remoto homologado; toda a prova é local e não cobre latência de rede, hibernação de provedor ou transferência de tenant.
4. O pico de RAM do processo do worker não foi medido nesta rodada.

## 8. Evidências desta rodada

- `evidencias/baseline.json` — perfil medido antes das mudanças.
- `evidencias/skills-14.txt` — seis consultas `npx skills find` obrigatórias.
- `evidencias/worker/relatorio.json` — job real, progresso, cancelamento, retomada, recusas e checksums.
- `evidencias/worker/base/` — base SQLite e artefatos da execução (dados sintéticos).
- `evidencias/regressao-14.txt` — regressão completa após as mudanças.

