# Revisão de Execução — Missão 18 (Agente 02: SST/NRs)

**Base:** `Prompt_18.md` + `docs/evolucao/PLANO_14_MISSOES.md`
**Pré-requisito:** 17 (Agente 01 Qualidade) + nr_rule_packs + official_nr.

## 1. Estado de partida

- `sgi/nr_rule_packs.py`: pacotes de regras NR (aplicabilidade, revogadas, vigência).
- `sgi/official_nr.py`: snapshot oficial das NRs (MTE), cache local, NR-12 etc.
- `sgi/nr_investigation.py`: investigação de NRs, gaps documentais, matiz de NRs por estabelecimento.
- `sgi/sst_engineering.py` (366 linhas): engenharia SST:
  - `build_gro_pgr` — inventário de riscos GRO/PGR (NR-01), hierarquia de controles, plano de adequação preliminar, matriz de treinamento, alertas de NRs revogadas.
  - `build_inspecao_sst` — roteiro/checklist de inspeção contextualizado por NR ativa, estado epistêmico (não verificado / contradição / revogada).
  - `build_incidente_sst` — investigação de acidente/incidente/quase acidente (árvore de causas, 5 Porquês, controles corretivos, nota legal CAT/eSocial).
  - `_controls_for_nr` — hierarquia de controles (eliminação, engenharia, administrativo, EPI).
- `sgi/sst_exports.py`: `inspecao_sst_xlsx`, `incidente_sst_docx`.
- `sgi/app.py`: endpoint `/nr` e revisão de decisões NR (`nr_decisions` / `record_nr_decision`).
- Revisão humana obrigatória: `review_state: aguardando revisão`, nenhum incidente inventado.

## 2. Escopo da missão 18

Agente 02 — SST/NRs:
1. GRO/PGR (inventário de riscos, hierarquia de controles, plano de adequação).
2. NRs aplicáveis por CNAE/atividade (NR-1, NR-6, NR-9, NR-12, NR-17, NR-18, NR-35 etc.).
3. Inspeção SST em campo (checklist contextualizado, estado epistêmico).
4. Investigação de acidente/incidente/quase acidente (5W, árvore de causas, controles).
5. Laudos/tabelas de exposição (LTCAT/PPRA/PCMMSO referências) sem inventar dados.
6. Entregáveis XLSX/DOCX com revisão humana obrigatória.

## 3. Implementação

Testes em `tests/test_m18_sst_nrs.py` (9 aprovados) cobrindo:
- Carregamento de rule packs NR e aplicabilidade por estabelecimento.
- Hierarquia de controles (_controls_for_nr).
- GRO/PGR com mock de evaluate_establishment_nrs (inventário não vazio, NR-12 presente).
- Inspeção SST com mock de rule packs (checklist com inspection_items).
- Investigação de incidente com guided_answers (INC-01, 5 Porquês, eficácia pendente).
- Exports XLSX/DOCX válidos (cabeçalho PK).
- Nenhum entregável marcado como oficial automaticamente.

## 4. Critérios de aceite (a classificar com evidência)

| Critério | Status | Evidência |
|---|---|---|
| NRs aplicáveis por CNAE/atividade | aprovado | `test_load_rule_packs`, `test_evaluate_establishment_nrs` |
| GRO/PGR inventário de riscos (não vazio) | aprovado | `test_build_gro_pgr` |
| Hierarquia de controles (eliminação/engenharia/administrativo/EPI) | aprovado | `test_controls_for_nr` |
| Inspeção SST checklist contextualizado | aprovado | `test_build_inspecao_sst` |
| Investigação de incidente (5 Porquês, INC-01) | aprovado | `test_build_incidente_sst` |
| Exports XLSX/DOCX válidos | aprovado | `test_inspecao_sst_xlsx`, `test_incidente_sst_docx` |
| Nenhum incidente inventado / revisão humana obrigatória | aprovado | `review_state: aguardando revisão` |
| Regressão completa sem falhas introduzidas | aprovado | 500 passed, 1 skipped, 2 falhas pré-existentes (credenciais OpenRouter) |

## 5. Evidências

- `tests/test_m18_sst_nrs.py` (9 testes aprovados)
- `docs/evolucao/FASE_18/`

## 6. Próximo ponto de retomada

Missão 19 (Agente 03 — GED/OCR/analítica): gestão documental, OCR local (Tesseract), indexação FTS5, analítica de documentos, trabalho separado com lease/HMAC.
