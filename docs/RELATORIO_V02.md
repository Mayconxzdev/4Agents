# Portal SGI 0.2 — Relatório de desenvolvimento e verificação

Data: 23/11/2026. Ambiente de homologação de engenharia: Python 3.13.5/Linux.

## Mudanças implementadas sobre a versão 0.1

1. **Planos de auditoria:** criação de escopo, objetivo, auditor, critérios e checklist de 1 a 60 verificações. Cada verificação aceita avaliação humana, evidência vinculada, observação e revisor. O encerramento exige que todas tenham sido revisadas; "não determinado" é um resultado permitido para registrar lacunas. Planos concluídos não permitem alterar avaliações. Exportação de PDF e DOCX.
2. **Rastreamento de achados:** verificação registrada como "não atende" pode originar proposta de não conformidade com referência ao plano e critério. Não significa constatação certificadora automática.
3. **Documentos revisáveis:** novas revisões mantêm os binários antigos e não alteram vínculos históricos; registro do motivo da revisão, edição, SHA-256 e versão corrente. Download compara o arquivo com seu hash gravado. Upload de Office ganhou inspeção de partes ZIP e limites de descompactação.
4. **Pesquisa textual:** índice SQLite FTS5, com busca acentuada normalizada e separação por empresa, sem serviço remoto. Fallback por SQL LIKE quando FTS5 não está disponível.
5. **Indicadores:** importação atômica de CSV UTF-8 com validação de cabeçalho/período/valor, detecção de duplicatas, limite de 500 linhas e confirmação separada para sobrescrever medições existentes.
6. **Coordenador:** planos compostos agora incluem pendências de auditorias e triagens de NRs. Executa apenas ferramentas locais previamente permitidas após aprovação; evita criar tarefas pendentes duplicadas.
7. **Assistente:** possibilidade opcional de selecionar uma revisão documental para fornecer texto extraído, com consentimento explícito e limitação a 7.500 caracteres. Documentos `local` e `interno` NÃO são enviados a IA externa. Não consulta acervo nem envia anexos automaticamente. Não é RAG completo.
8. **Dossiê:** passou a registrar planos, verificações e estados das auditorias, além dos dados já existentes.
9. **Suporte:** diagnóstico de hardware e documentação de migração e homologação.

## Validação realizada

- `python -m pytest -q --disable-warnings` → **30 testes passaram** (29 anteriores + teste de orquestração composta; 21 herdados da 0.1).
- Teste real de upgrade sobre banco gravado pela aplicação 0.1: usuário, empresa, documento e download recuperados pela versão 0.2; esquema preservado.
- Exportações auditáveis PDF e DOCX validadas programaticamente e renderizadas para inspeção visual; sem clipping na amostra sintética.
- Verificação estática: `python -m compileall -q sgi scripts tests`.
- Diagnóstico local sem telemetria.

## Não testado e NÃO garantido

- Instalação, execução e performance em Windows real do consultor.
- E2E visual Playwright com navegador instalado; não há binário de Chromium neste ambiente.
- Conexão a uma IA local/nuvem real, quotas, tokens, prompts hostis avançados ou compatibilidade com todos os provedores.
- Antivírus/sandbox de arquivos, extração de todos os formatos malformados, PDFs de 1000 páginas e concorrência avançada.
- OCR de PDFs escaneados, análise de layout complexa, normas ISO licenciadas, regras jurídicas de NR e auditorias reais.
- Autenticidade/validade jurídica de documentos, assinatura digital e homologação por consultor/SST habilitado.
- Migrações completas via Alembic e rollback transacional de versões futuras; neste release a migração 0.1→0.2 é aditiva e testada.
- Empacotamento como executável Windows sem Python, assinatura e atualizações automáticas.

## Decisão de arquitetura

Não foram instalados n8n, OpenBot, Nod, Docling, Docker ou agentes terceirizados como dependência obrigatória. Sua seleção precisa decorrer de um fluxo que justifique recursos, permissões e manutenção. O motor de tarefas atual é determinístico e auditável, não um agente inteligente autônomo. O cliente continua responsável pela verificação profissional.
