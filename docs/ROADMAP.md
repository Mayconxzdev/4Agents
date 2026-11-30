# Roteiro após v0.2

**Já entregues em v0.2:** versões documentais com SHA, busca FTS5, planos de auditoria e checklist revisável, exportações de auditoria, importação CSV, ferramentas locais compostas e contexto documental opcional por seleção.

# Roteiro técnico após a base executável

## Princípios

- Valor para o consultor acima da quantidade de tecnologias.
- Fonte/edição/conteúdo autorizado antes de avaliações normativas.
- Separar informação ausente de descumprimento comprovado.
- Não enviar conteúdo empresarial para IA externa por padrão.
- Manter funcionamento local simples; serviços externos são adaptadores opcionais.
- Critérios de aceite verificáveis e testes de uso real por empresa.

## Base 0.1 (histórica)

Cadastro, autenticação, 4 áreas funcionais iniciais, documentos com extração, triagem e vínculos, achados e ações, indicadores, formulários, treinamento editável, diagnóstico de completude, coordenador por regras com aprovação, dossiê, backup/restauração, IA opcional básica e testes HTTP automatizados.

## P1 — engenharia de produto

1. Interface de edição, validação e exclusão com histórico e confirmação.
2. Migrações de banco com Alembic e testes de upgrade de instalações anteriores.
3. Diferencial entre revisões (diff) e aprovação documental com papéis; hash e série já implementados.
4. Extração com limites de CPU/RAM, OCR sob demanda e comparação Docling/Kreuzberg nos arquivos brasileiros.
5. Busca FTS5 já implementada; faltam trechos com página e linhagem automática de evidências.
6. Formulação, status, responsável e ações com máquina de estados auditável.
7. Backup agendado, restauração testada e criptografia opcional em repouso.
8. Instalador Windows assinado, diagnóstico de hardware, atualizador e testes em PCs reais.

## P2 — entrega profissional dos pacotes

- Auditorias: planejamento, objetivos, critérios autorizados, amostras, entrevistas, checklists, constatações, verificação de ações e relatórios configuráveis.
- NR: fontes vigentes controladas e regras explícitas de triagem por processo, instalação, agente/exposição, porte e exceções; pendências jurídicas e profissionais.
- Gestão documental: GED controlado, edições, revisão, formulários condicionais, relacionamentos, indicadores derivados de registros, importadores CSV/XLSX.
- Cursos: roteiros pedagógicos, exercícios, gabaritos revisáveis, apostila rica, slides diagramados, referências, avaliação de conteúdo e modelo de divulgação.

## P3 — IA agente confiável

- Pydantic AI como coordenador candidato; testes comparativos com LangGraph, sem impor múltiplos motores.
- Ferramentas tipadas: busca interna, abrir documento, preparar matriz, criar tarefa, gerar curso, calcular indicador, exportar relatório.
- Estado durável, checkpoints, controle de recursos, aprovações e rastro de execução.
- Model router local/nuvem configurável (ex.: Ollama/Groq/Cloudflare) com políticas por empresa e categoria de dados.
- RAG fundamentado em páginas/trechos **de documentos cujo processamento for permitido**.
- Integrações opcionais API/MCP, n8n/Activepieces, Playwright/browser-use somente quando houver demanda real.
- Conjunto de avaliações adversariais de prompt injection, evidências conflitantes, citações falsas e falhas de ferramentas.

## P4 — homologação do freelancer

- Executar atendimentos ponta a ponta com 5 tipos de empresas fictícias e dados isolados.
- Testes de 4/8/16 GB RAM sem GPU, instalação sem Docker, rede desligada, rede instável e backup/restauração.
- Avaliação com amostras reais e consultor da qualidade; validação por profissionais habilitados de SST quando pertinente.
- Segurança: revisão LGPD, licenças, retenção, rotação de segredos, logs, falhas, tratamento de PDFs maliciosos.
- Lançamento somente após critérios de aceite e avaliação da legislação aplicável.

## Referências principais verificadas em 23/11/2026

- Normas vigentes MTE: https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/comissao-tripartite-partitaria-permanente/normas-regulamentadora/normas-regulamentadoras-vigentes
- Copyright ISO: https://www.iso.org/copyright.html
- Pydantic AI: https://pydantic.dev/docs/ai/overview/
- Django 6.1 / alternativa futura: https://www.djangoproject.com/download/
- FastAPI: https://fastapi.tiangolo.com/
- OCA Management System: https://github.com/OCA/management-system
- Docling: https://github.com/docling-project/docling
- Browser Use: https://github.com/browser-use/browser-use
- Playwright: https://playwright.dev/python/
