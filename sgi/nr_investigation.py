"""Versioned NR investigation, deterministic two-stage discovery, and document gap audit.
Candidate requests and screening indicators for professional review, never asserted legal rulings.
Public reference: official MTE NR catalog. Current normative texts/portarias must be checked at review.
"""
from __future__ import annotations
import re
import unicodedata
from .norms import (
    CNAE_SECTOR_NRS,
    OFFICIAL,
    SCREENING,
    SCREENING_BY_CODE,
    STRUCTURAL_REVISION,
    cnae_risk_grade,
    evaluate_cipa_rule,
    evaluate_sesmt_rule,
    format_official_version,
)

REVISION = STRUCTURAL_REVISION

# Topics and possible evidence are intentionally separate from mandatory documents.
TOPICS = {
    1: ('gerenciamento de riscos; inventário de riscos; plano de ação; organização do trabalho; pgr; gro', 'Descrição de atividades e exposições; inventário e plano de ação, se aplicáveis; responsabilidades'),
    3: ('risco grave e iminente; interdição; embargo', 'Comunicações de fiscalização, avaliações e medidas de controle, se existentes'),
    4: ('SESMT; grau de risco; dimensionamento; técnico de segurança; engenheiro de segurança', 'CNAE, número de trabalhadores por estabelecimento, enquadramento e registros da estrutura de SST'),
    5: ('CIPA; comissão; prevenção de acidentes; sipat', 'Número de trabalhadores por estabelecimento, enquadramento, registros e organização da prevenção'),
    6: ('EPI; equipamento de proteção individual; certificado de aprovação; ficha de epi', 'Avaliação de riscos, seleção, entrega, orientação e controle de EPI'),
    7: ('PCMSO; saúde ocupacional; exame ocupacional; aso', 'Informações de riscos e registros do programa de saúde ocupacional, conforme avaliação habilitada; evitar dados clínicos desnecessários'),
    8: ('edificação; piso; circulação; instalação; escada; guarda-corpo', 'Plantas e inspeções de condições físicas e circulação'),
    9: ('agente físico; agente químico; agente biológico; exposição ocupacional; higiene ocupacional', 'Descrição de exposição, medidas de controle e avaliações técnicas disponíveis'),
    10: ('eletricidade; instalação elétrica; serviço elétrico; painel elétrico; subestação; quadro elétrico', 'Inventário das instalações, atividades, pessoal autorizado, diagramas, procedimentos e registros de inspeção; confirmar escopo'),
    11: ('movimentação de materiais; empilhadeira; içamento; armazenagem; ponte rolante; talha', 'Inventário de equipamentos, procedimentos de transporte, inspeções, operadores e layout'),
    12: ('máquina; equipamento rotativo; prensa; proteção de máquina; manutenção de máquinas; torno; serra; ventilador industrial; exaustor', 'Inventário de máquinas, características e uso; análise de riscos, proteções, procedimentos de intervenção e registros de manutenção; confirmar exceções'),
    13: ('caldeira; vaso de pressão; tubulação; tanque pressurizado; compressor de ar', 'Inventário e características técnicas dos equipamentos; registros de inspeção e responsável técnico, conforme escopo'),
    14: ('forno industrial; processo térmico; forno; estufa industrial; fundição', 'Inventário, condições de instalação, operação e medidas de controle térmico'),
    15: ('insalubridade; ruído; calor; poeira; agentes químicos; vibração; ltcat', 'Descrição das exposições, avaliações e laudos técnicos existentes; não inferir adicional automaticamente'),
    16: ('periculosidade; inflamável; explosivo; energia elétrica; radiação ionizante', 'Descrição de atividades e condições de exposição, avaliações técnicas e medidas de controle'),
    17: ('ergonomia; posto de trabalho; levantamento de carga; organização do trabalho; aep; aet', 'Descrição de postos, tarefas, exigências físicas e cognitivas, avaliações existentes'),
    18: ('canteiro; obra; construção civil; demolição; andaime; escavação', 'Descrição da obra, etapas, responsáveis, riscos, equipamentos e documentação de SST aplicável'),
    19: ('explosivos; material explosivo; detonação', 'Caracterização da atividade, instalações, licenças e controles, se pertinentes'),
    20: ('inflamáveis; combustível; armazenamento de combustível; tanque de combustível; glp; solvente', 'Inventário de produtos, quantidades, instalações, atividade, procedimentos e resposta a emergência'),
    21: ('trabalho a céu aberto; trabalho ao ar livre; intempéries', 'Descrição de tarefas externas, condições ambientais e medidas de proteção'),
    22: ('mineração; beneficiamento mineral; mina; lavra', 'Perfil operacional, instalações, riscos, medidas de controle e registros de SST'),
    23: ('incêndio; saída de emergência; extintor; rota de fuga; hidrante; avcb; brigada de incêndio', 'Descrição de instalações, rotas, sinalização, medidas de resposta e documentação local pertinente'),
    24: ('sanitário; vestiário; refeitório; água potável', 'Descrição de instalações de conforto, sanitários, alimentação e população atendida'),
    25: ('resíduo industrial; efluente industrial; descarte de resíduos; mtr; pgrs', 'Inventário de resíduos, processos de manejo e medidas de controle'),
    26: ('sinalização de segurança; produto químico; ficha de segurança; fispq; fds; rotulagem', 'Sinalização, identificação e informações de segurança de produtos pertinentes'),
    28: ('fiscalização; auto de infração; notificação', 'Comunicações oficiais, prazos, providências e registros de acompanhamento'),
    29: ('operação portuária; porto; carga portuária; terminal portuário', 'Descrição de operações, instalações, equipamentos e atividades de trabalhadores'),
    30: ('atividade aquaviária; embarcação; trabalho a bordo', 'Descrição de embarcação, operações e condições de trabalho'),
    31: ('agricultura; pecuária; silvicultura; atividade rural; aquicultura; agrotóxico', 'Descrição de atividades, máquinas, produtos, trabalhadores e exposições'),
    32: ('serviço de saúde; laboratório clínico; material biológico; assistência à saúde; hospital; clínica', 'Descrição de serviços, agentes e tarefas, medidas de controle e registros pertinentes'),
    33: ('espaço confinado; entrada em tanque; atmosfera perigosa; silo; galeria subterrânea', 'Caracterização dos espaços, atividades de entrada, procedimentos, permissões e resposta a emergência; confirmar classificação'),
    34: ('construção naval; reparação naval; desmonte naval; estaleiro', 'Descrição de operações, instalações, riscos e controles'),
    35: ('trabalho em altura; risco de queda; acesso elevado; telhado; linha de vida; cinto paraquedista', 'Descrição de tarefas, altura e risco de queda, planejamento, proteção, capacitação e emergência; verificar campo de aplicação'),
    36: ('abate; frigorífico; processamento de carnes; câmara fria', 'Descrição de processos, máquinas, tarefas, ergonomia e exposições'),
    37: ('plataforma de petróleo; operação offshore', 'Descrição da instalação, atividades, riscos e controles'),
    38: ('limpeza urbana; manejo de resíduos sólidos; coleta de resíduos; varrição', 'Descrição de atividades, equipamentos, rotas, exposições e medidas de controle'),
}

