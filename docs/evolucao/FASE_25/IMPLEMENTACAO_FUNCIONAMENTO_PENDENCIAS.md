# Portal SGI Professional — Fase 25: empresa real e pré-aceite confiável

**Executada em 07/12/2026 no Windows SERVIDOR. Versão alvo: 2.3.0.**

## Objetivo contratual dos cinco áudios

Atender consultoras e empresas de setores variados em um aplicativo Windows simples. A consultora cadastra a **empresa e a unidade**, informa os processos reais, importa documentos autorizados e descreve em linguagem natural o trabalho solicitado. O coordenador seleciona automaticamente as quatro competências e prepara materiais revisáveis:

1. **Qualidade e ISO:** diagnóstico, processos, auditoria, melhoria, procedimentos, planos e fontes versionadas.
2. **SST e NRs:** investigação de atividade, risco e estabelecimento, matriz de NRs candidatas, checklists, evidências e revisão de profissional habilitado.
3. **Documentos, dados e BI:** importação/OCR, planilhas, fórmulas, formulários, relatórios, rastreabilidade e indicadores.
4. **Ensino e treinamento:** plano de aula, apostila DOCX/PDF, slides PPTX, avaliação, exercícios, gabarito e materiais auxiliares que caibam realmente na carga horária.

**Vídeos narrados e TTS não integram o freela.** IA em nuvem e infraestrutura remota só funcionam mediante contas e políticas de privacidade/custos autorizadas; a operação offline não depende desses serviços.

## O que foi implementado nesta fase

### A. Diagnóstico por operações, não por um modelo fixo de empresa

