# Fase 26 — integridade do pré-aceite e QA Windows reprodutível

Data: 07/12/2026. Branch: `feat/sgi-v23-aceite-homologacao`.

## Objetivo
Preservar o escopo do Portal SGI Professional 2.3: uma interface Windows para consultoria em Qualidade/ISO, SST/NR, documentos/BI e treinamentos, com coordenador de quatro especialistas e isolamento por empresa e unidade. O vídeo narrado está fora do freela. Entrega de arquivos não significa certificação, atendimento normativo ou aceite comercial.

## Alterações nesta rodada

1. **Integridade do contrato no pré-aceite** em `sgi/delivery_acceptance.py`. Cada etapa planejada deve corresponder a um resultado, incluindo nomes repetidos. Se faltar resultado, o gate responde `blocked_incomplete`, independentemente de `goal_met=True`. Estados de revisão não vazios e desconhecidos também bloqueiam.
2. **Compatibilidade com operações locais legadas**: o motor determinístico anterior retorna resultados sem `review_state`. Não criar bloqueio falso: emitir `step_state_unclassified` como pendência de revisão humana, jamais aprovação automática.
3. **Privacidade do relatório**: as novas verificações comunicam apenas contagem/código, sem divulgar texto de operações privadas nem o nome da etapa não encontrada.
4. **Isolamento de coleta do pytest**: `tests/conftest.py` define `PORTAL_SGI_DATA` de testes antes de importar módulos HTTP com inicialização global, impedindo abrir o banco pessoal por acidente; recusa apontar explicitamente para o banco padrão do usuário.
5. **QA Windows com política de execução intacta**: `scripts/qa_isolado_windows.cmd` configura TEMP/TMP, DB e logs exclusivos em `.qa_tmp/`. Não requer executar PowerShell sem assinatura. O script devolve código de erro real.
6. **Regressão contínua**: `.github/workflows/windows-qa.yml` executa testes no Windows/Python 3.12 a cada push para main/PR e no comando manual; publica somente logs sem dados empresariais reais. Workflow adicionado, sua execução na infraestrutura GitHub ainda depende da publicação e do resultado remoto.
7. **Testes de contrato**: `tests/test_m26_integrity_gate.py` cobre etapa ausente, repetição, estados não reconhecidos, compatibilidade com etapa legada, falha preexistente e não divulgação de conteúdo.

## Execução verificável no SERVIDOR

Com o workspace `C:\Users\Projeto3\Desktop\Gui`, Python 3.12 na `.venv`:

```cmd
cd /d C:\Users\Projeto3\Desktop\Gui
scripts\qa_isolado_windows.cmd
scripts\qa_isolado_windows.cmd tests\test_m26_integrity_gate.py
```

