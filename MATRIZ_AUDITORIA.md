# Matriz de Auditoria — Portal SGI Professional 2.3 (atualizada em 07/12/2026)

Fonte da verdade sobre a evolução das 14 missões. Preserva a rastreabilidade dos relatórios históricos em `docs/evolucao/FASE_<ID>/`. **Não confunda um teste unitário aprovado com produto comercial homologado.**

## Níveis de evidência

- **N1 / Estrutura:** módulo ou contrato existe, é importável e possui versão/escopo.
- **N2 / Integração:** casos determinísticos e negativos passam, caminho de serviço real é exercitado.
- **N3 / Aplicação:** jornada de interface Windows e entregáveis reais comprovados, com dados autorizados.
- **N4 / Profissional/comercial:** parecer de especialista responsável, rubrica editorial e técnica, instalação em máquina de destino, privacidade, custo e requisitos críticos aceitos.

Uma missão pode atingir N1/N2 e permanecer **PARCIAL** frente à sua definição completa se faltar infraestrutura, aplicação real, profundidade profissional ou integração remota.

## Estado por missão

| Missão | N1/N2 | N3 | N4 | Situação fundamentada |
|---|---|---|---|---|
| 13A — Inteligência multimodal gratuita | Verificados em testes | Pendente de chamadas cloud reais | Pendente | 9 contratos, roteamento e políticas; contas/chaves reais, multimodalidade operacional e custo da conta não homologados |
| 13B — Discovery Lab, skills, MCP | Verificados em testes | GUI sintética parcial | Pendente | Registro, qualificação, rollback; MCP externo autenticado, sandbox de terceiros e descoberta ampla não homologados |
| 14 — Workers especializados | Verificados em testes | Worker em processo separado local | Pendente | Lease/checksum/cancelamento funcionais; nenhuma hospedagem remota autorizada comprovada |
| 15 — Pesquisa/evidências | Verificados em testes | Fluxos públicos e sintéticos parciais | Pendente | Evidence Graph e ranking; validação independente de todas as citações e corpora reais não concluída |
| 16A — Estúdio editorial | Verificados em testes | Exportações sintéticas abertas | Pendente | Relatórios PDF/PPTX existentes; não foi feita comparação ampla com motores externos nem parecer editorial da contratante |
| 16B — Estúdio visual | Verificados em testes | Exportações sintéticas | Pendente | PNG/SVG/PPTX testados; revisão visual completa por especialista não concluída |
| 17 — Qualidade/ISO | Verificados em testes | **N3 sintético parcial: GUI → trabalho → ZIP** | Pendente | FMEA/SPC/MSA/CAPA/SIPOC; normas licenciadas não redistribuídas; consultoria real requer revisão |
| 18 — Segurança/NRs | Verificados em testes | **N3 sintético parcial: GUI → trabalho → ZIP; 20 empresas no Service** | Pendente | Rule packs, enquadramento e inspeção; não substitui levantamento in loco/laudo/RT |
| 19 — GED/OCR/BI | Verificados em testes | **N3 sintético parcial: GUI → trabalho → ZIP; OCR real no Service** | Pendente | 46/46 novos testes multissetoriais incluindo OCR no PC; sem validação de todos os formatos de cliente |
| 20A — Capacitação | Verificados em testes | **N3 sintético parcial: GUI → curso → ZIP, sem vídeo narrado** | Pendente | Materiais PDF/PPTX/SCORM; avaliação pedagógica de cursos longos ainda não feita |
| 20B — Vídeo narrado | Recurso técnico opcional | Demonstração curta com fala pt-BR e ASR independente | **Fora do escopo do freela** | O contratante confirmou que vídeo narrado não faz parte da entrega; não bloquear aceite das demais missões. Manter o recurso desacoplado e sem dependência obrigatória. |
| 21 — Automação e cooperação | Verificados em testes | Integração sintética parcial | Pendente | Rotina e coordenação locais; serviços externos requerem autorizações |
| 22 — Interface Windows | Verificados em testes | **8/8 telas abertas; 4 trabalhos criados e exportados com dados sintéticos** | Pendente | Layout e erros CSS corrigidos; não equivale a todas as jornadas de usabilidade |
| 23 — Distribuição | Verificados em testes | Instalador NSIS 2.1 em teste | Pendente | PyInstaller/NSIS e SBOM reais; homologação externa comercial e assinatura de código pendentes |

