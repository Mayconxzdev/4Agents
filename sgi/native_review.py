"""Review operations for the native desktop. Explicit user decisions, versioned evidence."""
from sqlalchemy import select
from .models import Company,AuthorizedCriterion,CriterionAssessment,AuditPlan,AuditCheck,Document,Event,ConsultationJob,FormTemplate,FormSubmission
from .job_runner import lock,find_scoped
from .enterprise_memory import connect, document_node, event, owned_node, put, same_scope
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
def audits(service,cid,*,scope_id=None):
    with service.factory() as db:
        return [dict(id=p.id,title=p.title,status=p.status,checks=[dict(id=x.id,question=x.question,outcome=x.outcome,document_id=x.document_id,evidence_note=x.evidence_note,reviewed_by=x.reviewed_by) for x in db.scalars(select(AuditCheck).where(AuditCheck.company_id==cid,AuditCheck.scope_id==scope_id,AuditCheck.plan_id==p.id).order_by(AuditCheck.id))]) for p in db.scalars(select(AuditPlan).where(AuditPlan.company_id==cid,AuditPlan.scope_id==scope_id).order_by(AuditPlan.id.desc()))]
def review_check(service,cid,check_id,outcome,note,reviewer,document_id=None,*,scope_id=None):
    if outcome not in ('não verificado','atendido','não atendido','não aplicável'):raise ValueError('Resultado inválido.')
    if outcome!='não verificado' and (not reviewer.strip() or not note.strip()):raise ValueError('Registre responsável e justificativa.')
    with service.factory() as db:
        lock(db);c=db.get(AuditCheck,check_id)
        if not same_scope(c,cid,scope_id):raise ValueError('Verificação fora do escopo.')
        plan=db.get(AuditPlan,c.plan_id)
        if plan.status=='encerrado':raise ValueError('Auditoria encerrada.')
        if document_id:
            d=db.get(Document,document_id)
            if not same_scope(d,cid,scope_id) or not d.is_current:raise ValueError('Selecione evidência vigente deste escopo.')
        if outcome=='atendido' and not document_id:raise ValueError('Vincule evidência documental antes de registrar atendimento.')
        from .models import utcnow
        c.outcome=outcome;c.evidence_note=note;c.reviewed_by=reviewer;c.document_id=document_id;c.reviewed_at=utcnow()
        decision=put(db,cid,scope_id,f'audit_check:{c.id}','decisão',c.question,{'outcome':outcome,'note':note},
                     {'origin':'interna','actor':reviewer,'plan_id':plan.id},'verificado' if outcome!='não verificado' else 'pendente')
        if document_id:
            connect(db,decision,document_node(db,d))
        event(db,cid,scope_id,'revisar','auditoria_check',c.id,f'{reviewer}: {outcome}');db.commit()
def incorporate(service,cid,jid,index,reviewer,*,scope_id=None):
    if not reviewer.strip():raise ValueError('Identifique o responsável.')
    with service.factory() as db:
        lock(db);j=find_scoped(db,cid,jid,scope_id)
        if j.status!='aguardando revisão' or not 0<=index<len(j.results):raise ValueError('Trabalho não está pronto para revisão.')
        result=dict(j.results[index])
        reference=owned_node(db,cid,scope_id,result['artifact_id']) if result.get('artifact_id') else None
        if reference is not None and reference.stale:raise ValueError('Atualize o artefato antes de incorporá-lo.')
        if result.get('quality_warnings'):raise ValueError('Há alertas de qualidade pendentes. Não incorpore antes de revisar e gerar um material corrigido.')
        ident=materialize_draft(db,db.get(Company,cid),j,result)
        result['review_state']='incorporado';result['materialized_id']=ident;result['reviewed_by']=reviewer
        results=list(j.results);results[index]=result;j.results=results
        if ident is not None:
            professional=put(db,cid,scope_id,f"incorporated:{result['tool']}:{ident}",'decisão',result['label'],
                             {'entity_id':ident,'tool':result['tool']},{'origin':'interna','actor':reviewer},'verificado')
            if reference:
                connect(db,professional,reference,'derived')
        event(db,cid,scope_id,'incorporar rascunho','trabalho',jid,reviewer);db.commit()
        return ident
def forms(service,cid,*,scope_id=None):
    with service.factory() as db:
        return [dict(id=f.id,title=f.title,schema=f.schema) for f in db.scalars(select(FormTemplate).where(FormTemplate.company_id==cid,FormTemplate.scope_id==scope_id).order_by(FormTemplate.id.desc()))]
def submit_form(service,cid,fid,raw,*,scope_id=None):
    with service.factory() as db:
        lock(db);f=db.get(FormTemplate,fid)
        if not same_scope(f,cid,scope_id):raise ValueError('Formulário fora do escopo.')
        documents=[]
        def resolve(did):
            d=db.get(Document,did)
            if not same_scope(d,cid,scope_id) or not d.is_current:raise ValueError('Evidência fora do escopo vigente.')
            documents.append(d)
            return did
        data=validate_response(f.schema,raw,resolve)
        submission=FormSubmission(company_id=cid,scope_id=scope_id,form_id=f.id,payload=data)
        db.add(submission);db.flush()
        entry=put(db,cid,scope_id,f'form_submission:{submission.id}','registro',f.title,
                  {'submission_id':submission.id,'form_id':f.id},{'origin':'interna'},'declaração')
        for doc in documents:
            connect(db,entry,document_node(db,doc))
        from .enterprise_memory import scope_nodes
        from .models import KnowledgeNode
        template=db.scalar(scope_nodes(cid,scope_id).where(KnowledgeNode.identity==f'incorporated:formulario:{f.id}'))
        if template:
            if template.stale:raise ValueError('O formulário depende de uma revisão desatualizada.')
            connect(db,entry,template,'derived')
        event(db,cid,scope_id,'preencher','formulario',f.id);db.commit()
