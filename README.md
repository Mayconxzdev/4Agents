# Portal SGI Profissional — v0.5

Aplicação local de apoio à consultoria de sistemas de gestão, segurança do trabalho, documentos, dados e treinamentos. Esta versão amplia a v0.4 com entrada guiada, Ollama nativo, perfil de dados e entrega em ZIP, mas **não é uma versão comercial homologada nem emite pareceres de conformidade**.

## Instalação e execução

- Windows: instale Python 3.12 ou 3.13, extraia o ZIP, abra `ABRIR_PORTAL_SGI.cmd`. Ele prepara as dependências e abre o navegador após a verificação de saúde. Os arquivos BAT antigos continuam disponíveis. Crie sua senha na primeira execução. A instalação exige internet para dependências.
- Linux (ambiente utilizado nos testes): `python -m venv .venv`, ative o ambiente, `pip install -r requirements.txt`, `python -m uvicorn sgi.app:app --host 127.0.0.1 --port 8765`.
- Para testes: instale também `requirements-dev.txt` e execute `python -m pytest -q`. Não execute sobre dados de produção.
- OCR opcional: instale Tesseract com `por` e `eng`, e Poppler com `pdftoppm` disponíveis no PATH. Confira `tesseract --list-langs`. A instalação destes componentes no Windows ainda é manual. Sem OCR, a extração textual continua disponível e a indexação indica limites.
- Use apenas em loopback; não exponha o serviço na rede. A aplicação é para operação local individual.

## Atualização

Pare a versão anterior, faça backup pelo sistema e uma cópia independente da pasta de dados, extraia a versão nova em pasta separada e use o mesmo diretório de dados (`PORTAL_SGI_DATA`, se personalizado). A migração é aditiva; não substitua o banco por uma base de demonstração. Valide numa cópia antes de usar dados reais. Não volte à versão antiga sobre o banco já migrado; restaure a cópia anterior.

## Fluxo recomendado

1. Cadastre ou selecione a empresa e importe os documentos. Em Documentos, execute a indexação ampliada (OCR se necessário) e confira se o resultado é completo ou parcial.
2. Em Critérios, registre critérios próprios ou cujo uso esteja autorizado, identificando fonte, edição e código. Não use normas ISO em IA sem autorização adequada.
3. Em Configuração, opcionalmente adicione um modelo local compatível com a API OpenAI, como um modelo já instalado no Ollama ou LM Studio. Para provedor externo, use credencial própria e verifique custos, privacidade e limites. Nenhum provedor é gratuito ou habilitado por garantia. As chaves ficam em variável de ambiente ou cofre Windows; nunca as inclua no ZIP.
4. Na Central de trabalhos, escolha um dos quatro objetivos, descreva a demanda e selecione materiais e autorizações. O sistema prepara as ferramentas; o modo avançado permanece disponível. A IA pode sugerir o plano, mas não executa sem aprovação. Também é possível selecionar as ferramentas sem IA.
5. Confira o plano; execute uma etapa ou coloque o trabalho na fila. Acompanhe pelo detalhe do trabalho, pause/cancele ou retome. Uma chamada incerta interrompida não é repetida automaticamente.
6. Revise as fontes, resultados e limitações. Incorpore explicitamente os rascunhos de cursos/formulários gerados pela IA. Baixe todos os materiais em ZIP, inclusive os sete arquivos de curso quando gerados, ou exporte separadamente. O ZIP não aprova os rascunhos.
7. Para indicadores, selecione o CSV/XLSX no acervo e informe aba, colunas, operação e unidade. O modo guiado sugere colunas; datas ISO e DD/MM/AAAA são aceitas; percentuais usam a soma dos numeradores sobre a soma dos denominadores.

## O que mudou

- Central de trabalhos com 12 tipos de ferramenta, planejamento estruturado, fila persistente, retomada, confirmação e revisão.
- Indexação ampliada e OCR local, com localização de evidências e indicação de processamento parcial.
- Catálogo de triagem de NRs e critérios autorizados, matriz de evidências e avaliação humana.
- Indicadores determinísticos de CSV/XLSX, formulários condicionais, exportação CSV e evidência documental vinculada.
- Rascunhos estruturados de procedimentos, cursos e formulários por IA configurada; revisão de cursos com preservação de versões, exportação individual de procedimento.
- Pesquisa restrita a fontes públicas previamente cadastradas e captura com hash/data; não é busca geral na web.
- Controle de autorização, escopo de fontes, citações verificadas, configuração de provedores e fallback restrito.

## Limites desta entrega

Veja `docs/RELATORIO_V05.md` e `docs/GUIA_ACEITE_V05.md`. Os relatórios da v0.1–v0.3 e o roadmap anterior são históricos e não descrevem integralmente a versão atual. Testes de integração com IA utilizam respostas HTTP controladas. A sondagem real isolada do Ollama no Windows é relatada separadamente; não equivale à execução integral do aplicativo. Instalação do projeto no Windows, navegador real, hardware do cliente, revisão especializada e aceite comercial permanecem pendentes. Os cinco áudios não estão integralmente disponíveis nesta sessão. Use os quatro pacotes reconstruídos da conversa como escopo provisório, não como contrato definitivo.
