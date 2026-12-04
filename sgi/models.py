"""Modelo relacional para o consultor SGI. Cada registro operacional tem company_id."""
from datetime import datetime, timezone
from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, ForeignKeyConstraint, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Scoped:
    scope_id: Mapped[int | None] = mapped_column(ForeignKey('enterprise_scopes.id'), nullable=True)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Company(Base):
    __tablename__ = "companies"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    cnpj: Mapped[str] = mapped_column(String(18), default="")
    website: Mapped[str] = mapped_column(String(255), default="")
    cnae_principal: Mapped[str] = mapped_column(String(120), default="")
    cnaes_secundarios: Mapped[list] = mapped_column(JSON, default=list)
    uf: Mapped[str] = mapped_column(String(4), default="")
    sector: Mapped[str] = mapped_column(String(180), default="")
    headcount: Mapped[int | None] = mapped_column(Integer, nullable=True)
    description: Mapped[str] = mapped_column(Text, default="")
    external_ai_allowed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class EnterpriseScope(Base):
    __tablename__ = 'enterprise_scopes'
    __table_args__ = (
        UniqueConstraint('company_id', 'parent_key', 'kind', 'name_key'),
        UniqueConstraint('company_id', 'id'),
        ForeignKeyConstraint(['company_id', 'parent_id'], ['enterprise_scopes.company_id', 'enterprise_scopes.id']),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey('companies.id'), index=True)
    parent_id: Mapped[int | None] = mapped_column(nullable=True)
    parent_key: Mapped[int] = mapped_column(default=0)
    kind: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(180))
    name_key: Mapped[str] = mapped_column(String(180))
    identifier: Mapped[str] = mapped_column(String(60), default='')


class Document(Scoped, Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    filename: Mapped[str] = mapped_column(String(255))
    storage_name: Mapped[str] = mapped_column(String(80))
    mime: Mapped[str] = mapped_column(String(100))
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(Integer)
    category: Mapped[str] = mapped_column(String(70), default="Evidência")
    edition: Mapped[str] = mapped_column(String(60), default="1")
    confidentiality: Mapped[str] = mapped_column(String(20), default="local")
    extraction_status: Mapped[str] = mapped_column(String(40), default="pendente")
    extracted_text: Mapped[str] = mapped_column(Text, default="")
    series_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    revision_index: Mapped[int] = mapped_column(Integer, default=1)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class DocumentPassage(Base):
    """Rastreabilidade do conteúdo: cada passagem tem origem e versão de documento."""
    __tablename__ = "document_passages"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    location: Mapped[str] = mapped_column(String(180))
    position: Mapped[int] = mapped_column(Integer)
    body: Mapped[str] = mapped_column(Text)



class Engagement(Base):
    __tablename__ = "engagements"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    objective: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(40), default="planejado")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Requirement(Base):
    __tablename__ = "requirements"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True)
    title: Mapped[str] = mapped_column(String(180))
    screening_question: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(Text)
    reference_label: Mapped[str] = mapped_column(String(130), default="Consultar versão vigente")
    review_date: Mapped[str] = mapped_column(String(15), default="2026-11-23")


