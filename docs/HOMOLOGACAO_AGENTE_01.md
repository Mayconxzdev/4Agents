# Homologação — Agente 01 (Sistemas de Gestão, Qualidade, ISO, Implementação e Auditorias)

Este documento registra a conclusão técnica, a verificação quantitativa independente, os testes em empresas inéditas de segmentos distintos e a validação pela interface Windows nativa do **Agente 01 do Portal SGI**.

## 1. Capacidades Qualificadas e Ativação Seletiva

Cada metodologia foi registrada como capacidade qualificada e opcional no núcleo autônomo (`sgi/autonomy.py`, `sgi/capability_adapters.py`, `sgi/consultation.py`), sendo acionada apenas quando pertinente ao objetivo ou solicitada — nunca como etapa obrigatória de todos os trabalhos:

| Capacidade | Ferramenta | Metodologias e Entregáveis Editáveis | Quando é ativada |
| :--- | :--- | :--- | :--- |
| Contexto e diagnóstico | `pesquisa_empresa`, `diagnostico` | Perfil organizacional, diagnóstico documental e plano de investigação | Padrão em trabalhos de qualidade ou pesquisa |
| Requisitos e evidências | `matriz`, `analise` | Matriz de critérios autorizados e rastreabilidade a evidências (respeitando licenciamento ISO/ABNT) | Quando há critérios autorizados cadastrados |
| Implantação SGI e melhoria | `implantacao_sgi` | Cronograma PDCA de 5 fases em Gantt (`cronograma-implantacao.xlsx`) e plano executivo (`plano-implantacao.docx`) | Termos: implantação, cronograma, roadmap, plano de melhoria, PDCA |
| Processos, SIPOC e BPMN | `processos`, `sipoc_bpmn` | Matriz SIPOC + interdependências (`sipoc-processos.xlsx`), fluxograma visual (`fluxograma-processos.png`), Mermaid (`.mmd`), BPMN 2.0 XML (`processos.bpmn`) e relatório (`mapa-sipoc-bpmn.docx`) | Termos: processo, mapeamento, SIPOC, BPMN, fluxograma, interdependência |
| Documentação controlada | `procedimento` | Políticas, manuais, POPs e instruções de trabalho editáveis | Quando solicitado procedimento/instrução/POP |
| Auditoria assistida | `auditoria` | Plano de auditoria e checklist contextualizado com processos, SIPOC, FMEA, critérios e NRs (`checklist-auditoria.xlsx`) | Padrão em qualidade ou quando solicitada auditoria |
| NCs, 5 Porquês, Ishikawa, 8D e CAPA | `nc_5w2h`, `capa_8d` | Plano 5W2H (`plano-5w2h.xlsx`), relatório 8D + 5 Porquês (`capa-8d-ishikawa.docx`), diagrama 6M (`ishikawa-6m.png`), planilha de eficácia (`capa-eficacia.xlsx`) e incorporação na UI Windows | Termos: 5W2H, não conformidade, ação corretiva, 8D, Ishikawa, 5 Porquês, CAPA, causa raiz |
| Riscos, oportunidades e FMEA | `riscos_fmea` | Matriz FMEA com Action Priority AIAG-VDA colorida + aba Oportunidades ISO 6.1 (`matriz-riscos-fmea.xlsx`), gráfico de prioridades (`fmea-prioridades.png`) e relatório (`relatorio-fmea.docx`) | Termos: FMEA, matriz de risco, riscos e oportunidades, modo de falha |
| Controle Estatístico e Medição | `spc_msa` | Cartas de controle I-MR e X-barra/R (`carta-spc-XX.png`), capabilidade Cp/Cpk/Pp/Ppk, estudo MSA Gauge R&R (`analise-spc-msa.xlsx`) e relatório (`relatorio-spc-msa.docx`) | Termos: SPC, CEP, carta de controle, Cpk, MSA, Gauge R&R, repetibilidade (exige planilhas numéricas) |

## 2. Verificação Quantitativa Independente

