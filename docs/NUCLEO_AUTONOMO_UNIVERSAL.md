# Núcleo autônomo do Portal SGI

## Auditoria da versão anterior

| Componente | Alteração nesta etapa |
| --- | --- |
| `autonomy.py` | As regras de categorias, a ordenação e `TOOL_METADATA` atendiam ao fluxo anterior. A rota Windows v2 passou a usar contratos e resolução por artefatos. O adaptador dos recursos existentes reaproveita domínio, foco de busca e contexto opcional. |
| `goals.py` | O v1 registrava pedido, revisões dos anexos e lista de passos. O v2 registra os produtos esperados e as condições que permitem avaliar a conclusão, independentemente dos passos que vierem a produzi-los. |
| `native_service.py` | O serviço normaliza o pedido, qualifica o catálogo, coleta o contexto e grava o grafo. A retomada de v2 recalcula o trabalho restante. |
| `consultation.py` | Os recursos anteriores são executados por adaptadores. A verificação do vínculo entre objetivo, empresa e documentos também ocorre antes de invocar uma extensão. |
| `job_runner.py` | A fila mantém a reserva da etapa e a gravação atômica. A rota v2 registra falhas, replana o restante e conserva checkpoints nas interrupções recuperáveis. |

## Objetivo, contrato e execução

O Windows grava novos trabalhos com `GoalSpec` v2. O contrato guarda o pedido original, a empresa, os anexos com revisão e hash, o perfil de execução, os entregáveis, o contexto, os requisitos, as restrições de seleção, os critérios por artefato e as condições de conclusão. O serviço aceita entregáveis estruturados em `Service.create_job(..., deliverables=[...])`. A interface interpreta o pedido livre com os aliases do catálogo. Se o usuário habilitar a interpretação local por IA, ela pode sugerir identificadores conhecidos de entregáveis. A interpretação não resolve dependências nem escolhe implementações.

Cada implementação registra um `CapabilitySpec` com identificador e versão da implementação, artefato entregue e versão, entradas obrigatórias (`requires`), contexto opcional (`consumes`), condições, permissões, recursos de hardware, qualidade declarada, custo e política de transação. Use o nome simples para a primeira versão do artefato e `nome@2` para a segunda. Implementações de um mesmo artefato e versão podem substituir umas às outras. Quando há esquema Pydantic declarado para o artefato, o registro recusa um segundo esquema diferente e aplica o esquema comum à saída de todos os produtores dessa versão.

O planejador começa pelos artefatos solicitados, procura produtores e resolve as entradas de cada produtor recursivamente. Uma alternativa só entra no grafo quando suas dependências também têm solução. As etapas do grafo são ordenadas pelas dependências obrigatórias. O contexto opcional entra quando já existe ou quando pode ser produzido antes sem bloquear o plano. Cada artefato tem uma etapa por trabalho e sua produção é compartilhada pelos consumidores.

As políticas e os recursos eliminam candidatos inelegíveis. Qualidade, custo e identidade ordenam os restantes de forma determinística. `minimum_quality` e `blocked_implementations` permitem restringir a seleção por objetivo. Uma condição como `evidence.inspecao.aprovada` pode depender de um artefato produzido pelo plano. A decisão é reavaliada assim que a saída chega, e o executor testa novamente a condição antes da chamada. O catálogo estende planos pela adição de contratos e implementações, inclusive combinações que atravessam os domínios.

O executor usa a fila SQLite existente. A conclusão aceita, o cursor e a projeção do novo grafo são gravados na mesma transação. Cada falha de implementação registrada exclui aquela alternativa pelo restante da execução, sem repetir resultados validados. Se houve interrupção depois de gravar um checkpoint, a fila pausa para permitir a retomada. Outros ramos seguem nos casos de replanejamento. Dependências sem solução, condições de conclusão pendentes e resultados insuficientes ficam visíveis para revisão. A pesquisa tem limites de profundidade e tentativas, e registra ciclos sem executá-los. O histórico exportado traz objetivo, dependências, decisões de replanejamento e a situação das condições de conclusão. Na interface, a dica de cada etapa mostra o motivo da escolha.

Trabalhos antigos com `GoalSpec` v1 ou anteriores continuam na rota de execução legada. Ao reiniciar, uma chamada que tenha ficado em andamento é pausada. Ao retomar um trabalho v2, o núcleo confere o objetivo e os anexos e recalcula o sufixo com a disponibilidade encontrada. Os resultados já gravados se mantêm no histórico.

## Qualificar uma extensão

Um adaptador interno registra um contrato e um callable no catálogo. Um pacote externo de confiança declara um ponto no grupo Python `portal_sgi.capabilities`. Seu callable recebe um registro temporário e cadastra suas implementações usando `registry.register`. Para autorizar a descoberta pelo aplicativo, indique em `PORTAL_SGI_CAPABILITY_APPROVALS` o caminho para um JSON com as triplas de nome da distribuição, versão instalada e nome do ponto de entrada. A qualificação local precisa confirmar os contratos, as permissões declaradas e a origem do código antes da aprovação. O instalado precisa estar disponível ao runtime Python do aplicativo. A lista autoriza código de confiança a executar no processo, com os privilégios do usuário.

