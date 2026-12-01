# Portal SGI para Windows

O Portal reúne a execução de trabalhos de qualidade, segurança e NRs, documentos e indicadores, e capacitação. A interface nativa usa o perfil Windows atual. Os trabalhos e anexos ficam no computador, por empresa.

## Instalar e abrir

1. Execute o instalador Windows x64 da pasta `ENTREGA` e abra **Portal SGI** pelo menu Iniciar. Para executar a partir do código-fonte, use `instalar_windows.bat` e `ABRIR_PORTAL.cmd` com Python 3.12 ou superior.
2. Antes de atualizar uma instalação, faça um backup em **Configurações**. O diretório padrão é `%USERPROFILE%\.portal_sgi`. Use `PORTAL_SGI_DATA` ou `--data-dir` para indicar outra base.
3. Em **Configurações**, o assistente lista os modelos de texto instalados no Ollama. Para adicionar um modelo, abra o catálogo oficial e cole a tag. Para usar Gemini, Groq, OpenAI ou OpenRouter, atualize o catálogo com a sua chave, escolha o modelo e valide a conexão.

A seleção local consulta as capacidades reportadas pelo Ollama e reserva memória para o sistema e o contexto. Entre os modelos disponíveis, o Portal prioriza modelos menores para planejamento e considera capacidade e tamanho para redação. Modelos de tradução, embeddings e tags remotas ficam fora da geração local. A busca semântica usa um modelo local de embeddings quando disponível. O Portal registra os modelos usados em cada resultado.

O catálogo da nuvem vem do provedor. A escolha do modelo e a autorização de envio são explícitas. As chaves ficam no cofre do Windows, fora dos backups. A configuração local por variáveis de ambiente continua disponível para serviços compatíveis, como o LM Studio.

## Executar e revisar um trabalho

Cadastre a empresa, escolha os anexos que você pode usar e descreva as entregas. Um pedido pode reunir diagnóstico, auditoria, investigação de NRs, indicadores, procedimento, formulário e curso. A fila encadeia os resultados, permite pausar e retomar e preserva as unidades já produzidas de um curso longo. O histórico mostra as etapas e dá acesso ao ZIP e aos materiais editáveis.

Verifique as fontes e revise os rascunhos antes de usá-los. Cadastre critérios ISO somente quando houver autorização para o conteúdo. A triagem de NRs e os materiais gerados exigem revisão profissional. A qualidade visual, técnica e pedagógica faz parte do aceite.

**Configurações → Restaurar backup em nova pasta** valida o banco e os anexos antes de abrir uma cópia. Use a própria interface para testar a restauração do backup em uma base separada.

## Testes e compilação

Execute no Windows com as dependências de desenvolvimento. A versão web é mantida como legado em `ABRIR_PORTAL_WEB_LEGADO.cmd`.

```powershell
.\.venv\Scripts\python.exe -m pip install -c constraints-windows-py312.txt -r requirements-desktop.txt -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\scripts\build_windows.ps1 -Installer
```

O instalador envolve Inno Setup. A captura de conteúdo dinâmico usa Playwright e um navegador compatível já instalado. A aplicação continua extraindo HTML quando o navegador estiver indisponível.

Para repetir um atendimento com Ollama, fontes públicas e base isolada:

```powershell
.\.venv\Scripts\python.exe scripts/homologar_portal.py --example vent-rio --hours 2
.\.venv\Scripts\python.exe scripts/homologar_portal.py --example vesper --hours 8
```

Os exemplos geram planilhas, manuais e critérios de teste. O script aceita `--manifest` para usar documentos autorizados em outra base. O JSON final registra as etapas concluídas, os modelos usados, as fontes, o encadeamento e os resultados das verificações técnicas. Consulte [o relatório histórico da v1.0](docs/RELATORIO_V10_HOMOLOGACAO.md) para a rodada anterior.
