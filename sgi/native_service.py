"""Local desktop service. No HTTP listener and no user password."""
from pathlib import Path
from hashlib import sha256
import os, uuid, mimetypes, sqlite3, tempfile, zipfile
from io import BytesIO
from contextlib import closing
from sqlalchemy import select, func, delete, update
from .models import (
    Company,
    Document,
    DocumentPassage,
    IndexRun,
    ConsultationJob,
    Event,
    AuthorizedCriterion,
    EvidenceLink,
    AuditCheck,
    Finding,
    CriterionAssessment,
)
from .documents import MAX_UPLOAD, ALLOWED_EXTENSIONS, validate_office_container
from .indexing import extended_index
from .consultation import configured_providers, provider_signature, resolve_docs, AI_TOOLS, TOOLS
from .job_runner import lock, find, Worker
from .storage import initialize_storage
from .native_exports import export_desktop
from .analytics import profile
from .company_lookup import valid_cnpj, normalize_cnpj, _normalize_website
from .provider_settings import save, environment_override
from .adaptive_ai import test_provider_connection

CLOUD_PROVIDERS = [
    {
        'name': 'Gemini',
        'base_url': 'https://generativelanguage.googleapis.com/v1beta/openai',
        'models': ['gemini-2.5-flash', 'gemini-2.5-pro', 'gemini-2.0-flash'],
        'default_model': 'gemini-2.5-flash',
    },
    {
        'name': 'Groq',
        'base_url': 'https://api.groq.com/openai/v1',
        'models': ['llama-3.3-70b-versatile', 'qwen/qwen3-32b', 'llama-3.1-8b-instant'],
        'default_model': 'llama-3.3-70b-versatile',
    },
    {
        'name': 'OpenAI',
        'base_url': 'https://api.openai.com/v1',
        'models': ['gpt-4.1-mini', 'gpt-4o-mini', 'gpt-4.1'],
        'default_model': 'gpt-4.1-mini',
    },
    {
        'name': 'OpenRouter',
        'base_url': 'https://openrouter.ai/api/v1',
        'models': ['google/gemini-2.5-flash', 'openai/gpt-4.1-mini', 'qwen/qwen3-32b'],
        'default_model': 'google/gemini-2.5-flash',
    },
]
KNOWN_CLOUD_BASES = {p['base_url'] for p in CLOUD_PROVIDERS}

