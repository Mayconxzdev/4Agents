# Release Notes — Portal SGI v2.0.0

**Data de publicação:** 02/12/2026  
**Artefato principal Windows x64:** `Portal_SGI_Setup_2.0.0_Windows_x64.exe` (`107,90 MB`)  
**SHA-256:** `b1e6f5211692f3c302651c2e7c089cd5e1dd21b89c98e3797a74a4d755526b10`

---

## Principais Entregas da Versão 2.0.0

### 1. Quatro Agentes Profissionais Especializados
- **Agente 01 (Qualidade, ISO e Implementação):** Diagnóstico organizacional, requisitos ISO 9001/14001/45001, SIPOC, fluxogramas/BPMN, matrizes de riscos e evidências, FMEA com prioridade AP, controle estatístico SPC/Cpk, 5W2H, CAPA 8D e auditoria assistida.
- **Agente 02 (Segurança do Trabalho e NRs):** Investigação adaptativa das Normas Regulamentadoras NR-01 a NR-38 por estabelecimento, unidade, CNAE, atividades, equipamentos e exposições, com SESMT/CIPA, conferência de vigência/portarias MTE e Rule Packs declarativos versionados.
- **Agente 03 (GED, Formulários, Dados e Indicadores):** Importação unitária e em lote, OCR local, leitura de tabelas/planilhas com cabeçalhos deslocados e unidades heterogêneas, cálculos exatos com `Decimal`, busca híbrida FTS5/vetorial, mascaramento LGPD, formulários condicionais/fórmulas e painéis de indicadores.
- **Agente 04 (Capacitação e Cursos):** Construção assistida de cursos completos com validação de fontes, distribuição de carga horária (`TimeBudget`), cobertura de objetivos (`LearningGraph`), apostila PDF, slides PPTX com notas do instrutor e banco de questões com gabarito.

### 2. Cooperação Interdisciplinar e Automação da Rotina
- Planejamento automático de trabalhos simples ou multidomínio a partir de pedidos naturais ou desvios de indicadores.
- Pastas monitoradas autorizadas com importação incremental, deduplicação, detecção de revisão e análise de impactos.
- Radar de pendências, vencimentos e exportação de agenda `.ics`, mantendo a revisão humana consolidada obrigatória antes de incorporar ao acervo.

### 3. Ecossistema Tecnológico Adaptativo e UX Desktop Nativa
- Aplicativo nativo Windows em `PySide6` pronto para uso **sem Python, Microsoft Office ou Docker**.
- Busca global (`Ctrl+K`), atalhos (`Ctrl+N`, `F1`), diagnóstico simplificado de hardware, escala de texto `115%`, modo Alto Contraste WCAG e revelação progressiva (`Discovery Lab` recolhido por padrão).
- Geração editorial padronizada (PDF, PPTX 16:9, HTML, SVG, XLSX, DOCX) com verificação automatizada de contraste WCAG (`>= 4.5:1`), ausência de páginas em branco e prevenção de sobreposição.

### 4. Distribuição, Upgrade e Segurança
- Instalador Windows `Inno Setup` verificado em instalação limpa (`352,87 MB` / `649` arquivos / abertura fria em `5,10 s`), upgrade `1.2.0 -> 2.0.0` com backup ZIP automático e desinstalação preservando dados locais.
- SBOM CycloneDX `1.6` (`64` componentes, `16` licenças de terceiros) e manifesto de integridade por SHA-256.

---

## Notas de Segurança e Pontos de Atenção
- Documentos `[local]` permanecem bloqueados para provedores em nuvem e fórmulas Excel recebem neutralização automática.
- Varredura real na API OSV (`64/64` pacotes PyPI): `62` limpos; `pillow 12.3.0` (`62` avisos, ex.: `CVE-2026-112390`) e `pip 25.0.1` (ferramenta de build, `12` avisos, ex.: `CVE-2025-8869`). Recomenda-se importar apenas arquivos de origem corporativa confiável e atualizar `pillow` no próximo ciclo de manutenção.
- Confira a lista completa de validações pendentes de confirmação comercial em [`MATRIZ_RASTREABILIDADE_FINAL.md`](MATRIZ_RASTREABILIDADE_FINAL.md) e [`HOMOLOGACAO_DEFINITIVA_2.0.0.md`](HOMOLOGACAO_DEFINITIVA_2.0.0.md).
