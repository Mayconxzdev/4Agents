# Missão 13B — pesquisa e ADR (03/12/2026)
 
## Decisão
Preservar CapabilityRegistry / DiscoveryLab / EcosystemRegistryStore / Goal / fila e ampliar a governança. Metadados públicos não são autorização nem instalação. Busca lexical normalizada PT-BR, cache descartável SQLite (TTL 1h, 100 consultas) e lista curta. Não integrar embeddings obrigatórios, serviço de gateway, servidor de skills nem SDK externo nesta revisão. Não foram instalados novos pacotes ou alteradas configurações globais. A instalação anterior v2.0.0 não foi reconstruída.
 
## Comparação de alternativas (GitHub, metadados verificados em 03/12/2026)
| Solução | Revisão / licença de código | Benefício / decisão |
|---|---|---|
| Núcleo SGI | HEAD c8fbf67740531dc1b9f6b6f328e016ef152c7a2f + alterações locais; licença dos componentes internos declarada no catálogo | Reutiliza contratos, dados locais, autorização e fila. Medida real em evidencias/descoberta-publica.json. Selecionada. |
| [lazy-tool](https://github.com/mcp-shark/lazy-tool) | 06cc200e85dd916dff7c0d789b7f0fca56192ab3 / MIT, última atualização 10/05/2026 | Busca sob demanda de ferramentas MCP; inspiração para lista curta, não adicionar segundo runtime. |
| [MCP Gateway Registry](https://github.com/agentic-community/mcp-gateway-registry) | d730ca616edc811929282c84ef13fa21b444a996 / Apache-2.0, 01/12/2026 | Gateway central com OAuth; potencial para implantação multiusuário, mas adiciona infraestrutura, autenticação e superfície operacional. |
| [pluggy](https://github.com/pytest-dev/pluggy) | 38e558f33f11065c7437d4cf420e675cd1b62660 / MIT, 30/11/2026 | Hooks Python; não resolve isolamento de código nem autorização sozinho; registro existente já resolve contratos. |
| [Skills Over MCP](https://github.com/modelcontextprotocol/ext-skills) | c040fe23ec084fbb540390f994a50c8c75e72f7b / Apache-2.0, 01/12/2026 | Distribuição de skills via MCP; manter como opção, sem migrar instruções para execução. |
 
Sem benchmark experimental externo de gateway/pluggy/lazy-tool: não executados nem instalados. Latência, consumo, CVEs transitivas, suporte Windows, qualidade PT-BR, licenças de assets e termos de hospedagem não qualificados para distribuição. Metadado SPDX é pista, não parecer de licença. Ausência de licença verificada ou custo conhecido impede promoção externa.
 
## Descoberta ampliada
- [skills CLI](https://github.com/vercel-labs/skills) (MIT, atualização 03/12), [skills.sh](https://skills.sh/), [Agent Skills specification](https://agentskills.io/specification): CLI instalada utilizada, help e sete buscas registradas em evidencias/skills.log. Todas com saída 0. Nenhuma instalação.
- Skill nova identificada: [tool-search](https://github.com/oimiragieo/agent-studio/blob/64b580eab27ba37673f042ecc12ac53413cd9dd5/.claude/skills/tool-search/SKILL.md), blob cd7f07c0cdf30f5685a2a907eb572f09b974fcb1, versão declarada 1.0.0, upstream sem SPDX verificado; própria skill declara verified:false. Lido como dado, não executado; conceito de descoberta e expansão sob demanda comparado com shortlist local. Não assumir redução percentual anunciada pela skill.
- Skill instalada supply-chain-risk-auditor localizada por AgentSkillsAdapter, hash real em evidencias/descoberta-publica.json, classe dev_skill. find-skills e differential-review consultadas para descoberta e auditoria; não embutir no runtime.
- MCP Registry oficial: https://registry.modelcontextprotocol.io/v0.1/servers?search=json&limit=10; retorno real e hashes dos metadados em evidencias/descoberta-publica.json. Não chamar os servidores encontrados; licença e custo desconhecidos.
- Repositórios comunitários verificados via GitHub: gengirish/skills-mcp (NOASSERTION), GetSkill-Agent/getskill-mcp (SPDX não verificado), satella-dev/skill-finder (SPDX não verificado; PostgreSQL/pgvector), skills-mcp/skills-mcp (SPDX não verificado, atualização 20/10/2025), yusufkaraaslan/Skill_Seekers (MIT, 27/11/2026). Rejeitados para instalação automática.
- Ferramentas de avaliação consideradas: cisco-ai-defense/skill-scanner (NOASSERTION), cisco-ai-defense/mcp-scanner (Apache-2.0), snyk/agent-scan (Apache-2.0), ossf/scorecard (Apache-2.0). Metadados verificados; binários não disponíveis no PATH consultado. Não executar scripts remotos sem inspeção e isolamento.
- https://modelcontextprotocol.io/specification/2026-07-28 (protocolo, ferramentas e transporte): adaptador experimental estrito para JSON/HTTP loopback; valida contratos e pin de descritor, não implementa todos os transportes nem OAuth. Teste com servidor sintético local real.
 
## Inventário de desenvolvimento
Windows, Python 3.12.10, Qt nativo. Skills compartilhadas em .agents/skills. Configuração Codex consultada por nomes, não credenciais: context7, serena, exa, node_repl. Antigravity: arquivo GEMINI.md em .gemini; integração MCP não integralmente auditada. mcp/fastmcp/jsonschema/pywinauto/hypothesis não instalados. ruff disponível. Nenhuma credencial real necessária.
 
## Limites da pesquisa
Não houve varredura integral de GitLab, Codeberg, crates.io, ModelScope, arXiv, OpenAlex e Crossref, SBOM novo completo ou auditoria de todas as versões comunitárias. Nenhum candidato remoto foi aprovado. Prioridade técnica nesta fase: segurança e capacidade nova funcional, não instalar catálogo. 
