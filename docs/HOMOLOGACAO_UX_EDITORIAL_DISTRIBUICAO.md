# Homologação — Experiência Windows Nativa, Sistema Editorial Adaptativo e Distribuição 2.0.0

**Data da homologação:** 02/12/2026  
**Versão distribuída:** Portal SGI `2.0.0` (Windows x64)  
**Instalador gerado:** `ENTREGA/Portal_SGI_Setup_2.0.0_Windows_x64.exe` (`107,90 MB`, SHA-256 `b1e6f5211692f3c302651c2e7c089cd5e1dd21b89c98e3797a74a4d755526b10`)

---

## 1. Pesquisa Aplicada de UX, Acessibilidade, Design Editorial e Empacotamento

Foram combinadas referências técnicas de interface nativa Windows (PySide6 / WinUI 3 / High-DPI / QAccessible), padrões de acessibilidade **WCAG 2.2 AA / AAA**, auditoria automática de renderização documental (`pypdfium2` + estatísticas de imagem + inspeção visual humana de PNGs) e busca ao catálogo aberto `skills.sh`:
- **Skills utilizadas e referenciadas:**
  - Localmente no fluxo de projeto e auditoria: `impeccable`, `accessibility-a11y-audit`, `release-readiness` e `find-skills`.
  - Catálogo `skills.sh` consultado via `npx -y skills find`: `nextlevelbuilder/ui-ux-pro-max-skill@ui-ux-pro-max` (486,1K instalações), `travisjneuman/.claude@document-skills` (3,3K instalações), `eyadsibai/ltk@document-processing` (1,3K instalações), `github/awesome-copilot@penpot-uiux-design` (13K instalações) e `joey-1123/opencode-v2-skills@py-side6-gui-design`. As regras aplicáveis de contraste, hierarquia tipográfica, divulgação progressiva e revisão visual foram implementadas nativamente em Python/PySide6 sem acoplar código externo não auditado.

---

## 2. Experiência Windows Nativa para Uso Não Técnico