Todos os cálculos quantitativos (`sgi/quality_engineering.py`) foram validados contra cálculos independentes na suíte automatizada (`tests/test_agent01_quality_suite.py`):

- **FMEA AIAG-VDA Action Priority (AP):** tabela de decisão (`Alta`, `Média`, `Baixa`) validada em todos os limiares críticos de Severidade, Ocorrência e Detecção (`S=9/7/5/3/1`).
- **SPC (AIAG / ISO 7870-2):**
  - Carta **I-MR** (`n=1`): média, amplitude móvel média ($\overline{MR}$), limites $LSC/LIC$ com $2{,}66 \cdot \overline{MR}$, $\sigma_{\text{within}} = \overline{MR}/1{,}128$, $\sigma_{\text{overall}}$, $C_p$, $C_{pk}$, $P_p$ e $P_{pk}$ conferidos com tolerância $< 10^{-3}$.
  - Carta **X-barra/R** (`n=3`, 5 subgrupos): constantes $A_2, D_3, D_4, d_2$, detecção de ponto fora de controle (subgrupo 5) e regra de sequência de Nelson (7+ pontos) validados.
- **MSA Gauge R&R (AIAG 4ª ed. Média e Amplitude):** $EV$, $AV$, $GRR$, $PV$, $TV$, $\%GRR$, $\%Tolerância$, $ndc$ e classificação AIAG (`Aceitável < 10% e ndc >= 5`, `Condicional 10%–30%`, `Inaceitável > 30%`) conferidos com tolerância $< 10^{-4}$.

## 3. Atendimentos Completos em Empresas Inéditas

Os fluxos foram executados de ponta a ponta em modo 100% simbólico/determinístico (com `httpx.Client.send` bloqueado para comprovar ausência de chamadas de rede ou LLM oculto):

1. **Usinagem Precisão Alpha Ltda (Indústria Metalmecânica CNC):**
   - Insumos: manual operacional (`.md`), planilha FMEA (`.xlsx`), medições dimensionais SPC com LSL/USL e subgrupos (`.xlsx`) e estudo MSA de micrômetro (`.xlsx`).
   - Entregas verificadas: diagnóstico, processos, SIPOC + BPMN 2.0 XML validado por parser XML, fluxograma PNG, matriz FMEA com AP Alta/Média, cartas SPC + MSA Gauge R&R e checklist de auditoria contextualizado com perguntas derivadas de FMEA e SIPOC.
2. **Clínica Diagnóstica Horizonte (Saúde / Laboratório):**
   - Insumos: critério interno autorizado (`QL-04`, sem reprodução indevida de texto licenciado ISO/ABNT) e relatório de inspeção com dois desvios reais.
   - Entregas verificadas: diagnóstico, cronograma PDCA de implantação em Gantt (`.xlsx`/`.docx`), auditoria, não conformidades 5W2H, relatório CAPA 8D + 5 Porquês + diagrama de Ishikawa 6M (`ishikawa-6m.png`).
   - Governança de eficácia: incorporação do 8D em `Finding` + `CorrectiveAction`, bloqueio automático ao tentar encerrar ação sem verificação formal de eficácia, e encerramento regular após registro de evidência objetiva e responsável.

## 4. Interface Windows e Governança

- **Acompanhamento de CAPA e Verificação de Eficácia:** adicionado o painel *"Não conformidades, CAPA e verificação de eficácia"* na tela **Revisão e acervo** (`native_review_ui.py`), com diálogo dedicado para atualizar status, evidência de implantação, parecer de eficácia e responsável, além da incorporação direta de rascunhos `nc_5w2h` e `capa_8d`.
- **Nenhuma declaração automática de conformidade ou certificação:** todos os achados, auditorias, FMEAs e CAPAs permanecem em revisão profissional até validação explícita do consultor.
- **Execução real da interface Windows:** `native_main.py --smoke` executado com `exit=0` e renderização da tela `review_page()` validada em teste automatizado com PySide6.
