"""Persisted contracts for the Windows job queue."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict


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


class GoalSpec(BaseModel):
    model_config = ConfigDict(extra='forbid')

    version: Literal[1] = 1
    company_id: int
    objective: str
    request: str
    deliverables: list[str]
    documents: list[DocumentRevision]
    execution_profile: ExecutionProfile
    public_research: bool


class InputRequired(ValueError):
    """A capability needs an input that the job does not have."""
