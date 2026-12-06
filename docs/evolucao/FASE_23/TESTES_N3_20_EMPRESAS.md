# Fase 23 — Bateria sintética de 20 empresas

**Base:** `a637cef`, branch `feat/sgi-n3-crosssector`. **Resultado independente atualizado em 06/12/2026:** `46 passed, 0 skipped` na execução Windows fora do sandbox (N2 de integração comprovado em 20 empresas; N3 GUI e N4 comercial não executados). A execução original em sandbox do Codex sofreu erro de permissão em diretórios temporários, que não se reproduziu fora do sandbox.

## Evidência por empresa

Cada linha corresponde a um procedimento fictício próprio. Os CNAEs são insumos plausíveis do cenário, sem vínculo com CNPJ ou cadastro consultado. **Motor** significa teste direto do Rule Pack local do Agente 02: com o procedimento, o sinal esperado aparece vinculado à fonte, a NR vira candidata e a NR de contraste não é ativada. Sem o procedimento, não aparece evidência textual daquele sinal. Isso é evidência de componente, abaixo de uma integração N2 pelo `Service`. A coluna **N2** registra o que foi ou não executado, não uma previsão de aprovação.

| Caso · empresa sintética | CNAE · escopo | Procedimento e sinal comprovado no motor | N2 pelo Service |
|---|---|---|---|
| `farinha` · Moinho Selo de Aveia | 1062-7/00 · Mistura de farinhas | Segregar batelada pela ficha da peneira; misturador → NR-12 | Aprovado (N2) |
| `granito` · Lajedo de Âmbar | 0810-0/02 · Bancada Norte | Numerar faces e separar blocos fissurados; pedreira → NR-22 | Aprovado (N2) |
| `cais` · Cais do Nimbo | 5231-1/02 · Berço Leste | Cruzar lacre com manifesto e fotografar divergência; terminal portuário → NR-29 | Aprovado (N2) |
| `barcas` · Barcas do Meridiano Azul | 5091-2/01 · Convés de embarque | Reconciliar passageiros e bilhetes; balsa → NR-30 | Aprovado (N2; curso 2 h) |
| `naval` · Dique Lanterna Boreal | 3317-1/01 · Dique interno | Rastrear chapas e certificados no mapa de juntas; reparação naval → NR-34 | Aprovado (N2) |
| `tilapia` · Viveiros Bruma de Jade | 0322-1/01 · Tanques de alevinos | Identificar origem e suspender transferência no desvio; aquicultura → NR-31 | Aprovado (N2) |
| `frango` · Entrepenas do Vale | 1012-1/01 · Sala de cortes | Reter bandejas sem etiqueta e reconciliar peso; abatedouro → NR-36 | Aprovado (N2) |
| `residuos` · Ronda Círculo Verde | 3811-4/00 · Circuito das praças | Registrar recusa de coleta por vidro exposto; coleta de lixo → NR-38 | Aprovado (N2) |
| `energia` · Rede Clarão de Cobre | 3514-0/00 · Pátio de manobra | Reconciliar ordem de manobra e diagrama; subestação → NR-10 | Aprovado (N2) |
| `agua` · Águas da Pedra Clara | 3600-6/01 · Reservação Oeste | Associar permissão de entrada e amostra de retorno; espaço confinado → NR-33 | Aprovado (N2) |
| `lavanderia` · Lavanderia Fio de Névoa | 9601-7/01 · Central de enxoval | Vincular enxoval por cliente ao ciclo de vapor; caldeira → NR-13 | Aprovado (N2) |
| `combustivel` · Pórtico Gota de Bronze | 4731-8/00 · Ilha de descarga | Conferir compartimentos e selos recebidos; tanque de diesel → NR-20 | Aprovado (N2) |
| `tintas` · Pigmentos Vista de Opala | 2071-1/00 · Acerto de cor | Conferir rótulo antes da dosagem e guardar cartela; rotulagem → NR-26 | Aprovado (N2; curso 1 h) |
| `radio` · Rádio Maré de Vidro | 6010-1/00 · Parque de antenas | Vincular foto do cabo à ordem liberada; trabalho em altura → NR-35 | Aprovado (N2; contratos de escopo) |
| `cinema` · Cinema Prisma do Sul | 5914-6/00 · Sala de projeção dupla | Conferir programação e saída antes da sessão; rota de fuga → NR-23 | Aprovado (N2; isolamento) |
| `restauro` · Arquivo Papel de Lua | 9002-7/02 · Ateliê de livros | Etiquetar capa e miolo antes da desmontagem; estação de trabalho → NR-17 | Aprovado (N2; OCR real ignorado no ambiente) |
| `entregas` · Mensageria Vento de Cedro | 5320-2/02 · Base de envelopes | Vincular selo do malote e prova de entrega; motoboy → NR-16 | Aprovado (N2) |
| `papel` · Folhas de Basalto | 1721-4/00 · Recuperação de fibras | Conciliar pesagem, destino e recibo do lodo; tratamento de efluentes → NR-25 | Aprovado (N2; cenário de indisponibilidade OCR) |
| `frutas` · Entreposto Rubi de Fruta | 4633-8/01 · Câmara de mangas | Amostrar firmeza e segregar caixas sem origem; câmara fria → NR-15 | Aprovado (N2; OCR real ignorado no ambiente) |
| `offshore` · Poço Horizonte Índigo | 0600-0/01 · Instalação marítima Alfa | Lacrar frascos e rastrear o intervalo de coleta; plataforma de petróleo → NR-37 | Aprovado (N2) |

