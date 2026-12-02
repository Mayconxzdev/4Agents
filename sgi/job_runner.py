"""Single-process durable queue for the local consultant.

A claim is committed before an external call, and database side effects/cursor
commit together. Interrupted jobs are paused on startup rather than replaying
an uncertain paid/external call. No external publication tools exist.
"""
from __future__ import annotations
from threading import Thread, Event as ThreadEvent
from uuid import uuid4
from sqlalchemy import select,text
from .models import ConsultationJob, Company
from .consultation import AI_TOOLS, TOOLS, run_tool
from .goals import InputRequired
from .capability_adapters import builtin_registry
from .universal_queue import ImplementationFailed, current_node, run_node, update_plan
from .enterprise_memory import event, record_result

class JobConflict(ValueError): pass


def lock(db):
    db.rollback();db.execute(text('BEGIN IMMEDIATE'))


def find(db,cid,jid):
    job=db.get(ConsultationJob,jid)
    if not job or job.company_id!=cid: raise JobConflict('Trabalho inexistente nesta empresa')
    return job


def find_scoped(db, cid, jid, scope_id):
    job = find(db, cid, jid)
    if job.scope_id != scope_id:
        raise JobConflict('Trabalho fora do escopo selecionado.')
    return job


def next_step(factory,folder,cid,jid,cursor,actor,*,queued=False,registry=None):
    token=uuid4().hex
    with factory() as db:
        lock(db);job=find(db,cid,jid)
        if job.cursor!=cursor or job.cursor>=len(job.steps) or job.status in ('cancelado','executando') or (job.status=='na fila' and not queued) or (queued and job.status!='na fila'):
            raise JobConflict('Etapa já executada, ocupada ou trabalho encerrado')
        tool=job.steps[cursor]
        universal = (job.options.get('goal_spec') or {}).get('version') == 2
        total_steps=len(job.steps)
        job.run_token=token;job.status='executando';job.last_error='';job.automatic=queued
        job.progress={'step_index':cursor,'total_steps':total_steps,'tool':tool,'stage':'iniciando','percent':0,'provider':''}
        event(db,cid,job.scope_id,'reservar etapa','trabalho',jid,tool,actor)
        db.commit()
    def is_cancelled():
        with factory() as check_db:
            current=check_db.get(ConsultationJob,jid)
            return current is None or current.run_token!=token or current.status!='executando'
    def on_progress(stage,percent,provider=''):
        try:
            with factory() as prog_db:
                lock(prog_db);current=find(prog_db,cid,jid)
                if current.run_token!=token or current.status!='executando':return
                current.progress={'step_index':cursor,'total_steps':total_steps,'tool':tool,'stage':str(stage),'percent':max(0,min(100,int(percent))),'provider':str(provider or '')}
                prog_db.commit()
        except Exception:
            pass
    def save_course_checkpoint(key, state):
        with factory() as checkpoint_db:
            lock(checkpoint_db);current=find(checkpoint_db,cid,jid)
            if current.run_token!=token or current.status!='executando' or current.cursor!=cursor:
                raise JobConflict('Execução cancelada ou alterada')
            options=dict(current.options)
            checkpoints=dict(options.get('course_checkpoints') or {})
            checkpoints.pop(key, None)
            checkpoints[key]=state
            options['course_checkpoints']=dict(list(checkpoints.items())[-2:])
            current.options=options
            event(checkpoint_db,cid,current.scope_id,'gravar checkpoint','trabalho',jid,tool,actor)
            checkpoint_db.commit()
    def finish(db,job,result,facts=None):
        if job.run_token!=token or job.status!='executando' or job.cursor!=cursor: raise JobConflict('Execução cancelada ou alterada; resultado descartado')
        record_result(db,job,result)
        job.results=[*job.results,result];job.cursor+=1;job.run_token=None
        if tool=='curso' and 'course_checkpoints' in job.options:
            job.options={k:v for k,v in job.options.items() if k!='course_checkpoints'}
        if universal:
            update_plan(job, registry, facts)
        model = (result.get('model') or {}).get('model', '')
        job.progress={'step_index':job.cursor,'total_steps':total_steps,'tool':tool,'stage':'concluido','percent':100,'provider':str(model)}
        job.status='aguardando revisão' if job.cursor==len(job.steps) else ('na fila' if queued else 'em andamento')
        action = 'registrar pendência' if (result.get('review_state') == 'pendente de insumo' or
                                           result.get('execution_state') == 'partial') else 'executar'
        event(db,cid,job.scope_id,action,'trabalho',jid,tool,actor);db.commit()
    try:
        if universal:
            registry = registry if registry is not None else builtin_registry()
            callbacks = {'is_cancelled': is_cancelled, 'on_progress': on_progress}
            if tool == 'curso':
                callbacks['save_course_checkpoint'] = save_course_checkpoint
            with factory() as db:
                job = find(db,cid,jid)
                if job.run_token != token:
                    raise JobConflict('Execução cancelada')
                node = current_node(job)
                if node.contract and node.contract.transaction == 'write':
                    lock(db);job = find(db,cid,jid)
                    if job.run_token != token:
                        raise JobConflict('Execução cancelada')
                    result, facts = run_node(db, db.get(Company,cid), job, folder, registry, {})
                    finish(db,job,result,facts)
                    return ''
                result, facts = run_node(db, db.get(Company,cid), job, folder, registry, callbacks)
            with factory() as db:
                lock(db);job = find(db,cid,jid);finish(db,job,result,facts)
        elif tool in AI_TOOLS or tool in ('pesquisa','pesquisa_empresa','perfil_dados','bi_auto','normas_fontes','sintese_executiva'):
            # Read-only computation: don't hold a SQLite write lock over the model request.
            with factory() as db:
                job=find(db,cid,jid)
                if job.run_token!=token: raise JobConflict('Execução cancelada')
                callbacks={'is_cancelled':is_cancelled,'on_progress':on_progress}
                if tool=='curso':callbacks['save_course_checkpoint']=save_course_checkpoint
                try:
                    result=run_tool(db,db.get(Company,cid),job,tool,folder,**callbacks)
                except InputRequired as exc:
                    result = {
                        'tool': tool, 'label': TOOLS[tool], 'data': {'Pendência': str(exc)},
                        'review_state': 'pendente de insumo', 'quality_warnings': [str(exc)],
                    }
            with factory() as db:
                lock(db);job=find(db,cid,jid);finish(db,job,result)
        else:
            with factory() as db:
                lock(db);job=find(db,cid,jid)
                if job.run_token!=token: raise JobConflict('Execução cancelada')
                result=run_tool(db,db.get(Company,cid),job,tool,folder);finish(db,job,result)
        return ''
    except ImplementationFailed as exc:
        with factory() as db:
            lock(db);job=find(db,cid,jid)
            if job.run_token==token:
                checkpoint = exc.node.contract.checkpoint_option if exc.node.contract else None
                if exc.interrupted and checkpoint and job.options.get(checkpoint):
                    job.run_token=None;job.status='pausado';job.last_error=str(exc)[:700]
                    job.progress={'step_index':cursor,'total_steps':len(job.steps),'tool':tool,'stage':'pausado','percent':0}
                    event(db,cid,job.scope_id,'pausar com checkpoint','trabalho',jid,exc.node.capability,actor)
                    db.commit()
                    return job.last_error
                update_plan(job,registry,exc.facts,exc)
                job.run_token=None
                job.status='aguardando revisão' if job.cursor==len(job.steps) else ('na fila' if queued else 'em andamento')
                job.progress={'step_index':cursor,'total_steps':len(job.steps),'tool':tool,'stage':'replanejado','percent':0}
                event(db,cid,job.scope_id,'replanejar','trabalho',jid,exc.node.capability,actor)
                db.commit()
        return ''
    except Exception as exc:
        msg=str(exc)[:700] if isinstance(exc,(ValueError,KeyError,TypeError)) else f'Falha interna ({type(exc).__name__}); consulte diagnóstico local'
        with factory() as db:
            lock(db);job=find(db,cid,jid)
            if job.run_token==token:
                job.run_token=None;job.status='pausado';job.last_error=msg
                job.progress={'step_index':cursor,'total_steps':total_steps,'tool':tool,'stage':'pausado','percent':0,'provider':''}
                event(db,cid,job.scope_id,'pausar por falha','trabalho',jid,f'{tool}: {type(exc).__name__}',actor);db.commit()
        return msg


