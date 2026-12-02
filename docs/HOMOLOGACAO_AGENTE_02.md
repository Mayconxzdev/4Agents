# Homologação — Agente 02 (Segurança do Trabalho e Normas Regulamentadoras)

Este documento registra a conclusão profissional, a arquitetura declarativa por Rule Packs, os testes em **8 segmentos brasileiros inéditos**, os cenários de contradição, revogação, vigência e estabelecimentos distintos, e a validação pela interface Windows do **Agente 02 do Portal SGI**.

## 1. Eliminação de Listas Fixas e Arquitetura de Rule Packs Declarativos

Foram removidas todas as listas preferenciais fixas de NRs que anteriormente enviesavam a investigação (`preferred = ['NR-01', 'NR-06', 'NR-10', 'NR-11', 'NR-12', 'NR-17']` em `sgi/consultation.py` e `['mte_catalogo','mte_nr1','mte_nr12','mte_nr4','mte_nr33','mte_nr35']` em `sgi/native_service.py`).

Em seu lugar, foi implementado um motor declarativo, versionado e extensível:

- **Rule Pack oficial declarativo (`sgi/rule_packs/br_nrs_v1.json`):** cobre todas as **36 NRs vigentes** (`NR-01` a `NR-38`, excluindo `NR-02` e `NR-27`) e o registro explícito de normas revogadas (`NR-02` — Portaria SEPRT 915/2019; `NR-27` — Portaria GM 262/2008) e programas substituídos (`PPRA` -> `PGR/GRO`, `PCMAT` -> `PGR da Obra NR-18`, `PGSSMATR` -> `PGRTR NR-31`).
- **Extensibilidade sem alterar código (`sgi/nr_rule_packs.py`):** aceita Rule Packs JSON adicionais na pasta `<data_dir>/rule_packs/*.json`, com validação de esquema e impressão digital `SHA-256` (`pack_digest`).
- **Estados epistêmicos explícitos:** toda norma investigada recebe classificação auditável entre:
  - `condição confirmada`
  - `contradição detectada` (quando a declaração `"não"` conflita com evidências documentais, equipamentos, exposições ou CNAE)
  - `exceção / dispensa condicional` (ex.: MEI NR-01 1.8.6 / NR-05 5.4.13.2; ME/EPP GR 1–2 sem exposições físicas/químicas/biológicas na NR-01 1.8.4 e NR-07 7.1.3; abaixo do limiar SESMT NR-04 Anexo II)
  - `requisito pertinente`
  - `norma candidata`
  - `informação insuficiente`
  - `não aplicável (declarado)`
  - `revogada`
- **Responsabilidade profissional preservada:** nenhuma norma é declarada conforme ou dispensada de forma definitiva sem decisão explícita de profissional legalmente habilitado.

## 2. Capacidades Qualificadas do Agente 02 e Integração ao Ecossistema

| Capacidade | Ferramenta | Entregáveis Editáveis e Integrações |
| :--- | :--- | :--- |
| Fontes oficiais MTE e vigência | `normas_fontes` | Consulta dinâmica ao catálogo oficial `gov.br/MTE` somente para NRs selecionadas pelo contexto real; extração de portarias, `vigencia_status`, `revoked_portarias` e `effective_dates`. |
| Investigação normativa por estabelecimento | `nrs` | Avaliação isolada por estabelecimento/unidade (`scope_id`), enquadramento SESMT (NR-04) e CIPA (NR-05), matriz de evidências, alertas de revogação, detecção de impacto normativo (`detect_normative_impact` + invalidação no Evidence Graph), necessidades de capacitação e plano preliminar de adequação (`matriz-nrs.xlsx` com 4 abas). |
| Inventário GRO/PGR e controles | `gro_pgr` | Inventário preliminar de riscos (NR-01) com matriz P×S, hierarquia de controles, plano de adequação e matriz de capacitações (`inventario-gro-pgr.xlsx`, `relatorio-gro-pgr.docx`). Incorporável em `Finding`/`CorrectiveAction` e consumido por `nc_5w2h` e `curso`. |
| Inspeção SST contextualizada | `inspecao_sst` | Roteiro e checklist de campo gerado a partir das NRs ativas, contradições e documentos revogados do estabelecimento (`roteiro-inspecao-sst.xlsx`). |
| Investigação de incidentes SST | `incidente_sst` | Árvore de causas / 5 Porquês, fatores imediatos e sistêmicos, contenção, controles preventivos e lembrete de governança CAT/eSocial S-2210 (`investigacao-incidente-sst.docx`). Incorporável em `CorrectiveAction`. |

