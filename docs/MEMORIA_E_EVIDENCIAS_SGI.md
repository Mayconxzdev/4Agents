# Memória empresarial e recuperação no Portal SGI

## Escopo de trabalho

O seletor do Windows distingue o contexto geral da empresa, seus estabelecimentos e suas unidades. Uma unidade pertence a um estabelecimento da mesma empresa. Documentos, trabalhos, decisões e artefatos do escopo ativo são consultados por empresa e escopo. As rotas web legadas continuam operando no contexto geral. A edição desktop usa o perfil Windows e permite ao operador escolher os escopos cadastrados.

**Unidades** cadastra a estrutura. **Memória** registra atividades, processos, responsáveis, afirmações e outros dados do escopo. Cada informação pode apontar para uma informação relacionada e para um documento. O serviço também aceita vários vínculos por registro. O histórico guarda título, conteúdo, origem, responsável e situação profissional. Uma declaração divergente fica como contradição. A informação em disputa não entra no contexto verificado de novos trabalhos.

O núcleo seleciona memória verificada e vigente do escopo ao guardar o objetivo. A seleção usa o título, o conteúdo, o pedido e a categoria. Diagnósticos apresentam as informações de memória que utilizaram. Adaptadores recebem o contexto do escopo e podem devolver os vínculos usados. A memória interna enviada ao processamento local continua sujeita ao escopo e à revisão selecionada.

## Linhagem e reexecução

O grafo registra entidades versionadas de documento, trecho, fonte externa, requisito, decisão, registro e artefato. Os artefatos podem ter componentes com vínculos próprios, como módulo, questão, seção, campo ou medição. Um trecho tem a revisão, a localização e o identificador de índice. O cálculo de indicadores registra as linhas físicas e as colunas usadas por medição, inclusive quando existem linhas vazias. Capturas externas registram endereço, data disponível e impressão digital.

Os vínculos nascem das citações, das referências efetivamente usadas pelo adaptador, dos registros calculados e dos vínculos explícitos indicados no pedido. Citações com granularidade por componente preservam essa granularidade no grafo. Quando a geração só fornece uma lista de fontes para o resultado inteiro, a dependência fica no nível do artefato. A apresentação de uma evidência ou declaração no grafo preserva a situação registrada, sem conferir verificação profissional automaticamente.

Na troca de revisão, uma consulta recursiva percorre as dependências registradas. **Evidências da etapa** permite abrir as origens. **Atualizar etapas afetadas** cria uma nova execução, mantém os identificadores das etapas válidas e agenda as etapas desatualizadas. O histórico anterior fica disponível e continua mostrando suas revisões de origem. Se um trecho que foi indicado explicitamente mudou ou passou a ter múltiplas correspondências, a reexecução exige revisão desse vínculo.

O grafo, os resultados e o cursor são confirmados na mesma transação. A fila conserva checkpoints e registra reservas, pausas, retomadas e decisões. O banco só permite acrescentar eventos ao histórico. A chave de reexecução evita criar dois trabalhos de atualização para a mesma origem e o mesmo conjunto de revisões. Arquivos idênticos são deduplicados dentro de cada escopo, e informações idênticas retornam sua revisão vigente.

Um diagnóstico registra os documentos que examinou, inclusive quando a amostra não contém a evidência procurada. Uma comparação histórica aponta para as duas revisões fixadas no pedido. Se uma revisão muda entre a leitura e a confirmação de uma etapa que depende de dados vigentes, a fila pausa a etapa sem gravar um resultado obsoleto como atual. Um trabalho pausado pode atualizar seus insumos e continuar pelas etapas pendentes, preservando resultados já confirmados que permanecem válidos.

## Armazenamento e pesquisa técnica

