# Portal SGI Professional 2.1 — Notas da Entrega Técnica

**Data-base:** 06/12/2026 · **Status:** entrega técnica candidata; aceite profissional N4 pendente.

## Escopo do freela

Atende às quatro áreas integradas: gestão da qualidade/ISO, SST/NRs, documentos/OCR/indicadores e cursos com apostilas, slides e avaliações. Interface Windows com empresas/estabelecimentos, solicitação natural, revisão e exportações. **Vídeos narrados não foram contratados.** O complemento audiovisual continua desacoplado, sem requisitos obrigatórios de instalação/aceite.

## Atualizações verificadas

- Motor local e testes: 577 testes aprovados, 1 ignorado, zero falhas antes das alterações finais de empacotamento; reexecutar regressão no HEAD final.
- Bateria de 20 empresas fictícias: 46/46 testes aprovados incluindo OCR Tesseract com idiomas português/inglês; N2 de integração, não N4.
- Ajustes de interface Windows, estados vazios, navegação, acessibilidade e captura de tela; configurações técnicas avançadas recolhidas.
- Exportação de curso: plano de aula, apostila, PPTX editável, atividades, avaliações, gabarito, cronograma e materiais complementares; sem geração de MP4 por padrão.
- Política de custo/privacidade e roteamento gratuito em testes. Provedores cloud reais dependem de chave/conta autorizada, quota vigente e consentimento; não prometer IA externa ilimitada.
- Instalação local sem Docker/Office/Python da cliente; compilação via PyInstaller e NSIS, ambos com possibilidade de uso comercial conforme respectivas condições.
- Distribuição alternativa portátil ZIP sem instalador, para ambientes em que a instalação de executáveis não assinados seja bloqueada.
- Dependências fixadas no ambiente de release limpo, com Pillow 13.0.0, sem pip do ambiente de desenvolvimento. Auditoria independente de 54 dependências sem vulnerabilidades conhecidas no momento da consulta.
- Inventário de integridade SHA-256 cobre também SBOM, avisos e licenças de terceiros, inclusive GPL/LGPL.

## Limites e pendências reais

- **Instalador NSIS**: o Windows do PC de desenvolvimento cancelou a execução de teste antes de instalar. Não declarar instalação limpa aprovada; a distribuição portátil é rota alternativa, a homologar após extração.
- **Assinatura digital de código**: ausente; isso pode gerar alertas ou bloqueios de segurança. Não recomendar desativá-los.
- **Guias e licenças**: Qt for Python LGPLv3/GPLv3 demanda obrigações de redistribuição; a avaliação jurídica de conformidade final fica pendente, embora os avisos e textos GPL/LGPL acompanhem o pacote.
- **N3 comercial**: empresas inéditas foram sintéticas; casos de consultoria e NRs com documentos públicos/autorizados e revisão da contratante ainda necessários.
- **N4**: responsabilidade técnica, avaliação pedagógica aprofundada e aceite formal da cliente não podem ser automatizados.
- **Infraestrutura remota**: workers locais estão testados; não há comprovação de hospedagem realmente remota e gratuita sem credenciais autorizadas.
- **Normas ABNT/ISO**: conteúdos licenciados não acompanham a instalação sem autorização.

## Arquivos

`ENTREGA/Portal_SGI_Setup_2.1.0_Windows_x64.exe`: instalador sem assinatura digital.
`ENTREGA/Portal_SGI_2.1.0_Portatil_Windows_x64.zip`: alternativa sem instalação.
`ENTREGA/*_manifest.json`: hash SHA-256, tamanho e condição dos testes.
`ENTREGA/Distribuicao-2.1.0/`: CycloneDX SBOM e licença de terceiros.

Os nomes indicam os artefatos esperados do pipeline; o manifesto local deve confirmar sua criação.

## Revisão e rastreabilidade

[Escopo e aceite](ACEITE_FREELA.md) · [Manual](MANUAL_DA_PROFISSIONAL.md) · [Primeiro uso](GUIA_PRIMEIRA_UTILIZACAO.md) · [Matriz N1–N4](../MATRIZ_AUDITORIA.md) · [Relatório da rodada](evolucao/FASE_23/RELATORIO_EXECUCAO_2026-12-06.md).

**Não marcar o freela como aceito até a cliente testar a entrega e registrar a aprovação.**


## Consolidação de versão e artefatos — 06/12/2026

- **Suíte integral final (código corrigido)**: `579 passed, 1 skipped, 2 warnings, 0 failures`, arquivo `.qa_tmp/freela-regressao-final-verde.log`; há também teste posterior isolado de bloqueio pedagógico por carga horária `1 passed`. Não somar baterias sem deduplicação.
- **NSIS 2.1.0 sem assinatura digital comercial**: `ENTREGA/Portal_SGI_Setup_2.1.0_Windows_x64.exe`, **102.530.513 bytes**, SHA-256 `55A864E9DF34A9A165B114D0AE388CE30ADEF14EC2A0093888EE01CBA267684A`. **Compilou**, mas Windows **cancelou** tentativa de instalação QA; NÃO homologado no computador de destino.
- **ZIP portátil 2.1.0**: `ENTREGA/Portal_SGI_2.1.0_Portatil_Windows_x64.zip`, **144.372.968 bytes**, SHA-256 `84CE8546A6780CF80975BFFC2A9CD807C2B8A167EBEF046FA701AD5B953CAC2A`. Verificação independente dos **645 hashes de arquivos** aprovou; **execução do ZIP após extração foi bloqueada pela proteção do Windows**, logo ainda não homologada.
- **Build isolado**: `PySide6/shiboken6==6.12.1`, módulo Qt Virtual Keyboard **ausente**; LGPL/GPL e avisos incluídos no payload; `Pillow==13.0.0`; auditoria de 54 bibliotecas em ambiente limpo sem vulnerabilidades conhecidas na consulta. A conformidade de todos os módulos Qt precisa de conferência jurídica antes de distribuição comercial.
- **Desinstalação**: substituído `RMDir /r "$INSTDIR"` por lista de remoção de arquivos realmente instalados + remoção não recursiva de diretórios vazios. Compilador NSIS validou o script; teste de desinstalação após instalação não ocorreu porque Windows cancelou o instalador.
- **Prova funcional**: 8 telas da GUI abertas e fotografadas, quatro áreas processadas a partir do botão da janela, ZIPs íntegros e arquivos reais. A entrada de empresa/POP foi preparada programaticamente no Service e a exportação foi acionada via Service; N3 sintético **parcial** e N4 comercial pendente.
- **Curso de 2h com fonte curta**: corrigido reconhecimento de "duas horas"; produz rascunho de 0,5 h, mas agora explicitamente `goal_met=False` + `course_extra_sources`, não aprovação enganosa. Apostila/slide sintéticos foram abertos e revisados; o curso ainda não tem profundidade para 2h.
- **Escopo**: vídeo narrado é **fora do freela**; qualquer complemento é separado, oculto no avançado e sem TTS cloud (rota fail-closed).
