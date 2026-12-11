# Avaliação documental — capacitação

## Ensaio local de 10/12/2026

A persona Instrutora forneceu planos de autoria guiada com teoria, práticas,
casos, rubricas e respostas. As organizações e fichas são fictícias. Foram
executados quatro trabalhos no Windows por importação, fila real, SQLite,
pré-aceite e exportação técnica do serviço da aplicação, em base exclusiva,
sem recursos externos. O ensaio não é uma sessão da instrutora no aplicativo
empacotado, nem demonstra que os cursos foram ministrados.

| Caso | Cronograma conferido no XLSX e roteiro | Apostila PDF / slides PPTX / questões | Pré-aceite | Nota técnica de bancada (0–5) |
|---|---|---|---|---:|
| Rota Clara Fictícia — devolução de caixas, 30 min | 12 + 18 min | 4 p. / 9 / 4 | Revisão profissional | 4,0 |
| Bancada Lume Fictícia — recepção laboratorial, 2 h | 35 + 40 + 45 min | 5 p. / 11 / 6 | Revisão profissional | 4,0 |
| Oficina Planalto Fictícia — rastreabilidade de amostras, 8 h | 75 + 75 + 75 + 80 + 85 + 90 min | 7 p. / 17 / 12 | Revisão profissional | 3,5 |
| Amostra Serra Fictícia — material de 2 h estendido para 8 h | 160 + 160 + 160 min | 5 p. / 11 / 6 | Bloqueado: profundidade e questões insuficientes | 1,0 |

As notas são avaliação técnica da persona, sem aceite humano. Nos casos breves,
os exercícios entregam uma decisão observável: o código BX-18 pode fechar o
retorno e a segunda caixa fica pendente; no laboratório, o gabarito mantém o
registro das 10h e incorpora a evidência de S99 às 14h. O caso de 8 h acrescenta
classificação, reconstrução contraditória de horários e auditoria com devolução
ao ponto de uso. O gabarito distingue anexo e validade: anexar E2 às 16h não
comprova que valia às 15h. O plano ainda exige ensaio facilitado: parte do
tempo depende de preparo de fichas, troca em grupos e devolutiva. As 1.145
palavras, 17 slides e 12 questões não provam 8 h de aula utilizável sem trabalho
suplementar. Nenhum caso alcançou a meta de 4,5/5.

## Conferência dos materiais

- A duração do pedido foi comparada à soma das linhas do XLSX e às etapas do
  roteiro. As quatro somas coincidem; isso comprova aritmética, não ritmo.
- Em cada pacote foi validado o CRC; 13 arquivos Office/PDF foram extraídos.
  DOCX de avaliação e gabarito preservaram todos os enunciados e respostas
  fornecidos. A apresentação reabriu com objetos editáveis, não só imagens.
  Não houve teste de edição em aplicativo Office compatível, nem conferência
  visual dos slides e DOCX neste ensaio.
- Foram renderizadas e vistas as 21 páginas das quatro apostilas PDF. A
  hierarquia dos módulos, os quadros de prática e o aviso de rascunho ficaram
  visíveis. Há páginas pouco preenchidas e quebras entre teoria e atividade;
  os hashes e IDs no apêndice são úteis para auditoria, mas densos para
  participantes. O Poppler avisou sobre fontes de fallback, sem perda visível
  de texto nos trechos conferidos.
- A matriz SST foi aberta no LibreOffice 26.8 e renderizada em PDF: 38 NRs em
  duas páginas A3 horizontais com título/cabeçalho repetidos; as abas de
  enquadramento, adequação/capacitação e impacto passaram a caber na largura
  de uma página. O PDF caiu de 9 para 5 páginas e todas as páginas foram
  inspecionadas visualmente. Os recortes e o PDF estão em [evidências da
  matriz](evidencias/). A matriz em 12 colunas tem fonte reduzida; zoom digital
  ou impressão A3 pode ser necessária. Excel desktop e impressoras A4 não
  foram homologados.
- O caso adverso produziu rascunhos, mas o pré-aceite bloqueou a entrega como
  completa: 449 palavras e seis questões, iguais ao caso de 2 h. Nenhum caso
  foi aprovado comercialmente.

## Defeitos corrigidos

1. O reconhecimento ignorava minutos em linguagem natural. O pedido de
   30 minutos agora prepara o curso correto; o cronograma sem marcações
   no conteúdo deixou de estender meia hora para uma hora.
2. O roteiro aplicava mínimos e arredondava cada etapa separadamente. Dois
   módulos de 15 min viravam 60 min no roteiro. A soma usa limites acumulados.
3. Autoria e auditoria exigiam uma questão com quatro alternativas. Agora
   aceitam questões discursivas com resposta e justificativa. Identificadores
   curtos como S99 são aceitos; respostas vazias continuam inválidas.
4. O formulário não deixava informar pré-requisitos. O campo é opcional;
   sem entrada, a confirmação permanece pendente.
5. O caderno do participante continha critérios que podiam revelar a
   resolução esperada da prática. O caderno preserva o caso e a instrução;
   a resposta fica no roteiro do instrutor. Conferido nos quatro ZIPs.

## Reprodução

```powershell
.\.venv\Scripts\python.exe scripts/homologar_capacitacao_final.py --out .qa-final/capacitacao-nova
$env:QT_QPA_PLATFORM = 'offscreen'
.\.venv\Scripts\python.exe -m pytest tests/test_course_guided_authoring.py tests/test_structured_course.py tests/test_m20a_educational_authoring.py tests/test_agent04_courses_suite.py tests/test_delivery_professional_package.py -q
```

Os arquivos da execução final ficaram em `.qa-final/capacitacao-final/`;
as folhas de contato localizadas em `.qa-final/capacitacao-defeitos-corrigidos/`
são da rodada anterior ao ajuste do caderno, sem alteração no PDF. Não
pertencem ao instalador. Fila,
exportação e leitura programática levaram de 5,38 a 8,38 s nesta máquina,
sem medida individual de CPU ou memória.

Regressão focada após o último ajuste: **41 aprovados em 26,45 s**.
