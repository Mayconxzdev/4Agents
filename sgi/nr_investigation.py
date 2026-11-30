"""Versioned investigation prompts, not a legal applicability engine.
The evidence labels are candidate requests for review, never asserted obligations.
Public reference: official MTE NR catalog; some individual MTE pages confirmed
in November 2026. Current normative texts/portarias must be checked at review.
"""
from .norms import OFFICIAL
REVISION='2026-11-24-investigacao-v1'
# Topics and possible evidence are intentionally separate from mandatory documents.
TOPICS={
1:('gerenciamento de riscos; inventário de riscos; plano de ação; organização do trabalho','Descrição de atividades e exposições; inventário e plano de ação, se aplicáveis; responsabilidades'),
3:('risco grave e iminente; interdição; embargo','Comunicações de fiscalização, avaliações e medidas de controle, se existentes'),
4:('SESMT; grau de risco; dimensionamento','CNAE, número de trabalhadores por estabelecimento, enquadramento e registros da estrutura de SST'),
5:('CIPA; comissão; prevenção de acidentes','Número de trabalhadores por estabelecimento, enquadramento, registros e organização da prevenção'),
6:('EPI; equipamento de proteção individual; certificado de aprovação','Avaliação de riscos, seleção, entrega, orientação e controle de EPI'),
7:('PCMSO; saúde ocupacional; exame ocupacional','Informações de riscos e registros do programa de saúde ocupacional, conforme avaliação habilitada; evitar dados clínicos desnecessários'),
8:('edificação; piso; circulação; instalação','Plantas e inspeções de condições físicas e circulação'),
9:('agente físico; agente químico; agente biológico; exposição ocupacional','Descrição de exposição, medidas de controle e avaliações técnicas disponíveis'),
10:('eletricidade; instalação elétrica; serviço elétrico; painel elétrico','Inventário das instalações, atividades, pessoal autorizado, diagramas, procedimentos e registros de inspeção; confirmar escopo'),
11:('movimentação de materiais; empilhadeira; içamento; armazenagem','Inventário de equipamentos, procedimentos de transporte, inspeções, operadores e layout'),
12:('máquina; equipamento rotativo; prensa; proteção de máquina; manutenção de máquinas','Inventário de máquinas, características e uso; análise de riscos, proteções, procedimentos de intervenção e registros de manutenção; confirmar exceções'),
13:('caldeira; vaso de pressão; tubulação; tanque pressurizado','Inventário e características técnicas dos equipamentos; registros de inspeção e responsável técnico, conforme escopo'),
14:('forno industrial; processo térmico; forno','Inventário, condições de instalação, operação e medidas de controle térmico'),
15:('insalubridade; ruído; calor; poeira; agentes químicos','Descrição das exposições, avaliações e laudos técnicos existentes; não inferir adicional automaticamente'),
16:('periculosidade; inflamável; explosivo; energia elétrica','Descrição de atividades e condições de exposição, avaliações técnicas e medidas de controle'),
17:('ergonomia; posto de trabalho; levantamento de carga; organização do trabalho','Descrição de postos, tarefas, exigências físicas e cognitivas, avaliações existentes'),
18:('canteiro; obra; construção civil; demolição','Descrição da obra, etapas, responsáveis, riscos, equipamentos e documentação de SST aplicável'),
19:('explosivos; material explosivo','Caracterização da atividade, instalações, licenças e controles, se pertinentes'),
20:('inflamáveis; combustível; armazenamento de combustível','Inventário de produtos, quantidades, instalações, atividade, procedimentos e resposta a emergência'),
21:('trabalho a céu aberto; trabalho ao ar livre','Descrição de tarefas externas, condições ambientais e medidas de proteção'),
22:('mineração; beneficiamento mineral; mina','Perfil operacional, instalações, riscos, medidas de controle e registros de SST'),
23:('incêndio; saída de emergência; extintor; rota de fuga','Descrição de instalações, rotas, sinalização, medidas de resposta e documentação local pertinente'),
24:('sanitário; vestiário; refeitório; água potável','Descrição de instalações de conforto, sanitários, alimentação e população atendida'),
25:('resíduo industrial; efluente industrial','Inventário de resíduos, processos de manejo e medidas de controle'),
26:('sinalização de segurança; produto químico; ficha de segurança','Sinalização, identificação e informações de segurança de produtos pertinentes'),
28:('fiscalização; auto de infração; notificação','Comunicações oficiais, prazos, providências e registros de acompanhamento'),
29:('operação portuária; porto; carga portuária','Descrição de operações, instalações, equipamentos e atividades de trabalhadores'),
30:('atividade aquaviária; embarcação; trabalho a bordo','Descrição de embarcação, operações e condições de trabalho'),
31:('agricultura; pecuária; silvicultura; atividade rural; aquicultura','Descrição de atividades, máquinas, produtos, trabalhadores e exposições'),
32:('serviço de saúde; laboratório clínico; material biológico; assistência à saúde','Descrição de serviços, agentes e tarefas, medidas de controle e registros pertinentes'),
33:('espaço confinado; entrada em tanque; atmosfera perigosa','Caracterização dos espaços, atividades de entrada, procedimentos, permissões e resposta a emergência; confirmar classificação'),
34:('construção naval; reparação naval; desmonte naval; estaleiro','Descrição de operações, instalações, riscos e controles'),
35:('trabalho em altura; risco de queda; acesso elevado','Descrição de tarefas, altura e risco de queda, planejamento, proteção, capacitação e emergência; verificar campo de aplicação'),
36:('abate; frigorífico; processamento de carnes','Descrição de processos, máquinas, tarefas, ergonomia e exposições'),
37:('plataforma de petróleo; operação offshore','Descrição da instalação, atividades, riscos e controles'),
38:('limpeza urbana; manejo de resíduos sólidos; coleta de resíduos','Descrição de atividades, equipamentos, rotas, exposições e medidas de controle'),
}
INDIVIDUAL={1:'nr-1',4:'norma-regulamentadora-no-4-nr-4',12:'norma-regulamentadora-no-12-nr-12',33:'norma-regulamentadora-no-33-nr-33',35:'norma-regulamentadora-no-35-nr-35'}

def guidance(code):
    n=int(code.split('-')[-1]);terms,docs=TOPICS[n]
    return {'topics':terms.split('; '),'candidate_documents':docs.split('; '),'reference':OFFICIAL+'/'+INDIVIDUAL[n] if n in INDIVIDUAL else OFFICIAL,'review_revision':REVISION}
