# Manual da profissional — Portal SGI Professional 2.3

## Para que serve

O Portal SGI integra quatro áreas de consultoria e capacitação em um aplicativo Windows: **(1) Qualidade e ISO, (2) Segurança do Trabalho e NRs, (3) GED/OCR, Formulários e Indicadores, (4) Cursos e Materiais Educacionais**. Uma solicitação pode mobilizar mais de uma área, mas o sistema não substitui a revisão técnica da profissional.

**Vídeo narrado não integra o escopo do freela.** O complemento de voz criado durante a pesquisa está disponível nas opções avançadas e não é obrigatório para produzir cursos, apostilas, slides e avaliações.

## Empresas e estabelecimentos

Cadastre empresa, CNAE, porte, operações e suas unidades. Não presuma que um CNAE isolado determina todas as NRs: atividades, exposições, instalações, equipamentos e o texto normativo vigente também são necessários. Antes de reutilizar modelos de uma empresa, verifique se a unidade ativa corresponde ao trabalho.

Documentos e trabalhos são associados ao cliente e à unidade; teste o isolamento antes de usar dados sensíveis em ambiente real.

## Solicitação natural e cooperação entre agentes

Abra **Novo trabalho** (Ctrl+N), selecione o cliente/unidade e descreva o resultado pretendido. Não é necessário escolher manualmente modelos de IA, skills ou ferramentas.

| Área | Exemplos de trabalho |
|---|---|
| Qualidade/ISO | Mapa de processos/SIPOC, diagnóstico, FMEA, não conformidades, ações 5W2H/CAPA, evidências para auditoria, indicadores/SPC |
| Segurança/NRs | Investigação contextual de NRs, identificação de perigos, matriz de aplicabilidade, inspeção, medidas preventivas e plano de ação |
| Documentos e dados | Importação e pesquisa, OCR quando disponível, comparação, formulários, análises de planilhas e dashboards |
| Capacitação | Plano de aula, ementa, apostila, apresentação PPTX editável, exercícios, avaliações e gabaritos |

Quando o sistema não tem dados necessários para cálculo ou afirmação normativa, registre a pendência e obtenha as evidências. **Não apresente hipóteses como achados confirmados**.

## Revisão e exportação

Acompanhe o trabalho, abra os documentos e analise fontes, números e texto antes de aprovar. O acervo de referência deve preservar versões e permitir corrigir resultados. Arquivos típicos: PDF, DOCX, PPTX, XLSX, HTML, SVG e ZIP, conforme a operação escolhida.

A validade de um PDF ou PPTX não comprova profundidade técnica. Confira aplicabilidade, referências verificáveis, clareza editorial e possibilidade de reutilização. Para cursos, valide carga horária, objetivos, material do participante, notas do instrutor e critérios de avaliação.

## NRs, normas e responsabilidade técnica

Consulte fontes oficiais do Ministério do Trabalho para as redações e portarias das NRs. Não redistribua textos ABNT/ISO protegidos sem licença. A plataforma não emite laudos, certificados ou responsabilidade técnica automaticamente. Confirme exigências locais, datas de vigência, instrumentos de medição, escopo, exceções e assinatura profissional quando aplicáveis.

## OCR e IA opcionais

O uso local básico não exige internet, Docker, Office ou modelo de IA pago. A versão 2.1 foi empacotada com **tesserocr e dados de OCR em português/inglês**; há teste sintético offline do motor. O executável Tesseract externo é uma alternativa opcional. Em qualquer PC, o diagnóstico deve confirmar o funcionamento real antes de confiar na extração. Provedores gratuitos de IA podem mudar cotas e termos. Não confie em limites indefinidos nem envie acervos classificados como internos/privados sem autorização específica.

Se um serviço cair, tente a função local determinística ou marque o resultado como parcial. Nunca escolha uma solução paga silenciosamente.

## Backup, restauração, atualização e segurança

- **Backup:** Configurações → Criar backup; teste o ZIP e armazene uma cópia em local autorizado.
- **Restauração:** sempre em uma **nova pasta**, para não sobrescrever a base atual.
- **Dados locais padrão:** `%USERPROFILE%\.portal_sgi`.
- **Atualização:** preservar bancos, documentos, configurações e backups; validar o instalador ou ZIP portátil no computador de destino.
- **Suporte:** F1 mostra diagnóstico, Ctrl+K busca e Ctrl+N abre trabalho. Ajuste escala e contraste nas Configurações.
- **Recursos técnicos:** Discovery Lab, modelos alternativos, MCPs e voz avançada ficam recolhidos por padrão.