INDIVIDUAL = {
    1: 'nr-1',
    4: 'norma-regulamentadora-no-4-nr-4',
    12: 'norma-regulamentadora-no-12-nr-12',
    33: 'norma-regulamentadora-no-33-nr-33',
    35: 'norma-regulamentadora-no-35-nr-35',
}

TRANSVERSAL_CORE = {'NR-01', 'NR-06', 'NR-07', 'NR-09', 'NR-17', 'NR-23', 'NR-24', 'NR-26'}
TRANSVERSAL_GENERAL = TRANSVERSAL_CORE | {'NR-04', 'NR-05', 'NR-08'}

# Evidências documentais típicas por NR para cruzamento real com o acervo da empresa.
NR_KEY_DOCUMENTS: dict[str, list[tuple[str, tuple[str, ...]]]] = {
    'NR-01': [
        ('PGR — Programa de Gerenciamento de Riscos', ('pgr', 'programa de gerenciamento de riscos', 'gro', 'gerenciamento de riscos ocupacionais')),
        ('Inventário de Riscos Ocupacionais', ('inventario de riscos', 'levantamento de perigos', 'matriz de riscos ocupacionais', 'avaliacao de riscos')),
        ('Plano de Ação de SST', ('plano de acao', 'cronograma de acoes', 'medidas de prevencao')),
        ('Ordens de Serviço / Capacitações de SST', ('ordem de servico', 'os de seguranca', 'integracao de seguranca', 'certificado de treinamento')),
    ],
    'NR-04': [
        ('Enquadramento CNAE / Grau de Risco e Dimensionamento SESMT', ('sesmt', 'dimensionamento', 'grau de risco', 'registro do sesmt', 'anexo ii')),
    ],
    'NR-05': [
        ('Documentação da CIPA ou Designação de Representante NR-05', ('cipa', 'ata de eleicao', 'ata de posse', 'ata de reuniao', 'representante da cipa', 'designado cipa', 'sipat')),
    ],
    'NR-06': [
        ('Fichas de Entrega e Controle de EPI (com CA)', ('ficha de epi', 'entrega de epi', 'controle de epi', 'certificado de aprovacao', 'equipamento de protecao individual')),
    ],
    'NR-07': [
        ('PCMSO — Programa de Controle Médico de Saúde Ocupacional', ('pcmso', 'controle medico de saude ocupacional', 'relatorio analitico')),
        ('Controle de ASOs / Exames Ocupacionais', ('aso', 'atestado de saude ocupacional', 'exame periodico', 'exame admissional')),
    ],
    'NR-08': [
        ('Inspeções de Edificações, Pisos e Circulação', ('inspecao predial', 'condicoes de edificacoes', 'planta baixa', 'piso e circulacao')),
    ],
    'NR-09': [
        ('Avaliações Ambientais / Higiene Ocupacional', ('higiene ocupacional', 'avaliacao ambiental', 'dosimetria', 'avaliacao quantitativa', 'agentes fisicos', 'agentes quimicos')),
    ],
    'NR-10': [
        ('Prontuário de Instalações Elétricas (PIE)', ('prontuario de instalacoes eletricas', 'pie', 'laudo eletrico', 'spda', 'aterramento')),
        ('Diagramas Unifilares e Procedimentos Elétricos', ('diagrama unifilar', 'esquema unifilar', 'procedimento eletrico', 'bloqueio eletrico', 'loto')),
        ('Capacitação e Autorização NR-10', ('nr-10', 'nr 10', 'autorizacao eletrica', 'treinamento nr-10', 'curso nr 10')),
    ],
    'NR-11': [
        ('Inventário e Inspeções de Equipamentos de Movimentação', ('empilhadeira', 'ponte rolante', 'talha', 'checklist de empilhadeira', 'inspecao de icamento')),
        ('Habilitação e Procedimentos de Operação NR-11', ('operador de empilhadeira', 'nr-11', 'nr 11', 'movimentacao de cargas')),
    ],
    'NR-12': [
        ('Inventário de Máquinas e Equipamentos', ('inventario de maquinas', 'lista de maquinas', 'cadastro de maquinas', 'catalogo de equipamentos')),
        ('Apreciação / Análise de Riscos de Máquinas (NR-12)', ('apreciacao de riscos', 'analise de riscos de maquinas', 'laudo nr-12', 'laudo nr 12', 'hrn')),
        ('Procedimentos de Operação, Manutenção e Bloqueio', ('procedimento de manutencao', 'manual de operacao', 'bloqueio e etiquetagem', 'loto', 'registro de manutencao')),
    ],
    'NR-13': [
        ('Prontuário e Registro de Segurança de Caldeiras/Vasos de Pressão', ('prontuario nr-13', 'vaso de pressao', 'caldeira', 'compressor', 'registro de seguranca', 'livro nr-13')),
        ('Relatórios de Inspeção NR-13 e ART', ('inspecao nr-13', 'inspecao nr 13', 'teste hidrostatico', 'valvula de seguranca', 'calibracao de manometro')),
    ],
    'NR-14': [
        ('Inventário e Procedimentos de Controle Térmico de Fornos', ('forno industrial', 'controle termico', 'inspecao de forno', 'nr-14')),
    ],
    'NR-15': [
        ('Laudo Técnico de Insalubridade / LTCAT', ('laudo de insalubridade', 'ltcat', 'insalubridade', 'limite de tolerancia', 'nr-15')),
    ],
    'NR-16': [
        ('Laudo Técnico de Periculosidade', ('laudo de periculosidade', 'periculosidade', 'area de risco', 'nr-16')),
    ],
    'NR-17': [
        ('AEP / AET — Avaliação ou Análise Ergonômica do Trabalho', ('aep', 'aet', 'avaliacao ergonomica', 'analise ergonomica', 'laudo ergonomico', 'nr-17')),
    ],
    'NR-18': [
        ('PGR da Obra / Projeto de Canteiro e Proteções Coletivas', ('pgr da obra', 'pcmat', 'canteiro de obras', 'nr-18', 'protecao coletiva')),
    ],
    'NR-19': [
        ('Licenças, Inventário e Controles de Explosivos', ('explosivo', 'paiol', 'plano de fogo', 'nr-19')),
    ],
    'NR-20': [
        ('Prontuário da Instalação de Inflamáveis e Combustíveis (NR-20)', ('prontuario nr-20', 'inflamaveis', 'combustiveis', 'plano de resposta a emergencia', 'nr-20')),
    ],
    'NR-21': [
        ('Medidas de Proteção para Trabalho a Céu Aberto', ('ceu aberto', 'abrigo', 'protecao solar', 'intemperies', 'nr-21')),
    ],
    'NR-22': [
        ('PGR da Mineração e Planos Operacionais NR-22', ('mineracao', 'lavra', 'nr-22', 'plano de transito')),
    ],
    'NR-23': [
        ('AVCB / CLCB e Inspeção de Equipamentos de Combate a Incêndio', ('avcb', 'clcb', 'corpo de bombeiros', 'inspecao de extintores', 'extintor', 'hidrante')),
        ('Plano de Emergência e Brigada de Incêndio', ('plano de emergencia', 'brigada de incendio', 'rota de fuga', 'simulado de evacuacao')),
    ],
    'NR-24': [
        ('Inspeção de Instalações Sanitárias, Vestiários e Refeitório', ('sanitario', 'vestiario', 'refeitorio', 'agua potavel', 'potabilidade', 'nr-24')),
    ],
    'NR-25': [
        ('PGRS / Inventário de Resíduos Industriais e MTR', ('pgrs', 'residuo industrial', 'residuos solidos', 'mtr', 'manifesto de transporte', 'destinacao de residuos', 'efluente')),
    ],
    'NR-26': [
        ('FDS / FISPQ de Produtos Químicos e Sinalização de Segurança', ('fispq', 'fds', 'ficha de dados de seguranca', 'rotulagem', 'ghs', 'sinalizacao de seguranca')),
    ],
    'NR-28': [
        ('Controle de Notificações e Autos de Fiscalização', ('auto de infracao', 'notificacao mte', 'fiscalizacao trabalhista', 'nr-28')),
    ],
    'NR-29': [
        ('Documentação de SST Portuária (NR-29)', ('operacao portuaria', 'ogmo', 'nr-29')),
    ],
    'NR-30': [
        ('Documentação de Segurança Aquaviária (NR-30)', ('embarcacao', 'aquaviario', 'nr-30')),
    ],
    'NR-31': [
        ('PGRTR — Programa de Gerenciamento de Riscos no Trabalho Rural', ('pgrtr', 'trabalho rural', 'agrotoxico', 'nr-31')),
    ],
    'NR-32': [
        ('Plano de Prevenção de Riscos com Perfurocortantes / PGRSS (NR-32)', ('pgrss', 'perfurocortante', 'material biologico', 'imunizacao', 'nr-32')),
    ],
    'NR-33': [
        ('Cadastro de Espaços Confinados e PET (Permissão de Entrada e Trabalho)', ('espaco confinado', 'pet', 'permissao de entrada', 'vigia', 'supervisor de entrada', 'nr-33')),
    ],
    'NR-34': [
        ('APR / PT e Controles de Construção e Reparação Naval (NR-34)', ('estaleiro', 'reparacao naval', 'trabalho a quente', 'nr-34')),
    ],
    'NR-35': [
        ('APR, Permissão de Trabalho (PT) e Capacitação em Altura (NR-35)', ('trabalho em altura', 'nr-35', 'nr 35', 'permissao de trabalho', 'linha de vida', 'ancoragem', 'resgate em altura')),
    ],
    'NR-36': [
        ('Avaliações de Frigorífico / Pausas e Ergonomia NR-36', ('frigorifico', 'abatedouro', 'camara fria', 'nr-36')),
    ],
    'NR-37': [
        ('Documentação de Segurança em Plataformas Offshore (NR-37)', ('plataforma de petroleo', 'offshore', 'nr-37')),
    ],
    'NR-38': [
        ('Procedimentos e Controles de Limpeza Urbana / Coleta (NR-38)', ('limpeza urbana', 'coleta de residuos', 'varricao', 'nr-38')),
    ],
}

