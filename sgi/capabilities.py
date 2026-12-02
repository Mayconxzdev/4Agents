"""Versioned contracts, qualified implementations and deterministic planning."""

from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
from importlib.metadata import entry_points
import re
from typing import Callable, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from .goals import Condition, GoalSpec

_ARTIFACT = re.compile(r'[a-z][a-z0-9_.-]{0,75}(?:@[1-9][0-9]{0,5})?\Z')
_MAX_NODES = 128
_MAX_SEARCH = 2048


def artifact_key(value):
    if not _ARTIFACT.fullmatch(value):
        raise ValueError(f'Identificador de artefato inválido: {value}')
    return value.removesuffix('@1')


class CapabilitySpec(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)

    key: str
    version: int = Field(default=1, ge=1)
    output: str
    requires: tuple[str, ...] = ()
    consumes: tuple[str, ...] = ()
    preconditions: tuple[Condition, ...] = ()
    postconditions: tuple[Condition, ...] = ()
    permissions: frozenset[Literal['generation', 'public_web', 'external_data']] = frozenset()
    ram_gib: float = Field(default=0, ge=0, allow_inf_nan=False)
    vram_gib: float = Field(default=0, ge=0, allow_inf_nan=False)
    quality: int = Field(default=50, ge=0, le=100)
    cost: int = Field(default=0, ge=0)
    transaction: Literal['read', 'write'] = 'read'
    checkpoint_option: str | None = None
    label: str = ''
    aliases: tuple[str, ...] = ()
    focus: str = ''
    domain: str = ''
    aggregate: bool = False

    @model_validator(mode='after')
    def valid_contract(self):
        if '@' in self.key:
            raise ValueError('A versão da implementação deve ser informada no campo version')
        for name in (self.key, self.output, *self.requires, *self.consumes):
            if artifact_key(name) != name:
                raise ValueError('Use a forma canônica do artefato (sem @1)')
        return self

    @property
    def identity(self):
        return f'{self.key}@{self.version}'


@dataclass(frozen=True)
class Implementation:
    spec: CapabilitySpec
    execute: Callable
    origin: str
    input_type: TypeAdapter | None = None
    output_type: TypeAdapter | None = None
    available: Callable | None = None


class CapabilityRegistry:
    def __init__(self):
        self._implementations = {}
        self._outputs = defaultdict(list)
        self._schemas = {}
        self.discovery_notes = []

    def register(self, spec, execute, *, origin='internal', input_type=None, output_type=None, available=None):
        if spec.identity in self._implementations or not callable(execute):
            raise ValueError(f'Implementação inválida ou já registrada: {spec.identity}')
        self._qualify_schema(self._schemas, spec.output, output_type)
        item = Implementation(spec, execute, origin, input_type, output_type, available)
        self._implementations[spec.identity] = item
        self._outputs[spec.output].append(item)

    def get(self, identity):
        return self._implementations.get(identity)

    def candidates(self, output):
        return sorted(self._outputs.get(output, ()), key=lambda x: (-x.spec.quality, x.spec.cost, x.spec.identity))

    def outputs(self):
        return {key: tuple(item.spec for item in self.candidates(key)) for key in self._outputs}

    @staticmethod
    def _qualify_schema(schemas, artifact, adapter):
        if adapter is None:
            return
        existing = schemas.get(artifact)
        if existing is not None and existing.json_schema() != adapter.json_schema():
            raise ValueError(f'Esquema diferente para o mesmo contrato: {artifact}')
        schemas[artifact] = adapter

    def validate_output(self, artifact, data):
        schema = self._schemas.get(artifact)
        if schema is not None:
            schema.validate_python(data, strict=True)

    def discover(self, approvals):
        """Load only entry points explicitly approved by the installation administrator."""
        if not approvals:
            return
        for point in entry_points(group='portal_sgi.capabilities'):
            dist = point.dist
            if dist is None:
                continue
            source = (dist.metadata['Name'], dist.version, point.name)
            if source not in approvals:
                continue
            try:
                staging = CapabilityRegistry()
                point.load()(staging)
                items = staging._implementations
                if items.keys() & self._implementations.keys():
                    raise ValueError('Identidade duplicada')
                schemas = dict(self._schemas)
                for artifact, adapter in staging._schemas.items():
                    self._qualify_schema(schemas, artifact, adapter)
                for item in items.values():
                    self.register(item.spec, item.execute, origin=f'{source[0]}=={source[1]}',
                                  input_type=item.input_type, output_type=item.output_type, available=item.available)
            except Exception as exc:
                self.discovery_notes.append(f'{point.name}: {type(exc).__name__}')


class PlanNode(BaseModel):
    target: str
    capability: str | None = None
    contract: CapabilitySpec | None = None
    requires: tuple[str, ...] = ()
    consumes: tuple[str, ...] = ()
    reason: str
    alternatives: tuple[str, ...] = ()


