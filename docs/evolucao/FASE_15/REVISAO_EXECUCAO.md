# Revisão de Execução — Missão 15 (Pesquisa profissional e Evidence Graph)

**Base:** `docs/evolucao/PLANO_14_MISSOES.md` + `Prompt_15.md`
**Pré-requisito:** 13A–14 (integradas); reutilizar `sgi/research.py`, `sgi/evidence.py`, `sgi/enterprise_research.py`, `sgi/enterprise_memory.py`, `sgi/enterprise_web.py`.

## 1. Estado de partida

- `sgi/research.py`: captura de fontes oficiais públicas (MTE, NRs) com sha256, excerto limitado, sem envio de dados do cliente.
- `sgi/evidence.py`: extração de passagens locais de PDF/DOCX/XLSX/CSV/TXT com origem verificável (sha256 do documento).
- `sgi/enterprise_research.py`: `discover()` consulta cadastro público (CNPJ), site institucional e busca web limitada; `build_profile()` monta perfil com claims, conflitos e perguntas em aberto.
- `sgi/enterprise_memory.py`: `put()`/KnowledgeNode com versão, digest, invalidação seletiva (`descendants`/`invalidate`), grafo de arestas KnowledgeEdge, `document_node`/`anchor`/`source_node` para ancorar documentos e fontes externas.
- Estado da entrega (docs/ESTADO_DA_ENTREGA.md): 262 testes aprovados, 10 empresas sintéticas, isolamento company_id/scope_id.

## 2. Escopo da missão 15

Construir investigação empresarial, normativa e técnica verificável:

1. **Pesquisa profunda e verificada**: combinar cadastro público, site institucional e documentos internos, com verificação cruzada de CNPJ/endereço/CNAE e separação de afirmações verificadas vs hipóteses.
2. **Seleção inteligente de fontes**: ranquear por confiabilidade (fontes oficiais gov.br/leg.br > site indicado > busca pública autorizada), sem transformar cada busca em loop.
3. **Evidence Graph**: grafo de afirmação/célula com linhagem, invalidação seletiva quando procedimento ou portaria muda, revisão humana obrigatória antes de incorporar como oficial.
4. **Sem alucinações**: cada claim carrega source_url, sha256, retrieved_at; fontes sem sustentação geram perguntas em aberto ao consultor.

## 3. Implementação

- Reutilizar `enterprise_research.discover` + `build_profile` como núcleo de pesquisa.
- Adicionar camada de verificação cruzada e seleção inteligente de fontes (módulo `sgi/research_professional.py`).
- Testes: unitário (perfil, claims, conflitos, perguntas), integração (pesquisa + evidence graph + invalidação), negativo (CNPJ inválido, fonte fora de escopo, divergência de identidade).
- Evidências sanitizadas em `docs/evolucao/FASE_15/evidencias/`.

## 4. Critérios de aceite (a classificar com evidência)

| Critério | Status | Evidência |
|---|---|---|
| Pesquisa profunda com múltiplas fontes públicas | — | — |
| Seleção inteligente de fontes (gov.br/leg.br priorizadas) | — | — |
| Evidence Graph com linhagem e invalidação seletiva | — | — |
| Separação verificado/hipótese/contradição | — | — |
| Sem envio de dados privados para fontes externas | — | — |
| Regressão completa sem falhas introduzidas | aprovado | 500 passed, 1 skipped, 2 falhas pré-existentes (credenciais OpenRouter) |

## 5. Próximo ponto de retomada

Implementar `sgi/research_professional.py` e testes em `tests/test_m15_*`.
