# Guia de Backup, Manutenção e Atualização — Portal SGI v2.0.0

Este guia explica onde os dados das suas empresas ficam armazenados, como criar cópias de segurança, como restaurar backups sem risco e o que acontece ao atualizar ou desinstalar o aplicativo.

---

## 1. Onde Ficam os Dados

- Os bancos de dados de empresas, acervos, revisões, trabalhos e memórias ficam guardados em pasta local do usuário (exibida em **Configurações -> Saúde do computador, backup e restauração -> Pasta de dados local** e acessível pelo botão **Abrir pasta de dados**).
- Os arquivos do programa (executável e bibliotecas) ficam separados na pasta de instalação do Windows (`Program Files`). Por isso, atualizar ou desinstalar o aplicativo **não apaga sua pasta de dados `.portal_sgi`**.

---

## 2. Como Fazer Backup Manual

1. Abra a aba **Configurações**.
2. Na caixa **Saúde do computador, backup e restauração**, clique em **Criar backup**.
3. O Portal SGI gera um arquivo `.zip` versionado contendo o banco SQLite e o acervo documental da área de trabalho.
4. **Higiene de segredos:** Arquivos `.env`, chaves de API e tokens eventualmente presentes nunca são incluídos nos snapshots de backup — ao restaurar em outro computador, configure novamente suas chaves opcionais de nuvem caso utilize.

> **Rotina recomendada:** Faça um backup semanal ou antes de grandes auditorias e copie o `.zip` gerado para um HD externo ou nuvem corporativa privada.

---

## 3. Restauração Segura em Nova Pasta e Rollback

- **Restaurar em uma nova pasta:** Em **Configurações -> Restaurar backup em nova pasta**, escolha o `.zip` de backup e o destino. Antes de extrair qualquer arquivo, o sistema valida caminhos internos contra ataques de travessia de diretório (*Zip Slip*) e exige confirmação explícita antes de substituir qualquer conteúdo existente.
- **Gerenciador de Rollback (após atualizações):**
  - Ao atualizar da versão `1.2.0` para `2.0.0`, o Portal SGI gera automaticamente um snapshot ZIP pré-atualização antes de aplicar qualquer mudança estrutural.
  - Caso deseje reverter após uma atualização, abra **Configurações -> Gerenciador de Rollback** para visualizar os snapshots registrados e restaurar a cópia de segurança anterior.

---

## 4. Atualização e Desinstalação Limpa

- **Atualizar para nova versão:** Basta executar o novo instalador por cima da instalação existente. O instalador preserva os dados de empresas; na primeira abertura após atualizar, o sistema cria snapshot de segurança automático.
- **Desinstalar o aplicativo:** Ao usar *Adicionar ou Remover Programas* do Windows, os arquivos executáveis do Portal SGI são removidos de forma limpa, mantendo preservados os dados e backups em `.portal_sgi`. Se realmente quiser apagar tudo ao encerrar um computador, remova manualmente a pasta de dados apenas depois de confirmar o backup externo.

---

## 5. Manutenção e Verificação de Integridade

- Pressione **`F1`** (ou clique em **Diagnóstico**) periodicamente para confirmar:
  - Espaço em disco disponível (mínimo recomendado de `2 GB` livres);
  - Estado e tamanho do banco de dados SQLite e busca FTS5;
  - Integridade dos motores locais de PDF/OCR.
- Caso substitua um arquivo de procedimento no computador de uma cliente, use **Nova revisão** em **Revisão e acervo** (ou uma pasta monitorada em **Rotina e Automação**) para manter o histórico versionado sem perder a rastreabilidade anterior.
