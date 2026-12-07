# Critérios de fechamento profissional (N4) — Portal SGI

**Status em 07/12/2026: NÃO HOMOLOGADO.** Este documento é uma trilha de aceite mensurável, não um certificado. Priorizar capacidades que atendam aos cinco áudios do freelance; vídeo narrado/TTS permanece opcional e fora do escopo.

## Caminho crítico para distribuir Windows com segurança

| Etapa | Entrada/requisito | Execução necessária | Evidência para encerrar |
|---|---|---|---|
| Publicador de código | Identidade do titular e certificado CA confiável com chave privada sob seu controle | Assinar EXE payload e NSIS, com timestamp, após gerar os binários do **mesmo commit testado**; nunca criar atalho para executar código não confiável | Validação Authenticode, hash SHA-256, cadeia confiável, identidade e timestamp |
| Build reproduzível | Python 3.12, constraints, SBOM, PyInstaller, NSIS | Executar build, inventário, manifesto de integridade, ZIP portátil; testar idempotência do desempacotamento | Pipeline final com hash de todos os arquivos e resultado assinado |
| Execução em Windows destino | PC x64 limpo e autorizado, segurança ativa | Instalar, abrir, cadastrar cliente, criar trabalho, editar e exportar documentos; reiniciar; testar OCR offline, backup/restauração, atualização e desinstalação | Screenshots, log de resultado, versões, backup restaurável e nenhum bloqueio de execução |
| Sem alterações silenciosas | Usuária e dados originais | Antes de atualizar, salvar/restaurar e verificar permanência de `%USERPROFILE%\.portal_sgi`; nunca remover dados no uninstall | Comparação de IDs, contagens, SHA dos documentos e histórico de eventos |

O instalador e o ZIP **2.3.0 existentes são candidatos não assinados e não homologados**, compilados antes do gate adicional da Fase 26. Não os anunciar como o release final.

## Aceite funcional na consultora

| Domínio | Fluxo real a executar | Bloqueio de aceite |
|---|---|---|
| Empresa/unidade | Três organizações autorizadas de setores distintos, escopos independentes, operações declaradas, mudanças de resposta com revisão e documentos vigentes | Vazamento entre clientes, estado de memória não verificado usado como fato, perda de backup |
| Qualidade/ISO (17) | Processo e fontes reais, mapeamento, auditoria, ação, indicadores, FMEA/5W2H, editoria | Norma licenciada copiada sem direito; afirmação automática de certificação |
| SST/NR (18) | Investigação do trabalho concreto, matriz de NRs candidatas, evidências e relatório revisado pelo profissional habilitado | Enquadramento por CNAE sem condições de campo; conclusões sem RT |
| GED/OCR/BI (19) | PDF digital/digitalizado, DOCX, XLSX com fórmulas/denominadores, PPTX, fontes duplicadas/alteradas, formatos e tamanhos reais do cliente | OCR não legível marcado como prova; fórmulas sem amostra de validação |
| Capacitação (20A) | Programa com público, objetivo, fontes autorizadas, duração, apostila, slides, atividades, questões e gabarito; piloto com instrutor | Duração fictícia, zero questões, profundidade insuficiente, dados indispensáveis ausentes |
| Quatro agentes (21/22) | Um pedido natural que combine todas as áreas, com correções e reprocessamento incremental via GUI Windows | Resultados incompletos, arquivo vazio, plano sem justificativa ou etapa não executada |
| Confirmação humana | Consultora confirma material e vincula revisão, arquivo final, escopo, responsável e data; contratante registra aceitação | `goal_met` ou simples clique técnico usados como aprovação comercial |

**Funcionalidade de produto ainda necessária para o último item:** implementar uma trilha explícita de signoff comercial/cliente separada do `delivery_acceptance`, amarrada a hash dos artefatos, revisão das fontes, identidade de quem aprovou e escopo empresa/unidade. Alteração posterior invalida o aceite. O pré-aceite não deve se autoelevar: `commercially_approved=False` permanece correto até essa implementação e uso voluntário.