Arquivo principal de UX moderna: [native_ux_polish.py](file:///c:/Users/Projeto3/Desktop/Gui/native_ux_polish.py) integrado em [native_main.py](file:///c:/Users/Projeto3/Desktop/Gui/native_main.py) e [native_routine_ui.py](file:///c:/Users/Projeto3/Desktop/Gui/native_routine_ui.py).

- **Aplicativo Windows 100% nativo:** PySide6 desktop sem servidor HTTP obrigatório, sem abrir navegador e sem exigir senha própria do aplicativo.
- **Inicialização rápida e primeira utilização assistida (`first_run_onboarding_dialog`):** detecta automaticamente hardware/prontidão offline e permite cadastrar a primeira empresa e vincular uma pasta de documentos em uma única janela acolhedora.
- **Entrada natural e importação em 1 clique na *Visão geral*:** barra **Trabalho cooperativo automático (sem escolher agente ou ferramenta)** acompanhada do botão **Importar arquivos**, além do indicador contextual de **Pendências** quando a empresa ativa possui alertas no Radar.
- **Busca global instantânea (`Ctrl+K` / botão `Buscar`):** pesquisa em tempo real empresas, documentos indexados, trabalhos executados, pendências vencidas e cursos em rascunho em linguagem natural.
- **Atalhos e acessibilidade (`apply_ux_theme`, `build_stylesheet`):**
  - Atalhos `Ctrl+K` (Busca rápida), `Ctrl+N` (Novo trabalho) e `F1` (Diagnóstico simplificado).
  - Escalamento de fonte (**100%**, **115%**, **130%**) e modo **Alto Contraste (WCAG AAA)** persistidos em `ux_preferences.json`.
  - Foco visível em controles interativos e `AccessibleName` em campos e seletores principais.
- **Divulgação progressiva em *Configurações*:** opções técnicas avançadas (`Discovery Lab`) permanecem recolhidas por padrão atrás de uma caixa de seleção, mantendo na visão principal apenas aparência, diagnóstico, backup/rollback e IA opcional, preservando ainda os botões diretos `Criar backup` e `Restaurar backup em nova pasta` para compatibilidade integral com fluxos existentes.

---

## 3. Capacidade Editorial Adaptativa e QA Visual por Renderização Real

Módulos criados e atualizados: [sgi/editorial_design.py](file:///c:/Users/Projeto3/Desktop/Gui/sgi/editorial_design.py), [sgi/editorial_qa.py](file:///c:/Users/Projeto3/Desktop/Gui/sgi/editorial_qa.py) e [sgi/export_theme.py](file:///c:/Users/Projeto3/Desktop/Gui/sgi/export_theme.py).

### 3.1 Identidade visual adaptativa (fim do modelo único rígido)
`resolve_editorial_profile` adapta paleta, arquétipo de capa, escala tipográfica (`body_pt`, `leading_pt`, `slide_body_pt`) e densidade de síntese conforme **setor empresarial**, **finalidade do material**, **público-alvo** (`diretoria`, `auditoria`, `operacional`, `tecnico`) e **cor opcional da marca**. Todo perfil passa por `ensure_wcag_contrast`, corrigindo automaticamente cores claras demais para garantir contraste mínimo WCAG 2.2 AA (>= 4,5:1).

| Perfil testado na auditoria visual | Setor / Finalidade / Público | Arquétipo de capa | Primária / Acento | Contraste texto sobre branco |
|---|---|---|---|---:|
| **Clínico & Farmacêutico** (`saude_farma`) | Cadeia de frio / Relatório Executivo / Diretoria | `editorial_split` (coluna vertical + editorial claro) | `#0B3954` / `#087E8B` | **15,74:1** (muted `7,09:1`) |
| **Industrial & Engenharia** (`industria_manufatura`) | Metalurgia NR-12 / POP Técnico / Técnico | `technical_grid` (quadro técnico estruturado) | `#1E3A5F` / `#B45309` | **14,63:1** (muted `7,58:1`) |

### 3.2 Materiais editoriais gerados e inspecionados visualmente
Cada trabalho concluído pode gerar em um clique (na *Revisão Consolidada*, botão **Pacote editorial (PDF, Slides, Painel)** via `Service.export_editorial_suite`) ou individualmente:
1. **Relatório Executivo / Técnico (PDF)** com capa adaptativa, faixa de KPIs, tabelas zebradas com cabeçalho repetido, gráfico vetorial nativo, apêndice técnico separado e paginação dinâmica `Página X de Y`.
2. **Apostila do Participante (PDF)** com capa dividida, quadro de carga horária/módulos, gráfico vetorial de distribuição em minutos, blocos práticos aplicados e verificação de aprendizagem sem cabeçalhos órfãos.
3. **Apresentação Widescreen 16:9 (PPTX)** com 4 layouts distintos (capa dividida, roteiro em grade de cards, conteúdo com painel lateral de ponto-chave/KPI e encerramento) + notas do apresentador em todos os slides.
4. **Formulário Operacional Imprimível (PDF)** com caixas `[ ] C  [ ] NC  [ ] N/A`, campos de identificação e bloco de assinaturas.
5. **Dashboard Executivo Offline (HTML + SVG embutido)** com zero chamadas externas (`http`/`https`), grade responsiva de KPIs e gráfico SVG com linha de meta.
6. **Diagrama de Processo / Fluxo (SVG geométrico)** com etapas numeradas, responsáveis e setas alinhadas sem corte de texto.

### 3.3 Defeitos encontrados e corrigidos pela inspeção visual real
Não foi considerada aprovação apenas por "arquivo gerado": todas as telas desktop (em `1280×760` padrão e `1024×680` com texto a **115%** e **Alto Contraste**) e todas as páginas/slides renderizados via `pypdfium2` e Chromium headless foram inspecionados como imagens PNG. Três defeitos reais apareceram e foram corrigidos antes do fechamento:
1. **Corte vertical de cards em resolução compacta + fonte ampliada (`1024×680`, 115%, Alto Contraste):** os `QFrame#card` dentro de `QScrollArea` comprimiam a altura mínima. Corrigido definindo `QSizePolicy.Minimum` nos cards e `QVBoxLayout.SetMinimumSize` no layout de rolagem em [native_main.py](file:///c:/Users/Projeto3/Desktop/Gui/native_main.py).
2. **Alinhamento centralizado implícito e falta de acento em rótulos de shapes PPTX:** em `render_editorial_slides_pptx`, caixas de shapes arredondados herdavam centralização do PowerPoint e o rótulo `Tecnico` aparecia sem acento. Corrigido com `PP_ALIGN.LEFT` explícito e mapa `AUDIENCE_LABELS` acentuado (`Técnico`) em [sgi/editorial_design.py](file:///c:/Users/Projeto3/Desktop/Gui/sgi/editorial_design.py).
3. **Proximidade da legenda `Meta: 95.0` com o valor da última barra no dashboard HTML+SVG:** movida a legenda `— — Linha de Meta: 95.0` para o cabeçalho direito do quadro do gráfico SVG, garantindo separação clara dos rótulos numéricos.

---

## 4. Distribuição Windows 2.0.0, Diagnóstico, Backup/Rollback e SBOM

Módulos e scripts: [sgi/windows_distribution.py](file:///c:/Users/Projeto3/Desktop/Gui/sgi/windows_distribution.py), [scripts/build_windows.ps1](file:///c:/Users/Projeto3/Desktop/Gui/scripts/build_windows.ps1), [scripts/installer.iss](file:///c:/Users/Projeto3/Desktop/Gui/scripts/installer.iss) e [LEIA-ME.txt](file:///c:/Users/Projeto3/Desktop/Gui/LEIA-ME.txt).

### 4.1 Evidências reais do ensaio em ambiente Windows limpo e sem privilégios administrativos
Executado com `Portal_SGI_Setup_2.0.0_Windows_x64.exe` em pasta limpa (`%LOCALAPPDATA%` / usuário padrão, sem administrador) e executando `PortalSGI.exe` com **`PATH` restrito exclusivamente a diretórios do Windows** (sem Python, sem Microsoft Office, sem Docker, sem GPU dedicada):

| Métrica medida em execução real | Valor observado |
|---|---|
| Tamanho do instalador (`Portal_SGI_Setup_2.0.0_Windows_x64.exe`) | **107,90 MB** |
| Tamanho instalado descompactado em disco | **352,87 MB** (**649 arquivos**) |
| Tempo de instalação silenciosa (`/VERYSILENT`) | **23,54 s** |
| Tempo de abertura a frio (`--smoke`) do `PortalSGI.exe` isolado | **5,10 s** (`exit = 0`) |
| Pico de memória RAM medido durante inicialização e renderização | **215,7 MB** |
| Atualização simulada `1.2.0 → 2.0.0` (incluindo JSON com UTF-8 BOM no Windows) | **`upgrade_120_to_200_ok = true`** com snapshot ZIP automático antes de migrar |
| Desinstalação silenciosa real | **`uninstall_exit = 0`**, executável removido e **dados em `.portal_sgi` preservados** |
| Verificação do manifesto de integridade SHA-256 | **`valid = true`** (`649` arquivos conferidos, 0 ausentes, 0 divergentes) |
| Inventário de dependências (SBOM CycloneDX 1.6) | **`64` componentes** (`sbom-portal-sgi-2.0.0.cdx.json` + `LICENCAS_TERCEIROS.txt`) |

### 4.2 Defeito corrigido durante o ensaio real do instalador
- No primeiro ensaio com o `.exe` compilado, o simulador de atualização gravou `release_state.json` via PowerShell com UTF-8 BOM (`\ufeff`), fazendo `json.loads` falhar silenciosamente ao ler `encoding='utf-8'`. Todas as leituras de preferências, estado de atualização, rollback e manifesto em [sgi/windows_distribution.py](file:///c:/Users/Projeto3/Desktop/Gui/sgi/windows_distribution.py) foram alteradas para **`encoding='utf-8-sig'`**, recompilando o instalador e confirmando `upgrade_120_to_200_ok: true` e `rollback_last_upgrade` funcional nos testes.

### 4.3 Requisitos mínimos medidos e limitações reais de hardware
- **Requisitos mínimos práticos para uso completo offline (sem IA generativa):**
  - Sistema: **Windows 10 / Windows 11 x64** em conta comum de usuário (sem privilégios de administrador).
  - Memória RAM: **4 GB mínimos / 8 GB recomendados** (o Portal consome ~`215,7 MB` de pico na interface desktop + margem para planilhas/PDFs).
  - Armazenamento livre: **2 GB livres recomendados** (`352,87 MB` da aplicação instalada + banco SQLite, uploads, PDFs/DOCX/PPTX e snapshots pré-atualização).
  - Software prévio exigido: **nenhum** (não exige Python, Microsoft Office, Docker ou servidor web).
- **Limitações reais em máquinas modestas ou sem GPU dedicada:**
  - Sem GPU dedicada, o modo offline determinístico e todas as gerações de relatórios, apostilas, slides, formulários, dashboards, NRs e auditorias funcionam integralmente em CPU.
  - Caso o usuário opte posteriormente por ativar **IA generativa local (Ollama)** em equipamentos com menos de **16 GB de RAM** ou sem GPU dedicada, a inferência local ficará restrita a modelos compactos (ex.: 3B–4B) com maior latência de resposta por token, sendo preferível o modo determinístico local ou provedor em nuvem autorizado sob demanda.
  - O instalador atual não possui assinatura Authenticode comercial (SmartScreen do Windows pode exibir aviso de editor desconhecido na primeira execução enquanto não houver certificado EV/OV comercial).

---

## 5. Regressão Automatizada Completa

- **Suíte dedicada de UX, Editorial e Distribuição:** [tests/test_ux_editorial_distribution_suite.py](file:///c:/Users/Projeto3/Desktop/Gui/tests/test_ux_editorial_distribution_suite.py) — **4 passed**.
- **Regressão completa do repositório:** `pytest -q` após todas as correções finais — **259 passed, 0 failed** (0 testes pulados ou relaxados).
