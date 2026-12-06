# Manual da profissional — Portal SGI Professional 2.2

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