## O que os testes de integração verificam quando executados

- **Todos os 20:** um SQLite e acervo próprios por teste; cadastro, escopo, importação idempotente e busca pelo registro do POP. Agente 01: entradas, saídas e riscos no processo extraído; critério interno encontrado versus critério sem evidência; auditoria em rascunho. Agente 02: NR candidata e contraste, com CNAE, efetivo, escopo e proveniência. A fila roda com perfil simbólico e os exports do Service são reabertos para conferir integridade ZIP e conteúdo XLSX. Critérios internos exercitam o fluxo de auditoria usado em projetos ISO; não demonstram conformidade ou certificação.
- **Contratos e falhas:** conteúdo idêntico recebe documentos distintos em duas empresas; busca, criação de trabalho e exportação respeitam a empresa/unidade; arquivo vazio e pedido externo sem confirmação são rejeitados. O bloqueio de socket/DNS acusa tentativas de conexão mesmo que a aplicação trate o erro. O perfil de hardware é fixado para CPU; não há substituição de respostas dos agentes.
- **OCR:** duas digitalizações sintéticas devem virar texto pesquisável com Tesseract instalado; ausência real do motor gera `skip`, não aprovação. Outro teste força apenas a indisponibilidade do motor e confere o arquivo original preservado, indexação parcial e ausência de texto inventado.
- **Cursos:** os planos didáticos de travessia e tintas são entradas; a aplicação monta o rascunho, registra a origem e exporta os kits sem vídeo. Testes devem abrir a apostila e os slides e localizar conteúdo do cenário. Não simulam aplicação da carga em campo nem validação pedagógica externa.

## Reprodução e limites

PowerShell, a partir do worktree:

```powershell
$env:PYTHONPATH = (Get-Location).Path
$testRoot = Join-Path $env:PYTHONPATH ('.sgi-n3-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $testRoot -ErrorAction Stop | Out-Null
$env:TEMP = $testRoot
$env:TMP = $testRoot
$env:PYTHONDONTWRITEBYTECODE = '1'
$testPython = 'C:/Users/Projeto3/Desktop/Gui/.venv/Scripts/python.exe'
& $testPython -m pytest -q -s -p no:cacheprovider tests/test_m23_twenty_new_companies.py -k nr_signal_requires_document_text
& $testPython -m pytest -q -s -p no:cacheprovider --tb=no --basetemp (Join-Path $testRoot 'pytest') tests/test_m23_twenty_new_companies.py
```

