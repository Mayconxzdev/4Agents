# Homologação Definitiva — Portal SGI v2.0.0

**Data da homologação técnica:** 02/12/2026  
**Versão candidata congelada:** `2.0.0` (commit base do binário congelado: `45d9395`)  
**Instalador Windows x64:** `ENTREGA/Portal_SGI_Setup_2.0.0_Windows_x64.exe`  
**Tamanho do instalador:** `107,90 MB` (`113.140.427` bytes)  
**SHA-256 do instalador:** `b1e6f5211692f3c302651c2e7c089cd5e1dd21b89c98e3797a74a4d755526b10`

> **Observação de governança:** Este dossiê registra exclusivamente medições, execuções e inspeções reais observadas nesta sessão de homologação. A assinatura de aceite comercial pertence à contratante após validação na estação de trabalho definitiva.

---

## 1. Resumo Executivo da Aptidão Técnica

A versão candidata **2.0.0** foi auditada de ponta a ponta sem alteração funcional no binário congelado (`45d9395`), cobrindo:

- Suíte regressiva completa (`262 passed, 0 failed` em `256,78 s` via `.\.venv\Scripts\python.exe -m pytest -q`) e bateria cega em **10 segmentos econômicos inéditos**, **cursos de 2h e 8h**, **segurança**, **LGPD**, **isolamento multiempresa** e **recuperação de falhas**.
- Execução real da interface nativa Windows (`PySide6`) e fluxo cooperativo interdisciplinar com medição objetiva de tempo, cliques, intervenções, perguntas e retrabalho.
- Verificação em ambiente Windows limpo (sem Python, sem Microsoft Office e sem Docker), upgrade assistido `1.2.0 -> 2.0.0` com backup automático prévio e desinstalação preservando dados locais.
- Sonda real controlada com **Ollama local** (`qwen3.5:4b` e `qwen3:4b`) e validação de queda segura quando o endpoint local não responde.
- Varredura de vulnerabilidades na API pública **OSV** (`https://api.osv.dev/v1/querybatch`) sobre todos os **64 componentes PyPI** do SBOM CycloneDX `1.6`.
- Auditoria visual automatizada (`pypdfium2`, `python-pptx`, WCAG `>= 4.5:1`) e inspeção humana direta das páginas, slides, dashboard HTML, diagrama SVG e telas da aplicação.

---

## 2. Bateria Cega em 10 Empresas Inéditas e Controles Transversais

Arquivo da bateria: [`tests/test_final_homologation_blind_battery.py`](../tests/test_final_homologation_blind_battery.py) — executado com bloqueio explícito de conexões HTTP externas (`httpx.Client.send` interceptado), garantindo operação 100% offline determinística. Resultado: **3 passed in 9.94s**.

| # | Empresa Simulada (Inédita no Código) | Segmento / Estrutura | Escopos e Vetores Verificados |
| :-: | :--- | :--- | :--- |
| 1 | FundiNorte Metalurgia Pesada S.A. | Indústria (CNAE `2451-2/00`, 180 func.) | Engenharia ISO 9001 (`processos`, `sipoc_bpmn`, `nc_5w2h`, `riscos_fmea`, `capa_8d`), SPC (`Cpk > 2.0`), FMEA AP e enquadramento `NR-04` (SESMT), `NR-05`, `NR-12`, `NR-14`, `NR-15`. |
| 2 | Rede Mercantil Sul Varejo Ltda | Comércio multiestabelecimento (140 func.) | Isolamento entre `Filial Centro` e `Centro de Distribuição` (NR-11); rejeição de regra condicional inválida e cálculo automático em formulário (`90.0%`). |
| 3 | ClearTech Facilities e Limpeza Predial Ltda | Serviços sem fábrica (55 func.) | Trabalho em altura (`NR-35`) e produtos químicos sem depender de perfil fabril. |
| 4 | Clínica Diagnóstica VidaPlena Ltda | Saúde (CNAE `8630-5/02`, 64 func.) | `NR-32` / biossegurança e mascaramento LGPD de CPF e e-mail via `lgpd_contextual_nlp_execute`. |
| 5 | ObraForte Engenharia Civil Ltda | Construção civil | Enquadramento `NR-18`, `NR-35`, `NR-10` com rastreamento de vigência normativa (`vigencia_status`). |
| 6 | NuvemBase Sistemas Corporativos S.A. | Tecnologia (dados heterogêneos) | Leitura de XLSX com cabeçalho deslocado, junção multifonte, conversão de unidade e cálculo exato validado contra `Decimal`. |
| 7 | RotaLivre Transportes Rodoviários S.A. | Logística (210 func.) | Queda de indicador (`84,5%`) disparando cooperação interdisciplinar + exportação editorial PDF/PPTX aprovada no QA visual. |
| 8 | Fazenda Serra Verde Agronegócio Ltda | Agricultura (CNAE `0115-6/00`, 35 func.) | `NR-31` detectada pelo setor/CNAE e emissão de `indispensable_questions` quando faltam planilhas para cálculo. |
| 9 | Grupo Polar Refrigeração Ltda | Controle de isolamento | Zero vazamento de documentos ou hits de busca (`global_search`) vindos de outras empresas cadastradas. |
| 10 | Oficina Mecânica Irmãos Prado ME | Baixa presença digital / microempresa | Cadastro e fluxo funcional apenas com texto operacional simples enviado pelo usuário. |

