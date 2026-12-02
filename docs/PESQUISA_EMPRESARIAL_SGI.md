# Pesquisa empresarial no Portal SGI

## Começar um atendimento

Em **Empresas**, pesquise por nome, CNPJ ou nome acompanhado do município e da UF. A lista distingue CNPJ completo, raiz, matriz ou filial quando declarada, município e situação. Selecione o estabelecimento antes de salvar. Uma filial com a mesma raiz da empresa ativa pode ser salva como estabelecimento dessa empresa. O cadastro manual continua disponível durante indisponibilidade dos provedores.

Use **Pesquisar fontes públicas após salvar** ou abra **Perfil empresarial**. O Portal pode começar pelo nome. Informe um endereço institucional ou fontes autorizadas quando já as conhecer. Para compor o perfil com material interno, abra **Novo trabalho**, selecione os anexos e peça o perfil empresarial. O perfil mostra a origem e a sustentação das observações e permite abrir a linhagem. Uma decisão profissional sobre uma divergência fica versionada na memória do escopo.

A opção **Descobrir a empresa em fontes públicas usando nome e CNPJ** autoriza o envio desses identificadores aos conectores de pesquisa. A opção de consultar MTE e NRs tem autorização separada. Quando a pesquisa termina sem observações sustentadas, o histórico conserva as lacunas e a meta de pesquisa permanece pendente.

## Auditoria e decisões de arquitetura

O cadastro anterior já validava os dígitos do CNPJ, mas a busca por nome parava no primeiro diretório que respondia. A consulta cadastral usava apenas o primeiro sucesso. A pesquisa institucional dependia de um URL já conhecido. O coletor legado parava se a raiz estivesse vazia, antes de tentar o navegador, e seguia apenas alguns links da primeira página. A extração interna já registrava trechos e coordenadas. O novo caminho preserva os adaptadores legados para trabalhos salvos e integra o perfil como capacidade do registro e como resultado do grafo.

