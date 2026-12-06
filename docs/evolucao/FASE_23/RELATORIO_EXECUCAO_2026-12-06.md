# Portal SGI Professional 2.1 — Execução e auditoria técnica independente (06/12/2026)

## Escopo

Relatório da rodada executada diretamente no PC Windows **SERVIDOR** em `C:\Users\Projeto3\Desktop\Gui`, preservando alterações locais pré-existentes e sem utilizar dados sigilosos de terceiros. Objetivo: corrigir problemas reais de distribuição, narração, testes e integração das 14 missões. **O nível N4 comercial não pode ser declarado sem aceitação profissional e casos reais autorizados.** Escopo comercial atualizado em 06/12: **vídeos narrados estão expressamente fora do freela**; sua presença como complemento opcional não constitui critério de aceite.

## Alterações efetivas

1. **Narração com fala real:** a antiga cadeia de fallback podia usar silêncio/tom de 440 Hz. Esses casos agora não são aceitos como narração completa. O módulo `sgi/tts_local.py` utiliza um modelo ONNX pt-BR Tiny Voca opcional em processo Python isolado e fallback de fala real eSpeak NG (instalado externamente, licença GPL). O fluxo SAPI Windows permanece opcional quando a sessão permite a voz.
2. **Verificador independente de idioma e roteiro:** `sgi/asr_local.py` faz transcrição offline de MP4 por faster-whisper, identifica idioma e compara o roteiro esperado. Falha fechada quando configurado e a gravação não é reconhecida. Não envia roteiros nem transcrições à nuvem e não grava texto confidencial nos relatórios.
3. **Instalação guiada de voz em outros PCs:** `scripts/instalar_voz_ptbr.ps1` oferece instalação opcional de recursos gratuitos em pasta local, fixa versões/revisões, testa SHA-256, instala um Python separado com uv e gera `config.json` com caminhos (sem credenciais). `sgi/voice_config.py` permite descoberta dessa configuração sem variáveis de desenvolvedor. A tela de Configurações possui botão para abrir o assistente após consentimento.
4. **Proteção Cloud TTS:** regras de seleção de preço/conta/modalidade/privacidade mais restritivas. Não foi feita inferência externa em documentos privados.
5. **Windows Qt:** corrigido o CSS com nomes de cor inexistentes (`error_bg`/`success_bg`), reorganizado o layout e corrigida a captura prematura do smoke test. A aplicação foi aberta e capturada em Windows real.
6. **Instalador NSIS:** `scripts/build_nsis.ps1` e `scripts/installer_nsis.nsi` permitem construir e instalar sem exigência de licença comercial do compilador (NSIS usa zlib/libpng). Dados em `%USERPROFILE%\.portal_sgi` são preservados quando o programa é removido. Compilação usa PyInstaller e gera SBOM/licenças/hash; instalador é **sem assinatura digital** até disponibilização de certificado.
7. **Revisão N2 de 20 empresas inéditas:** `tests/test_m23_twenty_new_companies.py` testa 20 empresas **sintéticas**, setores variados, contexto documental, isolamento por estabelecimento, enquadramento NR, auditoria e entregáveis; há relatório específico em `TESTES_N3_20_EMPRESAS.md`.
8. **Testes de segurança audiovisuais e configuração:** `tests/test_m20b_audio_production_gates.py`, `test_m20b_asr_local.py` e `test_m20b_voice_provision.py` evitam aprovação de sons artificiais, idioma não verificado, cloud TTS não autorizado e configuração inválida.

## Evidência real obtida

| Ensaio | Ambiente | Resultado registrado | Interpretação |
|---|---|---|---|
| Suíte existente após correção CSS e áudio | Windows Python 3.12 isolado | **577 passed, 1 skipped, 0 failed** (log: `.qa_tmp/regressao-final-voz-20261206.log`) | N2 regressão, não N3/N4 |
| Novos casos 20 empresas | Windows, `Service` real, dados fictícios | **46 passed, 0 skipped, 0 failed** (log: `.qa_tmp/n3_20_companies_ocr_20261206.log`) | N2 backend, com OCR real Tesseract pt/eng nesta execução |
| Verificador ASR + políticas de voz | Windows | **26 testes aprovados**, sem chamadas pagas | N2 da função e validadores |
| Narração neural + transcrição | Windows, CPU, sem inferência cloud | MP4 1280×720 H264/AAC com 2 cenas, 14,87 s, idioma pt (99,45% confiança), similaridade 98,9%, recuperação de palavras 96,67% | N3 *do fluxo de vídeo sintético*, não curso comercial completo |
| Provisionamento da voz | Windows, instalador opcional em pasta de testes | Exit 0; SHA-256 ONNX conferido; WAV de fala real pt-BR produzido; JSON lido pelo Portal sem variáveis de desenvolvimento | Funciona neste PC; repetir em PC limpo |
| Interface Windows | PySide6 real | App iniciou e screenshot real; teste de botão da voz aprovado | Prova de abertura e UI; não cobre todos os fluxos |
| Empacotamento | PyInstaller/NSIS Windows | Instalador gerado de fato; hash e tamanhos no manifesto em `ENTREGA` | Ainda requer instalação limpa, abertura pelo executável congelado e upgrade/rollback |