class ExecutionPlan(BaseModel):
    nodes: list[PlanNode]


def rejection(spec, goal, facts):
    permissions = {
        'generation': goal.execution_profile.allows_generation and facts.get('generation', False),
        'public_web': goal.public_research and goal.execution_profile != 'simbolico',
        'external_data': goal.execution_profile.allows_external_ai and facts.get('external_data', False),
    }
    if any(not permissions[key] for key in spec.permissions):
        return 'permissão indisponível'
    if spec.ram_gib > facts.get('ram_gib', 0) or spec.vram_gib > facts.get('vram_gib', 0):
        return 'recursos de hardware insuficientes'
    max_cost = goal.restrictions.get('max_cost')
    if max_cost is None:
        max_cost = facts.get('max_cost')
    if max_cost is not None and spec.cost > float(max_cost):
        return 'custo acima do limite permitido'
    disabled = goal.restrictions.get('blocked_implementations') or []
    if spec.identity in disabled or spec.key in disabled:
        return 'implementação bloqueada no objetivo'
    unavailable = facts.get('unavailable_implementations') or ()
    if spec.identity in unavailable or spec.key in unavailable:
        return 'implementação indisponível no ambiente atual'
    min_quality = goal.restrictions.get('minimum_quality', 0)
    if spec.quality < min_quality:
        return 'abaixo da qualidade mínima pedida'
    missing = []
    for condition in spec.preconditions:
        if condition.matches(facts):
            continue
        scope, _, path = condition.path.partition('.')
        producer = path.partition('.')[0]
        if scope != 'evidence' or producer not in spec.requires or producer in facts.get('evidence', {}):
            missing.append(condition.path)
    if missing:
        return 'pré-condições ausentes: ' + ', '.join(missing)
    return ''


def plan_goal(goal: GoalSpec, registry: CapabilityRegistry, facts, *, completed=(), settled=(), failed=()):
    """Resolve demanded artifacts backwards, committing only viable dependency branches."""
    targets = tuple(dict.fromkeys(artifact_key(x) for x in (*goal.requirements, *goal.deliverables)))
    completed, failed, settled = set(completed), set(failed), set(settled)
    nodes, waiting = {}, {}
    budget = _MAX_SEARCH

    def resolve(target, branch, path):
        nonlocal budget
        if target in completed or target in branch:
            return ''
        if target in settled:
            return f'{target} terminou sem evidência suficiente'
        if target in path:
            return 'ciclo: ' + ' → '.join((*path, target))
        if budget <= 0 or len(path) + len(branch) >= _MAX_NODES:
            return 'limite de planejamento atingido'
        budget -= 1
        candidates = registry.candidates(target)
        rejected = []
        for index, item in enumerate(candidates):
            spec = item.spec
            reason = 'tentativa anterior falhou' if spec.identity in failed else rejection(spec, goal, facts)
            if reason:
                rejected.append(f'{spec.identity}: {reason}')
                continue
            if item.available is not None:
                try:
                    available = item.available(deepcopy(facts))
                except Exception:
                    available = False
                if not available:
                    rejected.append(f'{spec.identity}: indisponível no ambiente atual')
                    continue
            probe = dict(branch)
            required = spec.requires
            for need in required:
                reason = resolve(need, probe, (*path, target))
                if reason:
                    rejected.append(f'{spec.identity} exige {need}: {reason}')
                    break
            else:
                why = f'{spec.identity} entrega {target} com qualidade {spec.quality}'
                if rejected:
                    why += '. Alternativas descartadas: ' + ' | '.join(rejected)
                branch.update(probe)
                branch[target] = PlanNode(
                    target=target, capability=spec.identity, contract=spec, requires=required, reason=why,
                    alternatives=tuple(x.spec.identity for x in candidates[index + 1:]),
                )
                return ''
        return (' | '.join(rejected) or f'nenhuma implementação registrada para {target}')[:1500]

    for target in targets:
        budget = _MAX_SEARCH
        if target in settled:
            continue
        error = resolve(target, nodes, ())
        if error:
            waiting[target] = PlanNode(target=target, reason=error)

    ordered, available = [], set(completed)
    while nodes:
        ready = [n for n in nodes.values() if set(n.requires) <= available]
        item = next((n for n in ready if not n.contract.aggregate and not (set(n.contract.consumes) & nodes.keys())), None)
        item = item or next((n for n in ready if not n.contract.aggregate), None) or ready[0]
        inputs = available if item.contract.aggregate else available.intersection((*item.requires, *item.contract.consumes))
        ordered.append(item.model_copy(update={'consumes': tuple(sorted(inputs))}))
        available.add(item.target)
        del nodes[item.target]
    return ExecutionPlan(nodes=[*ordered, *(n for k, n in waiting.items() if k not in available)])