_STOPWORDS = frozenset({
    'de', 'da', 'do', 'das', 'dos', 'em', 'no', 'na', 'nos', 'nas', 'para', 'por', 'com',
    'sem', 'ou', 'e', 'a', 'o', 'as', 'os', 'um', 'uma', 'se', 'que', 'ao', 'aos', 'conforme',
    'aplicaveis', 'aplicavel', 'existentes', 'pertinentes', 'disponiveis', 'evitar', 'confirmar',
    'escopo', 'excecoes', 'dados', 'registros', 'descricao', 'atividades', 'medidas', 'controle',
})


def _norm(text: str | None) -> str:
    s = unicodedata.normalize('NFKD', str(text or '')).encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'\s+', ' ', s.lower()).strip()


def _match_term(term: str, haystack_norm: str) -> bool:
    t = _norm(term)
    if not t or not haystack_norm:
        return False
    return bool(re.search(r'(?<!\w)' + re.escape(t) + r'(?!\w)', haystack_norm))


def _normalize_official_metadata(official_metadata) -> dict[str, dict]:
    if not official_metadata:
        return {}
    if isinstance(official_metadata, dict):
        if 'official_metadata' in official_metadata and isinstance(official_metadata['official_metadata'], dict):
            return official_metadata['official_metadata']
        if 'captures' in official_metadata and isinstance(official_metadata['captures'], list):
            official_metadata = official_metadata['captures']
        else:
            return {str(k).upper(): v for k, v in official_metadata.items() if isinstance(v, dict)}
    if isinstance(official_metadata, list):
        mapped: dict[str, dict] = {}
        for cap in official_metadata:
            if not isinstance(cap, dict):
                continue
            code = str(cap.get('nr_code') or cap.get('code') or '').upper()
            if not code:
                continue
            existing = mapped.get(code)
            if existing is None or (not existing.get('official_version') and cap.get('official_version')):
                mapped[code] = cap
        return mapped
    return {}