Entradas e saídas específicas podem usar `TypeAdapter`. O adaptador recebe o objetivo, os dados produzidos pelas dependências e os fatos da execução. Adaptadores descobertos não recebem o objeto da sessão SQLite. Um adaptador que envia dados a terceiros deve declarar `external_data`, e o planejador exige perfil externo e autorização compatível com o trabalho. Conectores MCP podem ser integrados por um adaptador qualificado que fixe o servidor, a ferramenta nomeada e o contrato. Descoberta no catálogo público não concede autorização local.

## Alternativas avaliadas

- O Unified Planning oferece abstrações de planejamento simbólico e integração com solucionadores. O catálogo atual trabalha com pré-condições e produção de artefatos, que puderam ser implementadas junto da fila existente sem acrescentar um solucionador separado. [Unified Planning](https://github.com/aiplan4eu/unified-planning)
- Dagster fornece composição de fluxos a partir de dependências de ativos. A fila desktop já cobre persistência, exclusão mútua, pausa e retomada, então o núcleo usa a mesma ideia de dependências sem introduzir um orquestrador adicional. [Software-defined assets](https://docs.dagster.io/guides/build/assets/defining-assets)
- Skills.sh e find-skills ajudam a descobrir instruções de trabalho para agentes. Para execução, o Portal requer um callable qualificado com um esquema inspecionável. O protocolo MCP descreve ferramentas e seus esquemas, e o catálogo MCP ajuda a localizar servidores candidatos. A descoberta aprovada no núcleo usa pontos de entrada do Python. [Find Skills](https://skills.sh/vercel-labs/skills/find-skills) · [Ferramentas MCP](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) · [MCP Registry](https://registry.modelcontextprotocol.io/) · [Pontos de entrada Python](https://docs.python.org/3/library/importlib.metadata.html#entry-points)

## Homologação

| Critério | Evidência obtida |
| --- | --- |
| 1. Registrar capacidade | Uma distribuição Python de teste aprovada foi descoberta por seu ponto de entrada. O novo artefato foi executado pela fila. Versões sem aprovação foram ignoradas. |
| 2. Substituir implementação | A síntese determinística substituiu a geração usando o mesmo objetivo v2. O ZIP confirmou os entregáveis originais. Esquemas incompatíveis para uma mesma versão foram recusados. |
| 3. Planejar pedidos inéditos | Dois pedidos sintéticos montaram rotas diferentes a partir do mesmo registro, com composição de capacidades adicionadas pelo teste. |
| 4. Resolver dependências | O planejador encadeou extração, medição e conclusão. A extração foi compartilhada com outro consumidor. |
| 5. Simular indisponibilidade | O teste induziu falha na chamada ao provedor local da síntese existente e executou pela fila a síntese determinística. |
| 6. Preservar resultados | A fila manteve as etapas aceitas diante de uma saída insuficiente, de uma evidência que mudou a escolha e de uma dependência indisponível em outro ramo. |
| 7. Detectar ciclos | Uma dependência circular ficou pendente com o caminho do ciclo. O objetivo independente continuou no plano. |
| 8. Planejar sem IA | Um trabalho composto passou pela fila com perfil simbólico, sem provedor generativo. |
| 9. Interface e fila Windows | O teste com o driver Qt do Windows cadastrou o pedido, invocou a fila e abriu o pacote produzido. A compilação PyInstaller passou e o executável abriu com banco isolado. |
| 10. Recuperar trabalhos | Um trabalho v1 interrompido reabriu, retomou na etapa seguinte e preservou a saída anterior. O curso já checkpointado retomou da segunda unidade sem repetir a primeira. |

- `python -m pytest -q` passou com **198 testes**. Permaneceram dois avisos de depreciação do cliente de testes Starlette e do evento Qt de arrastar.
- `python -m pytest -q tests/test_universal_core.py` passou com **11 testes**.
- A rodada com `QT_QPA_PLATFORM=windows` passou com **11 testes**, incluindo o fluxo pela interface Qt e a recuperação do curso após reabrir o banco.
- O executável compilado concluiu a verificação de abertura com código de saída zero e SHA-256 `5D996B8249922F90117CA7EA6BAC9D3E956A59AFC83A29E155412BE7B2CAFFC9`. A janela e o resultado ficaram em `ENTREGA/Homologacao-Nucleo-Autonomo`. A verificação do binário cobriu abertura e inicialização do banco.

A descoberta externa foi verificada com uma distribuição de teste instalada no ambiente Python. Extensões de terceiros específicas e conectores MCP precisam de qualificação individual antes de entrar no catálogo. O instalador 1.2.0 anterior não é a compilação desta etapa.
