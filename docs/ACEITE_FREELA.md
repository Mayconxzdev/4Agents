# Aceite do freela — Portal SGI Professional 2.3

Data do acordo de escopo: **06/12/2026**. Este documento separa o produto contratado das iniciativas tecnológicas opcionais da pesquisa das 14 missões.

## Entrega contratada

Aplicativo **Windows** utilizável por consultora de qualidade, segurança e capacitação, com experiência simples e quatro áreas integradas:

1. **Qualidade, ISO e consultoria**: diagnóstico por empresa e unidade, processos, riscos, plano de implantação, auditorias, não conformidades, indicadores e ferramentas de melhoria, com fonte e revisão.
2. **SST/NRs**: investigação contextualizada da atividade, matriz de aplicabilidade e evidências, inventário e planos de ação editáveis, apontando itens que exigem inspeção/RT.
3. **GED/documentos/OCR/dados**: importar, organizar, pesquisar, ler digitalização, extrair tabelas, analisar planilhas, gerar formulários, indicadores e exportações reutilizáveis.
4. **Capacitação**: cursos e treinamentos com planos de aula, apostilas, **apresentações editáveis**, exercícios, avaliações, gabaritos e material de apoio, com conteúdo consistente e referências.
5. **Coordenador autônomo**: receber pedido em linguagem natural, recuperar contexto de empresa/unidade, escolher agentes/capacidades, executar, permitir revisão e exportar arquivos. Evitar serviços pagos obrigatórios e não enviar dados confidenciais para endpoints gratuitos sem autorização explícita.
6. **Instalador ou distribuição Windows funcional**: funcionar em máquina não preparada, com fluxo de primeiro uso, atualização, suporte de backup/restauração, dados preservados, manual e versão rastreável.

**Exclusão expressa:** produção de **vídeo narrado** e síntese de voz **NÃO fazem parte do freela**. Missão 20B continua no histórico de P&D, mas **não é critério de aceite** nem deve introduzir instalação, custo, modelo ou configuração obrigatórios. Recursos extras ficam ocultos por padrão em *configurações avançadas* e não bloqueiam o uso profissional.

## Definição operacional de pronto

- Entrada: ao menos três empresas de perfis distintos, com documentos e casos de referência autorizados; nunca tratar testes sintéticos como laudos ou conformidade.
- Jornadas: a cliente realiza, pela interface real, um trabalho completo em cada agente e uma solicitação multidisciplinar. O processo tem etapas, histórico e revisões compreensíveis.
- Resultados: abrir PDFs, documentos editáveis, XLSX, PPTX e formulários; conferir profundidade, precisão de cálculos, fontes, hierarquia editorial e ausência de conteúdo inventado.
- NRs e ISO: citar fontes autorizadas, versão e limites; decisões que exigem medições, responsabilidade técnica ou licença normativa ficam marcadas para validação.
- Sistema: instalação Windows limpa, atualização, recuperação de backup, isolamento entre empresas, pesquisa, OCR, falha de rede, cotas esgotadas e operação local de base.
- Usabilidade: sem seleção manual de modelos/skills, sem dependência de vídeo narrado, sem diálogos técnicos para tarefas comuns.
- Segurança: dados e credenciais protegidos; nenhum caminho de cobrança não autorizada; dependências e licenças revisadas; arquivos de teste excluídos do pacote final.
- Entrega: repositório em commit identificado, changelog, instalador/alternativa portátil com hashes, SBOM, manual e relatório de testes reproduzíveis.

## Evidências na data de atualização

| Componente | Evidência disponível | Aceite comercial |
|---|---|---|
| Motor de back-end e testes | Versão 2.3: **641 testes aprovados**, 1 ignorado, 2 avisos de depreciação, zero falhas; regressão integral Windows (com triagem, backup e pré-aceite) | **Ainda não — falta validação profissional** |
| 20 empresas sintéticas e OCR | **20/20 execuções técnicas**, mas só **15 em revisão profissional sem bloqueio** e **5 bloqueadas** por curso insuficiente/dados pendentes. Nenhum caso foi aprovado comercialmente | **Ainda não — N4 exige empresas reais autorizadas** |
| Interface Windows | **9/9 telas**, entrevista com resposta persistida pela GUI, pré-aceite de quatro agentes com dois bloqueios claros e ZIP de 43 artefatos; sem envio externo de dados privados | **Ainda não — falta cliente real** |
| Pacote PyInstaller + NSIS | **2.3.0 compilado**: NSIS 102.572.403 bytes, portátil 144.425.581 bytes; **645/645 hashes validados**. Windows **cancelou a instalação e a execução portátil**; sem assinatura confiável, dados de teste preservados | **Ainda não — execução/instalação pendentes** |
| Vídeo narrado | Recurso complementar opcional; ensaio técnico de demonstração | **Fora do escopo** |
| Provedores externos e worker remoto | Contratos e ensaios locais; sem uso real autorizado, sem comprovação de nuvem gratuita suficiente | **Opcional, não prometer como ativo** |

O registro de aceite deve ser da cliente após um ensaio assistido. Não atribuir nível N4 à avaliação automatizada.

## Pendências que são de decisão/conta, não de código

- Contas e chaves pessoais de plataformas de IA gratuitas; limites de cotas atuais e autorizações.
- Textos de normas ISO/ABNT protegidas por licença.
- Documentos internos reais ou dados pessoais da consultora sem consentimento.
- Hospedagem realmente remota/contas gratuitas para processamento especializado.
- Assinatura de código confiável antes da distribuição: no Windows SERVIDOR, os dois executáveis sem assinatura foram **bloqueados antes da abertura**. Exige identidade do publicador, certificado CA e testes de instalação/executável assinado, sem desligar controles de segurança.
- Revisão e assinatura por profissional habilitada quando o conteúdo exigiu isso.

**Regra de priorização:** não aumentar escopo ou complexidade para ativar complementos opcionais antes de concluir jornadas essenciais e testar a instalação básica.