def resolve_rule_revision(code: str = '', official_meta: dict | None = None) -> str:
    """Combine structural investigation revision with dynamic MTE portaria/date metadata."""
    meta = official_meta or {}
    version_label = str(meta.get('official_version') or '').strip()
    if not version_label:
        version_label = format_official_version(
            str(meta.get('latest_portaria') or ''),
            str(meta.get('updated_at') or ''),
            str(meta.get('retrieved_at') or ''),
        )
    if version_label:
        return f'{REVISION} | MTE: {version_label}'
    return REVISION


def guidance(code: str, *, official_meta: dict | None = None) -> dict:
    n = int(code.split('-')[-1])
    terms, docs = TOPICS[n]
    return {
        'topics': terms.split('; '),
        'candidate_documents': docs.split('; '),
        'reference': OFFICIAL + '/' + INDIVIDUAL[n] if n in INDIVIDUAL else OFFICIAL,
        'review_revision': resolve_rule_revision(code, official_meta),
    }


def _extract_profile_fields(company_profile) -> dict:
    if company_profile is None:
        return {'cnaes': [], 'sector': '', 'description': '', 'headcount': None, 'porte': '', 'name': ''}

    def get_val(key, default=None):
        if isinstance(company_profile, dict):
            return company_profile.get(key, default)
        return getattr(company_profile, key, default)

    cnaes: list[tuple[str, str]] = []

    def add_cnae(item):
        if isinstance(item, dict):
            code = re.sub(r'\D', '', str(item.get('codigo') or item.get('code') or item.get('id') or ''))
            desc = str(item.get('descricao') or item.get('text') or '')
            if code or desc:
                cnaes.append((code, desc))
        elif isinstance(item, (str, int)):
            raw = str(item).strip()
            digits = re.sub(r'\D', '', raw)
            if digits and len(digits) >= 2 and re.fullmatch(r'[\d.\-/ ]+', raw):
                cnaes.append((digits, ''))
            elif raw:
                cnaes.append((digits if len(digits) >= 4 else '', raw))

    add_cnae(get_val('cnae_principal'))
    add_cnae(get_val('cnae'))
    for sec in (get_val('cnaes_secundarios') or []):
        add_cnae(sec)
    for sec in (get_val('secondary') or []):
        add_cnae(sec)

    raw_hc = None
    for hc_key in ('headcount', 'employees', 'trabalhadores', 'funcionarios', 'num_funcionarios'):
        val = get_val(hc_key)
        if val is not None and str(val).strip() != '':
            try:
                raw_hc = int(val)
                break
            except (ValueError, TypeError):
                continue

    return {
        'cnaes': cnaes,
        'sector': str(get_val('sector') or ''),
        'description': str(get_val('description') or ''),
        'headcount': raw_hc,
        'porte': str(get_val('porte') or ''),
        'name': str(get_val('name') or ''),
    }


