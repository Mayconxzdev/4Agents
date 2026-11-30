"""Review operations for the native desktop. Explicit user decisions, versioned evidence."""
from sqlalchemy import select
from .models import Company,AuthorizedCriterion,CriterionAssessment,AuditPlan,AuditCheck,Document,Event,ConsultationJob,FormTemplate,FormSubmission
from .job_runner import lock,find
from .consultation import materialize_draft
from .form_engine import validate_response

def criteria(service,cid):
    with service.factory() as db:
        return [dict(id=x.id,reference=x.reference,edition=x.edition,code=x.code,summary=x.summary,provenance=x.provenance,ai_allowed=x.ai_allowed,reviewer=x.reviewer) for x in db.scalars(select(AuthorizedCriterion).where(AuthorizedCriterion.company_id==cid).order_by(AuthorizedCriterion.id))]
def add_criterion(service,cid,reference,edition,code,summary,provenance,reviewer,ai_allowed=False):
    fields=[reference,edition,code,summary,provenance,reviewer]
    if any(not x.strip() for x in fields):raise ValueError('Preencha todos os campos, inclusive origem e responsável.')
    if any(len(x)>limit for x,limit in zip(fields,[150,60,60,6000,3000,120])):raise ValueError('Campo excede o limite.')
    with service.factory() as db:
        lock(db)
        if not db.get(Company,cid):raise ValueError('Empresa inexistente')
        if db.scalar(select(AuthorizedCriterion).where(AuthorizedCriterion.company_id==cid,AuthorizedCriterion.reference==reference,AuthorizedCriterion.edition==edition,AuthorizedCriterion.code==code)):raise ValueError('Critério já cadastrado nesta edição.')
        x=AuthorizedCriterion(company_id=cid,reference=reference,edition=edition,code=code,summary=summary,provenance=provenance,reviewer=reviewer,ai_allowed=ai_allowed)
        db.add(x);db.flush();db.add(Event(company_id=cid,action='cadastrar',entity='criterio',entity_id=x.id,details='Autorização declarada pelo consultor'));db.commit()
def audits(service,cid):
    with service.factory() as db:
        return [dict(id=p.id,title=p.title,status=p.status,checks=[dict(id=x.id,question=x.question,outcome=x.outcome,document_id=x.document_id,evidence_note=x.evidence_note,reviewed_by=x.reviewed_by) for x in db.scalars(select(AuditCheck).where(AuditCheck.company_id==cid,AuditCheck.plan_id==p.id).order_by(AuditCheck.id))]) for p in db.scalars(select(AuditPlan).where(AuditPlan.company_id==cid).order_by(AuditPlan.id.desc()))]
def review_check(service,cid,check_id,outcome,note,reviewer,document_id=None):
    if outcome not in ('não verificado','atendido','não atendido','não aplicável'):raise ValueError('Resultado inválido.')
    if outcome!='não verificado' and (not reviewer.strip() or not note.strip()):raise ValueError('Registre responsável e justificativa.')
    with service.factory() as db:
        lock(db);c=db.get(AuditCheck,check_id)
        if not c or c.company_id!=cid:raise ValueError('Verificação não pertence à empresa.')
        plan=db.get(AuditPlan,c.plan_id)
        if plan.status=='encerrado':raise ValueError('Auditoria encerrada.')
        if document_id:
            d=db.get(Document,document_id)
            if not d or d.company_id!=cid or not d.is_current:raise ValueError('Selecione evidência vigente desta empresa.')
        if outcome=='atendido' and not document_id:raise ValueError('Vincule evidência documental antes de registrar atendimento.')
        from .models import utcnow
        c.outcome=outcome;c.evidence_note=note;c.reviewed_by=reviewer;c.document_id=document_id;c.reviewed_at=utcnow()
        db.add(Event(company_id=cid,action='revisar',entity='auditoria_check',entity_id=c.id,details=outcome));db.commit()
def incorporate(service,cid,jid,index,reviewer):
    if not reviewer.strip():raise ValueError('Identifique o responsável.')
    with service.factory() as db:
        lock(db);j=find(db,cid,jid)
        if j.status!='aguardando revisão' or not 0<=index<len(j.results):raise ValueError('Trabalho não está pronto para revisão.')
        result=dict(j.results[index])
        if result.get('quality_warnings'):raise ValueError('Há alertas de qualidade pendentes. Não incorpore antes de revisar e gerar um material corrigido.')
        ident=materialize_draft(db,db.get(Company,cid),j,result)
        result['review_state']='incorporado';result['materialized_id']=ident;result['reviewed_by']=reviewer
        results=list(j.results);results[index]=result;j.results=results
        db.add(Event(company_id=cid,action='incorporar rascunho',entity='trabalho',entity_id=jid,details=reviewer));db.commit()
        return ident
def forms(service,cid):
    with service.factory() as db:
        return [dict(id=f.id,title=f.title,schema=f.schema) for f in db.scalars(select(FormTemplate).where(FormTemplate.company_id==cid).order_by(FormTemplate.id.desc()))]
def submit_form(service,cid,fid,raw):
    with service.factory() as db:
        lock(db);f=db.get(FormTemplate,fid)
        if not f or f.company_id!=cid:raise ValueError('Formulário não pertence à empresa.')
        def resolve(did):
            d=db.get(Document,did)
            if not d or d.company_id!=cid or not d.is_current:raise ValueError('Evidência não pertence à empresa ou não está vigente.')
            return did
        data=validate_response(f.schema,raw,resolve)
        db.add(FormSubmission(company_id=cid,form_id=f.id,payload=data))
        db.add(Event(company_id=cid,action='preencher',entity='formulario',entity_id=f.id));db.commit()