### Auditorias Complementares da Mesma Bateria
- **Cursos completos de 2h (3 módulos, 4 questões) e 8h (8 módulos, 10 questões):** `TimeBudget`, grafo pedagógico `LearningGraph` com 100% de cobertura dos objetivos, `audit_cross_material_consistency`, apostila PDF e apresentação PPTX aprovados.
- **Segurança, Privacidade e Backup:** Prompt injection mantido inerte como dado; injeção de fórmula Excel neutralizada com prefixo seguro (`'`); envio à nuvem bloqueado para documentos `[local]`; erro de rede degradado sem falha; ataque Zip Slip rejeitado na restauração de snapshot; `.env` e credenciais excluídos dos snapshots.

---

## 3. Telemetria Real na Interface Desktop e Comparativo de Automação

Executada em ambiente Windows com a classe real `native_main.Window`, utilizando `measure_automation_metrics` sobre trabalhos cooperativos reais sem IA externa (`ExecutionProfile.SYMBOLIC`):

| Empresa Simulada | Tempo de Execução | Etapas / Domínios | Vínculos Cruzados | Operação Humana | Cliques | Intervenções / Perguntas / Retrabalho | Economia vs. Baseline Manual |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Clínica Diagnóstica VidaPlena Ltda | `0,98 s` | `4` etapas / `3` domínios | `3` | `3,5 min` | `3` | `1` intervenção / `0` perguntas / `0` retrabalhos | `186,5 min` (`98,2%`, de `190 min` / `82` cliques) |
| FundiNorte Metalurgia Pesada S.A. | `0,99 s` | `5` etapas / `3` domínios | `6` | `3,5 min` | `3` | `1` intervenção / `0` perguntas / `0` retrabalhos | `226,5 min` (`98,5%`, de `230 min` / `100` cliques) |

---

## 4. Instalação Limpa no Windows, Upgrade, Rollback e Hardware

Verificação executada com o instalador congelado (`verify_clean_windows_install.ps1`) em máquina Windows x64 (`Windows 2025Server AMD64`, `63,9 GB` RAM, CPU-only sem GPU dedicada):

- **Instalação silenciosa limpa:** `649` arquivos instalados, `352,87 MB` em disco, **0** dependências externas exigidas (sem Python, sem Office, sem Docker).
- **Abertura fria do executável congelado (`PortalSGI.exe`):** `5,10 s` com pico de memória de `215,7 MB`.
- **Upgrade `1.2.0 -> 2.0.0`:** Geração automática de snapshot ZIP antes da atualização, preservação de bancos/empresas e restauração com proteção de rollback.
- **Desinstalação silenciosa limpa:** Remoção dos binários preservando intactos os arquivos de trabalho em `.portal_sgi`.

---

## 5. Teste Controlado com Ollama Local e Queda Segura

Modelos locais identificados em `http://127.0.0.1:11434`: `qwen3.5:4b`, `qwen3:4b`, `translategemma:4b`, `translategemma:12b`, `nomic-embed-text:latest`, `all-minilm:latest`.

- **Modo CPU-only com `think: false` (mesmo parâmetro padrão usado por `sgi/ai_router.py`):**
  - `qwen3.5:4b` respondeu em **`3,21 s`** com texto coerente em português sobre ISO 9001 seção 8.5.
  - `qwen3:4b` respondeu em **`9,01 s`**.
- **Observação operacional importante:** Sem `think: false` e em carregamento frio sem GPU dedicada, modelos da família `qwen3`/`qwen3.5` consomem orçamento de tokens/tempo em raciocínio interno (podendo atingir timeout em 90 s). Por isso o roteador do Portal SGI já envia `"think": False` por padrão nas chamadas ao Ollama.
- **Endpoint local inalcançável (`http://127.0.0.1:19999`):** `ConnectTimeout` tratado sem travar a aplicação, mantendo todas as funções determinísticas operacionais.

---

