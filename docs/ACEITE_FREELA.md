# Aceite do freela — Portal SGI Professional 2.3.2

Data do acordo de escopo: **06/12/2026**. Este documento separa o produto contratado das iniciativas tecnológicas opcionais da pesquisa das 14 missões.

## Entrega contratada

Aplicativo **Windows** utilizável por consultora de qualidade, segurança e capacitação, com experiência simples e quatro áreas integradas:

1. **Qualidade, ISO e consultoria**: diagnóstico por empresa e unidade, processos, riscos, plano de implantação, auditorias, não conformidades, indicadores e ferramentas de melhoria, com fonte e revisão.
2. **SST/NRs**: investigação contextualizada da atividade, matriz de aplicabilidade e evidências, inventário e planos de ação editáveis, apontando itens que exigem inspeção/RT.
3. **GED/documentos/OCR/dados**: importar, organizar, pesquisar, ler digitalização, extrair tabelas, analisar planilhas, gerar formulários, indicadores e exportações reutilizáveis.
4. **Capacitação**: cursos e treinamentos com planos de aula, apostilas, **apresentações editáveis**, exercícios, avaliações, gabaritos e material de apoio, com conteúdo consistente e referências.
5. **Coordenador autônomo**: receber pedido em linguagem natural, recuperar contexto de empresa/unidade, escolher agentes/capacidades, executar, permitir revisão e exportar arquivos. Evitar serviços pagos obrigatórios e não enviar dados confidenciais para endpoints gratuitos sem autorização explícita.
6. **Instalador ou distribuição Windows funcional**: funcionar em máquina não preparada, com fluxo de primeiro uso, atualização, suporte de backup/restauração, dados preservados, manual e versão rastreável.

**Exclusão expressa:** produção de **vídeo narrado** e síntese de voz **NÃO fazem parte do freela**. Missão 20B continua no histórico de P&D, mas **não é critério de aceite** nem deve introduzir instalação, custo, modelo ou configuração obrigatórios. Recursos extras ficam ocultos por padrão em *configurações avançadas* e não bloqueiam o uso profissional.

## Definição operacional de pronto

- Entrada: ao menos três empresas de perfis distintos, com documentos e casos de referência autorizados; nunca tratar testes sintéticos como laudos ou conformidade.
- Jornadas: a cliente realiza, pela interface real, um trabalho completo em cada agente e uma solicitação multidisciplinar. O processo tem etapas, histórico e revisões compreensíveis.
- Resultados: abrir PDFs, documentos editáveis, XLSX, PPTX e formulários; conferir profundidade, precisão de cálculos, fontes, hierarquia editorial e ausência de conteúdo inventado.
- NRs e ISO: citar fontes autorizadas, versão e limites; decisões que exigem medições, responsabilidade técnica ou licença normativa ficam marcadas para validação.
- Sistema: instalação Windows limpa, atualização, recuperação de backup, isolamento entre empresas, pesquisa, OCR, falha de rede, cotas esgotadas e operação local de base.
- Usabilidade: sem seleção manual de modelos/skills, sem dependência de vídeo narrado, sem diálogos técnicos para tarefas comuns.
- Segurança: dados e credenciais protegidos; nenhum caminho de cobrança não autorizada; dependências e licenças revisadas; arquivos de teste excluídos do pacote final.
- Entrega: repositório em commit identificado, changelog, instalador/alternativa portátil com hashes, SBOM, manual e relatório de testes reproduzíveis.

## Evidências na data de atualização

