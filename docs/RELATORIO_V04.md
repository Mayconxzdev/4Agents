# Relatório técnico — Portal SGI v0.4

## Entrega e escopo

Evolução aditiva da versão 0.3. O foco é transformar registros e exportações em trabalhos executáveis. Mantivemos FastAPI/SQLite, utilizando executor próprio com esquemas Pydantic e HTTP compatível com OpenAI, sem introduzir infraestrutura de múltiplos agentes, n8n, MCP ou bancos externos obrigatórios. O trabalho é executado por ferramentas especializadas, não por múltiplos modelos conversando.

| Área | Implementação | Limite |
|---|---|---|
| Trabalhos | Plano tipado, 12 ferramentas, confirmação, fila local, cursor e retomada, cancelamento, pausa após interrupção | Processo local único; não equivale a orquestração distribuída; reexecução de chamada externa incerta exige confirmação |
| Documentos | Índice ampliado, OCR Tesseract/Poppler em português, localizadores, revisão, hash, buscas | Upload 15 MB; índice ampliado até 500 páginas, 12 mil trechos, 4 milhões de caracteres, 20 mil linhas e 30 páginas OCR por execução; não há interpretação completa de layout complexo ou busca vetorial |
| ISO | Critérios próprios/autorizados, edição, matriz, rascunhos com fontes, revisão humana, auditoria vinculada | Não fornece texto integral ISO nem avaliação normativa completa; licenciamento e validação do especialista indispensáveis |
| NRs | Catálogo de triagem de 36 NRs e perguntas de investigação | Não constitui motor legal completo de aplicabilidade, exceções ou documentos obrigatórios; verificação especializada necessária |
| Dados | CSV/XLSX com mapeamento explícito, soma, média, contagem, percentual ponderado; até 50 mil linhas | Não faz junções arbitrárias, detecção automática universal de esquema ou BI avançado |
| Formulários | Campos condicionais e evidência documental, validação, CSV protegido contra fórmulas | Não integra automaticamente todas as respostas a indicadores; não possui editor visual avançado |
| Cursos | Geração estruturada via modelo configurado, rascunhos, revisão, sete opções de exportação | Qualidade pedagógica/visual em casos reais ainda precisa de revisão; não produz voz/vídeo |
| IA | Provedores compatíveis, seleção autorizada, fallback restrito, validação de esquemas e citações, cofre Windows opcional | Não há teste com modelo real/credenciais; recuperação lexical com até 30 trechos selecionados, não corpus ilimitado; não garante gratuidade |
| Pesquisa | Captura de fontes MTE pré-cadastradas, hash e data, reutilização autorizada | Não é pesquisa web genérica nem navegador autônomo; rede indisponível no ambiente de execução |

## Evidências e limites da homologação

A suíte anterior tinha 40 casos. A nova suíte verifica, entre outros pontos, OCR real em PDF sintético em português, PDF extenso, mapeamento XLSX, razão ponderada, rejeição de dados inválidos, isolamento entre empresas, persistência e reinicialização, plano e ferramentas, exportações de curso, revisão de versão, fontes inválidas, configuração de provedores e fallback, formulários condicionais. A geração por IA e captura de fontes são exercitadas por respostas HTTP controladas. Não confundir sucesso nesses contratos com qualidade de inferência ao vivo.

O navegador Chromium bloqueou o endereço loopback com `ERR_BLOCKED_BY_ADMINISTRATOR`, mesmo com servidor iniciado. Não houve homologação por cliques em navegador real. O acesso de rede da execução não permitiu obter fontes externas ao vivo. A instalação Windows, desempenho no notebook do consultor e cofre Windows não foram testados nativamente. Não houve avaliação normativa por especialista nem aceite do cliente. Os cinco áudios originais não foram recuperados integralmente.

## Fontes técnicas consultadas

- Ministério do Trabalho e Emprego: catálogo oficial de NRs vigentes — https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/comissao-tripartite-partitaria-permanente/normas-regulamentadora/normas-regulamentadoras-vigentes
- ISO: direitos autorais e restrições ao uso de conteúdo em IA — https://www.iso.org/copyright.html
- Tesseract: documentação — https://tesseract-ocr.github.io/tessdoc/
- OWASP: segurança de aplicações agênticas — https://genai.owasp.org/
- Keyring: documentação de armazenamento de credenciais — https://keyring.readthedocs.io/

Fontes técnicas não significam integração integral, autorização de reprodução ou validação jurídica.

## Resultado de execução

- 63/63 testes aprovados no diretório de desenvolvimento (49,04 s, Python 3.13/Linux).
- Migração verificada com banco criado pela aplicação v0.3 original: login, cadastro de empresa, documento e execução de novo trabalho foram preservados.
