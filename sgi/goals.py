"""Persisted contracts for the Windows job queue."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator


class ExecutionProfile(StrEnum):
    SYMBOLIC = 'simbolico'
    SPECIALIZED = 'local_especializado'
    LOCAL_AI = 'ia_local'
    EXTERNAL_AI = 'ia_externa'

    @property
    def allows_generation(self):
        return self in {self.LOCAL_AI, self.EXTERNAL_AI}

    @property
    def allows_external_ai(self):
        return self == self.EXTERNAL_AI


class DocumentRevision(BaseModel):
    document_id: int
    revision: int
    sha256: str


class Condition(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)

    path: str = Field(min_length=1, max_length=150)
    operation: Literal['present', 'equals', 'nonempty'] = 'present'
    value: JsonValue = None

    def matches(self, data):
        for part in self.path.split('.'):
            if not isinstance(data, dict) or part not in data:
                return False
            data = data[part]
        if self.operation == 'equals':
            return data == self.value
        if self.operation == 'nonempty':
            return bool(data)
        return data is not None


class GoalSpec(BaseModel):
    model_config = ConfigDict(extra='forbid')

    version: Literal[1, 2] = 1
    company_id: int
    objective: str
    request: str
    deliverables: list[str] = Field(max_length=64)
    documents: list[DocumentRevision]
    execution_profile: ExecutionProfile
    public_research: bool
    context: dict[str, JsonValue] = Field(default_factory=dict)
    restrictions: dict[str, JsonValue] = Field(default_factory=dict)
    requirements: list[str] = Field(default_factory=list, max_length=32)
    quality_criteria: dict[str, list[Condition]] = Field(default_factory=dict)
    completion: list[Condition] = Field(default_factory=list, max_length=32)

    @model_validator(mode='after')
    def validate_restrictions(self):
        quality = self.restrictions.get('minimum_quality', 0)
        blocked = self.restrictions.get('blocked_implementations', [])
        if type(quality) is not int or not 0 <= quality <= 100:
            raise ValueError('minimum_quality deve ser um inteiro de 0 a 100')
        if not isinstance(blocked, list) or any(not isinstance(key, str) for key in blocked):
            raise ValueError('blocked_implementations deve ser uma lista de identificadores')
        if self.version == 2 and not self.deliverables:
            raise ValueError('Informe ao menos um entregável')
        return self


class InputRequired(ValueError):
    """A capability needs an input that the job does not have."""


class RequestedDeliverables(BaseModel):
    model_config = ConfigDict(extra='forbid')
    deliverables: list[str] = Field(max_length=32)
