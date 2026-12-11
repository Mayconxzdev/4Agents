# Homologação de encerramento do Portal SGI — 11/12/2026

**Veredito: NÃO PRONTO.** Foram corrigidos defeitos que impediam o trabalho ou poderiam induzir a conclusões erradas. Persistem lacunas de material instrucional e de distribuição Windows; o aceite da contratante não aconteceu.

## Evidências

- O trabalho de encerramento parte da `main` em `2eba1e1`; a tag v2.3.2 e seus binários anteriores permanecem inalterados. Os novos binários são candidatos de QA, não uma nova release comercial. Os artefatos de build anteriores foram movidos intactos para `.qa-final/pre-rebuild-artifacts-20261211/` e `.qa-final/pre-final-acceptance-rebuild-20261211/`; não foram apagados.
- O [laboratório](MATRIZ_CENARIOS.csv) executou 54 jornadas de backend em 18 perfis: 54 ZIPs íntegros e 54 reaberturas; 28 pré-aceites bloqueados, 26 encaminhados para revisão, zero aprovações comerciais. Os dados internos são sintéticos; as empresas reais servem apenas de referência pública de setor. A matriz distingue as rodadas. Seis perfis tiveram a verificação aprofundada no backend, não cadastro e uso completos pela interface. Os caminhos `.qa/` e `.qa-final/` no CSV são locais e não versionados; hashes e controles permanecem para auditoria, sem distribuir os ZIPs brutos de QA.
- A restauração em outra base confirmou documentos e evidências de 18 unidades e 54 trabalhos. Um reteste de reprocessamento atualizou somente plano 5W2H e síntese, mantendo diagnóstico, SIPOC e auditoria.
- As observações técnicas parciais da matriz não são a rubrica ponderada de aceite: dados 4/5 na conferência de somas de 18 casos; qualidade 3/5 na conferência de cobertura de 18 casos; SST 3/5 nos oito casos avaliados de matriz; dez cursos de laboratório tiveram estrutura 3/5, mas ficaram bloqueados. Os quatro cursos com material direcionado são analisados separadamente.
- O pedido integrado foi disparado na janela Windows a partir do código, sem modelos: 11 etapas e 24 arquivos profissionais. O Portal manteve a trava de pré-aceite por dados faltantes. O ZIP técnico continuou disponível.
- A regressão total final passou com **759 aprovados, 1 ignorado, 0 falhas, 2 avisos em 664,30 s**. Os avisos são depreciações em `httpx`/Starlette `TestClient` e no construtor `QDragEnterEvent` do teste, não falhas de runtime. O novo caso focal de UI também foi executado em Windows.
- A build Windows final terminou com PyInstaller 6.22.3; payload de 651 arquivos/364.752.311 bytes e 64 componentes no SBOM. O contrato do PYZ passou e a extração estática do CArchive confirmou os literais de localização em `native_main`, sem executar o programa. O NSIS (110.465.817 bytes) e o ZIP portátil (158.741.361 bytes) foram gerados e têm hashes no [registro de distribuição](RESULTADO_INSTALACAO.md). Ambos estão sem assinatura; o ZIP marca `tested=false`. Não houve instalação nem publicação de binário.
- Uma jornada nativa da taxa foi acionada pela interface PySide6 sobre CSV sintético, gerou dois períodos, rastreou as células e exportou um ZIP íntegro de seis arquivos. Veja [captura e relatório](evidencias/taxa-natural-gui/). O capturador nativo do ambiente recusou acesso ao monitor, por isso a imagem veio de `QWidget.grab()`; não equivale a uma sessão manual independente.

## Reprodução e ferramentas

Execute pytest no diretório tests com PORTAL_SGI_DATA, TEMP e TMP apontando para um diretório QA exclusivo. Para uso nativo, execute python -m scripts.homologar_gui_pedido_unico_4_agentes --out <pasta-QA-nova> com QT_QPA_PLATFORM=windows. Para a bateria, execute python -m scripts.homologar_encerramento_multissetorial --out <pasta-QA-nova>; para capacitação, veja o comando na avaliação documental. A bateria guarda saídas brutas somente na pasta de QA; o CSV sanitizado mantém identificadores relativos, controles e hashes.

O ensaio usou Windows Server 2025, build 26100, 28 processadores lógicos, cerca de 64 GiB de RAM, Python 3.12 e Qt já instalado no ambiente. Usaram-se bibliotecas Office, GitHub Actions, LibreOffice/Poppler, SQLite e a fila do produto, sem acrescentar dependência ao instalador. Tempos de backend e exportação, sujeitos à concorrência local: médias de 2,53 s em qualidade, 4,88 s em SST, 5,98 s em dados e 6,94 s em cursos. Isso não é benchmark de notebook simples, nem inclui startup do EXE, sessão longa, CPU/memória por etapa ou atualização no PC de destino.

## Resultados detalhados

- [Defeitos e correções](DEFEITOS_E_CORRECOES.md)
- [Avaliação documental e capacitação](AVALIACAO_DOCUMENTAL.md)
- [Interface](AVALIACAO_UX.md)
- [Verificação normativa](VALIDACAO_NORMATIVA.md)
- [Instalação e hashes](RESULTADO_INSTALACAO.md)
- [Aceite e lacunas](ACEITE_FINAL.md)
- [Skills de desenvolvimento fixadas](FERRAMENTAS_DE_DESENVOLVIMENTO.md)