class Service:
    def __init__(self,folder):
        self.folder=Path(folder).resolve()
        self.engine,self.factory,_=initialize_storage(self.folder)
        self.worker=Worker(self.factory,self.folder)
        self.worker.start()
    def close(self):
        self.worker.shutdown()
        self.engine.dispose()
    def companies(self):
        with self.factory() as db:
            return [
                dict(
                    id=x.id,
                    name=x.name,
                    cnpj=x.cnpj,
                    sector=x.sector,
                    description=x.description,
                    website=getattr(x, 'website', '') or '',
                    cnae_principal=getattr(x, 'cnae_principal', '') or '',
                    cnaes_secundarios=list(getattr(x, 'cnaes_secundarios', None) or []),
                    uf=getattr(x, 'uf', '') or '',
                    headcount=getattr(x, 'headcount', None),
                )
                for x in db.scalars(select(Company).order_by(Company.name))
            ]
    def update_company_website(self,cid,website):
        website=(website or '').strip()
        if website:
            from .autonomy import public_url
            try:
                website=public_url(website)
            except OSError as exc:
                raise ValueError('Não foi possível resolver o domínio do site informado.') from exc
        with self.factory() as db:
            lock(db)
            company=db.get(Company,cid)
            if not company:raise ValueError('Empresa inexistente')
            if hasattr(company,'website'):
                setattr(company,'website',website)
            db.add(Event(company_id=cid,action='atualizar site',entity='empresa',entity_id=cid,details=website))
            db.commit()
            return getattr(company,'website',website)
    def add_company(self,name,cnpj='',sector='',description='',headcount=None,website='',cnae_principal='',cnaes_secundarios=None,uf=''):
        name=name.strip();cnpj=normalize_cnpj(cnpj)
        if not name or len(name)>180:raise ValueError('Informe o nome da empresa.')
        if cnpj and not valid_cnpj(cnpj):raise ValueError('CNPJ inválido.')
        if headcount is not None and not 0<=headcount<=10000000:raise ValueError('Quantidade inválida.')
        clean_website=_normalize_website(website) if (website or '').strip() else ''
        if isinstance(cnae_principal,dict):
            code=str(cnae_principal.get('codigo') or '').strip()
            desc=str(cnae_principal.get('descricao') or '').strip()
            clean_cnae=f'{code} - {desc}' if (code and desc) else (code or desc)
        else:
            clean_cnae=str(cnae_principal or '').strip()
        clean_cnae=clean_cnae[:120]
        clean_sec=[]
        for item in (cnaes_secundarios or [])[:30]:
            if isinstance(item,dict):
                code=str(item.get('codigo') or '').strip()
                desc=str(item.get('descricao') or '').strip()[:180]
                if code or desc:
                    clean_sec.append({'codigo':code,'descricao':desc})
            elif isinstance(item,str) and item.strip():
                clean_sec.append({'codigo':'','descricao':item.strip()[:180]})
        clean_uf=str(uf or '').strip().upper()[:4]
        with self.factory() as db:
            lock(db)
            if cnpj:
                for c in db.scalars(select(Company)):
                    if normalize_cnpj(c.cnpj)==cnpj:
                        updated=False
                        if clean_website and not (getattr(c,'website','') or '').strip():
                            c.website=clean_website;updated=True
                        if clean_cnae and not (getattr(c,'cnae_principal','') or '').strip():
                            c.cnae_principal=clean_cnae;updated=True
                        if clean_sec and not (getattr(c,'cnaes_secundarios',None) or []):
                            c.cnaes_secundarios=clean_sec;updated=True
                        if clean_uf and not (getattr(c,'uf','') or '').strip():
                            c.uf=clean_uf;updated=True
                        if updated:
                            db.commit()
                        return c.id
            c=Company(
                name=name,
                cnpj=cnpj,
                website=clean_website[:255],
                cnae_principal=clean_cnae,
                cnaes_secundarios=clean_sec,
                uf=clean_uf,
                sector=sector[:180],
                description=description[:12000],
                headcount=headcount,
                external_ai_allowed=False,
            )
            db.add(c);db.flush();db.add(Event(company_id=c.id,action='cadastrar',entity='empresa',entity_id=c.id,details='Desktop local'));db.commit();return c.id
    def docs(self,cid):
        with self.factory() as db:
            return [
                dict(
                    id=d.id,
                    title=d.title,
                    filename=d.filename,
                    status=d.extraction_status,
                    confidentiality=d.confidentiality,
                    revision_index=d.revision_index,
                    series_id=d.series_id,
                    size_bytes=d.size_bytes,
                )
                for d in db.scalars(select(Document).where(Document.company_id==cid,Document.is_current==True).order_by(Document.id.desc()))
            ]
    def set_document_confidentiality(self,cid,did,level):
        if level not in ('local','público'):
            raise ValueError("Confidencialidade inválida. Use 'local' ou 'público'.")
        with self.factory() as db:
            lock(db)
            d=db.get(Document,did)
            if not d or d.company_id!=cid or not d.is_current:
                raise ValueError('Documento não encontrado ou não está vigente.')
            d.confidentiality=level
            db.add(Event(company_id=cid,action='alterar confidencialidade',entity='documento',entity_id=d.id,details=level))
            db.commit()
            return dict(id=d.id,confidentiality=d.confidentiality)
    def delete_document(self,cid,did):
        with self.factory() as db:
            lock(db)
            d=db.get(Document,did)
            if not d or d.company_id!=cid:
                raise ValueError('Documento não encontrado.')
            storage_name=d.storage_name
            filename=d.filename
            db.execute(delete(DocumentPassage).where(DocumentPassage.document_id==d.id))
            db.execute(delete(IndexRun).where(IndexRun.document_id==d.id))
            db.execute(delete(EvidenceLink).where(EvidenceLink.document_id==d.id))
            db.execute(update(AuditCheck).where(AuditCheck.document_id==d.id).values(document_id=None))
            db.execute(update(Finding).where(Finding.document_id==d.id).values(document_id=None))
            db.execute(update(CriterionAssessment).where(CriterionAssessment.evidence_document_id==d.id).values(evidence_document_id=None))
            db.delete(d)
            db.flush()
            still_used=db.scalar(select(func.count(Document.id)).where(Document.storage_name==storage_name))
            db.add(Event(company_id=cid,action='excluir',entity='documento',entity_id=did,details=filename))
            db.commit()
        if storage_name and not still_used:
            (self.folder/'uploads'/storage_name).unlink(missing_ok=True)
        return True
    def replace_document(self,cid,did,path):
        path=Path(path); ext=path.suffix.lower()
        if ext not in ALLOWED_EXTENSIONS or path.stat().st_size>MAX_UPLOAD:
            raise ValueError('Formato não aceito ou arquivo acima de 15 MB: '+path.name)
        raw=path.read_bytes()
        if not raw or len(raw)>MAX_UPLOAD:
            raise ValueError('Arquivo vazio ou grande demais')
        validate_office_container(path.name,raw)
        digest=sha256(raw).hexdigest()
        with self.factory() as db:
            old=db.get(Document,did)
            if not old or old.company_id!=cid or not old.is_current:
                raise ValueError('Documento original não encontrado ou não está vigente.')
        passages,report=extended_index(path.name,raw,True)
        stored=uuid.uuid4().hex+ext;target=self.folder/'uploads'/stored
        target.write_bytes(raw)
        try:
            with self.factory() as db:
                lock(db)
                old=db.get(Document,did)
                if not old or old.company_id!=cid or not old.is_current:
                    raise ValueError('Documento original não encontrado ou não está vigente.')
                series_id=old.series_id or old.id
                old.series_id=series_id
                old.is_current=False
                next_rev=(old.revision_index or 1)+1
                d=Document(
                    company_id=cid,
                    title=path.name[:200],
                    filename=path.name[:255],
                    storage_name=stored,
                    mime=mimetypes.guess_type(path.name)[0] or 'application/octet-stream',
                    sha256=digest,
                    size_bytes=len(raw),
                    category=old.category,
                    edition=str(next_rev),
                    confidentiality=old.confidentiality,
                    extracted_text='\n'.join(p['body'] for p in passages)[:200000],
                    extraction_status='extraído' if report['status']=='indexado' else 'parcial: indexação ampliada',
                    series_id=series_id,
                    revision_index=next_rev,
                    is_current=True,
                )
                db.add(d);db.flush()
                for p in passages:db.add(DocumentPassage(company_id=cid,document_id=d.id,**p))
                db.add(IndexRun(company_id=cid,document_id=d.id,report=report))
                db.add(Event(company_id=cid,action='substituir',entity='documento',entity_id=d.id,details=f'Revisão {next_rev} (anterior #{old.id})'))
                db.commit();return d.id
        except Exception:target.unlink(missing_ok=True);raise
    def import_file(self,cid,path):
        path=Path(path); ext=path.suffix.lower()
        if ext not in ALLOWED_EXTENSIONS or path.stat().st_size>MAX_UPLOAD:raise ValueError('Formato não aceito ou arquivo acima de 15 MB: '+path.name)
        raw=path.read_bytes()
        if not raw or len(raw)>MAX_UPLOAD:raise ValueError('Arquivo vazio ou grande demais')
        validate_office_container(path.name,raw)
        digest=sha256(raw).hexdigest()
        with self.factory() as db:
            if not db.get(Company,cid):raise ValueError('Empresa inexistente')
            existing=db.scalar(select(Document).where(Document.company_id==cid,Document.sha256==digest,Document.is_current==True))
            if existing:return existing.id
        passages,report=extended_index(path.name,raw,True)
        stored=uuid.uuid4().hex+ext;target=self.folder/'uploads'/stored
        target.write_bytes(raw)
        try:
            with self.factory() as db:
                lock(db)
                d=Document(company_id=cid,title=path.name[:200],filename=path.name[:255],storage_name=stored,mime=mimetypes.guess_type(path.name)[0] or 'application/octet-stream',sha256=digest,size_bytes=len(raw),confidentiality='local',extracted_text='\n'.join(p['body'] for p in passages)[:200000],extraction_status='extraído' if report['status']=='indexado' else 'parcial: indexação ampliada')
                db.add(d);db.flush();d.series_id=d.id
                for p in passages:db.add(DocumentPassage(company_id=cid,document_id=d.id,**p))
                db.add(IndexRun(company_id=cid,document_id=d.id,report=report))
                db.add(Event(company_id=cid,action='importar',entity='documento',entity_id=d.id))
                db.commit();return d.id
        except Exception:target.unlink(missing_ok=True);raise
    def sheet_profile(self,cid,did,sheet=''):
        with self.factory() as db:
            d=resolve_docs(db,cid,[did],self.folder)[0]
            return profile((self.folder/'uploads'/d.storage_name).read_bytes(),d.filename,sheet)
    def discover_ai(self):
        from .adaptive_ai import detect
        return detect(self.folder)
    def configured_ai_summary(self):
        providers=configured_providers(self.folder)
        local=[p['model'] for p in providers if p.get('local')]
        cloud=[f"{p['name']}: {p['model']}" for p in providers if not p.get('local')]
        return {
            'local':local,
            'cloud':cloud,
            'providers':providers,
            'has_local':bool(local),
            'has_cloud':bool(cloud),
            'has_any':bool(local or cloud),
        }
    def cloud_providers(self):
        return [dict(p, models=list(p['models'])) for p in CLOUD_PROVIDERS]
    def test_cloud_connection(self,base,model,key):
        base=(base or '').strip().rstrip('/')
        model=(model or '').strip()
        key=(key or '').strip()
        if base not in KNOWN_CLOUD_BASES:
            raise ValueError('Provedor externo não reconhecido.')
        if len(key)>4096:
            raise ValueError('Informe uma chave de API válida.')
        res=test_provider_connection(base,model,key,api_style='compatible')
        return {
            'ok':True,
            'base_url':base,
            'model':res.get('model') or model,
            'latency_ms':res.get('latency_ms',0),
            'reply':res.get('reply',''),
        }
    def create_job(self,cid,objective,prompt,ids,ai=False,metric=None,form=False,procedure=False,research=False,facts=None,website='',auto=False,cloud=False):
        prompt=prompt.strip()
        if not 10<=len(prompt)<=8000:raise ValueError('Descreva o trabalho em pelo menos 10 caracteres.')
        if objective not in ('qualidade','seguranca','dados','treinamento'):raise ValueError('Objetivo inválido')
        ids=list(dict.fromkeys(ids));metric=metric or {}
        if metric.get('document_id') and metric['document_id'] not in ids:ids.append(metric['document_id'])
        config={p['name']:p for p in configured_providers(self.folder) if p['local'] or cloud}
        providers=list(config) if ai else []
        if ai and not providers:raise ValueError('IA local não configurada. Abra Configurações.')
        if (form or procedure) and not ai:raise ValueError('Autorize IA local para redigir o material.')
        with self.factory() as db:
            company=db.get(Company,cid)
            if not company:raise ValueError('Empresa inexistente')
            docs=resolve_docs(db,cid,ids,self.folder)
            if procedure and not docs:raise ValueError('Selecione referências para gerar o procedimento.')
            criteria=[x.id for x in db.scalars(select(AuthorizedCriterion).where(AuthorizedCriterion.company_id==cid,AuthorizedCriterion.ai_allowed==True).limit(30))]
            from .autonomy import plan,public_url
            website=(website or '').strip() or (getattr(company,'website','') or '').strip()
            if website:website=public_url(website)
            keys=['mte_catalogo','mte_nr1','mte_nr12','mte_nr4','mte_nr33','mte_nr35'] if research and auto else (['mte_catalogo'] if research else [])
            intent=None;planning_notice=[]
            if auto and ai and any(x in prompt.lower() for x in (' e também ',' além de ',' depois ',' juntamente ',' ao mesmo tempo ',' em seguida ',';')):
                local_config={n:p for n,p in config.items() if p['local']}
                if local_config:
                    from .consultation import call_model,IntentPlan
                    try:
                        intent,_=call_model(IntentPlan,'Classifique somente os ENTREGÁVEIS solicitados; temas citados dentro de um treinamento não são outros trabalhos. Objetivo inicial: '+objective+'\nPedido: '+prompt,[],{'providers':list(local_config),'provider_snapshot':{n:provider_signature(p) for n,p in local_config.items()},'_data_dir':self.folder,'local_only':True,'source_ai_authorized':True},company)
                    except ValueError:planning_notice.append('Planejamento semântico indisponível; aplicado planejamento local por regras.')
            steps,missing=plan(objective,prompt,docs,criteria,ai,metric,form,procedure,research,website,auto,intent)
            missing=planning_notice+missing
            if objective=='treinamento' and 'curso' not in steps:raise ValueError('Curso requer IA e fontes autorizadas.')
            if cloud and ai:
                if 'analise' in steps:raise ValueError('Critérios autorizados só podem ser processados localmente; desmarque nuvem.')
                if any(d.confidentiality!='público' for d in docs):raise ValueError('Nuvem bloqueada: há documentos locais/privados selecionados.')
                company.external_ai_allowed=True
            options={'native_context':True,'objective':objective,'document_ids':ids,'providers':providers,'provider_snapshot':{n:provider_signature(config[n]) for n in providers},'source_ai_authorized':ai,'allow_external':bool(cloud and ai),'facts':{k:v for k,v in (facts or {}).items() if v in ('sim','não')},'metric':metric,'criterion_ids':criteria,'research_keys':keys,'website':website,'research_as_source':bool(keys or website),'planning_notes':missing}
            job=ConsultationJob(company_id=cid,request_text=prompt,options=options,steps=steps,results=[],status='na fila',automatic=True)
            db.add(job);db.flush();db.add(Event(company_id=cid,action='enfileirar',entity='trabalho',entity_id=job.id,details='Desktop local'));db.commit();jid=job.id
        self.worker.wake.set();return jid
    def jobs(self,cid=None):
        with self.factory() as db:
            q=select(ConsultationJob).order_by(ConsultationJob.id.desc())
            if cid is not None:q=q.where(ConsultationJob.company_id==cid)
            out=[]
            for j in db.scalars(q.limit(100)):
                job_notes=list((j.options or {}).get('planning_notes') or [])
                results=[
                    {
                        'tool':r.get('tool',''),
                        'label':r.get('label',''),
                        'data':r.get('data',{}),
                        'review_state':r.get('review_state',''),
                        'quality_warnings':list(r.get('quality_warnings') or []),
                        'planning_notes':list(r.get('planning_notes') or []),
                    }
                    for r in (j.results or [])
                ]
                out.append(dict(
                    id=j.id,
                    company_id=j.company_id,
                    request=j.request_text,
                    status=j.status,
                    cursor=j.cursor,
                    steps=j.steps,
                    error=j.last_error,
                    progress=getattr(j,'progress',None) or {},
                    planning_notes=job_notes,
                    results=results,
                ))
            return out
    def resume(self,cid,jid):
        with self.factory() as db:
            lock(db);j=find(db,cid,jid)
            if j.status not in ('pausado','aguardando aprovação','em andamento'):raise ValueError('Trabalho não pode ser retomado.')
            j.status='na fila';j.last_error='';db.commit()
        self.worker.wake.set()
    def export(self,cid,jid,path):
        with self.factory() as db:
            j=find(db,cid,jid)
            if not j.results:raise ValueError('Ainda não há resultados.')
            raw=export_desktop(db,j,db.get(Company,cid))
        dest=Path(path);tmp=dest.with_name(dest.name+'.'+uuid.uuid4().hex+'.tmp')
        try:tmp.write_bytes(raw);os.replace(tmp,dest)
        finally:tmp.unlink(missing_ok=True)
    def export_job_to_folder(self,cid,jid,target_dir=None):
        with self.factory() as db:
            j=find(db,cid,jid)
            if not j.results:raise ValueError('Ainda não há resultados.')
            raw=export_desktop(db,j,db.get(Company,cid))
        dest_dir=Path(target_dir).resolve() if target_dir else (self.folder/'exports'/f'Trabalho-SGI-{jid}').resolve()
        dest_dir.mkdir(parents=True,exist_ok=True)
        extracted=[]
        editable=[]
        editable_exts={'.docx','.xlsx','.pptx','.pdf'}
        with zipfile.ZipFile(BytesIO(raw),'r') as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                parts=[p for p in Path(info.filename).parts if p not in ('','.','..')]
                if not parts:
                    continue
                out_path=(dest_dir.joinpath(*parts)).resolve()
                try:
                    out_path.relative_to(dest_dir)
                except ValueError:
                    continue
                out_path.parent.mkdir(parents=True,exist_ok=True)
                data=zf.read(info)
                tmp=out_path.with_name(out_path.name+'.'+uuid.uuid4().hex+'.tmp')
                try:
                    tmp.write_bytes(data)
                    os.replace(tmp,out_path)
                finally:
                    tmp.unlink(missing_ok=True)
                rel=out_path.relative_to(dest_dir).as_posix()
                extracted.append(rel)
                if out_path.suffix.lower() in editable_exts:
                    editable.append(rel)
        return {'folder':str(dest_dir),'files':extracted,'editable_files':editable}
    def backup(self,path):
        with tempfile.TemporaryDirectory() as td:
            snapshot=Path(td)/'portal_sgi.sqlite3'
            with closing(sqlite3.connect(self.folder/'portal_sgi.sqlite3')) as src,closing(sqlite3.connect(snapshot)) as dst:
                src.backup(dst);dst.commit()
            with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
                z.write(snapshot,snapshot.name)
                for f in (self.folder/'uploads').iterdir():
                    if f.is_file() and f.suffix.lower() in ALLOWED_EXTENSIONS and len(f.stem)==32:z.write(f,'uploads/'+f.name)