**Observação:** evitar somar números das baterias acima sem deduplicar. O único teste ignorado na regressão geral precisa ser analisado separadamente; nenhuma saída simulada foi promovida a sucesso. Os cenários OCR antes ignorados passaram após instalação do Tesseract.

## Dependências opcionais e licenças

- Tiny Voca pt-BR: origem `https://github.com/Haple/tiny-voca-ptbr-kokoro`, revisão `1e7ed993260ecdd91552762f7403c00632bf5dab`, Apache 2.0, ONNX com SHA256 `f6819ce8cd6eebf5cee2f5a9911c017fe348373fcb1dd42fe56ef885561eecde`.
- eSpeak NG: GPL, instalado externamente via WinGet; não incorporado ao instalador principal.
- faster-whisper tiny: modelo público fixado por revisão `d90ca5fe260221311c53c58e660288d3deb8d356`; inferência offline.
- FFmpeg: exige binário externo ou redistribuição licenciada e verificada (não declarar presente em todos os PCs). Sem FFmpeg, MP4 é indisponível e a função deve informar motivo real.
- NSIS: licença zlib/libpng; instalador não assinado comercialmente.

## Atualização de segurança e OCR no mesmo dia

- **Pillow** estava instalado em 12.3.0, apesar de `constraints-windows-py312.txt` exigir 13.0.0. Atualizado e confirmado em Python 3.12.10. A 13.0.0 (16/10/2026) corrige várias vulnerabilidades, conforme [notas oficiais](https://pillow.readthedocs.io/en/stable/releasenotes/13.0.0.html) e [oss-security](https://openwall.com/lists/oss-security/2026/10/21/24). A distribuição final foi recompilada após a atualização; confirmar SBOM e hash.
- **Tesseract 5.5.3** instalado no Windows com idiomas `por` e `eng`; repetida a bateria das 20 empresas, com `46 passed, 0 skipped, 0 failed`. O build também incorpora `tesserocr` e os modelos `por+eng` em `_internal/.tools/tessdata`: o ambiente isolado de release reconheceu `PORTAL SGI 7315` em imagem sintética sem conexão à internet. A execução do OCR dentro do executável congelado, no PC da cliente, ainda precisa de homologação.
- **Pillow13 regressão:** o conjunto integral foi repetido após atualizar o pacote; o log reproduzível está em `.qa_tmp/regressao-pillow13-20261206.log`. Usar o resultado efetivo do log para declarar aceite, nunca inferir resultado.
- **Interface:** captura de `Configurações` incluiu o botão de instalação da narração, inspecionada em `.qa_tmp/sgi-settings-voice-qa-bottom.png`. A captura com dados sintéticos da página inicial está em `.qa_tmp/ui_final_text_fix.png`.

## O que **não** foi homologado nesta rodada

- Provedores externos multimodais (OpenRouter, Groq, Gemini, etc.): não havia credenciais suficientes para ensaiar serviços reais sem risco de custo.
- Worker realmente hospedado em outra máquina/infra gratuita: o worker atual segue com prova local, não com benchmark remoto de produção.
- Conteúdo normativo privado licenciado ISO/IEC 80079-34: não foi fornecido, não pode ser redistribuído.
- Utilização com dados confidenciais reais de empresas, incluindo Vesper ou Vent Rio: depende de autorização/fornecimento; não utilizar automaticamente.
- 20 empresas pela interface gráfica: casos novos percorrem APIs do `Service`, e não 20 sessões de GUI.
- Avaliação pedagógica externa de apostila ou vídeo extenso e assinatura por profissional habilitado.
- Homologação N4 comercial: **pendente por definição**; nenhum teste de unidade equivale à validação de consultora ou assinatura de responsabilidade.

## Caminhos de continuidade

Após o compilador finalizar, comparar hash, testar instalação limpa em destino de testes, abrir `PortalSGI.exe` congelado via smoke real e testar a desinstalação preservando dados. Atualizar o status e o hash no README e no manifesto. Executar regressão completa sobre o commit final e preservar logs sanitizados. Somente publicar estado final comprovado.

**Atenção:** a conclusão geral das 14 missões permanece parcial onde dependem de credenciais, hospedagem, material licenciado, testes profissionais ou instalação em máquinas que ainda não foram disponibilizadas. Não marcar como N4 por inferência.