## 3. Homologação em 8 Segmentos Brasileiros Inéditos

Validados em `tests/test_agent02_sst_suite.py` (sem nenhuma regra específica por empresa no código):

1. **Saúde** (*Hospital Santa Clara*, CNAE `8610-1/01`, 180 trab.): ativou `NR-32`, `NR-13`, `NR-15`, `NR-04`, `NR-05`; não ativou `NR-22`, `NR-31`, `NR-18`.
2. **Construção** (*Construtora Horizonte Sul*, CNAE `4120-4/00`, 85 trab.): ativou `NR-18`, `NR-35`, `NR-21`, `NR-05`; não ativou `NR-32`, `NR-22`, `NR-31`.
3. **Agricultura** (*Fazenda Boa Esperança Agro*, CNAE `0115-6/00`, 42 trab.): ativou `NR-31`, `NR-21`, `NR-33`; não ativou `NR-32`, `NR-18`, `NR-22`.
4. **Comércio** (*Supermercado Estrela Varejo*, CNAE `4711-3/02`, 60 trab.): ativou `NR-17`, `NR-11`, `NR-23`, `NR-05`; não ativou `NR-22`, `NR-31`, `NR-32`.
5. **Escritório** (*TechNova Consultoria Digital ME*, CNAE `6201-5/01`, 8 trab., `ME`): GR 1, detectou dispensa condicional de PGR (NR-01 1.8.4), SESMT não obrigatório, representante designado NR-05 e `NR-17`; não ativou `NR-12`, `NR-18`, `NR-22`, `NR-31`, `NR-32`.
6. **Logística** (*TransLog Centro de Distribuição*, CNAE `5211-7/99`, 115 trab.): ativou `NR-11`, `NR-20`, `NR-16`, `NR-04`, `NR-05`.
7. **Mineração** (*Mineradora Serra Branca S.A.*, CNAE `0710-3/01`, 65 trab., GR 4): ativou `NR-22`, `NR-19`, `NR-15`, `NR-21` e enquadrou SESMT (`>= 50`) e CIPA (`>= 20`) como obrigatórios.
8. **Indústria** (*Metalúrgica Forja Real Ltda*, CNAE `2421-1/00`, 140 trab., GR 4): ativou `NR-12`, `NR-14`, `NR-13`, `NR-10`, `NR-25`, `NR-04`, `NR-05`.

Também foram comprovados:
- **Contradições e informações insuficientes:** `NR-35` declarada `"não"` com `"linha de vida"` no documento foi sinalizada como `contradição detectada`; ausência de CNAE/efetivo marcou `NR-04`/`NR-05` como `informação insuficiente`.
- **Documentos revogados e impacto de vigência:** detecção automática de `NR-02`, `NR-27`, `PPRA` e `PCMAT`, extração de `vigencia_status` em HTML oficial e detecção de alteração de portaria com invalidação no Evidence Graph.
- **Estabelecimentos diferentes da mesma empresa:** matriz administrativa (GR 1, 15 trab.) e unidade fabril (GR 4, 120 trab.) isoladas por `EnterpriseScope`, sem vazamento de NRs industriais para o escritório.

## 4. Interface Windows

- Adicionado o painel **"Decisões profissionais SST / NRs e prazos"** na tela **Revisão e acervo** (`native_review_ui.py`), permitindo registrar decisões técnicas de profissionais habilitados (com CREA/CRM/MTE e prazo) diretamente no Evidence Graph, além da incorporação de pendências de `gro_pgr` e `incidente_sst`.
- Validado com PySide6 (`review_page()`) e `native_main.py --smoke` (`exit=0`).
