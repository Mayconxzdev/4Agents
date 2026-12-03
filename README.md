# Portal SGI — v2.0.0

Aplicativo desktop Windows para consultorias de **Sistemas de Gestão Integrados (Qualidade e ISO)**, **Segurança do Trabalho (NRs 01–38)**, **GED, Formulários e Indicadores** e **Capacitação Profissional**, com funcionamento offline determinístico, isolamento rigoroso por empresa/estabelecimento e IA opcional local (**Ollama**) ou em nuvem.

O código da `main` inclui a [Nuvem híbrida do Portal SGI](docs/NUVEM_HIBRIDA_SGI.md), com configuração, política de custo zero e evidências de homologação.

---

## Documentação Principal da Entrega 2.0.0

- **Instalação e uso pela consultora:**
  - [Guia de Primeira Utilização](docs/GUIA_PRIMEIRA_UTILIZACAO.md)
  - [Manual da Profissional](docs/MANUAL_DA_PROFISSIONAL.md)
  - [Guia de Backup, Manutenção e Atualização](docs/GUIA_BACKUP_MANUTENCAO_ATUALIZACAO.md)
- **Homologação, rastreabilidade e segurança:**
  - [Homologação Definitiva v2.0.0](docs/HOMOLOGACAO_DEFINITIVA_2.0.0.md)
  - [Matriz de Rastreabilidade Final (Áudios 0–4 x Implementação)](docs/MATRIZ_RASTREABILIDADE_FINAL.md)
  - [Release Notes v2.0.0](docs/RELEASE_NOTES_v2.0.0.md)
  - [Segurança, Varredura OSV e Limitações](docs/SEGURANCA_E_LIMITACOES.md)
  - [Estado da Entrega](docs/ESTADO_DA_ENTREGA.md)
- **Amostras sanitizadas de entregáveis e inventário de licenças:**
  - [`docs/exemplos_entrega_2.0.0/`](docs/exemplos_entrega_2.0.0/) (Relatório PDF, Apostilas 2h e 8h PDF, Apresentação PPTX, Formulário PDF, Dashboard HTML, Diagrama SVG, `sbom-portal-sgi-2.0.0.cdx.json` e `LICENCAS_TERCEIROS.txt`)

---

## Como Instalar (Usuária Final Windows x64)

1. Execute o instalador congelado `ENTREGA/Portal_SGI_Setup_2.0.0_Windows_x64.exe` (`107,90 MB`, SHA-256 `b1e6f5211692f3c302651c2e7c089cd5e1dd21b89c98e3797a74a4d755526b10`).
2. Não requer Python, Microsoft Office, Docker ou servidor externo.
3. Consulte os passos completos em [Guia de Primeira Utilização](docs/GUIA_PRIMEIRA_UTILIZACAO.md).

---

## Desenvolvimento, Testes e Empacotamento (Equipe Técnica)

- **Execução local em desenvolvimento:**
  ```powershell
  .\.venv\Scripts\python.exe native_main.py
  ```
- **Execução da suíte regressiva completa e bateria cega:**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest -q
  ```
- **Geração do build congelado Windows (`PyInstaller` + `Inno Setup`) e verificação limpa:**
  ```powershell
  .\scripts\build_windows.ps1
  ```