## Regressão 06/12/2026

- **577 passed, 1 skipped, 0 failed**, 2 warnings, tempo 355,31s no Windows com diretório de testes e banco isolados. `Gui/.qa_tmp/regressao-final-voz-20261206.log`.
- **46 passed, 0 skipped, 0 failed** na bateria das 20 empresas sintéticas, em 74,88s, com Tesseract 5.5.3 e idiomas `por+eng`. `Gui/.qa_tmp/n3_20_companies_ocr_20261206.log`.
- Casos de TTS cloud, ausência de voz, silêncio, apito, idioma errado e roteiro incompatível cobertos por novas baterias. Uma reprodução real de MP4 curto teve correspondência ASR testada.

Os valores referem-se aos ensaios realizados; não somar sem deduplicar. O teste ignorado da suíte geral não foi promovido a sucesso.

## Continuidade e bloqueios

A evidência operacional detalhada, decisões, limites e caminhos estão em [Relatório da rodada 06/12](docs/evolucao/FASE_23/RELATORIO_EXECUCAO_2026-12-06.md). O kit de 20 empresas está em [Bateria multissetorial](docs/evolucao/FASE_23/TESTES_N3_20_EMPRESAS.md). O instalador será identificado pelo SHA-256 ao concluir o build e o teste de instalação.

**Bloqueios não solucionáveis por código isolado:** credenciais/contas gratuitas de provedores cloud; hospedagem remota autorizada; textos ABNT/ISO licenciados; dados reais sigilosos com autorização; assinatura do profissional responsável e certificado comercial de assinatura de código.

**Diretriz:** não declarar todo o projeto N4; não simular testes não realizados; reavaliar todas as linhas após novas homologações reais.


## Rodada Fase 24 — Generalização multiempresa (06/12/2026)

- **20 empresas sintéticas de setores distintos**, com dados individuais: 20/20 trabalhos executados e 20/20 `goal_met=true` na **rodada corrigida**; os ZIPs e DOCX/XLSX/PPTX/PDF/JSON pertinentes foram abertos e validados. Não representa auditoria ou conformidade real de 20 CNPJs.
- **Windows real:** nova página de Diagnóstico de entrada e 9/9 telas navegadas com capturas. **Um pedido natural pela GUI** distribuiu trabalho entre quatro agentes, gerou 43 arquivos e chegou à revisão, com perguntas indispensáveis ainda não respondidas.
- **Normas:** metadados oficiais ISO 9001:2026, ISO 14001:2026, ISO 45001:2018 (+Amd1:2024), ISO/IEC 80079-34:2018 e NR-01 com capítulo 1.5 efetivo em 26/05/2026. É um snapshot público datado, não licença textual, comprovação de certificação ou consulta atualizada em tempo real.
- **Correções TDD:** bloqueio de demandas sem planilha/fonte didática, isolamento de unidade de outra empresa, preservação de auditoria+NRs+BI+curso no mesmo pedido, reconhecimento de “Audite”, acervo não extraído marcado como pendente e filtro de palavras genéricas do curso que antes bloqueava cinco dos 20 atendimentos.
- **Limites inalterados:** N4 comercial depende da consultora e dados autorizados, ensaio na máquina de destino, verificação de licenças, aprovação profissional, contas e processamento remoto se usados. **Vídeo narrado fora do freela**.
- Evidências, reprodução e dados sintéticos: [Relatório da Fase 24](docs/evolucao/FASE_24/GENERALIZACAO_MULTIEMPRESA_2026-12-06.md).

