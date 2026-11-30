"""Local desktop service. No HTTP listener and no user password."""
from pathlib import Path
from hashlib import sha256
import os, uuid, mimetypes, sqlite3, tempfile, zipfile
from contextlib import closing
from sqlalchemy import select, func
from .models import Company, Document, DocumentPassage, IndexRun, ConsultationJob, Event, AuthorizedCriterion
from .documents import MAX_UPLOAD, ALLOWED_EXTENSIONS, validate_office_container
from .indexing import extended_index
from .consultation import configured_providers, provider_signature, resolve_docs, AI_TOOLS, TOOLS
from .job_runner import lock, find, Worker
from .storage import initialize_storage
from .native_exports import export_desktop
from .analytics import profile
from .company_lookup import valid_cnpj, normalize_cnpj
from .provider_settings import save, environment_override
import httpx
import httpcore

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
            return [dict(id=x.id,name=x.name,cnpj=x.cnpj,sector=x.sector,description=x.description) for x in db.scalars(select(Company).order_by(Company.name))]
    def add_company(self,name,cnpj='',sector='',description='',headcount=None):
        name=name.strip();cnpj=normalize_cnpj(cnpj)
        if not name or len(name)>180:raise ValueError('Informe o nome da empresa.')
        if cnpj and not valid_cnpj(cnpj):raise ValueError('CNPJ inválido.')
        if headcount is not None and not 0<=headcount<=10000000:raise ValueError('Quantidade inválida.')
        with self.factory() as db:
            lock(db)
            if cnpj:
                for c in db.scalars(select(Company)):
                    if normalize_cnpj(c.cnpj)==cnpj:return c.id
            c=Company(name=name,cnpj=cnpj,sector=sector[:180],description=description[:12000],headcount=headcount,external_ai_allowed=False)
            db.add(c);db.flush();db.add(Event(company_id=c.id,action='cadastrar',entity='empresa',entity_id=c.id,details='Desktop local'));db.commit();return c.id
    def docs(self,cid):
        with self.factory() as db:
            return [dict(id=d.id,title=d.title,filename=d.filename,status=d.extraction_status) for d in db.scalars(select(Document).where(Document.company_id==cid,Document.is_current==True).order_by(Document.id.desc()))]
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
                if any(d.confidentiality!='público' for d in docs):raise ValueError('Nuvem bloqueada: há documentos locais/privados.')
                company.external_ai_allowed=True
            options={'native_context':True,'objective':objective,'document_ids':ids,'providers':providers,'provider_snapshot':{n:provider_signature(config[n]) for n in providers},'source_ai_authorized':ai,'allow_external':bool(cloud and ai),'facts':{k:v for k,v in (facts or {}).items() if v in ('sim','não')},'metric':metric,'criterion_ids':criteria,'research_keys':keys,'website':website,'research_as_source':bool(keys or website),'planning_notes':missing}
            job=ConsultationJob(company_id=cid,request_text=prompt,options=options,steps=steps,results=[],status='na fila',automatic=True)
            db.add(job);db.flush();db.add(Event(company_id=cid,action='enfileirar',entity='trabalho',entity_id=job.id,details='Desktop local'));db.commit();jid=job.id
        self.worker.wake.set();return jid
    def jobs(self,cid=None):
        with self.factory() as db:
            q=select(ConsultationJob).order_by(ConsultationJob.id.desc())
            if cid is not None:q=q.where(ConsultationJob.company_id==cid)
            return [dict(id=j.id,company_id=j.company_id,request=j.request_text,status=j.status,cursor=j.cursor,steps=j.steps,error=j.last_error,results=[{'label':r['label'],'data':r.get('data',{})} for r in j.results]) for j in db.scalars(q.limit(100))]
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
    def backup(self,path):
        with tempfile.TemporaryDirectory() as td:
            snapshot=Path(td)/'portal_sgi.sqlite3'
            with closing(sqlite3.connect(self.folder/'portal_sgi.sqlite3')) as src,closing(sqlite3.connect(snapshot)) as dst:
                src.backup(dst);dst.commit()
            with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
                z.write(snapshot,snapshot.name)
                for f in (self.folder/'uploads').iterdir():
                    if f.is_file() and f.suffix.lower() in ALLOWED_EXTENSIONS and len(f.stem)==32:z.write(f,'uploads/'+f.name)