A distribuição usa o SQLite existente. As chaves de origem e destino de cada relação incluem empresa e escopo. Consultas recursivas percorrem a linhagem, e a busca textual usa o índice de documentos ou trechos já disponível. O modelo de proveniência aproveita a distinção do W3C entre entidade, atividade e agente, sem exigir um armazenamento RDF. A fila local já oferece persistência e recuperação suficientes para esta etapa. Temporal e bancos especializados em grafos foram considerados para um cenário com orquestração distribuída ou consultas mais amplas. [SQLite e consultas recursivas](https://www.sqlite.org/lang_with.html) · [SQLite FTS5](https://www.sqlite.org/fts5.html) · [W3C PROV](https://www.w3.org/TR/prov-dm/) · [Histórico de execução do Temporal](https://docs.temporal.io/workflow-execution/event)

A migração v5 adiciona escopos e nós sem reescrever documentos e resultados preexistentes. Os registros existentes permanecem no contexto geral. O backup usa uma cópia consistente do banco e inclui os anexos conferidos por hash. A restauração valida a integridade do SQLite e das relações em uma pasta temporária antes de publicar a base restaurada em um novo diretório. [API de backup do SQLite](https://sqlite.org/backup.html)

Resultados históricos sem vínculos persistidos continuam legíveis. A reconstrução retrospectiva de uma dependência exige documentação de origem suficiente. Novos resultados são ligados durante a execução. O nível mais fino de atualização depende das referências efetivamente disponíveis no artefato. A fila atual reexecuta a capacidade que produz o artefato quando um componente muda e reaproveita a identidade dos componentes que permanecem equivalentes.

O Git serviu de referência para identificação por conteúdo. No Portal, SHA-256 identifica os insumos e o SQLite mantém o histórico com o contexto, as decisões e a fila. O Kùzu oferecia um grafo embutido, mas o repositório oficial foi arquivado. Um segundo banco aumentaria a complexidade da distribuição e da recuperação. O armazenamento WAL mantém o banco no computador que executa o Portal. [Objetos do Git](https://git-scm.com/book/en/v2/Git-Internals-Git-Objects.html) · [Repositório do Kùzu](https://github.com/kuzudb/kuzu) · [SQLite WAL](https://www.sqlite.org/wal.html)

## Homologação reproduzível

Os cenários usam base e anexos sintéticos e executam a fila simbólica real. Os testes de integração exercitam quatro entregas profissionais ligadas à revisão de um procedimento, além do diagnóstico que consultou esse documento. Entre os dois módulos do curso, somente o primeiro fica obsoleto. O perfil da planilha, o segundo módulo e o diagnóstico da outra unidade preservam seus resultados. A reexecução mantém a identidade dos resultados reaproveitados. Os ensaios também cobrem contradição, acesso entre empresas e unidades, retomada de etapa em andamento, tentativa repetida de atualização, exclusão e reimportação de documento, e proteção contra uma referência capturada durante a troca de revisão.

O ensaio com Qt nativo passa pelo seletor de unidade, cria o trabalho pela janela, troca a revisão, solicita a atualização e usa os botões de backup e restauração. Os seletores de arquivos usam caminhos de teste e o banco restaurado é reaberto pelo serviço para conferir trabalho e evidências. No backend, o restauro confirma também os anexos, vínculos, estados e o ZIP exportado com `rastreabilidade.json`.

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
python -m pytest -q
$env:QT_QPA_PLATFORM = 'windows'
python -m pytest -q tests/test_enterprise_memory.py
```

A suíte completa registrou **204 testes aprovados** e dois avisos de depreciação do Starlette e do Qt. O conjunto focado executado com Qt nativo no Windows registrou **6 testes aprovados**, incluindo o percurso pela janela.

Uma base v4 foi criada pela revisão `0d414c1` e aberta na v5. A migração manteve o ID e SHA-256 do documento, o ID, o cursor e o JSON do trabalho e passou em `PRAGMA foreign_key_check`.

Em um ensaio separado, o processo que executava a fila foi encerrado durante a segunda etapa. Ao reabrir a base, o trabalho estava pausado no cursor 1. A retomada preservou o ID do trabalho e do primeiro artefato, gravou o segundo resultado uma única vez e manteve a relação entre eles. O histórico registrou a recuperação e um evento de execução para cada etapa concluída.

O executável Windows compilado com `scripts/build_windows.ps1` abriu uma base isolada com `--smoke`, retornou código 0 e criou um SQLite íntegro no esquema v5. Os módulos de interface, memória e armazenamento extraídos do pacote conferem com o código-fonte verificado.