class Worker:
    def __init__(self,factory,folder,*,registry=None):
        self.factory=factory;self.folder=folder;self.stop=ThreadEvent();self.wake=ThreadEvent();self.thread=None
        self.registry=registry
    def start(self):
        # Local server is single-instance. No automatic replay after crash/shutdown.
        self.stop.clear();self.wake.clear()
        with self.factory() as db:
            lock(db)
            for job in db.scalars(select(ConsultationJob).where(ConsultationJob.status.in_(['na fila','executando']))):
                job.status='pausado';job.run_token=None;job.last_error='Servidor reiniciado. Confira a última etapa e autorize a retomada; nenhuma chamada é repetida automaticamente.'
                event(db,job.company_id,job.scope_id,'recuperar após reinício','trabalho',job.id)
            db.commit()
        self.thread=Thread(target=self.loop,daemon=True,name='sgi-job-worker');self.thread.start()
    def loop(self):
        while not self.stop.is_set():
            try:
                with self.factory() as db:
                    job=db.scalar(select(ConsultationJob).where(ConsultationJob.status=='na fila').order_by(ConsultationJob.id))
                    item=(job.company_id,job.id,job.cursor,job.queued_by) if job else None
                if item:
                    try: next_step(self.factory,self.folder,*item,queued=True,registry=self.registry)
                    except JobConflict: pass
                    continue
            except Exception:
                # Keep worker alive; persistent queue is visible, no success is fabricated.
                pass
            self.wake.wait(.5);self.wake.clear()
    def shutdown(self):
        self.stop.set();self.wake.set()
        if self.thread:self.thread.join(timeout=2)
