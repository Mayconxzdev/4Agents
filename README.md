# Portal SGI Professional — 2.3.2 (candidato de encerramento do freela, 11/12/2026)

> **Estado desta fonte:** a tag [`v2.3.2`](https://github.com/Mayconxzdev/4Agents/tree/v2.3.2) e o binário validado no Actions vêm do commit `856d266b0352e04e4ad38ea527401909cdeef186`. O código de `main` evoluiu depois dessa tag e contém correções ainda não incorporadas ao instalador oficial; qualquer binário recriado deste checkout é uma nova candidata, não o artefato congelado da tag. Não há nova versão comercialmente homologada nesta fonte.

**Escopo do freela:** consultoria de Qualidade/ISO, SST/NRs, GED/OCR/indicadores e cursos (apostilas, apresentações, avaliações), integrados por uma interface Windows simples. **Vídeos narrados NÃO fazem parte do freela e NÃO são requisito de aceite.** Recursos de narração existentes são opcionais, ficam nas configurações avançadas e não devem aumentar o pacote mínimo nem bloquear a entrega.

**Novidade 2.3:** Triagem que faz perguntas específicas pelas operações reais declaradas, respostas com histórico por empresa/unidade e **pré-aceite independente** de entrega, que denuncia perguntas pendentes, versões/extrações inválidas e **cursos pedagogicamente insuficientes** mesmo quando o sistema produziu arquivos. Em nova bateria, **20/20 operações sintéticas concluíram tecnicamente; só 15 estavam sem bloqueio de pré-aceite, 5 cursos ficaram bloqueados por lacunas e 0 foram aprovados comercialmente**. Veja [Fase 25: implantação, funcionamento e pendências](docs/evolucao/FASE_25/IMPLEMENTACAO_FUNCIONAMENTO_PENDENCIAS.md) e [Fase 24](docs/evolucao/FASE_24/GENERALIZACAO_MULTIEMPRESA_2026-12-06.md). Dados privados nunca devem ser considerados informações verificadas sem revisão.

Aplicativo Windows nativo para consultoria de **Qualidade/ISO**, **SST e NRs**, **GED/Formulários/Indicadores** e **Capacitação**. A aplicação possui backend em Python, PySide6, banco SQLite isolado por empresa/estabelecimento e recursos locais determinísticos. A IA em nuvem só pode ser utilizada em trabalhos autorizados e com política de custo, privacidade e cotas.

**Homologação de encerramento de 11/12/2026:** a regressão completa registrou **759 aprovados, 1 ignorado, 0 falhas**. O payload foi recompilado em Windows; os contratos do PYZ e a localização estática de `native_main` foram conferidos. O instalador e o ZIP candidatos continuam sem assinatura; o ZIP marca `tested=false`, e nenhum pacote foi executado ou instalado. Consulte o [relatório completo](docs/HOMOLOGACAO_FINAL_FREELA/RELATORIO_FINAL.md) e os [hashes do candidato](docs/HOMOLOGACAO_FINAL_FREELA/RESULTADO_INSTALACAO.md). Esse resultado não converte o binário em release nem substitui o aceite profissional.

## Instalação

**Artefato oficial congelado 2.3.2:** o instalador NSIS `Portal_SGI_Setup_2.3.2_Windows_x64.exe` (**104.385.263 bytes**, SHA-256 `3CB3EEE5656872277BC5AB01F464B1EEE0720BCC008F1262AE7A46FB478D059C`) e o ZIP portátil `Portal_SGI_2.3.2_Portatil_Windows_x64.zip` (**149.781.489 bytes**, SHA-256 `D3E8AA2F7700EBFE5C4FF2BD8769165033C558343F5C2AB7CFEACF05F9348843`) vêm do commit/tag indicados acima. [Baixe os binários e seus manifestos](https://github.com/Mayconxzdev/4Agents/actions/runs/48556737678). O [teste de instalação, GUI empacotada, desinstalação e preservação dos dados](https://github.com/Mayconxzdev/4Agents/actions/runs/48556737678) passou no runner Windows; a [regressão independente](https://github.com/Mayconxzdev/4Agents/actions/runs/48556694228) registrou 655 testes aprovados, 8 ignorados e zero falhas. Esses resultados pertencem à tag, não às alterações posteriores em `main`. O instalador não está assinado comercialmente (`NotSigned`).

**Atenção:** nem a compilação da tag no Windows do GitHub nem uma compilação local garantem que o artefato possa ou deva executar no PC da consultora. O instalador não tem assinatura comercial e o smoke portátil local foi cancelado pelo Windows. Não contorne proteções. A distribuição depende de certificado/autorização do titular, revisão de direitos de terceiros e homologação no computador de destino. O instalador anterior v2.3.0 e seu histórico permanecem em [notas 2.3](docs/RELEASE_NOTES_v2.3.0.md).

**Novo fluxo de trabalho:** na interface, **Exportar ZIP** e **Abrir pasta de entregáveis** priorizam os arquivos profissionais e um resumo de pendências; o pacote técnico integral continua disponível internamente para auditoria e integrações. Em **Novo trabalho → Treinamento → Preparar plano didático guiado (sem IA)**, a profissional pode fornecer o conteúdo real e questões avaliativas sem criar JSON manualmente. Fatos e gabaritos não são inventados.

**Somente após homologação de segurança e assinatura de código**, o usuário Windows x64 poderá instalar e abrir **Portal SGI Professional** pelo Menu Iniciar. A interface básica não requer Python, Microsoft Office, Docker ou conta paga. Os dados ficam em `%USERPROFILE%\.portal_sgi` e devem ser preservados na desinstalação. **A versão candidata ainda não está liberada para instalação não supervisionada**; faça backup antes de atualizações e não desative a segurança do sistema.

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
scripts\qa_isolado_windows.cmd
.\scripts\build_nsis.ps1 -Version 2.3.2 -SkipPipInstall
```

O script `build_nsis.ps1` executa `build_windows.ps1` (PyInstaller), gera inventário SBOM/licenças e empacota o EXE via NSIS. A distribuição precisa de validação real Windows em uma conta de usuário sem privilégios elevados e de verificação do manifesto SHA-256.

Quando houver certificado Authenticode confiável autorizado pelo titular, o fluxo é: build do payload; `assinar_release_com_certificado.ps1 -Phase Payload`; ZIP portátil e NSIS sem recompilar o payload; `-Phase Installer`. O fluxo atual regenera o manifesto/SBOM após assinar o payload e registra o hash pós-assinatura do instalador somente após `Get-AuthenticodeSignature` retornar `Valid`. Sem certificado, mantenha os artefatos como não assinados; não gere nem instale certificados de teste.

### Licença do código do Portal

O código original do Portal neste repositório está sob [MIT](LICENSE), permitindo uso, alteração e distribuição comercial com preservação do aviso de copyright e da licença. Dependências, modelos, fontes, bibliotecas e demais materiais de terceiros mantêm suas próprias licenças; confira `licenses/`, o SBOM e os avisos distribuídos. O MIT não licencia normas ISO/ABNT protegidas, marcas, dados empresariais nem ativos de terceiros.

## Evidências históricas e limites de aceite

A referência atual de código e distribuição é a 2.3.2 descrita acima; os números de versões anteriores abaixo são históricos.

- **Quatro especialidades pela interface Windows:** quatro trabalhos sintéticos acionados pela GUI, processados e exportados em ZIP, com evidência visual de 8 telas. A preparação do cadastro e importação foi feita via Service, portanto N3 é parcial; veja [homologação GUI](docs/evolucao/FASE_23/HOMOLOGACAO_GUI_QUATRO_AGENTES_2026-12-06.md).

- **Regressão completa: 577 testes aprovados, 1 ignorado, 0 falhas**, repetida com **Pillow 13.0.0** no Windows em 06/12/2026 (log `regressao-pillow13-20261206.log`). O código N2 de integração foi ampliado com 20 empresas **sintéticas inéditas**: **46/46 testes passaram** com Tesseract pt/eng, executando fluxos de qualidade, SST, dados e cursos selecionados. Consulte [bateria multissetorial](docs/evolucao/FASE_23/TESTES_N3_20_EMPRESAS.md).
- A voz neural pt-BR e o verificador de roteiro foram ensaiados no PC de trabalho com arquivo de demonstração sintético. Uma videoaula comercial extensa exige avaliação pedagógica e revisão por profissional.
- Os níveis N3/N4 não estão automaticamente aprovados: empresas reais e documentos confidenciais dependem de autorização; a aceitação técnica de NRs/ISO exige profissional habilitado; texto normativo protegido pela ABNT/ISO não é distribuído; provedores externos e infraestrutura remota exigem contas autorizadas; assinatura digital de código requer certificado válido.
- Pillow 13.0.0 corrige vulnerabilidades de segurança de versões anteriores e é exigido em `constraints-windows-py312.txt`; o build final deve utilizar essa versão, com registro no SBOM. Não declare certificação ISO/NR nem laudos assinados a partir de saídas automáticas; o resultado permanece revisável pela especialista.

## Documentação histórica

[Manual da Profissional](docs/MANUAL_DA_PROFISSIONAL.md) · [Primeira Utilização](docs/GUIA_PRIMEIRA_UTILIZACAO.md) · [Matriz de Rastreabilidade dos Áudios](docs/MATRIZ_RASTREABILIDADE_FINAL.md) · [Nuvem Híbrida](docs/NUVEM_HIBRIDA_SGI.md) · [Segurança e Limitações](docs/SEGURANCA_E_LIMITACOES.md).
