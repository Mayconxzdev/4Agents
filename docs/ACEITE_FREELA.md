# Aceite do freela — Portal SGI Professional 2.1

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
| Motor de back-end e testes | 577 testes aprovados, 1 ignorado, 0 falhas com Pillow 13.0.0, em Windows | **Ainda não** |
| 20 empresas sintéticas e OCR | 46/46 testes aprovados via Service, Tesseract pt/eng | **Ainda não** |
| Interface Windows | 8/8 telas abertas; 4/4 percursos sintéticos GUI→processamento→ZIP, com cadastro/importação preparados via Service | **Ainda não — falta usuário real** |
| Pacote PyInstaller + NSIS | Build 2.1.0, hash e SBOM; instalador bloqueado no teste por cancelamento no Windows | **Ainda não** |
| Vídeo narrado | Recurso complementar opcional; ensaio técnico de demonstração | **Fora do escopo** |
| Provedores externos e worker remoto | Contratos e ensaios locais; sem uso real autorizado, sem comprovação de nuvem gratuita suficiente | **Opcional, não prometer como ativo** |

O registro de aceite deve ser da cliente após um ensaio assistido. Não atribuir nível N4 à avaliação automatizada.

## Pendências que são de decisão/conta, não de código

- Contas e chaves pessoais de plataformas de IA gratuitas; limites de cotas atuais e autorizações.
- Textos de normas ISO/ABNT protegidas por licença.
- Documentos internos reais ou dados pessoais da consultora sem consentimento.
- Hospedagem realmente remota/contas gratuitas para processamento especializado.
- Assinatura comercial de código, se for exigida pelo cliente; alternativas sem certificado têm avisos do Windows.
- Revisão e assinatura por profissional habilitada quando o conteúdo exigiu isso.

**Regra de priorização:** não aumentar escopo ou complexidade para ativar complementos opcionais antes de concluir jornadas essenciais e testar a instalação básica.