def _normalize_passages(passages_text) -> str:
    if not passages_text:
        return ''
    if isinstance(passages_text, str):
        return _norm(passages_text)
    parts: list[str] = []
    for item in passages_text:
        if isinstance(item, dict):
            parts.append(str(item.get('title') or ''))
            parts.append(str(item.get('text') or item.get('content') or ''))
        elif isinstance(item, (tuple, list)):
            parts.extend(str(x or '') for x in item)
        else:
            parts.append(str(item or ''))
    return _norm('\n'.join(parts))


def _cnae_matches_prefix(code: str, prefixes: tuple[str, ...]) -> bool:
    if not code:
        return False
    return any(code.startswith(p) for p in prefixes)


def discover_candidate_nrs(
    company_profile,
    passages_text=None,
    facts: dict | None = None,
    *,
    official_metadata: dict | list | None = None,
) -> list[dict]:
    """Stage 1 deterministic NR discovery using CNAE/GR (NR-04), headcount (NR-04/NR-05),
    company profile text, indexed document passages, and optional declared facts.
    """
    facts = facts or {}
    prof = _extract_profile_fields(company_profile)
    meta_by_code = _normalize_official_metadata(official_metadata)

    # Determine highest applicable Risk Grade across primary and secondary CNAEs.
    risk_grades = [g for code, _ in prof['cnaes'] if (g := cnae_risk_grade(code)) is not None]
    risk_grade = max(risk_grades) if risk_grades else None
    headcount = prof['headcount']
    porte = prof['porte']

    sesmt_eval = evaluate_sesmt_rule(risk_grade, headcount)
    cipa_eval = evaluate_cipa_rule(risk_grade, headcount, porte=porte)

    cnae_desc_text = ' '.join(desc for _, desc in prof['cnaes'] if desc)
    profile_norm = _norm(' '.join([prof['name'], prof['sector'], prof['description'], cnae_desc_text]))
    passages_norm = _normalize_passages(passages_text)

    # Map CNAE sector rules to candidate NRs.
    cnae_nr_reasons: dict[str, list[str]] = {}
    for code, desc in prof['cnaes']:
        if not code:
            continue
        for prefixes, nrs, label in CNAE_SECTOR_NRS:
            if _cnae_matches_prefix(code, prefixes):
                reason = f'CNAE {code} ({label})'
                for nr_code in nrs:
                    cnae_nr_reasons.setdefault(nr_code, [])
                    if reason not in cnae_nr_reasons[nr_code]:
                        cnae_nr_reasons[nr_code].append(reason)

    is_mei = 'MEI' in porte.upper()
    rows: list[dict] = []

    for code, title, question in SCREENING:
        nr_official = meta_by_code.get(code.upper()) or {}
        g = guidance(code, official_meta=nr_official)
        answer = str(facts.get(code, 'não informado')).strip().lower()
        profile_clues = [t for t in g['topics'] if _match_term(t, profile_norm)]
        text_clues = [t for t in g['topics'] if _match_term(t, passages_norm)]
        cnae_triggers = cnae_nr_reasons.get(code, [])

        score = 0
        reasons: list[str] = []
        headcount_rule = ''

        if answer == 'sim':
            score += 6
            reasons.append('Atividade explicitamente declarada como presente (sim).')

        if cnae_triggers:
            score += 4
            reasons.extend(cnae_triggers)

        if profile_clues:
            score += 2
            reasons.append('Pistas no perfil/CNAE: ' + ', '.join(profile_clues[:5]))

        if text_clues:
            score += 3
            reasons.append('Evidências/menções no acervo indexado: ' + ', '.join(text_clues[:5]))

        # Regras específicas de porte / Grau de Risco
        if code == 'NR-01':
            if is_mei:
                score = max(score, 1)
                reasons.append('MEI possui dispensa de elaboração de PGR (NR-01), mantendo obrigações gerais de informação e prevenção.')
            else:
                score += 5
                reasons.append('NR-01 (GRO/PGR) aplicável a organizações com empregados; revisar enquadramento de ME/EPP GR 1-2 se pertinente.')
        elif code == 'NR-04':
            headcount_rule = sesmt_eval['summary']
            reasons.append(headcount_rule)
            if sesmt_eval['required'] is True:
                score += 5
            elif sesmt_eval['required'] is None and risk_grade is not None:
                score += 2
            elif risk_grade is not None and risk_grade >= 3:
                score += 1
        elif code == 'NR-05':
            headcount_rule = cipa_eval['summary']
            reasons.append(headcount_rule)
            if cipa_eval['required'] is True:
                score += 5
            elif cipa_eval['representative_required'] is True:
                score += 3
            elif cipa_eval['required'] is None and not is_mei:
                score += 2
        elif code in TRANSVERSAL_CORE:
            if not is_mei:
                score += 3 if (risk_grade and risk_grade >= 3) else 2
                reasons.append(f'Norma transversal de SST ({title}) recomendada para triagem operacional.')
        elif code == 'NR-08':
            score += 1
            reasons.append('Condições físicas e circulação de edificações (triagem geral).')

        if answer == 'não':
            if text_clues or cnae_triggers:
                priority = 'media'
                candidate = True
                reasons.append('Atividade declarada como "não", porém há pistas no CNAE ou acervo; confirmar exceções.')
            else:
                priority = 'negada'
                candidate = False
                reasons.append('Atividade declarada como inexistente (não); confirmar escopo e exceções.')
        else:
            if score >= 5:
                priority = 'alta'
                candidate = True
            elif score >= 2:
                priority = 'media'
                candidate = True
            else:
                priority = 'baixa'
                candidate = False

        if not reasons:
            reasons.append('Sem indícios automáticos no perfil ou acervo; manter em triagem condicional.')

        rows.append({
            'code': code,
            'title': title,
            'question': question,
            'candidate': candidate,
            'priority': priority,
            'score': score,
            'risk_grade': risk_grade,
            'headcount': headcount,
            'headcount_rule': headcount_rule,
            'declared': answer,
            'reasons': list(dict.fromkeys(reasons)),
            'cnae_triggers': cnae_triggers,
            'profile_clues': profile_clues,
            'text_clues': text_clues,
            'candidate_documents': g['candidate_documents'],
            'documents_to_investigate': g['candidate_documents'],
            'reference': g['reference'],
            'rule_revision': g['review_revision'],
            'official_version': nr_official.get('official_version') or format_official_version(
                str(nr_official.get('latest_portaria') or ''),
                str(nr_official.get('updated_at') or ''),
            ),
            'updated_at': str(nr_official.get('updated_at') or ''),
            'latest_portaria': str(nr_official.get('latest_portaria') or ''),
            'review_required': True,
        })

    priority_order = {'alta': 0, 'media': 1, 'baixa': 2, 'negada': 3}
    rows.sort(key=lambda r: (priority_order.get(r['priority'], 9), -r['score'], int(r['code'].split('-')[1])))
    return rows


