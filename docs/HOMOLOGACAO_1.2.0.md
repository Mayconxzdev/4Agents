# Portal SGI 1.2.0

## O que foi entregue neste incremento

- A tela Novo trabalho oferece operação simbólica, processamento local com OCR opcional, IA local e IA externa com consentimento. As opções de modelo dependem do ambiente. O padrão usa processamento local sem geração.
- A fila guarda o objetivo estruturado, a empresa, as revisões e hashes dos anexos, o modo de execução e as etapas. O executor confere o registro antes de processar. Trabalhos antigos continuam com o formato em que foram salvos.
- Formulários, mapeamento, procedimentos e 5W2H podem ser compostos a partir de insumos estruturados. Para cursos, a composição preserva conteúdo, tempos e atividades fornecidos no plano didático autorizado. A fila registra insumos ausentes, mantém entregas independentes e evita exportar conteúdo inexistente como material concluído.
- O gerador de formulários organiza referências inequívocas antes dos campos dependentes. A validação rejeita referências e condições inválidas. No DOCX, a condição menciona a pergunta que a controla.

## Ensaios executados

| Ensaio | Resultado observado |
|---|---|
| Baseline `f4c888c` | 158 testes passaram antes das alterações. |
| Regressão após integração | A suíte passou com 186 testes. Após o ajuste de largura da tela, a bateria focada em perfis, Qt e distribuição passou com 20 testes. |
| Pedido pela interface Qt em modo simbólico | Empresa didática de restauração. A fila produziu auditoria, triagem de NRs, BI, formulário e curso em um pedido. A planilha de teste somou 20. O teste verificou os materiais esperados e a integridade do ZIP. |
| Interface em janela compacta | A tela Novo trabalho foi inspecionada em 900 e 1.160 px após o ajuste e abriu sem rolagem horizontal no perfil simbólico. |
| Documento digitalizado | Na mesma imagem de teste, o perfil simbólico registrou zero páginas de OCR e de visão. O perfil especializado registrou uma página de OCR, zero de visão e recuperou o número de lote. |
| Formulário gerado por IA local | Ollama `qwen3.5:4b` gerou um formulário de três campos a partir de situação simulada. Após incorporação, a condição ativou o campo correspondente. O serviço rejeitou o campo obrigatório vazio e salvou as respostas válidas. O DOCX foi renderizado em uma página e inspecionado. |
| Curso composto em modo simbólico | O plano didático de teste forneceu duas horas, em módulos de 45 e 75 minutos. A fila produziu os arquivos e o cronograma preservou a duração informada. Foram inspecionadas as quatro páginas da apostila e os sete slides renderizados. |
| Regressões simbólicas Vesper e Vent Rio | Auditoria, triagem de NRs e indicadores concluídos em bases separadas, com os insumos simulados das rodadas anteriores. Foram conferidas as seis medições mensais e os arquivos no pacote resultante. |
| Retomada da Vent Rio | Em uma cópia da base interrompida, o Ollama `qwen3.5:4b` produziu um formulário de 13 campos que passou pela validação de esquema. A fila avançou de 12 para 13 de 15 etapas. A primeira versão do curso gerou duas unidades e foi bloqueada na revisão. O ensaio foi pausado durante a tentativa de correção, com os checkpoints preservados. O procedimento sinalizado na rodada original ainda exige correção técnica. |
| Ambiente de compilação | A consulta ao OSV devolveu zero ocorrências para as 60 versões Python consultadas no momento do ensaio. O resultado cobre somente as entradas da consulta. |
| Recuperação | O backup do pedido simbólico foi restaurado em outra pasta. Foram preservados o objetivo, os dois anexos referenciados, oito etapas e os respectivos estados. A base restaurada exportou um novo pacote. |
| Distribuição Windows x64 | Variante Inno Setup com identidade e pasta temporárias. Os 635 arquivos do aplicativo instalado coincidiram com o inventário da distribuição. O executável abriu, a tela inicial foi capturada e a desinstalação preservou o banco de teste. O percurso integrado foi testado na interface Qt executada a partir do código. |

Os exemplos usaram dados simulados e foram executados em bases separadas. Foram reabertos 71 arquivos DOCX, XLSX, PDF e PPTX nos quatro pacotes de evidência. O pedido integrado, a apostila, a apresentação, o formulário e o relatório de OCR estão em `ENTREGA/Homologacao-1.2.0`.

O ensaio de apresentação usou conversão independente com LibreOffice. O CycloneDX Python produziu o mesmo SBOM em duas execuções do ambiente de compilação. O inventário de arquivos complementa o SBOM com nomes, tamanhos e hashes do conteúdo empacotado. O instalador 1.2.0 está sem assinatura Authenticode. [Parâmetros do LibreOffice](https://help.libreoffice.org/latest/en-US/text/shared/guide/start_parameters.html) · [CycloneDX Python](https://github.com/CycloneDX/cyclonedx-python/blob/main/docs/usage.rst) · [API OSV](https://google.github.io/osv.dev/post-v1-querybatch/)

## O que ainda precisa de comprovação

- Registro de capacidades com qualificação e troca de implementações, grafo de evidências por afirmação, isolamento por unidade e invalidação seletiva após revisão.
- Retomada isolada de resultado pendente com novo insumo, análise completa do impacto nas etapas dependentes e atualização normativa temporal dos pacotes.
- Cobertura dos métodos profissionais restantes, autoria extensa para tema novo, validação pedagógica por instrutor e aplicação de um curso de oito horas.
- Instalação em um Windows limpo de entrada, requisitos mínimos medidos, atualização e reversão verificadas no computador da cliente, assinatura do instalador e homologação comercial.
- Uso autenticado de IA externa no fluxo nativo com credencial autorizada, documentos reais da cliente e confirmação dos cinco áudios originais. A matriz do plano identifica os requisitos recuperados.

[Plano de evolução e critérios de aceite](PLANO_ECOSSISTEMA_SGI.md)
