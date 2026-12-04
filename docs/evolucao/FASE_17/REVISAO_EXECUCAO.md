# Revisão de Execução — Missão 17 (Agente 01: Qualidade, ISO e consultoria)

**Base:** `Prompt_17.md` + `docs/evolucao/PLANO_14_MISSOES.md`
**Pré-requisito:** 16A/16B (estúdios de exportação e visual) + Evidence Graph.

## 1. Estado de partida

- `sgi/quality_engineering.py` (988 linhas): engenharia de qualidade determinística:
  - `compute_fmea_ap` — AIAG-VDA Action Priority (Alta/Média/Baixa)
  - `compute_spc` — SPC I-MR / X-bar-R com Cp/Cpk/Pp/Ppk, Nelson Rule 2, OOC
  - `compute_msa_grr` — MSA Gauge R&R AIAG 4ª ed. (EV/AV/GRR/PV/TV, %Tolerância, ndc)
  - `generate_bpmn_and_mermaid` — Mermaid flowchart + BPMN 2.0 XML
  - `build_sipoc_bpmn` — SIPOC + interdependências + Mermaid + BPMN
  - `build_implementation_plan` — roadmap PDCA 5 fases, 20 semanas, cronograma
  - `_classify_ishikawa_6m` — classificação 6M (Método, Mão de obra, Máquina, Material, Mediçāo, Meio ambiente)
  - `build_capa_8d` — 5 Porquês, Ishikawa, 8D (D1-D8), eficácia pendente
  - `build_risks_fmea` — ISO 9001 6.1 + FMEA com RPN e AP
  - `build_spc_msa` — detecção automática de tabelas SPC/MSA em anexos
- `sgi/quality_exports.py` (581 linhas): XLSX/DOCX estilizados para plano, SIPOC, CAPA 8D, FMEA, SPC+MSA.
- `sgi/quality_visuals.py` (519 linhas): fluxograma PNG, Ishikawa PNG, SPC chart PNG, FMEA summary PNG.
- Revisão humana obrigatória: nenhum entregável é marcado como oficial; `review_state: aguardando revisão`.

## 2. Escopo da missão 17

Agente 01 — Qualidade/ISO:
1. Diagnóstico de conformidade (ISO 9001/14001/45001/80079-34) sem declarar certificação.
2. FMEA com RPN e AIAG-VDA Action Priority.
3. SPC (controle estatístico de processo) e MSA (Gauge R&R).
4. SIPOC + BPMN 2.0 + Mermaid.
5. Plano de implantação PDCA (5 fases, cronograma de 20 semanas).
6. CAPA / 8D / 5 Porquês / Ishikawa 6M.
7. Entregáveis editáveis XLSX/DOCX/PNG com revisão humana obrigatória.

## 3. Implementação

Testes em `tests/test_m17_quality_iso.py` (19 aprovados) cobrindo:
- FMEA AP (escala e valores)
- SPC (Cp/Cpk > 0) e MSA (pct_grr / pct_tolerance)
- BPMN/Mermaid (ordem correta: mermaid primeiro, bpmn segundo)
- Classificação Ishikawa 6M
- Exports XLSX/DOCX (cabeçalho PK válido)
- Visuals PNG (cabeçalho PNG válido)
- `build_*` com mock de `derive_work` e `extract_corpus` (integração controlada, sem inventar dados)

## 4. Critérios de aceite (a classificar com evidência)

| Critério | Status | Evidência |
|---|---|---|
| FMEA AP AIAG-VDA (Alta/Média/Baixa) | aprovado | `test_compute_fmea_ap`, `test_compute_fmea_ap_priority_scale` |
| SPC Cp/Cpk e estabilidade | aprovado | `test_compute_spc` |
| MSA Gauge R&R %Tolerância/ndc | aprovado | `test_compute_msa_grr` |
| BPMN 2.0 XML + Mermaid flowchart | aprovado | `test_generate_bpmn_and_mermaid` |
| SIPOC + BPMN com dados mockados | aprovado | `test_build_sipoc_bpmn_mocked` |
| Plano PDCA 5 fases + cronograma | aprovado | `test_build_implementation_plan_mocked` |
| Classificação Ishikawa 6M | aprovado | `test_classify_ishikawa_6m` |
| CAPA 8D (D1-D8, eficácia pendente) | aprovado | `test_build_capa_8d_mocked` |
| FMEA riscos/oportunidades ISO 9001 6.1 | aprovado | `test_build_risks_fmea_mocked` |
| SPC+MSA detecção de tabelas | aprovado | `test_build_spc_msa_mocked` |
| Exports XLSX/DOCX válidos | aprovado | `test_*_xlsx_docx` |
| Visuals PNG válidos | aprovado | `test_render_*_png` |
| Revisão humana obrigatória (não oficial automático) | aprovado | `review_state: aguardando revisão` |
| Regressão completa sem falhas introduzidas | aprovado | 500 passed, 1 skipped, 2 falhas pré-existentes (credenciais OpenRouter) |

## 5. Evidências

- `tests/test_m17_quality_iso.py` (19 testes aprovados)
- `docs/evolucao/FASE_17/`

## 6. Próximo ponto de retomada

Missão 18 (Agente 02 — SST/NRs): NR-1, NR-6, NR-9, NR-12, NR-17, NR-18, NR-35, LTCAT, PPP, mapa de riscos.