**Resultado final 2.2:** 609 testes aprovados, 1 ignorado, 2 avisos, zero falhas; 24 testes de GUI reaprovados após ajuste visual. Instalador compilado (hash no release), mas o Windows cancelou seu teste de execução; o ZIP portátil teve 645/645 hashes verificados. **N4 de instalação e aceite comercial continuam pendentes.**


## Fase 25 — 07/12/2026: triagem contextual, entrevista e bloqueio de falso aceite

- A classificação de operações é declarativa, baseada na descrição real e não em CNAE, setor ou nome: doze famílias de atividades, riscos **não confirmados**.
- As respostas da entrevista persistem em SQLite, versionadas por empresa/unidade e revisáveis, sem promover automaticamente declarações a fatos verificados. Respostas privadas não aparecem no JSON exportável; backup/restauração preserva histórico.
- O botão **Conferir entrega** informa fontes e revisões ausentes, OCR insuficiente, alertas, respostas pendentes e profundidade inadequada do curso. Os resultados sempre dependem de aprovação humana.
- **Evidência real de falsos positivos v2.2**: ZIP de 43 arquivos com curso didático de 30 minutos, mas profundidade pedagogicamente \`insuficiente\` e ausência de questões objetivas. Agora o envio é bloqueado, sem fabricar conteúdo.
- **20 empresas sintéticas**: 20/20 jobs com execução técnica concluída, mas **5/20 pré-aceites bloqueados**, **15/20 somente revisão humana** e **0/20 aprovação comercial**.
- **Windows**: instalação e execução do EXE portátil não assinados da v2.2 canceladas. O diagnóstico local mostra \`NotSigned\` e eventos CodeIntegrity (3033/3089), mas a causa exata do cancelamento requer correlação. Sem baixar políticas de segurança.
- **Pendências N4**: assinatura de código com certificação CA confiável, instalação/portátil reais em PC de destino autorizado, evidências e três clientes reais, revisão por consultora e técnico habilitado, adequação dos cursos, direitos das normas e Qt.
- [Especificação completa e evidências](docs/evolucao/FASE_25/IMPLEMENTACAO_FUNCIONAMENTO_PENDENCIAS.md). **Vídeo narrado fora do freela.**

## Fase 26 — 07/12/2026: integridade do pré-aceite e QA isolado

- **656 testes aprovados, 1 ignorado, 2 avisos, 0 falhas** no SERVIDOR (341,58 s); **649 aprovados, 8 ignorados, 2 avisos, 0 falhas no GitHub Actions** Windows limpo (234,57 s), artefato de log preservado. Teste focal do gate: 7/7; fallback PCM sem FFmpeg: 8/8. CI verde: https://github.com/Mayconxzdev/4Agents/actions/runs/47908636100.
- Integridade do plano/resultado, rejeição de estados de revisão desconhecidos, encaminhamento manual de resultados legados sem classificação explícita e proteção contra falsos `goal_met=true`.
- `tests/conftest.py` isola o banco antes de imports HTTP; `scripts/qa_isolado_windows.cmd` cria TEMP/TMP próprios; `.github/workflows/windows-qa.yml` executou com **sucesso** em Windows limpo. A GUI sintética gerou capturas legíveis após registrar fontes instaladas no Windows durante QA offscreen, sem distribuir arquivos de fonte.
- 20/20 trabalhos sintéticos executados; 15 requerem revisão profissional, 5 bloqueados, zero aprovados comercialmente. GUI dos quatro agentes: 10 etapas e 43 arquivos, com pendências corretamente bloqueadas.
- O PYZ reconstruído contém os contratos esperados; o EXE/NSIS final não passou por execução assinada e segura. N4 continua **pendente**.
- [Evidência técnica](docs/evolucao/FASE_26/REVISAO_EXECUCAO.md) · [Critérios N4 e alternativas de assinatura](docs/evolucao/FASE_26/CRITERIOS_N4.md).
