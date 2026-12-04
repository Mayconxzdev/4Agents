# Estado da Entrega — Portal SGI v2.0.0 (02/12/2026)

**Versão candidata congelada e homologada tecnicamente:** `2.0.0` (binário baseado no commit `45d9395`).  
**Instalador Windows x64:** `ENTREGA/Portal_SGI_Setup_2.0.0_Windows_x64.exe` (`107,90 MB`, SHA-256 `b1e6f5211692f3c302651c2e7c089cd5e1dd21b89c98e3797a74a4d755526b10`).

---

## Resumo do Estado Atual

- **Cobertura funcional completa dos 4 domínios dos áudios originais:** Qualidade/ISO (`Agente 01`), Segurança do Trabalho/NRs 01–38 (`Agente 02`), GED/Formulários/Indicadores (`Agente 03`) e Capacitação/Cursos (`Agente 04`), integrados ao núcleo cooperativo de rotina e automação.
- **Testes automatizados e bateria cega:** Suíte integral aprovada em regressão (**`262 passed, 0 failed`** em `256,78 s`), incluindo [`tests/test_final_homologation_blind_battery.py`](../tests/test_final_homologation_blind_battery.py) com **10 empresas simuladas inéditas** em segmentos distintos (Indústria, Comércio multiestabelecimento, Serviços, Saúde, Construção, Tecnologia, Logística, Agricultura, Isolamento e Baixa presença digital), cursos 2h/8h e segurança.
- **Verificação real Windows e IA local:** Instalador testado em instalação limpa sem Python/Office/Docker (`352,87 MB`, `649` arquivos, abertura fria `5,10 s`), upgrade `1.2.0 -> 2.0.0` com backup ZIP automático, desinstalação preservando dados, sonda real com Ollama (`qwen3.5:4b` em `3,21 s` e `qwen3:4b` em `9,01 s`) e varredura OSV de todos os `64` pacotes do SBOM.
- **Exemplos e manuais finais publicados:** Dossiê em [`HOMOLOGACAO_DEFINITIVA_2.0.0.md`](HOMOLOGACAO_DEFINITIVA_2.0.0.md), matriz de rastreabilidade em [`MATRIZ_RASTREABILIDADE_FINAL.md`](MATRIZ_RASTREABILIDADE_FINAL.md), manuais da usuária e kit de exemplos sanitizados em [`docs/exemplos_entrega_2.0.0/`](exemplos_entrega_2.0.0/).

## O que Depende de Confirmação Comercial da Contratante
- Validação em estação Windows da contratante com acervos reais (ex.: Vesper e Vent Rio).
- Fornecimento de texto normativo licenciado caso deseje uso literal da `ISO/IEC 80079-34`.
- Confirmação de escopo quanto a vídeo MP4 final/divulgação externa (item pedido como *"se possível"* no Áudio 4).


## Estado do workspace — Missão 13A (03/12/2026)

Main local sobre c8fbf677, alterações não commitadas; sem push. Regressão de código 326 aprovados, 1 ignorado. Descoberta pública real e teste GUI Windows offline de quatro domínios concluídos; inferência multicloud, benchmark remoto, modalidades adicionais e revisão independente pendentes. Estado da fase: **parcial, não homologada comercialmente**. O binário congelado v2.0.0 não foi reconstruído e não representa essas alterações. Consulte [relatório da fase](evolucao/FASE_13A/REVISAO_EXECUCAO_2026-12-03.md).


## Missao 13B - 03/12/2026

main local com 13A preservada. Discovery Lab: descoberta publica e lexical, metadados versionados, qualificacao/aprovacao/habilitacao, revogacao e rollback; integridade documental demonstrada no Windows com dados sinteticos. Regressao 347 passed, 1 skipped. Adaptador MCP loopback restrito testado; sandbox de terceiros, OAuth/transporte externo e homologacao comercial nao concluidos. Instalador congelado v2.0.0 inalterado. Ver docs/evolucao/FASE_13B/REVISAO_EXECUCAO_2026-12-03.md e GUIA_EXTENSAO.md.

## Missao 14 - 04/12/2026

Worker especializado separado, sobre a mesma base SQLite: envelope versionado com HMAC, lease, progresso, cancelamento cooperativo, retomada apos morte, checksum de entrada e saida, retry limitado, TTL e isolamento por empresa/escopo. Rasterizacao real de PDF (pypdfium2) executada em processo separado no Windows: 6 paginas em 547 ms contra 562 ms no modo local, 6/6 hashes conferidos; cancelamento e retomada comprovados. O app abre sem worker e sem rede. Hospedagem remota gratuita nao foi homologada: nenhuma conta autorizada e nenhuma opcao verificada oferece CPU/OCR sustentavel sem cartao. Instalador congelado v2.0.0 inalterado. Ver docs/evolucao/FASE_14/README.md.
