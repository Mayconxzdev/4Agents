# Portal SGI 0.3 — homologação técnica orientada aos quatro pacotes

**Data do ciclo:** 23/11/2026. **Classificação:** integração automatizada aprovada; homologação profissional integral **não atingida**.

## Evidências da execução

- **40 de 40 testes de integração aprovados** executando `python -m pytest -q` no Linux, Python 3.13.
- **30 testes regressivos** da 0.2 mantidos, mais **10 cenários de homologação** da 0.3.
- Banco SQLite temporário e arquivos isolados por teste; não houve importação de dados privados.
- **Teste de navegador real: NÃO CONCLUÍDO.** Chromium bloqueado pelo ambiente (`ERR_BLOCKED_BY_ADMINISTRATOR`) ao acessar `127.0.0.1`, apesar de o servidor HTTP local responder ao cliente HTTP. Existe script reexecutável `scripts/browser_smoke.py` para um Windows/Chromium sem esse bloqueio.
- **PDFs originais públicos: NÃO IMPORTADOS NESTE CICLO.** As páginas foram examinadas via pesquisa pública; downloads diretos foram bloqueados neste ambiente. Script `scripts/homologar_fontes_publicas.py` preparado para obter PDFs originais na máquina do consultor, com confirmação explícita. Não afirmar que a extração de documentos originais foi testada.
- **Amostra real de CSV:** 15 registros de 2000, coletados em um arquivo público do IPP/Prefeitura do Rio de Janeiro, em `tests/fixtures/ipp_populacao_rio_amostra_publica.csv`, preservando as colunas originais e valores vistos no repositório. Foi testada ingestão documental e busca do valor 6.312.372. Não são medições SGI.
- **PDFs de auditoria e DOCXs com tabelas:** arquivos sintéticos criados durante testes. Verificados via HTTP, com extração/localização e separação de registros entre empresas.
- **Revisão visual:** PDF de auditoria e dossiê, e DOCX de dossiê renderizados e inspecionados. Corrigido caso de ressalva solta em segunda página de PDF; criado teste de regressão. A apresentação PPTX de 7 slides foi convertida em PDF no LibreOffice e seus dois primeiros slides foram inspecionados visualmente. Isso não substitui testes extensivos de design com documentos complexos.

## Cenários que efetivamente passaram

1. PDF multipágina: trecho encontrado com **página 2**, título, edição e SHA-256.
2. Pesquisa de documento antigo: a versão atual substitui resultados sem apagar arquivo e histórico anterior.
3. Isolamento: conteúdo de uma empresa não aparece na busca de outra, incluindo acesso direto a arquivos.
4. Word com tabela: achado vinculado a **tabela 1, linha 2**.
5. CSV público: ingestão preserva valores e rastreabilidade do arquivo.
6. Triagem NR: obriga justificativa e revisor, vínculo documental sem atestar conformidade.
7. Arquivos inválidos/imagens: extração sinaliza falhas; não inventa texto ou conteúdo de OCR.
8. Integração: plano de auditoria, resultado não determinado, indicador com CSV, formulário preenchido, exportação de curso/apostila e backup.
9. Atualização 0.2/0.3: reindexação de arquivos antigos requer integridade SHA-256 antes de recriar trechos.
10. Busca XSS: entrada do usuário é escapada na resposta HTML.
11. PDF 62 páginas: marca extração parcial e não indexa as páginas 61–62.
12. Curso incompleto: verificador exibe pendências; exportar documento não significa que foi validado.
13. CSV de medições com linha inválida: toda a importação é rejeitada, sem criar medição parcial.
14. Exportação PDF do dossiê com ressalvas: texto completo em uma página no cenário editorial de regressão, sem observação órfã em página seguinte.

## Cobertura dos áudios — realidade, sem marketing

