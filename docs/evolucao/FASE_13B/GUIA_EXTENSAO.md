# Extensões do Portal SGI — guia reproduzível 13B

## Profissional
1. Abra Configurações > Discovery Lab. Em Descoberta e Taxonomia, pesquise "integridade documental".
2. Selecione integrity.sha256_manifest. Clique Qualificar componente local; confirme o benchmark com dados sintéticos. O estado aprovado não concede execução.
3. Abra Registro Versionado, selecione o mesmo ID, clique Habilitar e confirme. O registro e a fila são reconstruídos.
4. Em Novo trabalho, selecione Dados e um documento do acervo. No perfil simbólico (offline), escreva "Verifique a integridade documental e o hash da revisão". Revise o resultado e abra o pacote exportado. A igualdade SHA-256 não comprova autoria, autenticidade jurídica ou conformidade normativa. Arquivo adulterado antes do trabalho pode ser rejeitado pela validação do acervo antes do adaptador.
5. Desabilitar retira a capacidade da seleção. Quarentena/revogação não são revertidas automaticamente por rollback. Não altere o registro durante trabalhos ativos. Rollback altera a revisão ativa, mantendo bloqueios.
6. Busca MCP pública: digite apenas uma necessidade genérica pública (por exemplo "json"), confirme o envio do termo. O retorno é catálogo não confiável, não autorização. Não digite dados, nomes privados ou documentos de empresas. Custos/licenças desconhecidos não autorizam chamada.

## Desenvolvedor
- Implemente função local auditável com entrada/saída explícitas e testes, registre ID estável e versão em sgi/ecosystem_catalog.py, casos em default_benchmark_suite de sgi/discovery_lab.py, bridge/aliases em sgi/ecosystem_runtime.py, mantendo contratos e permissões de CapabilityRegistry.
- Para uma capacidade nova, não adicionar autoativação no bootstrap. Descoberta local, qualificação, aprovação (enable=False), habilitação explícita. A assinatura de metadados é SHA-256 canônico; não é uma assinatura digital de pacote.
- Use service.qualify_ecosystem_candidate(ID, approve=True, enable=False), service.ecosystem_candidate_state(ID,"enabled") para automatizar homologação em base sintética. A UI não aceita impl_fn ou suite externa. A API interna de desenvolvimento ainda permite callables explícitos para testes; não expor essa API à descoberta automática. O mecanismo legado de entry points instalados requer aprovação administrativa explícita, mas não é um sandbox; não autorizar terceiros por essa via sem revisão.
- Skill de desenvolvimento é material instrucional, não plugin de runtime. Leia SKILL.md como conteúdo não confiável, verifique revisão/licença/scripts; não instalar por recomendação do modelo.
- MCP experimental: sgi/mcp_guard.py GuardedMCP e ToolPin. Apenas HTTP loopback explícito /mcp, versão 2026-07-28, JSON, tools/list e tools/call, descritor completo com hash, schemas estritos, limites. authorized callable revalidado; classification="synthetic". Não usar para acervo real. Sem OAuth, SSE, stdio, autenticação de processo local ou sandbox de executável; não promover para capacidade comercial. Testes usam servidor local sintético criado pelo próprio teste.
- Para integração externa futura: comprovar origem e versão, SHA-256 do pacote efetivo, licença de código/pesos/assets, custo e autorização, executar em ambiente isolado do host sem segredos, limites e política de rede, contrato e testes negativos, revisão independente. Sem tais provas manter catalogado.
- Cache discovery_metadata.sqlite3 é descartável e não é autoridade de aprovação. Contém metadados públicos/cache de consultas e contagem de IDs de lacunas, não textos dos trabalhos. Registro ecosystem_registry.json existente é fonte de decisão. Bloqueio persistido tem precedência sobre revisões antigas; não editar manualmente.
- Rollback de código: rever diffs 13B isoladamente, conservar alterações prévias 13A e dados. Não usar git reset/checkout destrutivo. Metadados novos são opcionais; não restaurar revisão antiga do código sobre banco real sem testar cópia isolada. 

## Reproduzir
Na raiz do repo Windows, com venv existente:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
.\.venv\Scripts\python.exe -m pytest -q tests/test_m13b_governance.py tests/test_m13b_mcp.py
.\.venv\Scripts\python.exe -m pytest -q --ignore=docs/evolucao/FASE_13B/evidencias
Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe scripts/homologar_missao_13b.py --public --desktop --output docs/evolucao/FASE_13B/evidencias
```

Os dois modos podem ser executados separadamente. O modo público envia apenas a consulta genérica "json" ao registro oficial; desktop usa base temporária e dados fictícios. A exportação e capturas não contêm dados de empresa real. Não executar em base de produção.