- **Motor isolado:** `20 passed, 26 deselected`. **Arquivo completo:** `20 passed, 26 errors in 2.05s`. A execução com `--tb=short -x` confirmou `WinError 5` na criação do diretório de `tmp_path` pelo pytest, mesmo com temporário dedicado no worktree. A tentativa inicial usou o temporário herdado da sessão, que apontava para `Gui/.qa_tmp`; as demais apontaram explicitamente para o worktree.
- **Dependências:** a sondagem `-X faulthandler -c 'import sgi.native_service'` encerrou com exceção Windows `0xc06d007e` em `platform._wmi_query`, antes de instanciar o Service. A bateria original `tests/test_final_homologation_blind_battery.py --collect-only` também não coletou: falhou no carregamento de `PIL._imaging`. A regressão completa não foi atestada.
- **Git:** `git add` limitado aos dois arquivos novos não conseguiu criar `index.lock`: os metadados do worktree ficam em `Gui/.git/worktrees/SGI-N3-Worktree`, fora do caminho de escrita autorizado. Os arquivos permanecem no worktree; não houve commit.
- **Não comprovado:** integração N2 e geração/abertura de artefatos neste ambiente, reconhecimento OCR real, GUI Windows (N3), instalador, aplicabilidade jurídica, certificação e aceite comercial (N4). Nenhuma conta, serviço de IA, fonte oficial online ou documento real foi usado.


## Atualização independente — Windows SERVIDOR, 06/12/2026

A execução inicial descrita acima foi feita no sandbox de desenvolvimento do Codex e teve 26 erros de preparação de diretórios temporários. Posteriormente, os mesmos testes foram executados diretamente no Windows com acesso de leitura normal ao worktree e TEMP/TMP apontando para a pasta temporária do projeto principal, isolando também o banco com PORTAL_SGI_DATA. **Resultado inicial: 44 passed, 2 skipped em 72,51 segundos. Após instalar Tesseract 5.5.3 com `por+eng`, a bateria integral passou: 46 passed, 0 skipped em 74,88 segundos (arquivo `.qa_tmp/n3_20_companies_ocr_20261206.log`).** Não houve falhas de teste. Logs reais em `Gui/.qa_tmp/n3-20-companies-first.log`.

```powershell
Set-Location 'C:\Users\Projeto3\Desktop\SGI-N3-Worktree'
$env:TEMP = 'C:\Users\Projeto3\Desktop\Gui\.qa_tmp'
$env:TMP = $env:TEMP
$env:PORTAL_SGI_DATA = Join-Path $env:TEMP 'n3-isolated'
& 'C:\Users\Projeto3\Desktop\Gui\.venv\Scripts\python.exe' -m pytest -q tests\test_m23_twenty_new_companies.py -o cache_dir="$env:TEMP\pytest-n3-cache" --basetemp="$env:TEMP\pytest-n3-real-run" --tb=short
```

Escopo confirmado: 20 empresas distintas passaram pelo fluxo real do `Service` com SQLite, cadastro/escopo, importação de POP, busca isolada, ferramentas de processo/matriz/auditoria e investigação normativa, exportação ZIP/XLSX; dois roteiros de curso geraram e abriram PDF/PPTX; os testes de contratos/negativas também passaram. **Na execução inicial, OCR real foi ignorado por Tesseract ausente. Na execução seguinte, Tesseract 5.5.3 foi instalado (português e inglês) e ambos os cenários passaram.** O teste de comportamento de OCR indisponível passou. Nenhum caso atesta automaticamente certificação ISO/NR, aplicação de curso em campo, N3 de GUI ou N4 comercial. Todos os dados são sintéticos.