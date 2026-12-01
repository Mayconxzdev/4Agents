"""Catálogo de perguntas de TRIAGEM e referências estruturais NR-04/NR-05; não representa parecer jurídico.

Metadados e regras de triagem próprias, não cópias de texto protegido.
Verifique sempre edição, vigência e necessidade de avaliação habilitada.
"""
from __future__ import annotations
import re

OFFICIAL = "https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/comissao-tripartite-partitaria-permanente/normas-regulamentadora/normas-regulamentadoras-vigentes"
STRUCTURAL_REVISION = "estrutural-nr-v2"


def format_official_version(
    latest_portaria: str = '',
    updated_at: str = '',
    retrieved_at: str = '',
) -> str:
    """Build a human-readable NR version label combining dynamic MTE portaria and date."""
    port = ' '.join(str(latest_portaria or '').split())
    upd = ' '.join(str(updated_at or '').split())
    ret = str(retrieved_at or '').strip()[:10]
    if port and upd:
        return f'{port} (atualizado em {upd})'
    if port:
        return port
    if upd:
        return f'Atualizado em {upd}'
    if ret:
        return f'Capturado no MTE em {ret}'
    return ''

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
    (3, 'Embargo e interdição', 'Há situações ou determinações de risco grave e iminente a investigar?'),
    (4, 'SESMT', 'Foram verificados atividade econômica, grau de risco e número de trabalhadores?'),
    (8, 'Edificações', 'Há edificações e condições físicas do ambiente de trabalho a verificar?'),
    (11, 'Transporte e movimentação de materiais', 'Há transporte, movimentação, armazenagem ou manuseio de materiais?'),
    (13, 'Caldeiras, vasos de pressão, tubulações e tanques', 'Há equipamentos pressurizados ou tanques abrangidos a investigar?'),
    (14, 'Fornos', 'Há fornos industriais ou processos térmicos a investigar?'),
    (15, 'Atividades e operações insalubres', 'Há agentes ou condições potencialmente insalubres a avaliar tecnicamente?'),
    (16, 'Atividades e operações perigosas', 'Há atividades potencialmente perigosas a avaliar tecnicamente?'),
    (18, 'Construção', 'Há atividades da indústria da construção?'),
    (19, 'Explosivos', 'Há produção, armazenamento ou manuseio de explosivos?'),
    (20, 'Inflamáveis e combustíveis', 'Há instalações ou operações com inflamáveis ou combustíveis?'),
    (21, 'Trabalhos a céu aberto', 'Há atividades ao ar livre?'),
    (22, 'Mineração', 'Há atividade de mineração ou beneficiamento mineral?'),
    (24, 'Condições sanitárias e de conforto', 'Foram verificadas instalações sanitárias, alimentação e conforto?'),
    (25, 'Resíduos industriais', 'Há resíduos industriais a gerenciar?'),
    (26, 'Sinalização de segurança', 'Há produtos químicos e sinalização de segurança a verificar?'),
    (28, 'Fiscalização e penalidades', 'Há notificações, autos ou prazos de fiscalização a acompanhar?'),
    (29, 'Trabalho portuário', 'Há operações portuárias?'),
    (30, 'Trabalho aquaviário', 'Há atividades aquaviárias?'),
    (31, 'Agricultura, pecuária, silvicultura, exploração florestal e aquicultura', 'Há atividades rurais ou aquicultura?'),
    (32, 'Serviços de saúde', 'Há atividades em serviços de saúde?'),
    (34, 'Construção, reparação e desmonte naval', 'Há atividades de construção, reparação ou desmonte naval?'),
    (36, 'Abate e processamento de carnes', 'Há abate ou processamento de carnes?'),
    (37, 'Plataformas de petróleo', 'Há atividades em plataformas de petróleo?'),
    (38, 'Limpeza urbana e manejo de resíduos sólidos', 'Há serviços de limpeza urbana ou manejo de resíduos sólidos?'),
]
SCREENING += [(f'NR-{n:02d}', title, question) for n, title, question in ADDITIONAL]

SCREENING_BY_CODE = {code: (title, question) for code, title, question in SCREENING}

