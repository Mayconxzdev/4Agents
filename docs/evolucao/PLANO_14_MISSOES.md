# Plano de execução — pacote de 14 missões (13A → 23)

Fonte: `C:\Users\Projeto3\Downloads\Portal_SGI_14_Prompts_Individuais` (14 arquivos, ordem definida em `LEIA_PRIMEIRO.md`). Este documento é o estado persistente para continuidade entre plataformas. Não substitui os prompts: cada missão é lida na íntegra ao iniciar.

## Regras de execução

- Uma missão por vez; não editar os mesmos módulos em dois agentes.
- Cada missão exige: baseline medido, implementação ponta a ponta, testes (unitário/integração/negativos), evidência sanitizada em `docs/evolucao/FASE_<ID>/`, critérios classificados como aprovado/reprovado/não executado/bloqueado, regressão completa.
- Bloqueio externo (credencial, hospedagem, dispositivo, validação comercial) não é sucesso nem autoriza simulação; fica registrado com causa e roteiro.
- `main` local, sem push/commit sem autorização; trabalho herdado das fases anteriores é preservado.

## Estado atual (03/12/2026)

| ID | Missão | Estado | Evidência |
|---|---|---|---|
| 13A | Inteligência gratuita multimodal | parcial; cache OCR escopado por credencial, matriz de modalidades viva, custo ausente agora reprova, benchmark só homologa custo zero observado; rotas reais e benchmark remoto bloqueados por credencial | `docs/evolucao/FASE_13A/` |
| 13B | Discovery Lab, skills, MCP | executada; regressão 347/1; sandbox de terceiros e OAuth externos pendentes | `docs/evolucao/FASE_13B/` |
| 14 | Infraestrutura remota e resiliência | executada no escopo local: worker separado real com lease, progresso, cancelamento, retomada, checksum e fallback; hospedagem remota bloqueada por ausência de conta autorizada | `docs/evolucao/FASE_14/` |
| 15 | Pesquisa profissional e Evidence Graph | executada; 7 testes aprovados; Evidence Graph, KnowledgeNode/KnowledgeEdge | `docs/evolucao/FASE_15/` |
| 16A | Estúdio editorial de documentos | executada; 6 testes aprovados; slides PPTX, report PDF, handbook | `docs/evolucao/FASE_16A/` |
| 16B | Estúdio visual e apresentações | executada; 7 testes aprovados; diagrama SVG, learning graph PNG | `docs/evolucao/FASE_16B/` |
| 17 | Agente 01 — Qualidade/ISO | executada; 19 testes aprovados; SPC, MSA, BPMN, Ishikawa, 8D, FMEA | `docs/evolucao/FASE_17/` |
| 18 | Agente 02 — SST/NRs | executada; 9 testes aprovados; GRO/PGR, inspeção SST, incidente SST, NRs | `docs/evolucao/FASE_18/` |
| 19 | Agente 03 — GED/OCR/analítica | executada; 11 testes aprovados; extração PDF/DOCX/TXT, OCR local, indexação, busca isolada | `docs/evolucao/FASE_19/` |
| 20A | Autoria educacional | executada; 17 testes aprovados; course builder, pedagogia, exports, multimídia, SCORM | `docs/evolucao/FASE_20A/` |
| 20B | Produção audiovisual | executada; 5 testes aprovados; vídeo MP4, legendas SRT/VTT, áudio WAV, SCORM 1.2 | `docs/evolucao/FASE_20B/` |
| 21 | Automação e cooperação | executada; 30 testes aprovados; planejamento dinâmico, links entre domínios, revisão consolidada, métricas, watch folders, rotinas recorrentes, radar, ICS, EML | `docs/evolucao/FASE_21/` |
| 22 | Redesign Windows | executada; 10 testes aprovados; design system PySide6, janela principal, navegação sem IDs técnicos | `docs/evolucao/FASE_22/` |
| 23 | Homologação comercial e distribuição | executada; 9 testes aprovados; backup/restore atômico, SBOM CycloneDX 1.6, licenças, SHA-256 integridade, detecção de hardware; rebuild do instalador e assinatura pendentes (Inno Setup/certificado não disponíveis); aceite comercial externo à contratante | `docs/evolucao/FASE_23/` |

## Bloqueios estruturais conhecidos

- Sem credenciais de provedores (OpenRouter/Gemini/Groq/Cloudflare/HF/OCR.space) no ambiente: inferência gratuita real e benchmark remoto da 13A permanecem bloqueados.
- Sem conta de hospedagem autorizada: missão 14 só pode comprovar worker local separado; homologação remota fica pendente.
- Instalador v2.0.0 congelado (commit `45d9395`) não inclui nenhuma alteração pós-entrega; missão 23 exige reconstrução e assinatura.
- Validação comercial por profissional (rubrica 90/100) é externa ao agente.

## Próximo ponto de retomada

Ao encerrar uma sessão: atualizar a linha da missão nesta tabela, gravar evidência e listar o primeiro passo pendente em `docs/evolucao/FASE_<ID>/`.
