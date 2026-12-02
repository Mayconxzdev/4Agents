"""Review operations for the native desktop. Explicit user decisions, versioned evidence."""
from sqlalchemy import select
from .models import Company,AuthorizedCriterion,CriterionAssessment,AuditPlan,AuditCheck,Document,Event,ConsultationJob,FormTemplate,FormSubmission,Finding,CorrectiveAction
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


def corrective_actions(service, cid, *, scope_id=None):
    with service.factory() as db:
        findings_map = {
            f.id: f
            for f in db.scalars(
                select(Finding).where(Finding.company_id == cid, Finding.scope_id == scope_id)
            )
        }
        rows = db.scalars(
            select(CorrectiveAction)
            .where(CorrectiveAction.company_id == cid, CorrectiveAction.scope_id == scope_id)
            .order_by(CorrectiveAction.id.desc())
        )
        out = []
        for a in rows:
            f = findings_map.get(a.finding_id)
            out.append({
                'id': a.id,
                'finding_id': a.finding_id,
                'finding_title': f.title if f else f'Achado #{a.finding_id}',
                'finding_severity': f.severity if f else 'média',
                'finding_status': f.status if f else 'aberto',
                'title': a.title,
                'owner': a.owner,
                'due_date': a.due_date,
                'status': a.status,
                'evidence_note': a.evidence_note,
                'efficacy_verified': bool(a.efficacy_verified),
                'verification_note': a.verification_note,
                'verified_by': a.verified_by,
                'verified_at': a.verified_at.isoformat() if a.verified_at else '',
            })
        return out


def verify_action_effectiveness(
    service,
    cid,
    action_id,
    status,
    evidence_note,
    efficacy_verified,
    verification_note,
    reviewer,
    *,
    scope_id=None,
):
    valid_statuses = ('planejada', 'em andamento', 'concluída', 'ineficaz', 'encerrada')
    if status not in valid_statuses:
        raise ValueError('Status de ação inválido.')
    if efficacy_verified and (not (reviewer or '').strip() or not (verification_note or '').strip()):
        raise ValueError('Informe o responsável e a evidência objetiva antes de confirmar a eficácia.')
    if status == 'encerrada' and not efficacy_verified:
        raise ValueError('Uma ação só pode ser encerrada após verificação formal de eficácia.')
    with service.factory() as db:
        lock(db)
        a = db.get(CorrectiveAction, action_id)
        if not same_scope(a, cid, scope_id):
            raise ValueError('Ação corretiva fora do escopo.')
        from .models import utcnow
        a.status = status
        a.evidence_note = (evidence_note or '').strip()
        a.efficacy_verified = bool(efficacy_verified)
        a.verification_note = (verification_note or '').strip()
        if efficacy_verified or (reviewer or '').strip():
            a.verified_by = (reviewer or '').strip()
            a.verified_at = utcnow()
        f = db.get(Finding, a.finding_id)
        if f and same_scope(f, cid, scope_id):
            siblings = list(db.scalars(select(CorrectiveAction).where(CorrectiveAction.finding_id == f.id)))
            if siblings and all(x.efficacy_verified for x in siblings):
                f.status = 'encerrado'
            else:
                f.status = 'aberto'
        put(
            db, cid, scope_id,
            f'capa_action:{a.id}',
            'decisão',
            a.title,
            {
                'status': a.status,
                'efficacy_verified': a.efficacy_verified,
                'verification_note': a.verification_note,
                'finding_id': a.finding_id,
            },
            {'origin': 'interna', 'actor': a.verified_by or 'consultor'},
            'verificado' if a.efficacy_verified else 'pendente',
        )
        event(db, cid, scope_id, 'verificar_eficacia', 'acao_corretiva', a.id, f'{a.verified_by or "-"}: {a.status} (eficaz={a.efficacy_verified})')
        db.commit()


def nr_decisions(service, cid, *, scope_id=None):
    from .enterprise_memory import scope_nodes
    from .models import KnowledgeNode
    with service.factory() as db:
        rows = db.scalars(
            scope_nodes(cid, scope_id)
            .where(KnowledgeNode.identity.like('nr_decision:%'))
            .order_by(KnowledgeNode.id.desc())
        )
        return [
            {
                'id': n.id,
                'nr_code': n.identity.split(':', 1)[1],
                'title': n.title,
                'decision': (n.payload or {}).get('decision', ''),
                'justification': (n.payload or {}).get('justification', ''),
                'due_date': (n.payload or {}).get('due_date', ''),
                'reviewer': (n.provenance or {}).get('actor', ''),
                'stale': bool(n.stale),
            }
            for n in rows
        ]


def record_nr_decision(service, cid, nr_code, decision, justification, reviewer, *, due_date='', scope_id=None):
    valid = (
        'aplicável — confirmado',
        'não aplicável — exceção validada',
        'contradição esclarecida',
        'pendente de vistoria',
    )
    code = (nr_code or '').strip().upper()
    if not code:
        raise ValueError('Informe o código da NR (ex.: NR-12, NR-32).')
    if decision not in valid:
        raise ValueError('Decisão profissional SST inválida.')
    if not (reviewer or '').strip() or not (justification or '').strip():
        raise ValueError('Informe o profissional habilitado responsável e a justificativa técnica.')
    with service.factory() as db:
        lock(db)
        node = put(
            db, cid, scope_id,
            f'nr_decision:{code}',
            'decisão',
            f'Decisão profissional {code}',
            {
                'nr_code': code,
                'decision': decision,
                'justification': justification.strip(),
                'due_date': (due_date or '').strip(),
            },
            {'origin': 'interna', 'actor': reviewer.strip()},
            'verificado' if decision != 'pendente de vistoria' else 'pendente',
        )
        event(db, cid, scope_id, 'decisao_nr', 'nr', node.id, f'{code}: {decision} ({reviewer.strip()})')
        db.commit()
        return node.id
