# Guia de Primeira Utilização — Portal SGI v2.0.0

Este guia conduz você do zero até o primeiro trabalho completo entregue no Windows em menos de 10 minutos.

---

## 1. Requisitos e Instalação

- **Sistema operacional:** Windows 10 ou Windows 11 (64 bits).
- **O que você NÃO precisa instalar:** Python, Microsoft Office, Docker ou bancos de dados externos — tudo já vai empacotado no instalador.
- **Passo a passo:**
  1. Dê um duplo clique em `Portal_SGI_Setup_2.0.0_Windows_x64.exe`.
  2. Siga o assistente padrão (`Avançar` -> `Instalar` -> `Concluir`).
  3. Se o computador já possuía a versão `1.2.0`, o instalador preservará suas empresas e o Portal SGI criará automaticamente um backup de segurança antes de atualizar os dados.

---

## 2. Primeira Abertura e Checagem Rápida

1. Abra o **Portal SGI** pelo atalho da Área de Trabalho ou Menu Iniciar.
2. Na primeira inicialização, o **Assistente inicial** apresenta um resumo rápido de uso (você pode reabri-lo depois em **Configurações -> Assistente inicial**).
3. Pressione **`F1`** (ou clique em **Diagnóstico** no canto superior direito) e confirme se os itens essenciais estão verdes:
   - Banco local e busca instantânea FTS5 ativos;
   - Leitura de PDFs (`pypdfium2`) e OCR prontos;
   - Espaço livre em disco acima de `2 GB`.

---

## 3. Escolhendo como Trabalhar (Sem IA ou com IA Opcional)

Você pode começar imediatamente no modo offline padrão, sem configurar nada:

- **Sem IA externa (Recomendado para começar rápido):** Leitura de documentos, cálculo estatístico/indicadores, enquadramento de NRs, formulários, matrizes, estruturação de cursos e exportações PDF/PPTX/XLSX/DOCX funcionam na hora, em segundos.
- **Com IA local gratuita (Privacidade máxima via Ollama):**
  - Se você já instalou o aplicativo **Ollama** no Windows e baixou um modelo leve (como `qwen3.5:4b` ou `qwen3:4b`), o Portal SGI detectará automaticamente na barra inferior (`Local: ...`).
  - *Dica prática para computadores sem placa de vídeo dedicada:* dê preferência a `qwen3.5:4b` ou `qwen3:4b`. O Portal SGI já configura automaticamente respostas objetivas sem travar em raciocínio longo.
- **Com IA em nuvem (Opcional):** Em **Configurações**, conecte uma chave de API se desejar usar modelos em nuvem apenas para arquivos **não marcados como `[local]`**.

---

## 4. Seu Primeiro Trabalho em 4 Passos

1. Clique em **`+ Empresa`** no topo e preencha o nome da empresa, CNPJ, CNAE e descrição da operação (pode usar uma empresa fictícia para treinar primeiro).
2. Abra **Revisão e acervo**, clique em **Importar em lote** e selecione um procedimento ou planilha de exemplo da empresa.
3. Pressione **`Ctrl+N`** (ou clique em **Novo trabalho**), escolha ou digite um objetivo — por exemplo: *"Diagnosticar NRs aplicáveis ao CNAE e montar plano de ação 5W2H para os pontos críticos"* — e clique em iniciar.
4. Quando o status mudar para **aguardando revisão**, abra o resultado, confira as entregas e clique em **Exportar** para gerar o Relatório em PDF, a Apresentação em PowerPoint ou a Apostila.