Arquivo principal: \`sgi/operation_intake.py\`.

A triagem usa **somente a descrição das operações declaradas** pelo cliente e encontra sinais em até doze famílias: máquinas, eletricidade, trabalho em altura, produtos químicos, materiais biológicos, transporte, alimentos, cadeia fria, dados pessoais, estoque, construção e desenvolvimento de software.

Uma empresa pode ter várias operações. Cada sinal adiciona uma pergunta específica em Qualidade, SST ou Dados, com justificativa. O módulo **não** usa CNAE/segmento como comprovação, nem emite conclusão legal ou afirma que o risco foi constatado. Dados vagos continuam com perguntas abertas de identificação do processo.

Módulo existente \`sgi/enterprise_readiness.py\` foi estendido para mostrar essas perguntas no topo das áreas e um resumo das respostas registradas. O snapshot de referências normativas públicas foi revisado em **07/12/2026**; informações publicadas depois dessa data são sinalizadas para verificação nova.

### B. Entrevista que grava respostas sem misturar empresas

Reutiliza o modelo de memória \`KnowledgeNode\`, sem outro banco. A consultora acessa **Visão geral → Diagnóstico de entrada → Registrar ou atualizar resposta** e escolhe a pergunta, escreve a declaração e identifica quem a registrou.

A resposta fica no SQLite **da empresa e da unidade**, como estado \`declaração\`, **não** como fato profissionalmente comprovado. Mudanças geram revisões auditáveis; declarações contraditórias ficam marcadas. Respostas não verificadas não são promovidas automaticamente para a memória de fatos da IA. Uma empresa não enxerga respostas de outra.

O JSON exportável da triagem contém somente contagem e status das respostas. Não inclui os textos privados da entrevista. O conteúdo local é preservado por backup e restauração da base.

### C. Conferência independente antes de enviar ao cliente

Arquivo principal: \`sgi/delivery_acceptance.py\`, serviço \`Service.delivery_acceptance\` e botão **“Conferir entrega”** na página de trabalho do Windows.

Resultados possíveis:

- **\`blocked_incomplete\`**: existem problemas verificáveis, por exemplo ausência de respostas, objetivo não concluído, etapas bloqueadas, OCR insuficiente, fontes inexistentes ou desatualizadas, alertas não tratados ou *auditoria pedagógica insuficiente*. A interface instrui **não encaminhar ao cliente**.
- **\`professional_review_required\`**: o contrato automatizado terminou e não há bloqueios detectados, mas faltam revisão técnica, editorial, pedagógica, numérica, autorização/assinatura e aceite explícito.

A ferramenta **nunca** retorna aprovação comercial automática; \`commercially_approved=false\` e \`professional_signoff=false\`. O resumo pré-aceite não exporta transcrição do cliente, dados pessoais, texto normativo licenciado ou trechos confidenciais.

### D. Corrigido o falso positivo de cursos

Uma inspeção real do pacote de quatro agentes revelou: 43 arquivos no ZIP e \`goal_met=true\`, mas o curso de meia hora tinha **0 questões objetivas** e a auditoria interna do próprio curso marcou \`depth_status="insuficiente"\` (1 lacuna). Antes, isso não era exposto na tela principal e não bloqueava o pré-aceite.

Agora o botão **Conferir entrega** detecta e bloqueia essa insuficiência; a tela do trabalho também mostra alerta. **Não foi criado conteúdo pedagógico fictício apenas para passar em testes.** Os documentos reais autorizados e o instrutor devem fornecer base adequada ou ajustar a duração.

## Comprovação nesta rodada

- **Testes unitários/de integração:** 68 aprovados na bateria de triagem, empresas, memória, cursos e pré-aceite (posteriormente ampliada com testes de backup e 300 combinações sintéticas).
- **Teste GUI real da entrevista:** cadastro e gravação de resposta no Windows, controle de revisão e privacidade corretos; [captura](evidencias/triagem-com-resposta.png).
- **9/9 páginas principais:** abertas e capturadas, incluindo Diagnóstico de entrada com botões de resposta.
- **Teste GUI real de quatro agentes:** coordenou auditoria, NRs, procedimento, indicadores, formulário, treinamento e síntese. Gerou 43 artefatos; botão de conferência **bloqueou o envio** por duas causas: cinco respostas indispensáveis ainda não fornecidas e profundidade didática insuficiente; [captura](evidencias/pre-aceite-reprovado.png).
- **20 empresas sintéticas de setores diferentes:** 20/20 trabalhos concluíram seu objetivo automatizado. Na triagem de pré-entrega, **15 exigiam apenas revisão profissional e 5 estavam bloqueados** (todas as cinco capacitações sem respostas e profundidade didática adequada). **Zero tiveram aceite comercial**. [Relatório JSON dos 20 casos](evidencias/20-empresas-com-preaceite.json).
- **Backup de entrevista:** responde e recupera o mesmo texto em uma base restaurada. Teste com 300 variações de descrições de empresas não gerou conclusões automáticas de conformidade.
- **Windows executável 2.2 não assinado:** tanto installer NSIS quanto EXE portátil falharam ao abrir em SERVIDOR com **“A operação foi cancelada pelo usuário”**. Extração portátil íntegra, mas nenhum smoke de EXE foi produzido. O diagnóstico seguro \`scripts/diagnosticar_distribuicao_windows.ps1\` confirma \`NotSigned\` nos dois binários e obtém metadados de eventos CodeIntegrity. Não alterou segurança nem afirma causa exata sem correlação de eventos.

## Fluxo final esperado para uma consultora

**1. Escolher cliente e estabelecimento.** A base será separada por empresa/unidade.

**2. Registrar operações concretas.** O Portal monta as perguntas da triagem. A consultora responde com responsável e histórico; declarações não são automaticamente confirmadas.

**3. Importar fontes/documentos e aceitar somente uso de IA externo quando permitido.** O Portal cataloga versões e usa o caminho local quando o dado é privado ou a nuvem não está habilitada.

**4. Descrever um objetivo.** Ex.: “Audite os procedimentos de manutenção, investigue NRs pertinentes, analise as planilhas e gere treinamento com apostila e slides.” O coordenador divide em tarefas dos quatro agentes, sem ordem fixa.

**5. Verificar resultados.** Após o processamento, a consultora pode responder lacunas, atualizar evidências e revisar documentos editáveis.

**6. Conferir entrega.** O botão próprio lista bloqueios e revisões pendentes, incluindo profundidade do curso, números e riscos. Exporta checklist JSON técnico sem respostas privadas.

**7. Só entregar com aceite humano.** A validação técnica/legal e assinatura de profissional responsável continuam atribuídas a pessoas autorizadas.

## O que falta para uma homologação comercial N4 e como fazer

| Pendência | Responsável e implementação | Situação |
|---|---|---|
| **Binários confiáveis no Windows** | Titular da distribuição obtém certificado de assinatura de código confiável no Microsoft Trusted Root Program ou canal oficial equivalente. Integrar assinatura Authenticode e timestamp ao build, assinar EXE gerado e instalador, verificar hash e cadeia e testar em máquina destino com segurança ativa. | **Bloqueado por ausência de identidade/certificado e cancelamento de execução** |
| **Instalação em PC de destino** | Testar pacote assinado em Windows x64 limpo/autorizado: primeiro uso, onboarding, salvamento, backup/restauração, atualização, desinstalação preservando dados, OCR offline, abrir/editar todos os formatos. | **Pendente; não usar desativação do Defender/Smart App Control** |
| **Clientes reais e regras reais** | Consultora cede consentimento e no mínimo três organizações/unidades diferentes com casos autorizados. Conferir classificação, NRs, versões e escopo do SGQ em dados reais, sem copiar normas protegidas. | **Pendente de acesso e revisão profissional** |
| **Treinamentos insuficientes** | Obter material técnico mais rico/autorizado e público-alvo, completar questões e exercícios, validar palavras e minutos com instrutor. Se não houver substância, diminuir a duração ou solicitar fontes, em vez de fabricar páginas. | **Pré-aceite passa a bloquear corretamente, mas cinco cenários sintéticos permanecem insuficientes** |
| **Infra remota / IA grátis** | Contas/políticas autorizadas, termos de uso e consentimento, teste das cotas e custos reais. Um motor gratuito não implica uso comercial irrestrito; privado permanece local. | **Opcional: não depende de serviços pagos para a operação determinística** |
| **Licenças e responsabilidade** | Conferência de licenças LGPL/GPL de Qt/PySide6/terceiros, normas ISO licenciadas, direitos de dados, revisão de material NR e registro de quem aprovou. | **Revisão legal e profissional pendente** |
| **Aceite comercial** | Executar com consultora os trabalhos das quatro áreas + um pedido multidisciplinar, inspecionar artefatos visuais e técnicos, documentar correções, autorização final assinada. | **Não aprovado** |

Fontes normativas públicas:
- https://www.iso.org/quality-management/iso-9001-2026
- https://www.iso.org/standard/14001
- https://www.iso.org/standard/45001
- https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/comissao-tripartite-partitaria-permanente/normas-regulamentadora/normas-regulamentadoras-vigentes/nr-1

Fontes Microsoft para assinatura e diagnósticos:
- https://learn.microsoft.com/en-us/windows/apps/develop/smart-app-control/code-signing-for-smart-app-control
- https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/operations/event-id-explanations
- https://learn.microsoft.com/en-us/windows/win32/seccrypto/using-signtool-to-sign-a-file
- https://learn.microsoft.com/windows/apps/package-and-deploy/code-signing-options

## Princípio de honestidade

**Gerar um ZIP, passar em testes sintéticos ou ter \`goal_met=true\` não prova entrega profissional, certificação, atendimento legal, duração didática efetiva ou instalação funcional em todos os Windows.** O Portal deve tratar a última decisão como humana, rastreável e baseada em evidência.


## Complemento v2.3: conferência documental explícita das respostas

A primeira versão da entrevista salvava a declaração, mas ainda não permitia promovê-la a uma informação **verificada** dentro da mesma tela. Isso foi integrado na Fase 25:

1. A consultora registra a resposta por empresa/unidade.
2. Importa documento vigente e com extração legível da **mesma** empresa/unidade.
3. Na área do diagnóstico, clica **“Conferir resposta com documento”**.
4. Seleciona a pergunta e a evidência, identifica quem revisou e registra justificativa de verificação.
5. O Portal grava nova revisão \`verificado\` vinculada ao documento no grafo de evidências. **Só então essa informação fica disponível para a memória verificada utilizada pelo coordenador.** O sistema não afirma que apenas possuir um documento comprova a declaração: a conferência é uma decisão expressa da profissional.
6. Mudança posterior da declaração preserva histórico e exige nova verificação; fontes de outra empresa/unidade ou OCR incompleto não podem ser usadas para validar.

A jornada completa foi exercitada na interface Windows: 1 resposta cadastrada, depois conferida com documento autorizado, estado \`verificado\`, revisão 2, sem vazamento de conteúdo no JSON da triagem. O teste negativo rejeitou documentos inexistentes e de outra empresa.


**Evidência visual da verificação**: [Triagem com contexto conferido e revisionado](evidencias/triagem-conferida-com-documento.png), capturada em Windows usando documento sintético da própria empresa. A UI sinaliza “✓ Conferida” e o resumo mostra zero declarações pendentes. A decisão registrada é do ator do teste; não corresponde a auditoria profissional real.


## Artefatos efetivamente produzidos no PC SERVIDOR (07/12/2026)

| Pacote | Tamanho | SHA-256 |
|---|---:|---|
| \`ENTREGA/Portal_SGI_Setup_2.3.0_Windows_x64.exe\` | 102.572.403 bytes | \`93B28E6FBC11EFE5629C0D9AA8916516F87CF3F982F2FA5564171F9C11B44E20\` |
| \`ENTREGA/Portal_SGI_2.3.0_Portatil_Windows_x64.zip\` | 144.425.581 bytes | \`ADCCA4936A3139F707741F5ECBEA3E5677BA4BF882551A4C85F789806F617773\` |

A integridade do ZIP foi confrontada com \`ENTREGA/Distribuicao-2.3.0/manifesto-integridade-2.3.0.json\`, **645/645 arquivos aprovados**, incluindo os módulos novos \`sgi.operation_intake\`, \`sgi.delivery_acceptance\`, \`sgi.enterprise_readiness\`, \`sgi.native_service\` e \`sgi.course_pedagogy\`. O NSIS foi compilado com lista explícita dos arquivos para desinstalação sem exclusão indiscriminada da pasta.

**Teste de execução:** pacote portátil extraído com sucesso, mas \`PortalSGI.exe\` foi cancelado pelo Windows antes de abrir. A tentativa de instalar NSIS 2.3.0 foi igualmente cancelada. Ambos os testes conservaram a base de QA. Relatórios ficam em \`.qa_tmp/m25-portable-2.3.0-smoke/report.json\` e \`.qa_tmp/installer-e2e-report.json\`. A causa exata ainda exige correlação dos eventos de segurança no dispositivo de destino; ausência de assinatura confiável é um fato verificado e uma barreira de distribuição, mas não prova isoladamente qual política cancelou o lançamento.

**Status N4: não homologado.** Os pacotes são candidatos de teste e assinatura, não instaladores liberados para usuários reais. Não desativar Defender/Smart App Control.