## Módulos extensíveis e IA externa

| Missão | Falta material | Contrato de validação |
|---|---|---|
| 13A Multicloud/multimodal | Conta gratuita autorizada e modelo real, política comercial, cotas e privacidade | Medir latência, quota, custo efetivo, erros e fallback; testar negação de egress para documento privado |
| 13B Discovery Lab/MCP | Sandbox real para ferramentas terceirizadas e MCP externo autenticado | Permissões por ferramenta e empresa, timeout, egress allowlist, auditoria, rollback, prompt injection adversarial |
| 14 Workers | Execução em serviço remoto autorizado | TLS/mTLS ou credenciais de curta vida, isolamento, lease/idempotência, cancelamento, retry, integridade de resultados |
| 15 Fontes | Corpo de documentos autorizados e revisão independente | Página/edição/documento versionado, citação auditável, obsolescência invalida entrega |
| 16A/B Editorial/Visual | Avaliação profissional de legibilidade e consistência | Rubrica por formato, captura em aplicações reais, fontes/imagens licenciadas, acessibilidade |
| 23 Distribuição | Assinatura e instalação na máquina destino | N4 somente depois de smoke de EXE e uso no Windows com proteções ativas |

Para segurança agentic: não confiar em instruções encontradas em documentos, páginas web ou resultados de ferramentas; validar escopos e usar privilégio mínimo. A aprovação da consultora não deve conceder privilégios automaticamente ao agente.

## Registro de evidências

- Código-fonte e testes: branch e PR da Fase 26, no GitHub.
- Logs sintéticos somente locais em `.qa_tmp/`; não sincronizar bases reais para GitHub.
- Fase 25: `docs/evolucao/FASE_25/IMPLEMENTACAO_FUNCIONAMENTO_PENDENCIAS.md`.
- Fase 26: `docs/evolucao/FASE_26/REVISAO_EXECUCAO.md`.
- Matriz de 14 missões: `MATRIZ_AUDITORIA.md`.

**Regra de encerramento:** N2 + N3 sintético não equivale a N4; somente evidência de instalação, operação com fontes autorizadas, revisão profissional e aceite de contratante permite declarar a entrega comercial concluída.

## Assinatura sem compra imediata de certificado — alternativas verificadas

A documentação oficial da Microsoft de 2026 ([opções de assinatura](https://learn.microsoft.com/windows/apps/package-and-deploy/code-signing-options)) confirma duas possibilidades: **SignPath Foundation** fornece assinatura grátis apenas a projetos de código aberto elegíveis, e **pacotes MSIX aceitos na Microsoft Store** são assinados gratuitamente pela própria Store. Essas condições NÃO tornam o atual EXE/NSIS assinado nem garantem conta de publicação gratuita.

- **SignPath Foundation**: verificar os [termos oficiais](https://signpath.org/terms) antes de solicitar. Exige licença open source reconhecida pela OSI para todos os componentes aplicáveis, sem dual licensing comercial, e avaliação externa. O repositório **não possui arquivo de licença open source no diretório raiz neste commit**; não adotar uma licença unilateralmente: titular/contratante deve decidir titularidade, sublicenciamento e estratégia comercial.
- **Microsoft Store/MSIX**: caso a titular aceite esse modelo de distribuição, projetar e testar empacotamento MSIX, permissões da aplicação, ciclo de publicação e requisitos da Store. A assinatura da Store é gratuita *após aceitação*, mas conta de desenvolvedor e distribuição obedecem às regras da loja.
- **Software fechado distribuído por EXE/NSIS**: utilizar certificado CA confiável do titular ou serviço de assinatura aceito, com custos e elegibilidade verificados. Autossignatura local e hash de ZIP não substituem confiança pública do Windows.

Nenhuma dessas rotas deve ser apresentada como concluída sem certificado válido e teste real no Windows de destino, nem deve ser imposta sem decisão do titular.
