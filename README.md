# Portal SGI Professional — v2.1.0 (base técnica de 06/12/2026)

**Escopo do freela:** consultoria de Qualidade/ISO, SST/NRs, GED/OCR/indicadores e cursos (apostilas, apresentações, avaliações), integrados por uma interface Windows simples. **Vídeos narrados NÃO fazem parte do freela e NÃO são requisito de aceite.** Recursos de narração existentes são opcionais, ficam nas configurações avançadas e não devem aumentar o pacote mínimo nem bloquear a entrega.

Aplicativo Windows nativo para consultoria de **Qualidade/ISO**, **SST e NRs**, **GED/Formulários/Indicadores** e **Capacitação**. A aplicação possui backend em Python, PySide6, banco SQLite isolado por empresa/estabelecimento e recursos locais determinísticos. A IA em nuvem só pode ser utilizada em trabalhos autorizados e com política de custo, privacidade e cotas.

## Instalação

**Instalador atual gerado nesta evolução:** `ENTREGA/Portal_SGI_Setup_2.1.0_Windows_x64.exe`. Foi adotado o compilador NSIS sob licença zlib/libpng, para evitar uma dependência comercial de compilação. O instalador foi gerado em Windows real e precisa passar também pelos testes de instalação limpa antes da liberação final.

No Windows x64, execute o instalador e abra **Portal SGI Professional** pelo Menu Iniciar. A instalação básica não requer Python, Microsoft Office, Docker ou serviço externo. Os dados ficam em `%USERPROFILE%\.portal_sgi` e são preservados na desinstalação. Não instale versões desconhecidas sobre dados importantes sem fazer um backup pelo próprio Portal.

**OCR offline no pacote:** o build 2.1 inclui `tesserocr` e modelos `por`/`eng` em `_internal/.tools/tessdata`; teste de CPU sem internet reconheceu corretamente um texto sintético com o código `PORTAL SGI 7315`. O executável externo Tesseract 5.5.3 continua sendo um fallback opcional e não deve ser exigido se o motor embarcado funcionar no PC de destino.

O instalador anterior 2.0.0 está documentado em [Estado da Entrega 2.0.0](docs/ESTADO_DA_ENTREGA.md); seus resultados de homologação não devem ser atribuídos automaticamente a esta atualização.

## Complemento opcional fora do freela: voz pt-BR e vídeos

Em **Configurações → Narração em português brasileiro → Preparar voz pt-BR gratuitamente**, a profissional pode autorizar o assistente que instala componentes gratuitos *separadamente* no perfil Windows: eSpeak NG (GPL), Tiny Voca pt-BR (Apache 2.0), Python isolado com ONNX e faster-whisper tiny para conferir idioma/roteiro. A instalação básica do Portal continua leve; nenhum modelo neural é embarcado obrigatoriamente no instalador principal.

- O assistente `scripts/instalar_voz_ptbr.ps1` é reproduzível, pede autorização, baixa fontes/modelos públicos fixados por revisão e verifica o SHA-256 do modelo neural.
- As configurações de caminhos (não chaves nem textos) ficam em `%LOCALAPPDATA%\PortalSGI\voice-engine\config.json`.
- O áudio é sintetizado localmente, sem enviar o texto privado para um serviço remoto. Havendo transcrição offline configurada, o Portal testa se a fala é em português e corresponde ao roteiro.
- Um WAV silencioso, um tom de 440 Hz ou um arquivo sem fala inteligível não constitui narração aprovada. Ausência de modelos deve aparecer como recurso opcional indisponível.
- eSpeak NG tem licença GPL e é instalado externamente, não incorporado ao aplicativo comercial. Confira a compatibilidade de uso do modelo e demais dependências no seu contexto.

## Desenvolvimento

```powershell
.\.venv\Scripts\python.exe native_main.py
.\.venv\Scripts\python.exe -m pytest -q
.\scripts\build_nsis.ps1 -Version 2.1.0 -SkipPipInstall
```

O script `build_nsis.ps1` executa `build_windows.ps1` (PyInstaller), gera inventário SBOM/licenças e empacota o EXE via NSIS. A distribuição precisa de validação real Windows em uma conta de usuário sem privilégios elevados e de verificação do manifesto SHA-256.

## Evidências e limites de aceite

- **Quatro especialidades pela interface Windows:** quatro trabalhos sintéticos acionados pela GUI, processados e exportados em ZIP, com evidência visual de 8 telas. A preparação do cadastro e importação foi feita via Service, portanto N3 é parcial; veja [homologação GUI](docs/evolucao/FASE_23/HOMOLOGACAO_GUI_QUATRO_AGENTES_2026-12-06.md).

- **Regressão completa: 577 testes aprovados, 1 ignorado, 0 falhas**, repetida com **Pillow 13.0.0** no Windows em 06/12/2026 (log `regressao-pillow13-20261206.log`). O código N2 de integração foi ampliado com 20 empresas **sintéticas inéditas**: **46/46 testes passaram** com Tesseract pt/eng, executando fluxos de qualidade, SST, dados e cursos selecionados. Consulte [bateria multissetorial](docs/evolucao/FASE_23/TESTES_N3_20_EMPRESAS.md).
- A voz neural pt-BR e o verificador de roteiro foram ensaiados no PC de trabalho com arquivo de demonstração sintético. Uma videoaula comercial extensa exige avaliação pedagógica e revisão por profissional.
- Os níveis N3/N4 não estão automaticamente aprovados: empresas reais e documentos confidenciais dependem de autorização; a aceitação técnica de NRs/ISO exige profissional habilitado; texto normativo protegido pela ABNT/ISO não é distribuído; provedores externos e infraestrutura remota exigem contas autorizadas; assinatura digital de código requer certificado válido.
- Pillow 13.0.0 corrige vulnerabilidades de segurança de versões anteriores e é exigido em `constraints-windows-py312.txt`; o build final deve utilizar essa versão, com registro no SBOM. Não declare certificação ISO/NR nem laudos assinados a partir de saídas automáticas; o resultado permanece revisável pela especialista.

## Documentação histórica

[Manual da Profissional](docs/MANUAL_DA_PROFISSIONAL.md) · [Primeira Utilização](docs/GUIA_PRIMEIRA_UTILIZACAO.md) · [Matriz de Rastreabilidade dos Áudios](docs/MATRIZ_RASTREABILIDADE_FINAL.md) · [Nuvem Híbrida](docs/NUVEM_HIBRIDA_SGI.md) · [Segurança e Limitações](docs/SEGURANCA_E_LIMITACOES.md).
