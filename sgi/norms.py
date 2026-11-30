"""Catálogo de perguntas de TRIAGEM; não representa parecer sobre aplicabilidade.

Metadados e perguntas próprias, não cópias de texto protegido.
Verifique sempre edição, vigência e necessidade de avaliação habilitada.
"""
OFFICIAL = "https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/comissao-tripartite-paritaria-permanente/normas-regulamentadora/normas-regulamentadoras-vigentes"
# Endereço canônico mantido em separado para retificação documental futura.
OFFICIAL = "https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/comissao-tripartite-partitaria-permanente/normas-regulamentadora/normas-regulamentadoras-vigentes"

SCREENING = [
    ("NR-01", "Disposições gerais e gerenciamento de riscos", "Foram identificados perigos e processos de SST, com informações sobre atividades e exposições?"),
    ("NR-05", "CIPA", "Há dados sobre estrutura organizacional, empregados e organização da prevenção?"),
    ("NR-06", "Equipamento de proteção individual", "Há atividades que demandem investigação sobre fornecimento, seleção, utilização ou controle de EPIs?"),
    ("NR-07", "Controle médico de saúde ocupacional", "Há informações sobre trabalhadores, riscos ocupacionais e acompanhamento de saúde ocupacional?"),
    ("NR-09", "Avaliação e controle de exposições ocupacionais", "Há exposição potencial a agentes físicos, químicos ou biológicos a investigar?"),
    ("NR-10", "Segurança em instalações e serviços em eletricidade", "Existem atividades em instalações elétricas ou serviços envolvendo eletricidade?"),
    ("NR-12", "Segurança no trabalho em máquinas e equipamentos", "Há operação, manutenção, acesso ou intervenção em máquinas e equipamentos?"),
    ("NR-17", "Ergonomia", "Há condições de trabalho que demandem avaliação ergonômica?"),
    ("NR-23", "Proteção contra incêndios", "As instalações, rotas e procedimentos de emergência foram identificados?"),
    ("NR-33", "Espaços confinados", "Existem ambientes com características que exijam investigação de espaços confinados?"),
    ("NR-35", "Trabalho em altura", "Há atividades com risco de queda em altura a serem investigadas?"),
]

# Catálogo de investigação, não regras jurídicas de aplicabilidade. NR-2 e NR-27 revogadas.
ADDITIONAL = [
(3,'Embargo e interdição','Há situações ou determinações de risco grave e iminente a investigar?'),
(4,'SESMT','Foram verificados atividade econômica, grau de risco e número de trabalhadores?'),
(8,'Edificações','Há edificações e condições físicas do ambiente de trabalho a verificar?'),
(11,'Transporte e movimentação de materiais','Há transporte, movimentação, armazenagem ou manuseio de materiais?'),
(13,'Caldeiras, vasos de pressão, tubulações e tanques','Há equipamentos pressurizados ou tanques abrangidos a investigar?'),
(14,'Fornos','Há fornos industriais ou processos térmicos a investigar?'),
(15,'Atividades e operações insalubres','Há agentes ou condições potencialmente insalubres a avaliar tecnicamente?'),
(16,'Atividades e operações perigosas','Há atividades potencialmente perigosas a avaliar tecnicamente?'),
(18,'Construção','Há atividades da indústria da construção?'),
(19,'Explosivos','Há produção, armazenamento ou manuseio de explosivos?'),
(20,'Inflamáveis e combustíveis','Há instalações ou operações com inflamáveis ou combustíveis?'),
(21,'Trabalhos a céu aberto','Há atividades ao ar livre?'),
(22,'Mineração','Há atividade de mineração ou beneficiamento mineral?'),
(24,'Condições sanitárias e de conforto','Foram verificadas instalações sanitárias, alimentação e conforto?'),
(25,'Resíduos industriais','Há resíduos industriais a gerenciar?'),
(26,'Sinalização de segurança','Há produtos químicos e sinalização de segurança a verificar?'),
(28,'Fiscalização e penalidades','Há notificações, autos ou prazos de fiscalização a acompanhar?'),
(29,'Trabalho portuário','Há operações portuárias?'),
(30,'Trabalho aquaviário','Há atividades aquaviárias?'),
(31,'Agricultura, pecuária, silvicultura, exploração florestal e aquicultura','Há atividades rurais ou aquicultura?'),
(32,'Serviços de saúde','Há atividades em serviços de saúde?'),
(34,'Construção, reparação e desmonte naval','Há atividades de construção, reparação ou desmonte naval?'),
(36,'Abate e processamento de carnes','Há abate ou processamento de carnes?'),
(37,'Plataformas de petróleo','Há atividades em plataformas de petróleo?'),
(38,'Limpeza urbana e manejo de resíduos sólidos','Há serviços de limpeza urbana ou manejo de resíduos sólidos?'),
]
SCREENING += [(f'NR-{n:02d}', title, question) for n,title,question in ADDITIONAL]
