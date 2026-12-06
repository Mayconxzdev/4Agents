# Homologação funcional Windows — Quatro especialidades, 06/12/2026

## Objetivo e escopo

Comprovar os quatro percursos contratados de **Qualidade/ISO, SST/NRs, GED/dados e capacitação** no Windows **SERVIDOR**, preservando privacidade e custo zero. **Vídeos narrados estão expressamente fora do freela.**

Os dados abaixo são **sintéticos**. O cadastro e a importação do POP foram preparados pelo `Service` local de forma determinística; **a solicitação foi acionada por clique real na janela PySide6**, percorreu o coordenador/serviço e terminou com resultado revisável. O ZIP foi exportado programaticamente pelo mesmo método público `Service.export`, sem simular a criação do entregável. **Isto é N3 funcional parcial**, não uma demonstração completa de todos os botões da interface e não N4 comercial.

## Bateria de interface e navegação

`python scripts/homologar_gui_fluxos_windows.py --data-dir <diretório QA> --screenshots <diretório QA>`

**8/8 telas abriram e geraram capturas reais**, incluindo início, empresas, solicitação de trabalho, segurança, acervo, histórico, agenda e configurações. Não houve exceção nessas telas. A pesquisa por IA externa foi desabilitada intencionalmente neste ensaio para evitar conexão e custo.

| Tela | Evidência |
|---|---|
| Início | [Captura](evidencias/01_home.png) |
| Novo trabalho | [Captura](evidencias/03_new_work.png) |
| Acervo e revisão | [Captura](evidencias/05_documents.png) |
| Configurações | [Captura](evidencias/08_settings.png) |

## Quatro trabalhos reais do aplicativo, com dados sintéticos

`python scripts/homologar_gui_trabalho_real.py --area <qualidade|seguranca|dados|treinamento> --base <pasta QA> --out <pasta de evidências>`

| Área | Estado observado | ZIP | Entregáveis confirmados |
|---|---|---:|---|
| Qualidade/ISO | aguardando revisão | 245.896 bytes | Diagnóstico, processos, auditoria, NC/5W2H, procedimento, DOCX/XLSX, JSON de rastreabilidade |
| SST/NRs | aguardando revisão | 167.097 bytes | Diagnóstico, relatório NR, matriz NRs XLSX e rastreabilidade |
| GED/dados | aguardando revisão | 191.543 bytes | Diagnóstico, procedimento, BI automático e formulário |
| Cursos/capacitação | aguardando revisão | 1.062.730 bytes | Plano DOCX, apostila DOCX/PDF, slides PPTX, exercícios, avaliação, gabarito, divulgação, cronograma XLSX, material complementar, guia do instrutor, pacote SCORM |

Todos os ZIPs foram abertos com `ZipFile`, testados quanto a corrupção e verificados para conter arquivos. Não houve chamada de provedor pago. Capturas reais:

- [Qualidade](evidencias/gui-trabalho-qualidade.png)
- [Segurança](evidencias/gui-trabalho-seguranca.png)
- [GED/dados](evidencias/gui-trabalho-dados.png)
- [Capacitação](evidencias/gui-trabalho-treinamento.png)

## O que NÃO foi comprovado neste ensaio

- O cadastro pelo formulário modal e a seleção de arquivos por diálogo (a preparação foi feita via Service).
- O clique específico no botão de exportação do aplicativo (exportação feita via Service).
- A correção normativa de cada NR, validade de norma ABNT/ISO licenciada ou assinatura por responsável técnico.
- A profundidade e qualidade comercial do conteúdo de cursos extensos, ou sua aplicação real a alunos.
- Uso de provedores gratuitos de IA com credenciais autorizadas ou execução de worker em nuvem.
- Uma instalação limpa real em máquina da cliente ou resultado de atualização de 2.0→2.1 (o instalador foi cancelado pelo Windows no PC de desenvolvimento).
- A revisão e aceite do contratante.

**Aceite técnico correto:** percurso end-to-end sintético funcional de cada um dos quatro agentes; documentos e ZIPs gerados. **Aceite comercial N4 permanece pendente.**


## Auditoria de profundidade do curso — falha encontrada e corrigida

A abertura real do `01-curso/apostila.pdf` e `slides.pptx` revelou **4 páginas de apostila** (3.409 caracteres extraíveis) e **9 slides**. Os documentos estavam marcados como rascunho e tinham boa estrutura editorial básica, mas **não sustentavam o pedido de duas horas**: o motor compôs apenas 0,5 h a partir do POP curto.

Causa confirmada: `hours_requested` não interpretava números escritos em português (`duas horas`, `oito horas`). A função foi corrigida com testes. O cálculo determinístico **não inventa conteúdo** para inflar a duração: se o pedido excede o volume fundamentado, o curso permanece com duração sustentada, registra a lacuna `course_extra_sources` e solicita fontes extras. Também foi corrigido `universal_queue.update_plan`: diante dessa lacuna crítica, **`goal_met=False`**, mesmo quando o ZIP e os documentos foram tecnicamente gerados.

Reexecução independente com pedido **de duas horas** e o mesmo POP curto:
- `GOAL_MET False`
- `DURATION [0.5]`
- `MISSING: course_extra_sources` e `course_audience`
- Aviso: conteúdo insuficiente para cumprir carga horária; fornecer materiais e validar duração.

**Conclusão:** o percurso de treinamento é tecnicamente funcional, mas **a capacitação de 2h NÃO está aprovada para aplicação** neste caso. Um instrutor deve fornecer material técnico/pedagógico suficiente e revisar o pacote. A entrega em rascunho com aviso é o comportamento seguro e não substitui a geração completa após dados adequados.