# Tabela de referência de Grau de Risco (NR-04 Anexo I) por prefixo CNAE 2.0 (4 dígitos específicos + 2 dígitos por divisão).
CNAE_RISK_GRADE_SPECIFIC = {
    '0600': 4, '0910': 4, '0990': 4,
    '1011': 3, '1012': 3, '1013': 3,
    '1921': 3, '1922': 3, '1931': 3,
    '2011': 3, '2012': 3, '2013': 3, '2014': 3, '2092': 4,
    '2320': 4, '2391': 4, '2392': 4,
    '2411': 4, '2412': 4, '2421': 4, '2422': 4, '2423': 4, '2424': 4, '2451': 4, '2452': 4,
    '2511': 4, '2512': 3, '2531': 4, '2532': 4, '2539': 4,
    '3011': 3, '3012': 3,
    '4120': 3, '4211': 4, '4212': 4, '4213': 4, '4221': 4, '4222': 4, '4291': 4, '4292': 4,
    '4311': 4, '4312': 4, '4313': 4, '4391': 4,
    '4681': 3, '4682': 3, '4684': 3, '4731': 3, '4784': 3,
    '5231': 3, '5232': 3, '5239': 3,
    '8610': 3, '8630': 3, '8640': 3,
}

CNAE_RISK_GRADE_DIVISION = {
    '01': 3, '02': 3, '03': 3,
    '05': 4, '06': 4, '07': 4, '08': 4, '09': 4,
    '10': 3, '11': 3, '12': 3, '13': 3, '14': 2, '15': 3, '16': 3, '17': 3, '18': 3,
    '19': 3, '20': 3, '21': 3, '22': 3, '23': 3, '24': 4, '25': 3, '26': 3, '27': 3,
    '28': 3, '29': 3, '30': 3, '31': 3, '32': 3, '33': 3,
    '35': 3, '36': 3, '37': 3, '38': 3, '39': 3,
    '41': 3, '42': 4, '43': 3,
    '45': 3, '46': 2, '47': 2,
    '49': 3, '50': 3, '51': 3, '52': 3, '53': 2,
    '55': 2, '56': 2,
    '58': 2, '59': 2, '60': 2, '61': 2, '62': 1, '63': 1,
    '64': 1, '65': 1, '66': 1,
    '68': 1, '69': 1, '70': 1, '71': 1, '72': 2, '73': 1, '74': 1, '75': 3,
    '77': 2, '78': 1, '79': 1, '80': 3, '81': 3, '82': 1,
    '84': 1, '85': 2, '86': 3, '87': 2, '88': 2,
    '90': 2, '91': 2, '92': 1, '93': 2, '94': 1, '95': 3, '96': 2, '97': 2, '99': 1,
}

# NRs setoriais/técnicas fortemente associadas a divisões ou grupos CNAE.
CNAE_SECTOR_NRS: list[tuple[tuple[str, ...], tuple[str, ...], str]] = [
    (('01', '02', '03'), ('NR-31', 'NR-21', 'NR-12'), 'Atividade rural, florestal ou aquicultura'),
    (('05', '07', '08', '09'), ('NR-22', 'NR-19', 'NR-21', 'NR-12'), 'Indústria extrativa / mineração'),
    (('0600', '0910'), ('NR-37', 'NR-20', 'NR-13', 'NR-33', 'NR-16'), 'Extração de petróleo e gás'),
    (('1011', '1012', '1013'), ('NR-36', 'NR-12', 'NR-13', 'NR-15', 'NR-17'), 'Abate e processamento de carnes'),
    (tuple(f'{d:02d}' for d in range(10, 34)), ('NR-12', 'NR-11', 'NR-10', 'NR-15', 'NR-25', 'NR-26'), 'Indústria de transformação / manufatura'),
    (('19', '20'), ('NR-20', 'NR-13', 'NR-16', 'NR-26', 'NR-33'), 'Refino, combustíveis e produtos químicos'),
    (('24',), ('NR-14', 'NR-13', 'NR-15', 'NR-12', 'NR-25'), 'Metalurgia e processos térmicos'),
    (('3011', '3012'), ('NR-34', 'NR-33', 'NR-35', 'NR-12'), 'Construção e reparação naval'),
    (('33',), ('NR-12', 'NR-10', 'NR-35', 'NR-33'), 'Manutenção e instalação de máquinas e equipamentos'),
    (('35',), ('NR-10', 'NR-16', 'NR-35', 'NR-21'), 'Eletricidade e gás'),
    (('38', '39'), ('NR-38', 'NR-25', 'NR-15', 'NR-21'), 'Coleta, manejo de resíduos sólidos e descontaminação'),
    (('41', '42', '43'), ('NR-18', 'NR-35', 'NR-21', 'NR-10', 'NR-11', 'NR-12'), 'Indústria da construção'),
    (('4681', '4682', '4731', '4784'), ('NR-20', 'NR-16', 'NR-23'), 'Comércio de combustíveis e inflamáveis'),
    (('49', '52'), ('NR-11', 'NR-17', 'NR-21'), 'Transporte e armazenagem'),
    (('50',), ('NR-30', 'NR-21'), 'Transporte aquaviário'),
    (('5231', '5232', '5239'), ('NR-29', 'NR-11', 'NR-35'), 'Operação portuária e terminais'),
    (('86',), ('NR-32', 'NR-15', 'NR-07', 'NR-06'), 'Serviços de atenção à saúde'),
]

