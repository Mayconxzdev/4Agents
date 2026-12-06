# Portal SGI Professional 2.2.0 — Notas da Entrega Técnica

**06/12/2026 · Windows x64 · Escopo do freela confirmado**

## O que mudou em relação à 2.1

- **Diagnóstico de entrada universal:** uma tela antes do trabalho identifica perfil da empresa/unidade, estado de OCR/acervo, perguntas específicas dos quatro agentes e referências normativas públicas datadas. Não confunde CNAE, certificados e exposição real.
- **Revisões ISO atualizadas:** ISO 9001:2026 (16/09/2026), ISO 14001:2026 (15/04/2026), ISO 45001:2018 + emenda 2024, ISO/IEC 80079-34:2018, NR-01 vigência do capítulo 1.5 em 26/05/2026. A cliente deve usar cláusulas autorizadas/licenciadas quando exigidas.
- **Coordenação real entre os quatro especialistas:** preserva todas as áreas de um pedido natural (auditoria + NR + planilha/BI + formulário + curso), reconhece “Audite” e não inicia um atendimento incompleto sem insumos indispensáveis.
- **Isolamento e confiabilidade:** recusa unidade de outra empresa e evita considerar OCR incompleto como evidência legível. Referências de normas cadastradas permanecem separadas por cliente e não expõem cláusulas privadas na triagem.
- **Cursos com fonte:** o formato genérico do pedido não vira falso assunto técnico. O sistema usa o POP pertinente e recusa um tema específico não sustentado; mantém a barreira contra carga horária prometida sem material suficiente.
- **Interface:** reorganização dos comandos do trabalho em duas linhas, descrição com quebra adequada e contraste automático para o texto do progresso, sem rolagem horizontal desnecessária.
- **Sem vídeo narrado no freela:** gravações e TTS são complementos fora do escopo; não integram critérios de aceite nem a operação básica.

## Evidência técnica reproduzível

- Regressão integral Windows **609 testes aprovados**, 1 ignorado, 2 alertas de API deprecada, nenhuma falha (log `.qa_tmp/m24-full-regression.log`). Após ajuste visual, bateria focada **24 aprovados** e percurso GUI completo novamente aprovado.
- **20/20 clientes sintéticos de setores diversos** concluíram seus objetivos técnicos e exportaram materiais editáveis. O servidor bloqueou as conexões HTTP na execução offline dos testes.
- **9/9 telas Windows** abertas; fluxo natural pela GUI criou 43 arquivos de um único pedido envolvendo 4 agentes, e preservou lacunas reais para revisão.
- [Detalhes, reprodução, setores, fontes e capturas](evolucao/FASE_24/GENERALIZACAO_MULTIEMPRESA_2026-12-06.md).

## Pacotes previstos no diretório de entrega

`ENTREGA/Portal_SGI_Setup_2.2.0_Windows_x64.exe` (instalador NSIS).
`ENTREGA/Portal_SGI_2.2.0_Portatil_Windows_x64.zip` (distribuição portátil).
`ENTREGA/Distribuicao-2.2.0/` (manifesto SHA-256, CycloneDX, licenças).
`ENTREGA/Portal_SGI_Setup_2.2.0_manifest.json` (dados do compilador e hash).
`ENTREGA/Portal_SGI_2.2.0_Portatil_manifest.json` (hash e resultado de verificação).

Os artefatos só devem ser distribuídos se o manifesto SHA-256 do pacote definitivo confirmar sua integridade. **Não há assinatura digital comercial**. A proteção do Windows havia cancelado o teste real de instalação da versão 2.1; a 2.2 também precisa de teste em um computador de destino conforme políticas locais, sem desativar mecanismos de segurança.

## Pendências reais para N4

A aceitação do produto por uma consultora com casos de empresas **reais e autorizadas**, análise de adequação normativa e auditoria técnica por profissional habilitado; qualidade efetiva de cursos e materiais longos; confirmação de nuvem/infraestrutura somente em contas autorizadas; assinatura digital quando comercialmente exigida; conformidade de redistribuição Qt. **Nenhum sistema testa todas as empresas do mundo sem dados de contexto e revisão especializada.**

A publicação do código e a geração de ZIP/instalador comprovam uma **entrega candidata**, não certificação ISO, laudo SST ou validação comercial automática.


## Fechamento do build Windows 2.2.0

**Instalador NSIS**: `ENTREGA/Portal_SGI_Setup_2.2.0_Windows_x64.exe` — 102.550.461 bytes, SHA-256 `CD3084D6A4A4709FED1A43F21C7F55D63C3421E98A6AE2131B39103DBBE849EB`. Compilação final aprovada. Não assinado.

**ZIP portátil**: `ENTREGA/Portal_SGI_2.2.0_Portatil_Windows_x64.zip` — 144.393.287 bytes, SHA-256 `781102F358980D2C1179F4CED149EF37DC11A5A2D7CEBEF3E23B69D22245A2FA`. Validação independente da integridade dos **645 arquivos** contra o manifesto SHA-256 **aprovada**. Execução do EXE extraído ainda não aprovada.

**Auditoria de pacotes**: 54 dependências do ambiente isolado de release; `pip-audit` retornou **zero vulnerabilidades conhecidas** nesta consulta. Não comprova ausência de vulnerabilidades futuras ou conformidade legal com todas as licenças.

**Homologação silenciosa do instalador**: **FALHOU no ambiente Windows SERVIDOR**. Tentativa em 06/12/2026 às 15:27, `installed=false`, `frozen_app_smoke=false`, `uninstalled=false`, `data_preserved=true`. O Windows cancelou a execução antes de copiar arquivos, sem intervenção para desativar a proteção. Evidência local `.qa_tmp/installer-e2e-report.json`. **Não declarar a instalação pronta para qualquer PC**.

**Testes de código**: regressão integral **609 passed, 1 skipped, 2 warnings, 0 failures**, mais 24 testes de GUI após o último ajuste visual, com uma jornada integrada real de interface novamente aprovada. A análise do PyInstaller confirmou presença no pacote dos módulos `sgi.enterprise_readiness`, `sgi.routine_coordinator`, `sgi.native_service` e `sgi.course_builder`.

**Resultado:** candidata funcional no ambiente de desenvolvimento, com pacote íntegro e código aberto entregue; **N4 comercial/instalação final ainda dependente de ensaio autorizado em outro Windows e aceitação profissional**.