**Regressão definitiva após a correção do WAV: 656 testes aprovados, 1 ignorado, 2 avisos de depreciação, 0 falhas** em 341,58 s no SERVIDOR, com `PORTAL_SGI_DATA` e TEMP isolados. Log local: `.qa_tmp/qa-6541-32511/resultado-pytest.log`. CI GitHub Actions (Windows sem FFmpeg): **649 aprovados, 8 ignorados, 2 avisos, 0 falhas em 234,57 s**; workflow [#4](https://github.com/Mayconxzdev/4Agents/actions/runs/47908636100) concluído com sucesso e log publicado no artefato `portal-sgi-regressao-windows` (ID 16100505930). O ensaio anterior, antes do fallback PCM, teve 648 aprovados. Os 8 ignorados do CI estão associados a dependências opcionais; não somar baterias sobrepostas.

Bateria sintética `python -m scripts.homologar_multissetorial_20 --out .qa_tmp\m26\multissetorial`: **20/20 fluxos técnicos aprovados**. Validação do novo gate sobre os mesmos trabalhos: **15/20 revisão profissional necessária; 5/20 bloqueados por respostas e profundidade de curso; 0 aprovações comerciais**. Fontes e dados fictícios: não demonstram uso comercial em empresas reais.

## Pendências e percurso de fechamento N4

- **Executável e instalador**: a segunda reconstrução de 07/12/2026 recolocou os candidatos 2.3 em `ENTREGA`. ZIP portátil: **144.425.271 bytes**, SHA-256 `7FCB9FF8E9C0C5F42AE78CC0D0B474A44DB897A3EE040FBED7EF68578833A1C9`, **646 itens com CRC válido**. NSIS: **102.580.146 bytes**, SHA-256 `9BFCAE07DF7B3ACAA973576C655992A111826F78740A0001D8CCFA82FE114D7D`, Authenticode `NotSigned`. Ambos correspondem aos hashes declarados nos manifestos. O `PYZ-00.pyz` reconstruído passou na verificação de presença de contratos, mas **assinatura e execução real permanecem reprovadas/não homologadas**. Assinar EXE e instalador com certificado CA confiável do titular via `scripts/assinar_release_com_certificado.ps1`, recalcular hashes e homologar abertura, atualização, desinstalação, preservação de dados e OCR em máquinas autorizadas, sem desativar Defender/Smart App Control.
- **Aceite profissional**: consultora com dados/autorização de pelo menos três empresas reais deve validar diagnóstico, cada área técnica, resultados multidisciplinares, cálculos, revisões ISO/NR, cursos e assinatura dos responsáveis. Só pessoas habilitadas podem afirmar conformidade legal ou certificar.
- **Cursos bloqueados**: obter fontes/roteiros autorizados, responsável, público, tempo real e avaliação pedagógica; reprocessar e testar. Não fabricar profundidade ou gabaritos.
- **Nuvem gratuita/worker remoto**: fornecedores, limites, termos comerciais, chaves e consentimento explícito são externos; nenhuma conta deve ser presumida. Testar falhas, cotas, custos, isolamento e não envio de confidencial antes de ativar.
- **Licenciamento**: revisar Qt/PySide6 LGPL, ferramentas empacotadas, fontes e normas licenciadas, e a autoria dos materiais.

A interface operacional é: selecionar empresa/unidade → informar operações → responder perguntas/atribuir evidências → importar documentos → solicitar objetivos → coordenador distribui aos quatro agentes → conferir resultados e pendências → botão Conferir entrega → profissional revisa e aprova explicitamente. `professional_review_required` NÃO significa liberado para cliente.

Assegurar que testes, GUI e pacotes finais estejam sincronizados no mesmo commit antes de anunciar release. Nenhuma alegação N4 sem evidência humana.

## Correção adicional — falha descoberta em Windows sem FFmpeg (07/12/2026)

O primeiro CI independente (GitHub Actions run 47907032008, Python 3.12/Windows x64) encontrou **1 falha, 640 aprovados, 8 ignorados** porque `verify_wav_is_not_silent` considerava o tamanho de um WAV prova de áudio quando `ffmpeg` não estava instalado. Um arquivo de silêncio de 3 segundos passou incorretamente no teste negativo. Essa falha **não aparecia no SERVIDOR** onde FFmpeg está instalado. Foi tratada como bug real, não como teste incômodo.

- Corrigido em `sgi/course_multimedia.py`: fallback PCM usa amostras reais para largura de 8/16/24/32 bits, reconhece centro 128 no WAV de 8 bits, usa limiar comparável ao FFmpeg (-45 dB) e recusa formato não suportado/sem medições.
- Não classifica ruído ou tom como *fala*: confirmação de fala real depende dos níveis de análise específicos, que continuam fechados sem as ferramentas necessárias.
- Acrescentados 8 testes em `tests/test_m26_wav_fallback.py`: **8/8 aprovados**, forçando ambiente sem FFmpeg. Bateria audiovisual existente: **10/10 aprovados** no SERVIDOR.
- Workflow `.github/workflows/windows-qa.yml` ajustado para incluir artefatos de log na pasta oculta e falhar se a evidência não for preservada.
- **Conclusão verificada:** CI independente em Windows limpo **649 aprovados, 8 ignorados e 0 falhas**, artefato de log carregado com sucesso; SERVIDOR **656 aprovados, 1 ignorado e 0 falhas**. Links e tempos na seção de execução.

## Evidências visuais legíveis em ambiente de testes

No SERVIDOR a plataforma `Qt offscreen` reportava **zero famílias de fontes** e a captura antiga representava todos os caracteres como quadrados. Isso era uma **limitação da renderização em teste**, não comprovação de defeito da GUI interativa. O script `scripts/homologar_gui_pedido_unico_4_agentes.py` foi ajustado para carregar, **somente no processo de QA em offscreen**, as fontes já presentes no próprio Windows e falhar explicitamente caso nenhuma fonte seja encontrada. **Nenhum arquivo de fonte foi incluído no repositório ou distribuído.**

Nova execução visual sintética: 10 de 10 etapas com cinco áreas coordenadas e síntese, ZIP de 43 arquivos (CRC validado), 2 bloqueios de pré-aceite e zero aprovações comerciais. Screenshot de execução é **instantâneo intermediário**, não deve ser tratado como indicador final de progresso.

![Trabalho de quatro agentes no Portal SGI — empresa fictícia](evidencias/pedido-quatro-agentes.png)

![Tela legível de pré-aceite com duas pendências bloqueantes](evidencias/pre-aceite.png)

[Evidência de execução gerada pela GUI](evidencias/relatorio-gui-sintetico.json).

**Nota de release:** os binários 2.3 listados acima foram compilados antes da correção de áudio no commit `b81f000`. Seus hashes são válidos **para aqueles candidatos**, mas eles não incluem necessariamente o último código testado. Regenerar os pacotes a partir do commit definitivo, assinar e realizar smoke tests em Windows com proteções ativas antes de entregar a qualquer cliente.
