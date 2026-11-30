# Portal SGI 0.5 — relatório técnico de evolução

## Alterações

1. Quatro objetivos na tela de trabalhos. Planejamento guiado por regras, validado no servidor; modo avançado preservado. Provedores locais selecionados automaticamente somente ao solicitar IA; externos requerem seleção e autorização. Erros de preparação mostram a informação faltante.
2. Exportação agrupada ZIP sem modificar banco: relatório geral, dados estruturados, relatório individual de cada resultado e sete materiais quando há curso gerado. O estado incompleto fica declarado.
3. Suporte explícito a Ollama nativo (loopback, JSON Schema, `think:false`, timeout de 240 s, limite de geração e validação Pydantic). Protocolo compatível anterior preservado. Detecção de modelos locais por botão. A seleção não prova capacidade de geração, nem exclui toda possibilidade de proxy local configurado pelo usuário.
4. Perfil de colunas de CSV/XLSX com sugestões por amostra, datas brasileiras e CSV CP1252; cálculo continua validando todas as linhas. Não faz junções arbitrárias.
5. Fichas próprias de investigação de 36 NRs com termos de busca, documentos candidatos e revisão de catálogo; pistas da empresa e documentos não são declaração de aplicabilidade. URLs específicas MTE para NR-1, NR-4, NR-12, NR-33, NR-35. Catálogo não é motor jurídico de requisitos.
6. Iniciador de um clique, instalação de dependências em ambiente virtual, abertura após saúde HTTP; teste browser guiado separado em base fictícia. Python 3.12/3.13 ainda necessário; não é instalador autônomo.

## Fontes

- MTE: https://www.gov.br/trabalho-e-emprego/pt-br/assuntos/inspecao-do-trabalho/seguranca-e-saude-no-trabalho/ctpp-nrs/normas-regulamentadoras-nrs
- ISO: https://www.iso.org/copyright.html — restrições de uso de conteúdo em IA.
- Ollama: https://github.com/ollama/ollama/blob/main/docs/api.md — chat estruturado, formato JSON Schema e controle de raciocínio.
- Playwright: https://playwright.dev/python/docs/intro — teste de navegador.

## Limites

O produto permanece em desenvolvimento; não equivale a consultoria autônoma universal. A versão não inclui cópias de normas ISO nem dispensa licença e validação habilitada. NRs são triagem orientada a evidências, não regras legais completas. Não há pesquisa web genérica, embeddings, junções de planilhas arbitrárias ou homologação de qualidade de todos os materiais. OCR Windows exige componentes adicionais. O ambiente local de desenvolvimento tem restrições de rede/navegador. O ZIP não foi transferido automaticamente para o Windows: a pasta remota e dependências foram preparadas, mas a política do navegador bloqueou o acesso ao arquivo do chat e o conector não possui transferência binária entre ambientes. A execução do aplicativo completo no Windows depende da importação do ZIP. Não se atesta a conclusão contratual sem os áudios originais e o aceite do consultor.

## Evidências da rodada

- Suíte local: 70 testes passaram em 43,35 segundos.
- SERVIDOR: Python 3.12.10, ambiente virtual e bibliotecas instaladas em Gui.
- Ollama real: endpoint compatível inicial retornou conteúdo vazio por limite após 43,131 s; endpoint nativo com esquema e think=false retornou JSON válido em 7,838 s. Teste isolado de curso com dois módulos, três questões e duração de uma hora validou o esquema em 85,06 s. Não é teste de ponta a ponta do aplicativo nem validação pedagógica.
- Download do ZIP pelo usuário e homologação no Windows seguem pendentes.
