# Aceite profissional — Portal SGI 0.5

Não marcar um item como concluído apenas pela existência de uma tela ou de um arquivo. Executar com dados fictícios ou documentos reais autorizados, registrar versão, duração, evidências e revisão. Os quatro pacotes são reconstruídos do histórico; conferir os cinco áudios originais com o cliente antes do aceite contratual.

## Instalação e uso

- Windows 3.12/3.13: abrir `ABRIR_PORTAL_SGI.cmd` em pasta extraída; confirmar criação de conta, uso local, ausência de dados de demonstração, backup e restauração. Instalar Tesseract por/eng e Poppler se OCR for necessário. Testar em máquina equivalente à do cliente.
- Em Configurações, detectar Ollama local ou cadastrar serviço compatível autorizado; testar geração e falhas; não habilitar nuvem por padrão. Não enviar material protegido ou confidencial sem autorização.
- Para homologação técnica: instalar `requirements-dev.txt` e `playwright`, executar `python -m pytest -q`, `python -m playwright install chromium`, `python scripts/browser_guided_smoke.py --live-ai` (modelo local disponível; `--model` para escolher outro). Não rodar sobre banco de produção. Guardar logs e arquivos da pasta qa_guided.

## Casos de aceite

| Pacote | Caso mínimo | Conferência de aceite |
|---|---|---|
| ISO e qualidade | Organização de serviços e indústria; documentos contraditórios e revisões | Critérios autorizados, diagnóstico fundamentado, plano de auditoria, mapa de processos, procedimento, riscos e plano de ação. Não inventar conformidade ou fonte. |
| NR | Indústria, construção e serviço de saúde com dados incompletos | Investigação por estabelecimento, regras e exceções vigentes, documentos pertinentes, lacunas e revisão SST. Triagem não é parecer. |
| Documentos e BI | PDF escaneado, PDF extenso, DOCX com tabelas, CSV brasileiro, XLSX multiabas | Rastreabilidade, extração parcial explícita, indicadores recalculáveis, formulários preenchíveis e cruzamento de dados validado. |
| Cursos | Treinamento completo com tema, público, duração, programa e fontes permitidas | Apostila e slides legíveis, plano, exercícios, avaliação, gabarito e divulgação coerentes. Revisão técnica e pedagógica indispensável. |
| Segurança | Documentos maliciosos, perda de rede, cota e reinicialização | Bloqueio de envio indevido, isolamento, retomada sem duplicação, credenciais protegidas, ausência de falso sucesso. |

## Status de release

- 0.5: quatro fluxos guiados, planejamento limitado a ferramentas conhecidas, perfil de planilha, triagem enriquecida, download agrupado, Ollama nativo e configuração local. Não aprova automaticamente rascunhos.
- Pendente: motor legal integral e revisão especializada; corpus ISO autorizado; pesquisa web aberta, busca semântica e interpretação integral de acervos arbitrários; dados cruzados, painéis avançados e formulários completos; qualidade editorial e técnica em diversos cursos reais; instalador autônomo Windows e instalação no notebook do cliente; teste integral dos fluxos em navegador Windows e aceite do cliente. Não distribuir como solução homologada antes destes gates.