## 6. Varredura de Vulnerabilidades do SBOM na API OSV

- **SBOM auditado:** [`docs/exemplos_entrega_2.0.0/sbom-portal-sgi-2.0.0.cdx.json`](exemplos_entrega_2.0.0/sbom-portal-sgi-2.0.0.cdx.json) (CycloneDX `1.6`, `64` componentes PyPI, `16` rótulos de licença em [`LICENCAS_TERCEIROS.txt`](exemplos_entrega_2.0.0/LICENCAS_TERCEIROS.txt)).
- **Consulta em lote:** `64 / 64` componentes consultados com sucesso em `https://api.osv.dev/v1/querybatch`.
- **Resultado objetivo:**
  - **`62` de `64` pacotes** não apresentaram avisos registrados no OSV.
  - **`pillow 12.3.0`** retornou **`62` avisos** no OSV (por exemplo `GHSA-22hg-r758-rrw9` / `CVE-2026-112390`, severidade `HIGH`, envolvendo processamento de imagens TIFF/MIC). Mitigação imediata recomendada: manter a abertura restrita a documentos confiáveis do acervo corporativo e atualizar `pillow` no próximo ciclo de manutenção.
  - **`pip 25.0.1`** retornou **`12` avisos** (por exemplo `GHSA-4xh5-x5gv-qwph` / `CVE-2025-8869`, severidade `MODERATE`). Impacto prático na versão distribuída é **residual**, pois `pip` é ferramenta do ambiente de empacotamento e não é exposta à usuária no executável congelado.

---

## 7. Auditoria Visual e Exemplos Sanitizados de Entrega

Os exemplos gerados exclusivamente com dados fictícios/simulados estão reunidos em [`docs/exemplos_entrega_2.0.0/`](exemplos_entrega_2.0.0/):

- [`Relatorio-Executivo-Exemplo.pdf`](exemplos_entrega_2.0.0/Relatorio-Executivo-Exemplo.pdf) (`3` páginas) — `audit_pdf_visual_quality` aprovado (`0` issues).
- [`Apostila-2h-Exemplo.pdf`](exemplos_entrega_2.0.0/Apostila-2h-Exemplo.pdf) (`3` páginas) — `audit_pdf_visual_quality` aprovado (`0` issues).
- [`Apostila-8h-Exemplo.pdf`](exemplos_entrega_2.0.0/Apostila-8h-Exemplo.pdf) (`4` páginas) — `audit_pdf_visual_quality` aprovado (`0` issues). *Nota visual observada na inspeção direta de PNG:* no gráfico de carga horária com 8 módulos na mesma barra horizontal, os rótulos curtos do eixo X (`M1: ...` a `M8: ...`) ficam próximos e podem se encostar levemente; o conteúdo dos módulos e das páginas internas permanece legível e sem cortes.
- [`Apresentacao-Exemplo.pptx`](exemplos_entrega_2.0.0/Apresentacao-Exemplo.pptx) (`6` slides) — `audit_pptx_visual_quality` aprovado (`0` issues).
- [`Formulario-Operacional-Exemplo.pdf`](exemplos_entrega_2.0.0/Formulario-Operacional-Exemplo.pdf) (`1` página) — `audit_pdf_visual_quality` aprovado (`0` issues).
- [`Dashboard-Executivo-Exemplo.html`](exemplos_entrega_2.0.0/Dashboard-Executivo-Exemplo.html) e [`Diagrama-Processo-Exemplo.svg`](exemplos_entrega_2.0.0/Diagrama-Processo-Exemplo.svg) — renderizados e inspecionados visualmente com contraste WCAG `>= 4.5:1` (`7,0:1` a `15,63:1` em todas as verificações).
- **Telas reais do aplicativo Windows:** capturadas sem `offscreen` usando fontes nativas do sistema nas abas de rotina, revisão e acessibilidade (`1024x680` com texto `115%` e Alto Contraste), legíveis e sem sobreposição de botões.

---

## 8. Decisão de Homologação e Pendências Comerciais

- **Status Técnico (Build `2.0.0`):** **Apto para entrega final** conforme escopo contratado nos 4 pacotes de agentes, cooperação de rotina, qualidade visual e empacotamento Windows x64.
- **Confirmações que cabem à contratante (não declaradas unilateralmente aqui):**
  1. Aceite formal após teste em sua estação Windows definitiva com acervos reais (ex.: Vesper e Vent Rio).
  2. Fornecimento de textos licenciados caso deseje critérios completos da `ISO/IEC 80079-34`.
  3. Definição comercial sobre o item opcional do Áudio 4 (*vídeo finalizado e materiais de divulgação externos* além da apostila, slides com notas de locução e roteiro já entregues).