| Componente | Evidência técnica verificada em 10/12/2026 | Aceite comercial |
|---|---|---|
| Motor de back-end e testes | **655 testes aprovados, 8 ignorados e 0 falhas** no [Windows independente do GitHub](https://github.com/Mayconxzdev/4Agents/actions/runs/48556694228). Houve 2 avisos não bloqueantes. | **Pendente de validação profissional com casos reais** |
| Multiempresa, normas e dados | **20/20 trabalhos sintéticos** da bateria anterior concluíram tecnicamente; 15 foram encaminhados para revisão e 5 bloqueados por lacunas. Não demonstram conformidade legal. | **Pendente de documentos autorizados e responsável** |
| Interface dos quatro agentes | Ensaio GUI com pedido integrado executou **10/10 etapas e exportou pacote técnico com 43 arquivos**; pré-aceite manteve **1 bloqueio** por lacunas de informação/revisão no cenário de 2.3.2, sem aprovação comercial. | **Pendente de aceite pela consultora** |
| Entrega profissional simplificada | Reexportado o mesmo caso pelo método da aplicação: **23 arquivos relevantes**, com DOCX de revisão, matérias de Qualidade, SST, BI e Capacitação, ZIP CRC válido e alertas preservados. O pacote técnico não foi removido do sistema. | **Pendente de conferência editorial e técnica** |
| Capacitação sem IA | Formulário de autoria guiada integrado à interface; auxilia a fornecer material técnico e questões sem arquivo JSON manual. Os 5 testes novos de exportação/autoria passaram no SERVIDOR; ainda requer avaliação de cursos reais e sua profundidade. | **Pendente de avaliação pedagógica** |
| Pacote PyInstaller + NSIS | O [build 2.3.2 no GitHub](https://github.com/Mayconxzdev/4Agents/actions/runs/48556737678) **instalou, abriu EXE portátil e instalado, desinstalou e preservou dados**. Manifestos e hashes disponíveis. **NotSigned**. | **Pendente de assinatura confiável e ensaio no destino** |
| Vídeo narrado | Módulo opcional legado preservado sem fazer parte do fluxo principal. | **Fora do escopo** |
| Nuvem/MCP/worker remoto | Recursos anteriores preservados como opcionais, sem prometer contas gratuitas ou conexões não comprovadas. | **Não é requisito contratual** |

O registro de aceite deve ser da cliente após um ensaio assistido. Não atribuir nível N4 à avaliação automatizada.

## Pendências que são de decisão/conta, não de código

- Contas e chaves pessoais de plataformas de IA gratuitas; limites de cotas atuais e autorizações.
- Textos de normas ISO/ABNT protegidas por licença.
- Documentos internos reais ou dados pessoais da consultora sem consentimento.
- Hospedagem realmente remota/contas gratuitas para processamento especializado.
- Assinatura de código confiável antes da distribuição: no Windows SERVIDOR, os executáveis anteriores sem assinatura tiveram a execução cancelada. **O candidato 2.3.2 do commit 856d266 foi aberto e instalado em runner Windows limpo**, mas permanece `NotSigned` e pode ser bloqueado no dispositivo da consultora. Exige titular e certificado de editora confiável, sem desativar controles de segurança.
- Revisão e assinatura por profissional habilitada quando o conteúdo exigiu isso.

**Regra de priorização:** não aumentar escopo ou complexidade para ativar complementos opcionais antes de concluir jornadas essenciais e testar a instalação básica.

## Encerramento técnico 2.3.2 — o que não se confunde com aceite do cliente

- **Código e CI:** a suíte completa aprovada está em [GitHub Actions 48556694228](https://github.com/Mayconxzdev/4Agents/actions/runs/48556694228) (655 aprovados, 8 ignorados, zero falhas). Não somar às baterias locais sobrepostas.
- **Instalação:** [GitHub Actions 48556737678](https://github.com/Mayconxzdev/4Agents/actions/runs/48556737678) valida *no runner Windows* instalação, smoke da GUI empacotada, desinstalação e preservação dos dados. O pacote está sem assinatura de código; os resultados não autorizam contornar Smart App Control ou usar outro computador sem homologação.
- **Entregáveis:** no pedido sintético integrado, a exportação técnica manteve 43 arquivos e a nova exportação profissional gerou 23 com resumo dos impedimentos. Rascunhos continuam sujeitos a revisão.
- **Capacitação:** o percurso controlado por formulário Qt importou plano didático, gerou curso de 2h, 9 slides, apostila, avaliação e gabarito. A auditoria pedagógica foi conectada ao modo estruturado, e esse caso terminou em `professional_review_required` (zero bloqueios automatizados). Isso não valida automaticamente a adequação técnica, a carga horária nem o gabarito sem a instrutora.
- **Aceite comercial:** exige que a consultora verifique serviços para empresas reais autorizadas, fontes ISO/NRs, resultados editáveis e direitos/licenças. Não converter validação de código em aprovação técnica/legal.


### Binários finais desta rodada (tag `v2.3.2`, commit `856d266`)

- NSIS `Portal_SGI_Setup_2.3.2_Windows_x64.exe`: **104.385.263 bytes**; SHA-256 `3CB3EEE5656872277BC5AB01F464B1EEE0720BCC008F1262AE7A46FB478D059C`.
- Portátil `Portal_SGI_2.3.2_Portatil_Windows_x64.zip`: **149.781.489 bytes**; SHA-256 `D3E8AA2F7700EBFE5C4FF2BD8769165033C558343F5C2AB7CFEACF05F9348843`.
- Download dos candidatos e SBOM: [artefato do GitHub Actions #48556737678](https://github.com/Mayconxzdev/4Agents/actions/runs/48556737678/artifacts/16411490379). Prazo de retenção curto; não é um instalador assinado comercialmente.
- CI final: [655 aprovados, 8 ignorados, zero falhas](https://github.com/Mayconxzdev/4Agents/actions/runs/48556694228). As verificações de Windows incluíram `installed=true`, `frozen_app_smoke=true`, `uninstalled=true` e `data_preserved=true`.


### Fechamento verificado em 10/12/2026

- **Fonte de verdade:** tag [`v2.3.2`](https://github.com/Mayconxzdev/4Agents/tree/v2.3.2), commit `856d266b0352e04e4ad38ea527401909cdeef186`. Arquivos de documentação na `main` podem receber ajustes sem alterar essa tag.
- **Homologação:** [run 48556737678](https://github.com/Mayconxzdev/4Agents/actions/runs/48556737678) validou build PyInstaller + NSIS, aplicativo portátil, instalação, abertura, desinstalação, preservação de dados e trabalho integrado com exportação profissional. **655 passed, 8 skipped, 0 failed** na [regressão independente](https://github.com/Mayconxzdev/4Agents/actions/runs/48556694228).
- **Download:** [candidato não assinado e manifestos](https://github.com/Mayconxzdev/4Agents/actions/runs/48556737678/artifacts/16411490379); expiração automática do artefato em **17/12/2026**. Armazene cópia verificada localmente para evitar depender da retenção temporária.
- **Não declarar entrega comercial aprovada:** faltam certificado de assinatura de código confiável, ensaio no Windows de destino sem afrouxar a segurança e aprovação dos materiais com documentos autorizados pela consultora. Não há justificativa para ampliar agentes, frameworks, MCP ou vídeo narrado como requisito antes desse aceite.