# Limiares mínimos de trabalhadores por estabelecimento para constituição obrigatória:
# NR-04 Anexo II (SESMT) e NR-05 Quadro I (CIPA).
SESMT_THRESHOLDS = {1: 501, 2: 501, 3: 101, 4: 50}
CIPA_THRESHOLDS = {1: 81, 2: 51, 3: 20, 4: 20}


def cnae_risk_grade(cnae_code: str | int | None) -> int | None:
    digits = re.sub(r'\D', '', str(cnae_code or ''))
    if len(digits) < 2:
        return None
    if len(digits) >= 4 and digits[:4] in CNAE_RISK_GRADE_SPECIFIC:
        return CNAE_RISK_GRADE_SPECIFIC[digits[:4]]
    return CNAE_RISK_GRADE_DIVISION.get(digits[:2])


def evaluate_sesmt_rule(risk_grade: int | None, headcount: int | None) -> dict:
    if risk_grade not in SESMT_THRESHOLDS:
        return {'required': None, 'threshold': None, 'summary': 'Grau de risco não determinado; confirmar CNAE principal para dimensionamento do SESMT (NR-04).'}
    threshold = SESMT_THRESHOLDS[risk_grade]
    if headcount is None or headcount <= 0:
        return {'required': None, 'threshold': threshold, 'summary': f'Grau de risco {risk_grade}: SESMT obrigatório a partir de {threshold} trabalhadores (informar efetivo por estabelecimento).'}
    if headcount >= threshold:
        return {'required': True, 'threshold': threshold, 'summary': f'Efetivo de {headcount} trabalhadores com Grau de Risco {risk_grade} atinge o limiar do Anexo II da NR-04 (>= {threshold}) para constituição de SESMT.'}
    return {'required': False, 'threshold': threshold, 'summary': f'Efetivo de {headcount} trabalhadores com Grau de Risco {risk_grade} está abaixo do limiar de SESMT próprio ({threshold}); verificar eventual SESMT compartilhado/regionalizado.'}


def evaluate_cipa_rule(risk_grade: int | None, headcount: int | None, porte: str = '') -> dict:
    if 'MEI' in str(porte or '').upper():
        return {'required': False, 'representative_required': False, 'threshold': None, 'summary': 'MEI dispensado de constituir CIPA e de nomear representante da NR-05 (item 5.4.13.2).'}
    if risk_grade not in CIPA_THRESHOLDS:
        return {'required': None, 'representative_required': None, 'threshold': None, 'summary': 'Grau de risco não determinado; confirmar CNAE e efetivo para dimensionamento da CIPA (NR-05).'}
    threshold = CIPA_THRESHOLDS[risk_grade]
    if headcount is None or headcount <= 0:
        return {'required': None, 'representative_required': None, 'threshold': threshold, 'summary': f'Grau de risco {risk_grade}: CIPA constituída a partir de {threshold} trabalhadores; abaixo disso, representante designado da NR-05.'}
    if headcount >= threshold:
        return {'required': True, 'representative_required': False, 'threshold': threshold, 'summary': f'Efetivo de {headcount} trabalhadores com Grau de Risco {risk_grade} atinge o limiar do Quadro I da NR-05 (>= {threshold}) para constituição de CIPA.'}
    return {'required': False, 'representative_required': True, 'threshold': threshold, 'summary': f'Efetivo de {headcount} trabalhadores com Grau de Risco {risk_grade} fica abaixo do limiar de CIPA ({threshold}); aplicável designação de representante da NR-05.'}