def _normalize_doc_collection(doc_titles_and_texts) -> list[tuple[str, str]]:
    docs: list[tuple[str, str]] = []
    if not doc_titles_and_texts:
        return docs
    if isinstance(doc_titles_and_texts, dict):
        for title, text in doc_titles_and_texts.items():
            docs.append((str(title), _norm(f'{title} {text}')))
        return docs
    for item in doc_titles_and_texts:
        if isinstance(item, dict):
            title = str(item.get('title') or item.get('filename') or item.get('name') or 'Documento sem título')
            text = str(item.get('text') or item.get('content') or '')
            docs.append((title, _norm(f'{title} {text}')))
        elif isinstance(item, (tuple, list)) and len(item) >= 2:
            title = str(item[0] or 'Documento sem título')
            text = str(item[1] or '')
            docs.append((title, _norm(f'{title} {text}')))
        else:
            raw = str(item or '')
            docs.append((raw[:80] or 'Documento', _norm(raw)))
    return docs


def _fallback_patterns_for_doc(doc_label: str) -> tuple[str, ...]:
    tokens = [w for w in re.findall(r'[a-z0-9]{4,}', _norm(doc_label)) if w not in _STOPWORDS]
    return tuple(dict.fromkeys(tokens))


def audit_nr_document_gaps(nr_rows: list[dict], doc_titles_and_texts, *, only_candidates: bool = True) -> dict:
    """Cross-check candidate NR documents against the company's actual document repository,
    identifying evidenced documents and actionable missing-document gaps.
    """
    docs = _normalize_doc_collection(doc_titles_and_texts)
    has_candidate_flag = any('candidate' in row for row in nr_rows)
    if only_candidates and has_candidate_flag:
        target_rows = [row for row in nr_rows if row.get('candidate')]
    else:
        target_rows = list(nr_rows)

    audited_rows: list[dict] = []
    actionable_gaps: list[dict] = []
    covered_count = 0
    partial_count = 0
    pending_count = 0
    total_found = 0
    total_missing = 0

    for row in target_rows:
        code = row['code']
        title = row.get('title') or SCREENING_BY_CODE.get(code, ('', ''))[0]
        key_specs = NR_KEY_DOCUMENTS.get(code)
        if not key_specs:
            fallback_docs = row.get('candidate_documents') or row.get('documents_to_investigate') or guidance(code)['candidate_documents']
            key_specs = [(d, _fallback_patterns_for_doc(d)) for d in fallback_docs]

        found_docs: list[dict] = []
        missing_docs: list[dict] = []

        for doc_name, patterns in key_specs:
            matched_sources: list[str] = []
            matched_terms: list[str] = []
            for src_title, src_norm in docs:
                hits = [pat for pat in patterns if _match_term(pat, src_norm)]
                if hits:
                    matched_sources.append(src_title)
                    for h in hits:
                        if h not in matched_terms:
                            matched_terms.append(h)
            if matched_sources:
                found_docs.append({
                    'document': doc_name,
                    'matched_sources': matched_sources,
                    'matched_terms': matched_terms,
                })
            else:
                gap = {
                    'nr_code': code,
                    'nr_title': title,
                    'document': doc_name,
                    'action': f'[{code}] Solicitar, elaborar ou anexar evidência documental: {doc_name}.',
                }
                missing_docs.append(gap)
                actionable_gaps.append(gap)

        total_expected = len(key_specs)
        coverage = round(len(found_docs) / total_expected, 3) if total_expected else 0.0
        if found_docs and not missing_docs:
            status = 'coberto'
            covered_count += 1
        elif found_docs and missing_docs:
            status = 'parcial'
            partial_count += 1
        else:
            status = 'pendente'
            pending_count += 1

        total_found += len(found_docs)
        total_missing += len(missing_docs)

        audited_rows.append({
            'code': code,
            'title': title,
            'priority': row.get('priority', 'media'),
            'candidate': row.get('candidate', True),
            'status': status,
            'coverage_ratio': coverage,
            'found_documents': found_docs,
            'missing_documents': missing_docs,
            'rule_revision': row.get('rule_revision', REVISION),
            'official_version': row.get('official_version', ''),
            'updated_at': row.get('updated_at', ''),
            'latest_portaria': row.get('latest_portaria', ''),
            'review_required': True,
        })

    dynamic_revisions = [
        str(r.get('rule_revision') or '')
        for r in audited_rows
        if r.get('official_version') or r.get('updated_at') or r.get('latest_portaria')
    ]
    if not dynamic_revisions:
        dynamic_revisions = [
            str(r.get('rule_revision') or '')
            for r in target_rows
            if '| MTE:' in str(r.get('rule_revision') or '')
        ]
    review_rev = dynamic_revisions[0] if len(dynamic_revisions) == 1 else (
        f'{REVISION} | {len(dynamic_revisions)} NR(s) com versão oficial MTE capturada'
        if dynamic_revisions else REVISION
    )

    return {
        'rows': audited_rows,
        'actionable_gaps': actionable_gaps,
        'summary': {
            'total_nrs_audited': len(audited_rows),
            'covered': covered_count,
            'partial': partial_count,
            'pending': pending_count,
            'total_found_documents': total_found,
            'total_missing_documents': total_missing,
        },
        'review_revision': review_rev,
        'review_required': True,
    }