## Limitações antes de entrega ao cliente

Os testes automatizados e as 20 empresas **sintéticas** ajudam a detectar regressões. Para o aceite do freela, a cliente precisa executar jornadas completas e revisar entregáveis de casos reais autorizados. Integrações em nuvem e processamento realmente remoto dependem de contas/ambientes autorizados. O instalador não possui assinatura comercial, podendo gerar avisos de segurança do Windows.

Consulte [Primeira Utilização](GUIA_PRIMEIRA_UTILIZACAO.md), [Aceite do Freela](ACEITE_FREELA.md) e a [Matriz de Auditoria](../MATRIZ_AUDITORIA.md).


## Nova jornada v2.3: triagem e entrevista que aprendem sobre cada empresa

Na **Visão geral**, selecione a empresa e estabelecimento ativo, depois clique em **Diagnóstico de entrada**. O Portal monta perguntas adicionais com base **somente na descrição das operações** (máquinas, eletricidade, altura, estoque, alimentos, transporte, dados pessoais etc.). O CNAE é contexto, **não prova** de enquadramento de NRs ou de certificação.

Cada área oferece **Registrar ou atualizar resposta**, mostrando uma pergunta por vez. A consultora escreve o que recebeu do cliente e identifica quem registrou. O SQLite guarda a declaração com revisão e escopo, sem misturar empresas. O sistema **não** trata uma declaração como evidência verificada automaticamente. A opção **Ver todas as perguntas** apresenta questionário completo e justificativas. O JSON exportável contém apenas o andamento da entrevista, não o texto privado das respostas.

## Nova jornada v2.3: conferência antes de mandar ao cliente

Depois de executar o trabalho, abra **Conferir entrega**. Essa checagem é diferente do sucesso da execução: o coordenador pode gerar 43 arquivos e ainda deixar lacunas.

O pré-aceite marca **Corrigir antes do envio** quando encontra falta de resposta, extratos OCR incompletos, documento ausente ou substituído, etapa pendente, aviso técnico e **profundidade pedagógica insuficiente**. Exibe qual é a próxima ação, sem ocultar os alertas da auditoria.

Quando não há problemas automatizados detectados, mostra **Revisão profissional**, *não* uma aprovação comercial. Consulte e valide a norma na edição correta, os critérios licenciados, números, perigos reais, carga horária, material e responsável técnico. Só a consultora pode decidir quando encaminhar ao cliente.

O botão **Exportar checklist sem conteúdo privado** produz uma síntese JSON com códigos, estados e providências, sem o texto das declarações ou documentos.

**Exemplo identificado em teste:** curso de 30 minutos foi exportado com apostila e slides, mas tinha apenas questões discursivas, e o auditor pedagógico marcou profundidade insuficiente. Agora o Portal bloqueia o pré-aceite desse caso e exige correção.

**Limite de distribuição:** o instalador e o EXE portátil sem assinatura tiveram a execução cancelada pelo Windows do SERVIDOR; somente uma compilação tecnicamente íntegra não comprova instalação comercial. Consulte [Fase 25](evolucao/FASE_25/IMPLEMENTACAO_FUNCIONAMENTO_PENDENCIAS.md).


## Material de curso sem IA — fluxo guiado (2.3.1)

Na área **Novo trabalho → Cursos e treinamentos**, descreva o curso com a duração no pedido (por exemplo, "Prepare um treinamento de 2 horas"). Clique **Preparar plano didático guiado (sem IA)**.

O formulário aceita título, público-alvo, objetivos e, por módulo, conteúdo técnico, estudo de caso, prática, critérios de correção e questões respondidas com justificativa. Uma questão de múltipla escolha deve apresentar alternativas **A) B) C) D)**, tudo no mesmo campo da pergunta, e a resposta deve indicar a opção correta. O assistente exige pelo menos três perguntas com respostas e justificativas; conteúdos incompletos não são convertidos em treinamento aprovado.

Após salvar, o plano é importado automaticamente como documento local do estabelecimento e selecionado. O sistema reutiliza o motor já existente para produzir **apostila DOCX/PDF, slides PPTX editáveis, avaliação e gabarito**, sem gerar fatos técnicos que não tenham sido fornecidos. O modo sem IA requer conhecimento real da instrutora. Alternativamente, uma IA local configurada pode elaborar materiais a partir de fontes autorizadas, sempre sujeitos à revisão.

**Atenção:** o pré-aceite pode bloquear um curso com conteúdo superficial, carga horária desproporcional, poucas questões ou lacunas. Corrija os dados reais e regenere a etapa afetada, sem substituir fatos por respostas fictícias.