| Alternativas estudadas | Decisão |
| --- | --- |
| [BrasilAPI](https://github.com/BrasilAPI/BrasilAPI/blob/main/pages/docs/doc/cnpj.json), [openCNPJ](https://opencnpj.com.br/documentacao/), [Minha Receita](https://github.com/cuducos/minha-receita), [CONCLA](https://cnae.ibge.gov.br/apresentacao-concla.html) e [API governamental](https://www.gov.br/conecta/catalogo/apis/consulta-cnpj) | CNPJ via adaptadores sanitizados e comparação limitada entre provedores. As réplicas de um cadastro têm a mesma origem de base. A classificação CNAE do estabelecimento é tratada como cadastro. A API governamental e a ingestão integral da Receita têm requisitos de acesso ou de distribuição diferentes. |
| [Brave Search](https://api-dashboard.search.brave.com/documentation/services/web-search), [SearXNG](https://docs.searxng.org/dev/search_api.html), [DuckDuckGo sem JavaScript](https://duckduckgo.com/duckduckgo-help-pages/features/non-javascript/) e [Mwmbl](https://api.mwmbl.org/api/v2/docs) | Busca configurável com opções públicas. No ambiente de desenvolvimento, o RSS público do Bing respondeu enquanto o HTML do DuckDuckGo retornou HTTP 202; respostas de busca apenas propõem endereços. O Portal exige sinal de identidade na fonte antes de associar uma página descoberta. |
| [Crawlee](https://github.com/apify/crawlee-python), [Trafilatura](https://github.com/adbar/trafilatura/blob/master/docs/usage-python.rst), [Firecrawl e skill](https://www.skills.sh/firecrawl/cli/firecrawl), [Playwright MCP](https://github.com/microsoft/playwright/blob/main/docs/src/getting-started-mcp.md) | A coleta local mantém HTTPX e Playwright já distribuídos. Navegação limitada por domínio, orçamento, `robots.txt` e permissões. O navegador entra como alternativa para páginas estáticas insuficientes. Serviços MCP adicionais e crawlers completos acrescentariam runtimes, manutenção ou custos à instalação. |
| [Docling](https://github.com/docling-project/docling), [Docling MCP](https://github.com/docling-project/docling-mcp), [MarkItDown](https://github.com/microsoft/markitdown) e [MCP Minha Receita](https://github.com/leandrolcruz/minha-receita-mcp) | A ingestão reaproveita leitores locais e preserva coordenadas em PDF digital, Word e planilhas. DOCX/XLSX públicos passam pela validação de contêiner. OCR de anexos segue o perfil de execução já existente. PDFs públicos sem camada de texto podem permanecer parciais. |

## Contrato de evidência

- O CNPJ completo identifica um estabelecimento. A raiz permite relacionar candidatos, e os dados de um CNPJ não são herdados como fatos por outras unidades.
- Cada observação possui a classe da fonte e um grau textual de sustentação. Uma divulgação de serviço, produto ou instalação é uma declaração institucional. Um trecho selecionado no acervo é evidência documental atribuída ao escopo. Confirmação depende de decisão registrada pela profissional. Hipóteses descrevem lacunas do pedido.
- A origem guarda URL ou documento, hash, localizador e data da coleta. Datas de vigência são guardadas quando aparecem na fonte. Provedores divergentes ficam no mesmo histórico. A data efetiva pode resolver uma situação cadastral quando as observações a explicitam. Divergências restantes preservam os valores para conferência.
- Se uma fonte publicar somente CNPJs diferentes do estabelecimento selecionado, suas observações ficam em separado e não alimentam automaticamente as entregas sobre a empresa até revisão.
- Os resultados públicos são reutilizados por 48 horas no cache local. Uma atualização malsucedida pode aproveitar a captura anterior com indicação de origem. O perfil e os vínculos persistem no banco e acompanham o backup. A cópia temporária pública pode ser refeita. Anexos internos só participam quando selecionados e seus trechos não são reaproveitados automaticamente em um novo trabalho.
- O planejador pode executar a capacidade pública por nome, CNPJ ou endereço indicado. O caminho local usa anexos e decisões autorizadas. Um diagnóstico posterior pode reutilizar observações públicas de um perfil vigente no mesmo escopo. O grafo registra a dependência para que a alteração da origem invalide o resultado correspondente.

`PORTAL_SGI_BRAVE_SEARCH_KEY` e `PORTAL_SGI_SEARXNG_URL` configuram conectores opcionais. O nome e a identificação pública são os únicos insumos empresariais enviados aos conectores de descoberta. A pesquisa continua sujeita à disponibilidade e às regras das fontes consultadas.

## Homologação de 2 de dezembro de 2026

Foram escolhidos dois lotes independentes após o congelamento do código, cada um com oito empresas inéditas de segmentos diferentes. A primeira seleção foi feita após `ae99ab0`. A segunda veio após `76978c0`. A entrega `8741445` repetiu o segundo lote após um ajuste geral para rejeitar HTML entregue no endereço de um arquivo. Os casos identificam a revisão que os executou. A rotina usou bases temporárias e a fila real, com acesso às fontes pela rede e sem IA generativa. [Primeiro corpus](homologacao_pesquisa/corpus-primeira-rodada.json) · [Segundo corpus](homologacao_pesquisa/corpus-segunda-rodada.json) · [Resultados resumidos](homologacao_pesquisa/resultados-resumidos.json)

A revisão `d8fc2e6` corrigiu o envio da autorização de descoberta na janela **Novo trabalho**. O código de pesquisa medido no corpus permaneceu igual ao de `8741445`.

| Setor e empresa inédita da entrega | CNPJ e município | Páginas públicas | Termos temáticos encontrados |
| --- | --- | ---: | ---: |
| Indústria · Frasle Mobility | Coincidiram | 3 | 0/2 |
| Comércio · Grupo Mateus | Coincidiram | 0 | 0/2 |
| Serviços · Ser Educacional | Coincidiram | 6 | 2/2 |
| Saúde · Fleury | Coincidiram | 6 | 2/2 |
| Construção · Cyrela Brazil Realty | Coincidiram | 0 | 0/2 |
| Tecnologia · Intelbras | Coincidiram | 1 | 0/2 |
| Agricultura · Boa Safra Sementes | Coincidiram | 6 | 2/2 |
| Logística · Rumo | Coincidiram | 1 | 2/2 |

O CNPJ e o município foram comparados com o cadastro público da CVM, usando registros de companhia de capital aberto. Os termos da última coluna foram definidos a partir dos perfis institucionais antes da execução. Eles medem cobertura dos trechos recuperados. A contagem depende das expressões selecionadas e não mede a veracidade de toda a publicação. No primeiro lote, os oito CNPJs coincidiram. O cadastro da CVM apontou Joinville para Tupy, enquanto as duas réplicas consultadas devolveram São Paulo. A diferença entre fontes ficou registrada para conferência. [Cadastro da CVM](https://dados.cvm.gov.br/dataset/cia_aberta-cad)

- **Homônimos e filial.** A busca por Hospital São Lucas devolveu oito candidatos, com três CNPJs de estabelecimento da mesma raiz no Rio de Janeiro. A pesquisa sem CNPJ ficou inconclusiva e pediu confirmação da identidade. A consulta seguinte pelo CNPJ `60.884.855/0016-30` recuperou a filial do Rio e coletou o registro público autorizado. [Publicação do Ministério da Saúde](https://bvsms.saude.gov.br/bvs/saudelegis/Saes/2024/prt1328_23_01_2024.html)
- **Presença digital limitada e indisponibilidade.** Para a associação de produtores de Sena Madureira, o Portal preservou os cadastros e coletou a portaria municipal autorizada. Com um domínio propositalmente indisponível, a mesma pesquisa obteve essa fonte alternativa e registrou a falha do endereço. [Publicação municipal](https://www.senamadureira.ac.gov.br/publicacoes-transparencia/portaria-n%C2%BA137%2F2026---gestor-e-fiscal-do-contrato-n%C2%BA047%2F2026---chp-n%C2%BA003%2F2026)
- **Regressões e contradição.** Vesper e Vent Rio tiveram cadastro e trechos institucionais recuperados. O catálogo histórico da Vent Rio indexado na internet apresenta um CNPJ diferente do selecionado. Na consulta direta, o endereço devolveu HTML, que a entrega recusou como documento. O cenário de um catálogo que efetivamente contém outro CNPJ foi reproduzido com controle de conteúdo e verificou o isolamento de suas afirmações. [Catálogo histórico indexado](https://www.ventrio.ind.br/catalogos/ventfog_fixo_catalogo.pdf#page=1)
- **Recuperação com endereço indicado.** O Grupo Mateus ganhou seis páginas ao indicar o endereço institucional. A tentativa no RI da Cyrela continuou sem páginas porque não foi possível verificar as regras de coleta. A página institucional pretendida da Intelbras retornou HTTP 403. [Entradas da rodada adicional](homologacao_pesquisa/corpus-enderecos-indicados.json)

Na repetição da entrega, nenhuma afirmação factual emitida no corpus ficou sem referência e nenhuma foi promovida à situação de confirmação profissional. As fontes citadas continuam sendo declarações ou registros com seu próprio escopo. A cobertura depende da presença digital, das regras de acesso e da possibilidade de associar a fonte ao cadastro.

A suíte completa passou em 215 testes, com dois avisos de depreciação preexistentes. O conjunto focado com Qt nativo no Windows passou em 42 testes. A automação abriu o perfil a partir de uma empresa cadastrada apenas com nome e passou pelo envio de trabalhos e pela retomada com revisão documental. Foram usados controles para falha de rede, cache anterior, contradições, mensagens cadastrais inválidas e páginas dinâmicas sem HTML útil.

O executável Windows de `d8fc2e6` abriu uma base isolada no esquema 5 e saiu com código 0 no teste de abertura. Os módulos de pesquisa, cadastro, serviço e interface do pacote foram conferidos contra o código-fonte. SHA-256 do executável verificado `250ed31713d017f7dee267ebbdfe8f4047ac6b9f3d2d6aa957bdeef2226248ef`.

```powershell
python scripts/homologar_pesquisa_empresarial.py --corpus docs/homologacao_pesquisa/corpus-segunda-rodada.json --output ENTREGA/Homologacao-Pesquisa-SGI/resultado-local.json
```