| Capacidade solicitada | Estado neste ciclo | Pendências para homologação |
|---|---|---|
| Diagnóstico, ISO e auditoria | **Parcial**: registro, evidência, plano, checklist, achados e relatório | Motor de requisitos ISO legalmente autorizado, amostragem inteligente, análise por processo, auditoria baseada em evidências reais e revisão de especialista |
| Triagem de NRs | **Parcial**: perguntas genéricas, revisões e vinculação | Regras de aplicabilidade por estabelecimento, diferenças de NR por atividade e vigência, documentos obrigatórios, revisão de SST habilitada |
| GED, formulários e indicadores | **Parcial**: versões, hash, FTS, passagens, formulários e séries CSV | OCR e PDFs escaneados, planilhas maiores e formatos arbitrários, linhagem e fórmulas de indicadores, permissões e governança por empresa |
| Cursos e materiais | **Parcial**: DOCX, PDF, PPTX, avaliação e verificador estrutural | Produzir conteúdo técnico complexo sem depender de texto fornecido, validação pedagógica, revisão editorial e visual, autorização de fontes, certificação quando cabível |
| IA/agentes e orquestração | **Parcial**: adaptador de IA opcional e coordenador por regras | Agentes reais com ferramentas, tarefas duráveis, fallback de modelos, testes de alucinação, tracing, experiência guiada completa |
| Instalação e uso em notebook modesto | **Não homologado no Windows** | Instalar e usar em Windows real de 4/8/16 GB; benchmarks de CPU/RAM, testes com rede ruim, antivírus, atualização e restauração |
| Segurança e privacidade | **Parcial**: autenticação, CSRF, hashes, isolamento testado | Revisão externa de segurança, antimalware, proteção de backups, RBAC se necessário, LGPD e segurança de agentes |

## Melhorias realmente implementadas nesta versão

- `sgi/evidence.py`: extrai/indexa trechos com localização de origem em PDFs, DOCX, XLSX, CSV e texto, com teto de trabalho documentado.
- `sgi/models.py`: tabela `document_passages`, mantendo documento/revisão/empresa.
- `sgi/app.py`: pesquisa local `/empresas/{id}/evidencias`, reindexação de arquivos antigos somente se SHA-256 conferir, isolamento e revisão atual.
- `sgi/quality.py`: checklist conservador de completude dos materiais pedagógicos (`/empresas/{id}/cursos/{curso}/qualidade`). **Não aprova conteúdo técnico.**
- Exportações existentes e fluxos de auditoria, indicadores e cursos preservados.
- Suíte de testes com casos adversariais e amostra pública de dados reais.

## Limitações técnicas adicionais

- Busca de passagens é lexical e limitada a um subconjunto de passagens por requisição; ausência de resultado **não é prova de ausência**.
- Páginas após a 60ª não são indexadas; se necessário, extrair integralmente com proteção de recursos e origem por página.
- PDFs escaneados e imagens continuam sem OCR. Um arquivo com defeito é registrado com falha de extração, não utilizado como evidência textual.
- Fontes de dados genéricas como o CSV original da Prefeitura podem ser armazenadas/buscadas; **não viram automaticamente indicadores** porque o formato do indicador exige período, valor e fonte.
- Algumas saídas aceitam conteúdo informado pelo instrutor como insumo e ainda podem conter pendências; não considerar material pronto para uso profissional.
- O teste de navegador bloqueado e a ausência dos PDFs oficiais originais no banco impedem declarar aceite visual ou desempenho em casos reais complexos.

## Critérios para o aceite final

Exigir sessões completas **reais** com o consultor, documentos autorizados de ao menos cinco perfis empresariais (ex.: serviços, indústria, saúde/laboratório, construção e educação), e um especialista SST/ISO responsável pela validação das análises correspondentes. Testar dados grandes, escaneados, conflitantes, legislação atualizada, interrupções, tempo de execução e recuperação de backup. Cada cenário deve ter casos de sucesso, falha esperada e ausência de evidência, com evidência de execução. Nenhum texto neste relatório é parecer sobre entidades públicas pesquisadas.
