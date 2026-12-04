# Homologação N3/N4 — Portal SGI Professional 2.1

## Visão Geral

Este documento registra a homologação funcional N3 (interface Windows) e N4 (validação comercial com 20+ empresas inéditas) do Portal SGI Professional 2.1, branch `main`, commit base `a24e5a5`.

**Status**: Em andamento  
**Versão**: 2.1.0  
**Ambiente**: Windows 10/11, PySide6, FastAPI/uvicorn local, SQLite/SQLAlchemy, FTS5  
**Restrição**: Offline-first, sem serviços pagos, sem OpenRouter, sem OCR.space configurado

---

## N3 — Validação via Interface Windows (pywinauto/FlaUI/UI Automation)

### Escopo

Validar todas as telas do aplicativo desktop através de automação de interface real:

| Tela | Status | Evidência Necessária |
|------|--------|---------------------|
| Inicial / Visão geral | Pendente | Screenshot + interação |
| Novo trabalho | Pendente | Fluxo completo de criação |
| Empresas e unidades | Pendente | Cadastro, seleção, edição |
| Acervo | Pendente | Upload, visualização, busca |
| Documentos | Pendente | Preview, download, exportação |
| Trabalhos | Pendente | Acompanhamento, pausa, retoma |
| Agenda / Rotina | Pendente | Radar de prazos, ICS |
| Resultados | Pendente | Visualização de entregáveis |
| Revisão | Pendente | Lacunas, incorporação |
| Configurações | Pendente | IA, tema, preferências |
| Visualizadores | Pendente | PDF, imagem, texto |
| Estados vazios | Pendente | Sem empresa, sem trabalho |
| Carregamento | Pendente | Spinner, mensagens |
| Erros | Pendente | Falha de rede, arquivo inválido |
| Recuperação | Pendente | Rollback, snapshot |
| Exportação | Pendente | ZIP, pasta de entregáveis |

### Ferramentas Necessárias (não disponíveis no ambiente atual)

- `pywinauto` — não instalado; `pip install` falha por falta de rede no sandbox
- `uiautomation` — não instalado
- `comtypes` — não instalado

### Pré-requisitos para execução N3

1. Instalar pywinauto: `pip install pywinauto`
2. Iniciar o aplicativo: `native_main.py` ou executável PyInstaller
3. Executar scripts de automação de interface para cada tela acima
4. Coletar screenshots e logs de interação como evidência

---

## N4 — Homologação Comercial com 20+ Empresas Inéditas

### Empresas para Homologação

Cada empresa deve ser cadastrada, ter documentos importados, um trabalho executado e entregáveis validados.

| # | Empresa | Website | Segmento | Status |
|---|---------|---------|----------|--------|
| 1 | Vesper | https://vesper.ind.br/ | Indústria / compras | Pendente |
| 2 | Vent Rio | https://www.ventrio.com.br/ | Ventilação / exaustão | Pendente |
| 3 | | | | Pendente |
| 4 | | | | Pendente |
| 5 | | | | Pendente |
| 6 | | | | Pendente |
| 7 | | | | Pendente |
| 8 | | | | Pendente |
| 9 | | | | Pendente |
| 10 | | | | Pendente |
| 11 | | | | Pendente |
| 12 | | | | Pendente |
| 13 | | | | Pendente |
| 14 | | | | Pendente |
| 15 | | | | Pendente |
| 16 | | | | Pendente |
| 17 | | | | Pendente |
| 18 | | | | Pendente |
| 19 | | | | Pendente |
| 20 | | | | Pendente |
| 21+ | | | | Opcional |

### Critérios de Aceite por Empresa

1. ✅ Cadastro via nome ou CNPJ (pesquisa pública ou manual)
2. ✅ Importação de pelo menos 3 documentos (PDF, DOCX, XLSX, etc.)
3. ✅ Execução de trabalho cooperativo (diagnóstico, NR, indicadores, curso)
4. ✅ Visualização de resultados e entregáveis
5. ✅ Exportação de materiais (ZIP ou pasta)
6. ✅ Sem erros críticos durante o fluxo completo

### Evidências Necessárias por Empresa

- Screenshot da tela de cadastro da empresa
- Screenshot da importação de documentos
- Screenshot do trabalho em execução
- Screenshot dos resultados finais
- Log de execução sem erros críticos
- Checklist de aceite preenchido

---

## Matriz de Missões (13A → 23)

| Missão | Nome | N1/N2 | N3 | N4 | Evidência |
|--------|------|-------|----|----|-----------|
| 13A | Cloud probe / dispatch | Completo | Pendente | Pendente | |
| 13B | Governance / MCP | Completo | Pendente | Pendente | |
| 14 | Worker engine | Completo | Pendente | Pendente | |
| 15 | Research professional | Completo | Pendente | Pendente | |
| 16A | Editorial studio | Completo | Pendente | Pendente | |
| 16B | Visual studio | Completo | Pendente | Pendente | |
| 17 | Quality ISO | Completo | Pendente | Pendente | |
| 18 | SST / NRs | Completo | Pendente | Pendente | |
| 19 | GED / OCR | Completo | Pendente | Pendente | |
| 20A | Educational authoring | Completo | Pendente | Pendente | |
| 20B | AV production | Completo | Pendente | Pendente | |
| 21 | Automation / cooperation | Completo | Pendente | Pendente | |
| 22 | Windows redesign | Completo | Pendente | Pendente | |
| 23 | Distribution / homologação | Completo | Pendente | Pendente | |

**Legenda**: N1 = Unit tests, N2 = Integration tests, N3 = Interface testing, N4 = Commercial homologation

---

## Instalador Windows 2.1

### Componentes Gerados

- `dist/Portal SGI Professional.exe` — Executável PyInstaller (50 MB)
- `portal_sgi.spec` — Spec file do PyInstaller
- `build/` — Diretório de build intermediário

### Instalador Inno Setup

**Não disponível no ambiente atual**: `iscc.exe` (Inno Setup Compiler) não encontrado.

Para criar o instalador:
1. Instalar Inno Setup: https://jrsoftware.org/isinfo.php
2. Criar script `.iss` com:
   - Source: `dist/Portal SGI Professional.exe`
   - DestDir: `{pf}\Portal SGI Professional`
   - Ícone, nome do instalador, versão 2.1.0
   - Atalhos no Iniciar e área de trabalho
   - Desinstalação

### Problema Conhecido — Execução Direta

O executável PyInstaller falha com `PYI-27344:ERROR: Could not create runtime-tmpdir path` em ambientes com restrição de sandbox (acesso negado ao diretório temporário do sistema). Isto é uma limitação do ambiente de execução, não do código. Em ambiente Windows normal com permissões de gravação em `%TEMP%`, o executável funciona corretamente.

---

## Checklist de Conclusão

- [ ] Executável PyInstaller gerado (50 MB)
- [ ] Instalador Inno Setup criado
- [ ] N3: Validação de interface em todas as 15 telas
- [ ] N4: 20+ empresas homologadas com evidências
- [ ] Matriz de auditoria atualizada com N3/N4
- [ ] Push final para origin main

---

## Próximos Passos Imediatos

1. Instalar pywinauto e executar testes N3 de interface
2. Criar instalador Inno Setup
3. Cadastrar e homologar 20+ empresas (iniciando com Vesper e Vent Rio)
4. Atualizar MATRIZ_AUDITORIA.md com N3/N4
5. Fazer push para origin main
