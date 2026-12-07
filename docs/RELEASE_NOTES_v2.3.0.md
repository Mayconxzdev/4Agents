# Portal SGI Professional 2.3.0 — Notas técnicas da versão

**07/12/2026 — Windows x64 — edição de pré-homologação profissional**

## Principal resultado

A versão 2.3.0 não muda a meta contratual dos cinco áudios: um aplicativo Windows com quatro agentes que trabalham cooperativamente para empresas reais diferentes. A novidade é tornar o processo **adequado a qualquer setor descrito** e sobretudo **seguro contra falso aceite comercial**.

### Capacidades novas

1. **Operações reais em vez de modelo por setor:** a triagem identifica atividades declaradas (máquinas, eletricidade, altura, produtos químicos/biológicos, transporte, alimentos, cadeia fria, dados pessoais, estoques, construção e software) e apresenta perguntas relevantes. Nunca conclui obrigações de NR apenas com CNAE.
2. **Entrevista e respostas persistentes:** tela nativa, identificação do registrador, isolamento por empresa/unidade, versões anteriores auditáveis, marcação de respostas contraditórias; salvo no SQLite e preservado por backup. A profissional pode agora **conferir com documento vigente** e registrar justificativa/evidência da mesma unidade para promover a declaração a contexto verificado, sem aceitar conferência automatizada.
3. **Pré-aceite independente:** botão **Conferir entrega** no trabalho e exportação JSON sem conteúdo privado. Verifica objetivos, etapas, fontes, revisões, OCR, alertas de qualidade, perguntas não respondidas e **auditoria pedagógica**. Não aprova automaticamente o que precisa de profissional.
4. **Detecção de curso superficial:** um caso real de teste sintético gerou apostila/PDF/slides, mas o auditor já registrara **profundidade insuficiente** e zero questões objetivas; o novo gate bloqueia envio e exige revisão. Não inventa conteúdo para passar nos testes.
5. **Diagnóstico seguro do Windows:** resumo local de assinatura e eventos CodeIntegrity, sem desativar App Control, Defender ou SmartScreen. Preparado script de **assinatura Authenticode** com certificado CA real instalado; não executa sem chave do titular/SignTool confiável.
6. **Rastreabilidade de testes:** scripts de GUI para entrevista e pré-aceite com screenshots, regressão determinística em 20 empresas sintéticas, backup/restore e 300 descrições aleatórias para prevenir falsa inferência de conformidade.

## Resultados observados

**20 empresas sintéticas**: 20/20 objetivos de execução concluídos; **15/20 disponíveis apenas para revisão profissional**, **5/20 bloqueadas antes do envio** (todos cursos com dados pendentes e profundidade pedagógica insuficiente); **0/20 comercialmente aprovadas**. Isso corrige a interpretação enganosa de que ZIP válido = entrega pronta.

**Quatro agentes na GUI**: dez etapas, 43 arquivos produzidos e ZIP íntegro. A nova tela exibe **2 bloqueios** — cinco dados indispensáveis e profundidade pedagógica — e não concede aceite.

**Entrevista GUI real**: persistiu resposta de operação industrial no SQLite e exibiu um contador de respostas, sem exportar texto privado. Backup/restauração e isolamento empresa/unidade aprovados.

**Distribuição**: NSIS e portátil da 2.2 foram extraídos/inspecionados, mas **o Windows cancelou a execução de ambos**, não há teste real do EXE congelado aprovado. O relatório do novo script diagnosticou binários **NotSigned**; eventos 3033 e 3089 não comprovam sem correlação que uma política específica bloqueou o lançamento.

### Verificações de regressão e artefatos

Ver [Fase 25](evolucao/FASE_25/IMPLEMENTACAO_FUNCIONAMENTO_PENDENCIAS.md) para especificação, resultados e passos reprodutíveis, e [manual da consultora](MANUAL_DA_PROFISSIONAL.md) para o uso.

**Fechamento da versão 2.3.0:** regressão integral **641 testes aprovados, 1 ignorado, 2 avisos de depreciação e zero falhas**. Auditoria das 54 dependências do build: **zero vulnerabilidades conhecidas detectadas na data da consulta**. ZIP portátil validado arquivo a arquivo: **645/645 conferidos**. Instalador e portátil **não assinados e não executáveis no Windows SERVIDOR** (cancelamento antes do smoke; dados de QA preservados).

## Segurança, normas e distribuição

As referências ISO 9001/14001 e NR-01 são metadados públicos verificados em 07/12/2026; cláusulas normativas licenciadas exigem autorização. Empresas não podem ser consideradas conformes com base no software ou no CNAE. Processos privados não podem ser enviados para provedor gratuito sem permissão.

**Vídeo narrado e geração de voz continuam fora do freela.** Nenhum serviço proprietário pago é obrigatório para processamento determinístico local. A atualização não elimina a necessidade de validar direitos de software de terceiros, instrução de profissionais e aceitação por empresas reais.

A assinatura comercial deve usar **certificado de código confiável** e timestamp; o processo \`scripts/assinar_release_com_certificado.ps1\` exige explicitamente identidade do titular (não utiliza autoassinatura). Só após assinatura e nova verificação de hash é possível homologar instalação e execução numa máquina de destino, sem desligar proteções do Windows.


## Artefatos efetivamente produzidos no PC SERVIDOR (07/12/2026)

| Pacote | Tamanho | SHA-256 |
|---|---:|---|
| \`ENTREGA/Portal_SGI_Setup_2.3.0_Windows_x64.exe\` | 102.572.403 bytes | \`93B28E6FBC11EFE5629C0D9AA8916516F87CF3F982F2FA5564171F9C11B44E20\` |
| \`ENTREGA/Portal_SGI_2.3.0_Portatil_Windows_x64.zip\` | 144.425.581 bytes | \`ADCCA4936A3139F707741F5ECBEA3E5677BA4BF882551A4C85F789806F617773\` |

A integridade do ZIP foi confrontada com \`ENTREGA/Distribuicao-2.3.0/manifesto-integridade-2.3.0.json\`, **645/645 arquivos aprovados**, incluindo os módulos novos \`sgi.operation_intake\`, \`sgi.delivery_acceptance\`, \`sgi.enterprise_readiness\`, \`sgi.native_service\` e \`sgi.course_pedagogy\`. O NSIS foi compilado com lista explícita dos arquivos para desinstalação sem exclusão indiscriminada da pasta.

**Teste de execução:** pacote portátil extraído com sucesso, mas \`PortalSGI.exe\` foi cancelado pelo Windows antes de abrir. A tentativa de instalar NSIS 2.3.0 foi igualmente cancelada. Ambos os testes conservaram a base de QA. Relatórios ficam em \`.qa_tmp/m25-portable-2.3.0-smoke/report.json\` e \`.qa_tmp/installer-e2e-report.json\`. A causa exata ainda exige correlação dos eventos de segurança no dispositivo de destino; ausência de assinatura confiável é um fato verificado e uma barreira de distribuição, mas não prova isoladamente qual política cancelou o lançamento.

**Status N4: não homologado.** Os pacotes são candidatos de teste e assinatura, não instaladores liberados para usuários reais. Não desativar Defender/Smart App Control.
