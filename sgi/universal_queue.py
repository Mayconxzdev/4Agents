"""Run registry implementations through the existing durable job transaction."""

from .capabilities import ExecutionPlan, rejection
from .capability_adapters import Invocation, planning_facts, step_specs
from .consultation import validate_job_goal
from .goals import GoalSpec, InputRequired
from .capabilities import plan_goal
from .enterprise_memory import scoped_context


class ImplementationFailed(Exception):
    def __init__(self, node, reason, facts, *, interrupted=False):
        super().__init__(reason)
        self.node, self.facts = node, facts
        self.interrupted = interrupted


def current_node(job):
    plan = ExecutionPlan.model_validate(job.options['execution_plan'])
    suffix = job.steps[job.cursor:]
    if [node.target for node in plan.nodes] != suffix or len(set(job.steps)) != len(job.steps):
        raise ValueError('Grafo salvo diverge das etapas na fila.')
    return plan.nodes[0]


def _evidence(results):
    return {result['tool']: result['data'] for result in results
            if result.get('execution_state') == 'fulfilled'}


def run_node(db, company, job, folder, registry, callbacks):
    node = current_node(job)
    goal, docs = validate_job_goal(db, company, job, folder, current=node.target != 'revisoes')
    if goal.version != 2:
        raise ValueError('Versão incompatível do objetivo universal.')
    facts = planning_facts(goal, job.options, docs, job.options.get('planning_environment', {}),
                           external_allowed=company.external_ai_allowed)
    facts['evidence'] = _evidence(job.results)
    memory = scoped_context(db, job)
    facts['enterprise_memory'] = memory
    facts['context'] = {**facts['context'], 'enterprise_memory': memory}
    if not node.capability:
        relevant = [v['reason'] for v in job.options.get('decision_log', ())
                    if v['target'] == node.target]
        reason = (' | '.join([node.reason, *relevant]))[:1800]
        return {'tool': node.target, 'label': node.target, 'data': {'Pendência': reason},
                'review_state': 'pendente de insumo', 'quality_warnings': [reason],
                'execution_state': 'pending'}, facts

    item = registry.get(node.capability)
    if item is None or item.spec != node.contract:
        raise ImplementationFailed(node, 'Implementação registrada ou contrato do plano indisponível.', facts)
    why = rejection(item.spec, goal, facts)
    if why or any(need not in facts['evidence'] for need in item.spec.requires):
        raise ImplementationFailed(node, why or 'Dependência sem resultado aceito.', facts)

    from copy import deepcopy
    from json import dumps

    try:
        if item.available is not None and not item.available(facts):
            raise InputRequired('Implementação indisponível no ambiente atual.')
        inputs = {k: facts['evidence'][k] for k in node.consumes if k in facts['evidence']}
        if item.input_type is not None:
            inputs = item.input_type.validate_python(inputs, strict=True)
        native = (db, company, job, folder, callbacks) if item.origin == 'internal' else None
        invocation_facts = {**facts, 'evidence': inputs}
        invocation_goal = goal.model_copy(deep=True)
        invocation_goal.context['enterprise_memory'] = memory
        if memory and 'external_data' in item.spec.permissions:
            raise InputRequired('A memória deste trabalho é local.')
        result = item.execute(Invocation(node.target, invocation_goal, deepcopy(inputs),
                                         deepcopy(invocation_facts), native))
        if not isinstance(result, dict) or not isinstance(result.get('data'), dict):
            raise InputRequired('O adaptador retornou um resultado fora do contrato.')
        registry.validate_output(node.target, result['data'])
        if result.get('review_state') in ('requer_correcao', 'pendente de insumo'):
            raise InputRequired(' | '.join(result.get('quality_warnings') or ['Resultado insuficiente na revisão.']))
        failed = [c.path for c in (*item.spec.postconditions, *goal.quality_criteria.get(node.target, ()))
                  if not c.matches(result['data'])]
        if failed:
            raise InputRequired('Critérios não atendidos: ' + ', '.join(failed))
        dumps(result, allow_nan=False)
    except Exception as exc:
        detail = str(exc)[:700] if item.origin == 'internal' or isinstance(exc, InputRequired) else type(exc).__name__
        raise ImplementationFailed(node, f'{type(exc).__name__}: {detail}', facts,
                                   interrupted=not isinstance(exc, InputRequired)) from exc
    state = 'partial' if result.get('review_state') in ('pesquisa inconclusiva', 'extração parcial') else 'fulfilled'
    result.update(tool=node.target, label=result.get('label') or item.spec.label or node.target,
                  capability=item.spec.identity, execution_state=state, planning_reason=node.reason)
    result.setdefault('context_used', list(inputs))
    result.setdefault('memory_used', [entry['id'] for entry in memory] if not item.spec.identity.startswith('portal.') else [])
    return result, facts


def update_plan(job, registry, facts, failure=None):
    goal = GoalSpec.model_validate(job.options['goal_spec'])
    evidence = _evidence(job.results)
    facts = {**facts, 'evidence': evidence}
    options = dict(job.options)
    decisions = list(options.get('decision_log', ()))
    if failure is not None:
        decisions.append({'target': failure.node.target, 'implementation': failure.node.capability,
                          'reason': str(failure)})
    settled = {r['tool'] for r in job.results}
    graph = plan_goal(goal, registry, facts, completed=evidence, settled=settled,
                      failed={d['implementation'] for d in decisions})
    prefix = job.steps[:job.cursor]
    job.steps = [*prefix, *(node.target for node in graph.nodes)]
    options['decision_log'] = decisions
    options['execution_plan'] = graph.model_dump(mode='json')
    options['step_specs'] = [s for s in options.get('step_specs', ()) if s['tool'] in prefix] + step_specs(graph, goal.request)
    if not graph.nodes:
        missing = set((*goal.deliverables, *goal.requirements)) - evidence.keys()
        unmet = [c.path for c in goal.completion if not c.matches(facts)]
        # Entregar um curso de 30 min quando foram solicitadas 2h NÃO cumpre
        # o objetivo, mesmo se todos os arquivos DOCX/PPTX/ZIP foram gerados.
        critical_gaps = {
            q.get('key') for r in job.results
            for q in (r.get('missing_questions') or ())
            if isinstance(q, dict) and q.get('key') in {'course_extra_sources'}
        }
        options['goal_met'] = not missing and not unmet and not critical_gaps
        if critical_gaps:
            options['planning_notes'] = [*options.get('planning_notes', ()),
                'Curso incompleto: carga horária solicitada não sustentada pelas fontes; '
                'forneça materiais adicionais e revise a duração antes de aprovar.']
        if unmet:
            options['planning_notes'] = [*options.get('planning_notes', ()),
                                         'Condições de conclusão pendentes: ' + ', '.join(unmet)]
    job.options = options
