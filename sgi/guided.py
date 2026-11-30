"""User-facing objectives mapped to controlled, reviewable backend plans."""
from __future__ import annotations

OBJECTIVES = {
    'qualidade': {'label': 'Qualidade, ISO e auditoria', 'description': 'Organizar um diagnóstico, evidências, processos e plano de auditoria.', 'prompt': 'Analise os documentos da empresa e prepare um diagnóstico e um plano de auditoria.', 'tools': ['diagnostico', 'auditoria']},
    'seguranca': {'label': 'Normas e segurança do trabalho', 'description': 'Investigar quais NRs precisam ser verificadas e registrar lacunas.', 'prompt': 'Investigue as NRs pertinentes às atividades da empresa e indique o que precisa ser confirmado.', 'tools': ['nrs']},
    'dados': {'label': 'Documentos, formulários e indicadores', 'description': 'Organizar evidências e criar um formulário ou calcular um indicador a partir de dados.', 'prompt': 'Organize as informações da empresa e prepare os documentos, formulários ou indicadores necessários.', 'tools': ['diagnostico']},
    'treinamento': {'label': 'Cursos e treinamentos', 'description': 'Preparar materiais de treinamento completos para revisão do instrutor.', 'prompt': 'Prepare um treinamento com apostila, slides, avaliação e gabarito. Indique público, tema e carga horária.', 'tools': ['curso']},
}


def guided_tools(objective, *, docs, criteria, providers, wants_ai, metric, form_requested, procedure_requested, research_keys, research_as_source):
    if objective not in OBJECTIVES:
        raise ValueError('Escolha um dos quatro objetivos do atendimento')
    have_sources = bool(docs or (research_keys and research_as_source))
    if wants_ai and not providers:
        raise ValueError('Configure uma IA local ou escolha um provedor autorizado antes de usar redação inteligente')
    steps = list(OBJECTIVES[objective]['tools'])
    if objective == 'qualidade':
        if criteria:
            steps.insert(1, 'matriz')
        if wants_ai and have_sources:
            steps.insert(-1, 'processos')
        if procedure_requested:
            if not wants_ai or not have_sources:
                raise ValueError('Para redigir um procedimento, selecione IA e fontes autorizadas')
            steps.append('procedimento')
    elif objective == 'dados':
        if metric.get('document_id'):
            steps.append('indicadores')
        if form_requested:
            if not wants_ai:
                raise ValueError('Para criar um formulário inteligente, habilite IA')
            steps.append('formulario')
        if procedure_requested:
            if not wants_ai or not have_sources:
                raise ValueError('Para redigir um procedimento, selecione IA e fontes autorizadas')
            steps.append('procedimento')
        if len(steps) == 1 and not docs:
            raise ValueError('Selecione documentos, um cálculo ou a criação de formulário')
    elif objective == 'treinamento' and (not wants_ai or not have_sources):
        raise ValueError('Para desenvolver um curso, habilite IA e selecione materiais autorizados ou uma fonte pública')
    if research_keys:
        steps.insert(0,'pesquisa')
    return steps
