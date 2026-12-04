# Segurança e Limitações — Portal SGI v2.0.0

## Garantias de Segurança e Privacidade Verificadas

1. **Execução 100% local por padrão (sem servidor web obrigatório):** A aplicação principal funciona como desktop Windows nativo (`PySide6` + SQLite FTS5), mantendo empresas, documentos e bancos isolados no computador da usuária, sem exigir login por navegador ou envio contínuo para terceiros.
2. **Isolamento estrito entre empresas e estabelecimentos:** Todas as consultas, importações, buscas (`Ctrl+K`) e trabalhos respeitam `company_id` e `scope_id` (`estabelecimento` / `unidade`), validado em bateria cega contra vazamento entre filiais e entre organizações distintas.
3. **Bloqueio de envio externo para arquivos `[local]`:** Documentos marcados como locais/privados impedem acionamento de provedores de IA em nuvem (`Nuvem bloqueada: há documentos locais/privados selecionados.`).
4. **Proteção LGPD e neutralização contra injeções:**
   - Mascaramento contextual de dados pessoais (CPF e e-mail) via `lgpd_contextual_nlp_execute`.
   - Conteúdos importados com instruções maliciosas (*prompt injection*) permanecem inertes como dados auditáveis.
   - Exportações para Excel neutralizam células iniciadas por `=`, `+`, `-`, `@` com prefixo seguro (`safe_excel_value`).
   - Restauração de backups ZIP rejeita entradas com travessia de diretório (*Zip Slip*) e backups nunca empacotam `.env` ou chaves de API.
5. **Governança e revisão humana obrigatória:** Nenhum documento normativo, plano 5W2H/8D, matriz de NR ou material de curso é incorporado automaticamente como oficial sem revisão e confirmação da profissional responsável.

---

## Varredura Real de Vulnerabilidades (SBOM / OSV)

Consulta executada em `02/12/2026` na API pública OSV (`https://api.osv.dev/v1/querybatch`) sobre todos os **64 componentes PyPI** do arquivo [`sbom-portal-sgi-2.0.0.cdx.json`](exemplos_entrega_2.0.0/sbom-portal-sgi-2.0.0.cdx.json):

- **62 pacotes sem avisos** no OSV na data da consulta.
- **`pillow 12.3.0` (`62` avisos no OSV, ex.: `GHSA-22hg-r758-rrw9` / `CVE-2026-112390`, severidade `HIGH`):** envolve leitura de formatos de imagem/TIFF especiais. *Mitigação:* abrir somente arquivos recebidos de fontes corporativas confiáveis e planejar atualização de `pillow` no próximo pacote de manutenção.
- **`pip 25.0.1` (`12` avisos no OSV, ex.: `GHSA-4xh5-x5gv-qwph` / `CVE-2025-8869`, severidade `MODERATE`):** presente no inventário do ambiente de empacotamento; não é executado pela usuária final dentro do aplicativo desktop empacotado.

---

## Limitações Conhecidas e Condições Operacionais

1. **Dependência de texto licenciado para normas privadas (ABNT/ISO):** O sistema estrutura critérios e metadados compatíveis com `ISO 9001`, `ISO 14001`, `ISO 45001` e `ISO/IEC 80079-34`, porém **não distribui textos normativos protegidos por copyright**. Para critérios literais de normas privadas (especialmente `80079-34`), é necessário importar o texto autorizado da licença do cliente/consultoria.
2. **IA local em máquinas sem GPU dedicada (`CPU-only`):** Modelos locais como `qwen3.5:4b` e `qwen3:4b` via Ollama funcionam normalmente em CPU (observado `3,21 s` e `9,01 s` com `"think": false` e resposta curta), mas respostas extensas em modo sem GPU são naturalmente mais lentas que em GPU ou nuvem. Sem `"think": false`, modelos de raciocínio podem atingir timeout em carregamento frio de 90 s.
3. **Vídeos finais e materiais gráficos publicitários (Áudio 4):** O sistema gera a estrutura didática, apostila PDF, slides PPTX com notas de locução e roteiro; não realiza renderização automática de vídeo MP4 narrado nem peças publicitárias externas.
4. **Limitação visual pontual em gráfico de apostila longa (`v2.0.0`):** Em apostilas com 8 ou mais módulos simultâneos no gráfico horizontal da capa interna, os rótulos curtos do eixo X (`M1: ...` a `M8: ...`) podem ficar muito próximos uns dos outros (sem afetar páginas internas ou legibilidade do conteúdo).
5. **Responsabilidade técnica e parecer legal:** O Portal SGI apoia o diagnóstico, a organização e a redação técnica; ele não substitui auditoria certificadora oficial, laudos assinados de insalubridade/periculosidade ou parecer jurídico formal.


## Adendo de seguranca - Missao 13B

Descoberta nao instala nem autoriza codigo. Skills de desenvolvimento permanecem dados instrucionais separados; candidatas externas nao passam a executar pela interface. Benchmark no processo nao equivale a sandbox de sistema operacional. Hash de metadados nao equivale a assinatura de codigo. MCP experimental restringe HTTP loopback, schemas e dados sinteticos; sem autenticacao externa ou acesso a acervo real. Registro tem lock no processo; revisao independente e isolamento de terceiros pendentes. Guia e evidencias em docs/evolucao/FASE_13B/.

## Adendo de seguranca - Missao 14 (04/12/2026)

O worker de renderizacao recebe apenas uma copia autorizada do PDF em pasta de staging por empresa, envelope JSON assinado com HMAC-SHA256 e o checksum do arquivo. Nunca recebe o banco, o acervo privado, credenciais ou documentos marcados como locais; documento privado e recusado antes da copia. A entrada e reverificada no worker e a saida e conferida de novo pelo Portal antes da conclusao. Tarefas vivem na mesma base SQLite do trabalho, com lease, retry limitado (3), TTL e purga; o app abre e opera sem o worker e sem rede, caindo para execucao local. Riscos residuais: cancelamento e cooperativo; residuo de uma pagina em renderizacao depende do TTL; o worker local confia no sistema de arquivos e no segredo HMAC do proprio PC; nao ha atestacao remota nem worker remoto homologado. Evidencias em docs/evolucao/FASE_14/.