class NRReview(Base):
    __tablename__ = "nr_reviews"
    __table_args__ = (UniqueConstraint("company_id", "requirement_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    requirement_id: Mapped[int] = mapped_column(ForeignKey("requirements.id"))
    status: Mapped[str] = mapped_column(String(40), default="investigar")
    justification: Mapped[str] = mapped_column(Text, default="")
    reviewer: Mapped[str] = mapped_column(String(120), default="")
    reviewed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class EvidenceLink(Base):
    __tablename__ = "evidence_links"
    __table_args__ = (UniqueConstraint("company_id", "requirement_id", "document_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    requirement_id: Mapped[int] = mapped_column(ForeignKey("requirements.id"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    relevance: Mapped[str] = mapped_column(String(30), default="a verificar")
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AuditPlan(Scoped, Base):
    """Plano de auditoria registrado e fechado apenas por revisão humana."""
    __tablename__ = "audit_plans"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    objective: Mapped[str] = mapped_column(Text, default="")
    scope: Mapped[str] = mapped_column(Text, default="")
    criteria: Mapped[str] = mapped_column(Text, default="")
    auditor: Mapped[str] = mapped_column(String(120), default="")
    scheduled_for: Mapped[str] = mapped_column(String(12), default="")
    status: Mapped[str] = mapped_column(String(30), default="rascunho")
    closing_note: Mapped[str] = mapped_column(Text, default="")
    signed_by: Mapped[str] = mapped_column(String(120), default="")
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AuditCheck(Scoped, Base):
    __tablename__ = "audit_checks"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("audit_plans.id"), index=True)
    question: Mapped[str] = mapped_column(String(500))
    criterion: Mapped[str] = mapped_column(Text, default="")
    outcome: Mapped[str] = mapped_column(String(30), default="não verificado")
    document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"), nullable=True)
    evidence_note: Mapped[str] = mapped_column(Text, default="")
    reviewed_by: Mapped[str] = mapped_column(String(120), default="")
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Finding(Scoped, Base):
    __tablename__ = "findings"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String(40), default="observação")
    severity: Mapped[str] = mapped_column(String(30), default="média")
    document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"), nullable=True)
    criterion: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="aberto")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class CorrectiveAction(Scoped, Base):
    __tablename__ = "corrective_actions"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    finding_id: Mapped[int] = mapped_column(ForeignKey("findings.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    owner: Mapped[str] = mapped_column(String(120), default="")
    due_date: Mapped[str] = mapped_column(String(12), default="")
    status: Mapped[str] = mapped_column(String(30), default="planejada")
    evidence_note: Mapped[str] = mapped_column(Text, default="")
    efficacy_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    verification_note: Mapped[str] = mapped_column(Text, default="")
    verified_by: Mapped[str] = mapped_column(String(120), default="")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Indicator(Scoped, Base):
    __tablename__ = "indicators"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    name: Mapped[str] = mapped_column(String(150))
    unit: Mapped[str] = mapped_column(String(40), default="%")
    target: Mapped[float | None] = mapped_column(Float, nullable=True)
    formula_note: Mapped[str] = mapped_column(Text, default="")


class Measurement(Scoped, Base):
    __tablename__ = "measurements"
    __table_args__ = (UniqueConstraint("indicator_id", "period"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    indicator_id: Mapped[int] = mapped_column(ForeignKey("indicators.id"), index=True)
    period: Mapped[str] = mapped_column(String(7))
    value: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(180), default="")


class FormTemplate(Scoped, Base):
    __tablename__ = "form_templates"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    title: Mapped[str] = mapped_column(String(150))
    schema: Mapped[dict] = mapped_column(JSON, default=dict)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class FormSubmission(Scoped, Base):
    __tablename__ = "form_submissions"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    form_id: Mapped[int] = mapped_column(ForeignKey("form_templates.id"), index=True)
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Course(Scoped, Base):
    __tablename__ = "courses"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    title: Mapped[str] = mapped_column(String(180))
    audience: Mapped[str] = mapped_column(String(180), default="")
    objectives: Mapped[str] = mapped_column(Text, default="")
    prerequisites: Mapped[str] = mapped_column(Text, default="")
    duration_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    references: Mapped[str] = mapped_column(Text, default="")
    promotional_text: Mapped[str] = mapped_column(Text, default="")
    questions: Mapped[list] = mapped_column(JSON, default=list)
    modules: Mapped[list] = mapped_column(JSON, default=list)
    parent_course_id: Mapped[int | None] = mapped_column(ForeignKey("courses.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class WorkItem(Base):
    __tablename__ = "work_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    title: Mapped[str] = mapped_column(String(180))
    kind: Mapped[str] = mapped_column(String(40), default="atividade")
    status: Mapped[str] = mapped_column(String(40), default="pendente")
    details: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ExecutionPlan(Base):
    __tablename__ = "execution_plans"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    request_text: Mapped[str] = mapped_column(Text)
    strategy: Mapped[str] = mapped_column(String(40), default="regras locais")
    steps: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(40), default="aguardando aprovação")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Event(Scoped, Base):
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"), nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(80))
    entity: Mapped[str] = mapped_column(String(80))
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    details: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

class ConsultationJob(Scoped, Base):
    """Plan and source selection are persisted before execution; each step commits atomically."""
    __tablename__ = 'consultation_jobs'
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey('companies.id'), index=True)
    request_text: Mapped[str] = mapped_column(Text)
    options: Mapped[dict] = mapped_column(JSON, default=dict)
    steps: Mapped[list] = mapped_column(JSON, default=list)
    results: Mapped[list] = mapped_column(JSON, default=list)
    cursor: Mapped[int] = mapped_column(Integer, default=0)
    progress: Mapped[dict] = mapped_column(JSON, default=dict)
    run_token: Mapped[str | None] = mapped_column(String(40), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default='')
    queued_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    automatic: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(40), default='aguardando aprovação')
    replay_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class WorkerTask(Base):
    """Specialized sub-task of a consultation job, executed by a separate worker.

    Lives in the same SQLite database as the durable queue: no broker, no
    central acervo. A lease makes a crashed worker's task reclaimable and the
    unique key makes duplicate delivery idempotent.
    """
    __tablename__ = 'worker_tasks'
    __table_args__ = (UniqueConstraint('company_id', 'job_id', 'node', 'attempt'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey('companies.id'), index=True)
    scope_id: Mapped[int | None] = mapped_column(ForeignKey('enterprise_scopes.id'), nullable=True)
    job_id: Mapped[int] = mapped_column(ForeignKey('consultation_jobs.id'), index=True)
    node: Mapped[str] = mapped_column(String(80))
    capability: Mapped[str] = mapped_column(String(60), default='pdf_rasterize')
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(20), default='queued')
    privacy: Mapped[str] = mapped_column(String(20), default='internal')
    authorized: Mapped[bool] = mapped_column(Boolean, default=False)
    dpi: Mapped[int] = mapped_column(Integer, default=144)
    max_pages: Mapped[int] = mapped_column(Integer, default=30)
    input_name: Mapped[str] = mapped_column(String(120), default='')
    input_sha256: Mapped[str] = mapped_column(String(64), default='')
    output_dir: Mapped[str] = mapped_column(String(120), default='')
    lease_owner: Mapped[str] = mapped_column(String(80), default='')
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    progress: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    last_error: Mapped[str] = mapped_column(Text, default='')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class KnowledgeNode(Base):
    __tablename__ = 'knowledge_nodes'
    __table_args__ = (
        UniqueConstraint('company_id', 'scope_key', 'id'),
        UniqueConstraint('company_id', 'scope_key', 'identity', 'revision'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey('companies.id'), index=True)
    scope_key: Mapped[int] = mapped_column(Integer, default=0)
    identity: Mapped[str] = mapped_column(String(240))
    revision: Mapped[int] = mapped_column(default=1)
    kind: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(240))
    state: Mapped[str] = mapped_column(String(30))
    digest: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    provenance: Mapped[dict] = mapped_column(JSON, default=dict)
    stale: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class KnowledgeEdge(Base):
    __tablename__ = 'knowledge_edges'
    __table_args__ = (
        ForeignKeyConstraint(['company_id', 'scope_key', 'dependent_id'],
                             ['knowledge_nodes.company_id', 'knowledge_nodes.scope_key', 'knowledge_nodes.id']),
        ForeignKeyConstraint(['company_id', 'scope_key', 'source_id'],
                             ['knowledge_nodes.company_id', 'knowledge_nodes.scope_key', 'knowledge_nodes.id']),
    )
    company_id: Mapped[int] = mapped_column(Integer)
    scope_key: Mapped[int] = mapped_column(Integer)
    dependent_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    relation: Mapped[str] = mapped_column(String(30), primary_key=True)

class IndexRun(Base):
    __tablename__ = 'index_runs'
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey('companies.id'), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey('documents.id'), index=True)
    report: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

class AuthorizedCriterion(Base):
    __tablename__ = 'authorized_criteria'
    __table_args__=(UniqueConstraint('company_id','reference','edition','code'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey('companies.id'), index=True)
    reference: Mapped[str] = mapped_column(String(150))
    edition: Mapped[str] = mapped_column(String(60))
    code: Mapped[str] = mapped_column(String(60))
    summary: Mapped[str] = mapped_column(Text)
    provenance: Mapped[str] = mapped_column(Text)
    ai_allowed: Mapped[bool] = mapped_column(Boolean, default=False)
    reviewer: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

class CriterionAssessment(Base):
    __tablename__ = 'criterion_assessments'
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey('companies.id'), index=True)
    criterion_id: Mapped[int] = mapped_column(ForeignKey('authorized_criteria.id'), index=True)
    outcome: Mapped[str] = mapped_column(String(40))
    evidence_document_id: Mapped[int | None] = mapped_column(ForeignKey('documents.id'),nullable=True)
    note: Mapped[str] = mapped_column(Text)
    reviewer: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
