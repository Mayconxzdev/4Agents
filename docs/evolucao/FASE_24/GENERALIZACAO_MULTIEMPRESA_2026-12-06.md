# Fase 24 — Generalização real para empresas distintas

**Portal SGI Professional 2.2.0** · execução em Windows SERVIDOR · 06/12/2026

## Escopo fiel aos cinco áudios

O usuário descreve em português o que precisa para sua empresa/unidade. O coordenador aproveita, sem duplicar sistemas, quatro especialistas: **Qualidade e normas ISO**, **SST/NRs**, **documentos/OCR/formulários/indicadores** e **capacitação profissional com apostilas, PPTX, avaliações e gabaritos**. O processamento local deve funcionar sem plano pago. **Vídeo narrado está expressamente fora do freela.**

## O que foi implementado nesta fase

1. **Triagem de entrada universal** `sgi/enterprise_readiness.py`: inventário dos documentos da empresa/unidade, status do OCR, perguntas contextuais nas quatro áreas e edições normativas versionadas. Não inventa CNAE, exposições, conformidade ou certificações. A interface Windows oferece **Diagnóstico de entrada**, botão no início, perguntas por área e exportação JSON.
2. **Isolamento multiempresa**: `Service.enterprise_readiness()` verifica `company_id/scope_id`, preserva documentos e critérios de cada cliente. A triagem exporta *somente* referência, edição e código de normas licenciadas, jamais os textos de cláusulas privadas.
3. **Cooperação por pedido único**: `routine_coordinator` foi corrigido para preservar auditoria, NRs, dados/BI, formulários e curso **no mesmo pedido**, inclusive o imperativo “Audite”. Não existe sequência fixa 1→2→3→4.
4. **Não avançar sem insumos indispensáveis**: cursos sem fonte autorizada e indicadores sem planilha deixam de gerar trabalhos ficticiamente concluídos. Unidades de outras empresas são rejeitadas antes do planejamento.
5. **Relevância pedagógica fundamentada**: pedido genérico “curso de meia hora baseado no POP” usa as informações do POP real; palavras de formato (apostila, slides, duração) não viram assunto técnico. Tema específico fora do conteúdo permanece bloqueado. As salvaguardas anteriores contra cursos com carga horária não sustentada continuam válidas.

## Metadados normativos oficiais verificados nesta data

| Norma | Edição e condição | Fonte pública |
|---|---|---|
| ISO 9001 | ISO 9001:2026, publicada **16/09/2026**; transição de certificação 2015 exige verificação, sem invalidação automática | https://www.iso.org/news/2026/09/ISO9001-2026 |
| ISO 14001 | ISO 14001:2026, publicada **15/04/2026** | https://www.iso.org/news/2026/04/iso-14001-2026-published |
| ISO 45001 | ISO 45001:2018, emenda climática 2024; revisão 2027 ainda **não publicada** | https://www.iso.org/standard/45001 |
| ISO/IEC 80079-34 | Edição 2018, sem cópia de texto licenciado | https://www.iso.org/standard/70293.html |
| NR-01 | Capítulo 1.5/GRO com revisão vigente desde **26/05/2026**, incluindo avaliação de fatores psicossociais relacionados ao trabalho | https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/comissao-tripartite-partitaria-permanente/normas-regulamentadora/normas-regulamentadoras-vigentes/nr-1 |

Este é um **snapshot offline datado**. Para demandas posteriores, conferir fonte oficial, vigência e transição; a referência não prova que uma norma se aplica ou que uma empresa esteja conforme.

## Testes e evidências

**GUI Windows real**: 9/9 telas abertas e capturadas, incluindo diagnóstico de entrada. Evidência: [Diagnóstico](evidencias/diagnostico-entrada.png).

**Um pedido natural, quatro especialistas**: o botão real **“Coordenar e executar”** produziu diagnóstico, investigação de NRs, auditoria, procedimento, perfil de dados, BI, 5W2H, formulário, curso e síntese. Trabalho em revisão, **43 arquivos**, ZIP íntegro de **1.735.787 bytes**. Os campos pendentes (responsável, prazo, público-alvo) permaneceram como perguntas, sem invenção. Evidência: [GUI cooperativa](evidencias/quatro-agentes-integrados.png).

**20 empresas sintéticas independentes**: `scripts/homologar_multissetorial_20.py` gerou POPs e planilhas por cliente, importou pela API real de Service, executou trabalhos de cada especialidade, exportou ZIPs e verificou DOCX/XLSX/PPTX/PDF/JSON. Bloqueou chamadas HTTP externas durante a execução. **20/20 trabalhos executados, 20/20 `goal_met=true`, zero erros** na rodada corrigida. A primeira rodada ficou em **15/20 objetivos concluídos** por erro no filtro de relevância de cursos, corrigido e reexecutado. Evidência: [Resultados completos sintéticos](evidencias/resultado-sintetico-20-empresas.json).

Comandos:
```powershell
.\.venv\Scripts\python.exe -m pytest -q
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\python.exe scripts\homologar_gui_fluxos_windows.py --data-dir .qa_tmp\gui-nova --screenshots .qa_tmp\imgs-novas
.\.venv\Scripts\python.exe scripts\homologar_gui_pedido_unico_4_agentes.py --out .qa_tmp\quatro-agentes-novo
.\.venv\Scripts\python.exe scripts\homologar_multissetorial_20.py --out .qa_tmp\20-empresas-nova --limit 20
```

**Importante:** `goal_met=true` comprova resultado segundo os contratos automáticos, não conformidade ISO/NR, desempenho pedagógico, inspeção real ou aceite comercial N4.

## Pendências para entrega comercial N4

- Homologar instalação/atualização/desinstalação em Windows de destino. O pacote anterior 2.1 teve execução bloqueada pelo Windows; não desativar proteção para forçar aprovação.
- Usar documentos e medições de empresas **reais e autorizadas**, com validação por consultora e profissional habilitado.
- Confirmar direitos de uso de normas licenciadas, interpretações e responsabilidades técnicas.
- Aplicar e revisar cursos de verdade, com tempo, conteúdo, avaliação e adequação ao público.
- Verificar políticas, custos e cotas de nuvem/worker com contas autorizadas. Offline já está testado.
- Verificar licenças dos componentes Qt e assinatura do código, se exigida.

**Decisão de arquitetura:** reutilizar Service, fila, acervo e coordenador existentes. Evitar frameworks aleatórios, dados inventados, novos agentes duplicados, IA obrigatória e funcionalidades audiovisuais fora do freela.


## Distribuição efetivamente gerada

- Instalador 2.2.0 (NSIS) 102.550.461 bytes, SHA-256 `CD3084D6A4A4709FED1A43F21C7F55D63C3421E98A6AE2131B39103DBBE849EB`; **instalação bloqueada pelo Windows, teste não aprovado**.
- ZIP portátil 2.2.0 144.393.287 bytes, SHA-256 `781102F358980D2C1179F4CED149EF37DC11A5A2D7CEBEF3E23B69D22245A2FA`; **645/645 arquivos validados** contra manifesto, execução após extração pendente.
- Código testado: 609/609 aprovações entre testes executados, 1 ignorado e 2 avisos de depreciação; após ajuste visual, 24 testes focados adicionais aprovados.
- Auditoria da distribuição isolada: 54 bibliotecas, zero vulnerabilidades conhecidas detectadas; 645 arquivos do payload.
- **Sem aprovação N4, sem assinatura de código e sem alegação de instalação funcional em qualquer PC ainda**. Consulte [notas da versão 2.2](../../RELEASE_NOTES_v2.2.0.md).
