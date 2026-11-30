# Guia de homologação prática — Portal SGI

Use apenas dados fictícios até validar privacidade e obter autorização das empresas reais.

## Preparação

1. Rode `diagnostico_windows.bat` e registre RAM, Windows, Python e espaço livre.
2. Execute `instalar_windows.bat`, depois `start_windows.bat`; cadastre senha forte.
3. Crie três empresas fictícias (indústria, escritório e prestação de serviços). Mantenha arquivos e respostas separados.
4. Faça download do `/backup` e teste a restauração em uma pasta de dados de testes, com o servidor parado.

## Pacote 1 — Sistemas de gestão e auditorias

- Crie a indústria e um atendimento formal com escopo.
- Anexe procedimento e registro de inspeção fictícios, classifique o documento e registre uma nova revisão.
- Na área **Planos de auditoria**, crie um plano com duas verificações, critérios de referência internos e auditor fictício.
- Avalie uma como `não atende` e outra como `não determinado`, com justificativas e evidência quando houver.
- Abra proposta de achado, crie ação corretiva, faça transições com evidência e verificação de eficácia.
- Encerre plano com revisor, exporte PDF/DOCX e confira que observações e fontes correspondem aos dados cadastrados.
- Tente alterar checklist encerrado: deve retornar conflito.

## Pacote 2 — NRs (triagem, não parecer)

- Cadastre atividades, porte e descrição do estabelecimento.
- Revise NR-12 e outra referência registrando situação, justificativa e responsável; confira a fonte MTE vigente.
- Vincule documento da própria empresa à NR com explicação. Tente vínculo com documento de outra empresa — deve falhar.
- No Coordenador, solicite acompanhamento de pendências NR, visualize e aprove o plano para gerar tarefas.
- Verifique que o relatório registra a triagem como preliminar e sem conclusão jurídica automática.

## Pacote 3 — GED, formulários e indicadores

- Anexe TXT, PDF selecionável, DOCX, CSV e XLSX fictícios.
- Teste pesquisa por palavra com e sem acento e confira o isolamento por empresa.
- Crie um formulário de inspeção com data, número, sim/não e campo obrigatório. Envie respostas válidas e inválidas.
- Cadastre indicador com meta e fórmulas documentadas, importe CSV `periodo;valor;fonte` com decimais brasileiros.
- Inclua uma linha inválida para confirmar que nenhuma medição parcial é gravada; depois reimporte corretamente.
- Confirme atualização de competência somente com checkbox de sobrescrita.

## Pacote 4 — Cursos

- Crie curso com objetivo, público, duração, conteúdo por módulo e perguntas com gabaritos fornecidos pelo instrutor.
- Exporte apostila e plano DOCX, apresentação PPTX, avaliação, gabarito e PDF de divulgação.
- Abra os arquivos em LibreOffice e Microsoft Office quando disponíveis. Verifique fontes, quebras, edição e consistência pedagógica.
- Avalie o caso de conteúdo vazio: o software deve declarar lacunas, não inventar requisitos.

## Segurança, experiência e capacidade

- Teste 320px, 390px, 768px e desktop; teclado, foco, formulários, rolagem e leitores de tela quando possível.
- Confirme sessão, CSRF, upload de arquivo proibido, arquivo adulterado (conflito de hash), cross-company, backup e restauração.
- Teste equipamentos de 4/8/16 GB, início a frio, uso prolongado, interrupção da rede, consumo de CPU/RAM e tempo de extração.
- Para IA local, selecione manualmente documento autorizado. Para IA externa, confirme que arquivo interno é bloqueado mesmo quando o usuário autoriza IA externa.
- Faça revisão técnica independente com o consultor e profissional habilitado quando for SST; registre achados e resolva antes de declarar produção.

## Critério de saída

Não aprovar o projeto somente com o resultado dos testes unitários. Cada pacote deve concluir cenários ponta a ponta sem mistura de empresas, números falsos, fonte normativa inventada ou entrega visual inutilizável.
