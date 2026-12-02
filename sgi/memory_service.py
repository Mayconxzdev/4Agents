"""Scope-aware service operations shared by the native UI and automation."""

from sqlalchemy import select

from .enterprise_memory import (
    MEMORY_KINDS, STATES, anchor, connect, descendants, event, node_dict, owned_node, put,
    require_scope, same_scope, scope_nodes,
)
from .evidence import normalize, search_passages
from .job_runner import find_scoped, lock
from .models import Company, ConsultationJob, Document, DocumentPassage, EnterpriseScope, Event, KnowledgeEdge, KnowledgeNode


class MemoryService:
    def add_scope(self, cid, kind, name, *, parent_id=None, identifier=''):
        name = ' '.join(name.split())
        if not name or len(name) > 180 or len(identifier) > 60:
            raise ValueError('Informe um nome de até 180 caracteres e um identificador válido.')
        if kind not in ('estabelecimento', 'unidade') or (kind == 'unidade') != (parent_id is not None):
            raise ValueError('Uma unidade deve pertencer a um estabelecimento desta empresa.')
        with self.factory() as db:
            lock(db)
            parent = require_scope(db, cid, parent_id)
            if parent is not None and parent.kind != 'estabelecimento':
                raise ValueError('Selecione um estabelecimento como origem da unidade.')
            key = normalize(name)
            row = db.scalar(select(EnterpriseScope).where(
                EnterpriseScope.company_id == cid, EnterpriseScope.parent_key == (parent_id or 0),
                EnterpriseScope.kind == kind, EnterpriseScope.name_key == key,
            ))
            if row:
                return row.id
            row = EnterpriseScope(company_id=cid, parent_id=parent_id, parent_key=parent_id or 0,
                                  kind=kind, name=name, name_key=key, identifier=identifier.strip())
            db.add(row)
            db.flush()
            event(db, cid, row.id, 'cadastrar', kind, row.id, name)
            db.commit()
            return row.id

    def scopes(self, cid):
        with self.factory() as db:
            require_scope(db, cid, None)
            return [
                {field: getattr(row, field) for field in ('id', 'parent_id', 'kind', 'name', 'identifier')}
                for row in db.scalars(select(EnterpriseScope).where(EnterpriseScope.company_id == cid)
                                      .order_by(EnterpriseScope.id))
            ]

    def record_memory(self, cid, scope_id, kind, title, value, *, state, actor, provenance, source_ids=()):
        title, actor = title.strip(), actor.strip()
        if kind not in MEMORY_KINDS or state not in STATES or not title or len(title) > 180 or not actor:
            raise ValueError('Informe categoria, título, situação e responsável pelo registro.')
        if not isinstance(value, dict) or not isinstance(provenance, dict):
            raise ValueError('O conteúdo e a proveniência devem ser objetos.')
        if provenance.get('origin') not in ('interna', 'externa'):
            raise ValueError('Informe a origem interna ou externa.')
        if provenance['origin'] == 'externa' and not provenance.get('reference'):
            raise ValueError('Informe a referência da informação externa.')
        identity = f'memory:{kind}:{normalize(title)}'
        with self.factory() as db:
            lock(db)
            require_scope(db, cid, scope_id)
            sources = [owned_node(db, cid, scope_id, key) for key in dict.fromkeys(source_ids)]
            if any(n.stale for n in sources):
                raise ValueError('Selecione evidências vigentes.')
            previous = db.scalar(scope_nodes(cid, scope_id).where(KnowledgeNode.identity == identity)
                                 .order_by(KnowledgeNode.revision.desc()).limit(1))
            if previous and state == 'declaração' and previous.state in ('verificado', 'declaração', 'contradição') and previous.payload != value:
                state = 'contradição'
            meta = {**provenance, 'actor': actor, 'source_ids': [n.id for n in sources]}
            node = put(db, cid, scope_id, identity, kind, title, value, meta, state)
            if previous is None or previous.id != node.id:
                if any(source.stale for source in sources):
                    raise ValueError('A nova revisão não pode depender de uma evidência que ela própria invalida.')
                for source in sources:
                    if source.identity == identity:
                        raise ValueError('Uma nova decisão não pode depender da própria série que está substituindo.')
                    connect(db, node, source)
                if state == 'contradição' and previous is not None:
                    connect(db, node, previous, 'contradicts')
                event(db, cid, scope_id, 'registrar decisão', 'memoria', node.id, f'{actor}: {state}')
            db.commit()
            return node.id

    def memory(self, cid, *, scope_id=None, history=False):
        with self.factory() as db:
            require_scope(db, cid, scope_id)
            query = scope_nodes(cid, scope_id).where(KnowledgeNode.kind.in_(MEMORY_KINDS))
            if not history:
                query = query.where(KnowledgeNode.stale.is_(False))
            return [node_dict(item) for item in db.scalars(query.order_by(KnowledgeNode.id.desc()))]

    def evidence(self, cid, node_id, *, scope_id=None):
        with self.factory() as db:
            node = owned_node(db, cid, scope_id, node_id)
            incoming = db.scalars(select(KnowledgeEdge).where(KnowledgeEdge.dependent_id == node.id))
            return {**node_dict(node), 'sources': [
                {'relation': edge.relation, **node_dict(owned_node(db, cid, scope_id, edge.source_id))}
                for edge in incoming
            ]}

    def evidence_anchor(self, cid, did, *, scope_id=None, passage_id=None, page=None, sheet=None, row=None, cell=None):
        locator = {k: v for k, v in dict(passage_id=passage_id, page=page, sheet=sheet, row=row, cell=cell).items()
                   if v is not None}
        if not locator:
            raise ValueError('Informe um trecho, página, linha ou célula.')
        if any(type(v) is not int or v < 1 for v in (page, row) if v is not None):
            raise ValueError('Página e linha começam em 1.')
        with self.factory() as db:
            lock(db)
            doc = db.get(Document, did)
            if not same_scope(doc, cid, scope_id) or not doc.is_current:
                raise ValueError('Documento fora do escopo vigente.')
            if passage_id is not None:
                passage = db.get(DocumentPassage, passage_id)
                if not passage or passage.document_id != did or passage.company_id != cid:
                    raise ValueError('Trecho fora da revisão selecionada.')
                locator['location'] = passage.location
            if cell is not None:
                from openpyxl.utils.cell import coordinate_from_string
                from openpyxl.utils.exceptions import CellCoordinatesException
                try:
                    column, cell_row = coordinate_from_string(cell)
                except (CellCoordinatesException, TypeError) as exc:
                    raise ValueError('Informe uma coordenada de célula, como B12.') from exc
                if row is not None and row != cell_row:
                    raise ValueError('A linha diverge da célula informada.')
                locator.update(row=cell_row, cell=f'{column.upper()}{cell_row}')
            node = anchor(db, doc, locator)
            db.commit()
            return node.id

    def search_evidence(self, cid, query, *, scope_id=None):
        with self.factory() as db:
            require_scope(db, cid, scope_id)
            return search_passages(db, cid, query, scope_id=scope_id)

    def events(self, cid, *, scope_id=None):
        with self.factory() as db:
            require_scope(db, cid, scope_id)
            return [{k: getattr(item, k) for k in ('id', 'action', 'entity', 'entity_id', 'details', 'created_at')}
                    for item in db.scalars(select(Event).where(Event.company_id == cid, Event.scope_id == scope_id)
                                           .order_by(Event.id.desc()).limit(250))]

    def impacted(self, cid, node_id, *, scope_id=None):
        with self.factory() as db:
            node = owned_node(db, cid, scope_id, node_id)
            affected = descendants(db, node)
            return [node_dict(item) for item in db.scalars(scope_nodes(cid, scope_id).where(
                KnowledgeNode.id.in_(affected), KnowledgeNode.kind.in_(('artefato', 'componente')),
            ).order_by(KnowledgeNode.id))]

    def document_evidence(self, cid, did, *, scope_id=None):
        from .enterprise_memory import document_node

        with self.factory() as db:
            lock(db)
            doc = db.get(Document, did)
            if not same_scope(doc, cid, scope_id):
                raise ValueError('Documento fora do escopo selecionado.')
            node = document_node(db, doc)
            db.commit()
            return node_dict(node)

    def replay_affected(self, cid, jid, *, scope_id=None):
        """Queue a new revision of a reviewable job, retaining its valid results."""
        from copy import deepcopy
        from .capability_adapters import planning_facts
        from .consultation import resolve_docs
        from .enterprise_memory import artifacts, digest, verified_context
        from .goals import DocumentRevision, GoalSpec
        from .universal_queue import update_plan

        with self.factory() as db:
            lock(db)
            original = find_scoped(db, cid, jid, scope_id)
            if original.status not in ('aguardando revisão', 'pausado'):
                raise ValueError('Pause o trabalho antes de atualizar os resultados.')
            saved = original.options.get('goal_spec') or {}
            if saved.get('version') != 2:
                raise ValueError('Este trabalho não possui um objetivo que permita atualização seletiva.')
            nodes = artifacts(db, original)
            affected = [r['tool'] for r in original.results
                        if r.get('artifact_id') in nodes and nodes[r['artifact_id']].stale]
            goal = GoalSpec.model_validate(saved)
            replacement = {}
            for snapshot in goal.documents:
                old = db.get(Document, snapshot.document_id)
                if not same_scope(old, cid, scope_id):
                    raise ValueError('A revisão anterior está indisponível. Selecione novamente os insumos.')
                if not old.is_current:
                    current = db.scalar(select(Document).where(
                        Document.company_id == cid, Document.scope_id == scope_id,
                        Document.series_id == old.series_id, Document.is_current.is_(True),
                    ))
                    if current is None:
                        raise ValueError('Não há nova revisão para um dos documentos.')
                    replacement[old.id] = current.id
            pending = original.status == 'pausado' and (set(original.steps[original.cursor:]) - {'revisoes'})
            if not affected and not (pending and replacement):
                raise ValueError('Nenhuma etapa deste trabalho precisa ser atualizada.')
            doc_ids = [replacement.get(d.document_id, d.document_id) for d in goal.documents]
            docs = resolve_docs(db, cid, doc_ids, self.folder, scope_id=scope_id)
            options = deepcopy(original.options)
            memory = verified_context(db, cid, scope_id, goal.request)
            lineage = options.get('lineage_job_id', original.id)
            key = digest([original.id, affected, doc_ids, [m['id'] for m in memory]])
            existing = db.scalar(select(ConsultationJob).where(ConsultationJob.replay_key == key))
            if existing:
                if existing.status == 'cancelado':
                    existing.status = 'na fila'
                    existing.last_error = ''
                    existing.progress = {'stage': 'na fila', 'percent': 0}
                    event(db, cid, scope_id, 'retomar atualização cancelada', 'trabalho', existing.id)
                    db.commit()
                    self.worker.wake.set()
                return existing.id

            goal.documents = [DocumentRevision(document_id=d.id, revision=d.revision_index, sha256=d.sha256) for d in docs]
            goal.context['enterprise_memory'] = memory
            # The target list of the follow-up includes an invalid dependency
            # even when that dependency was not requested as a final product.
            goal.requirements = list(dict.fromkeys([*goal.requirements, *affected]))
            options.update(goal_spec=goal.model_dump(mode='json'), document_ids=doc_ids,
                           lineage_job_id=lineage, replayed_from=jid,
                           decision_log=[], planning_notes=[])
            for transient in ('course_checkpoints', 'goal_met'):
                options.pop(transient, None)
            metric = options.get('metric', {})
            if metric.get('document_id') in replacement:
                metric['document_id'] = replacement[metric['document_id']]
            for links in options.get('evidence_links', {}).values():
                for group in links.values():
                    for source in group:
                        if source.get('document_id') in replacement:
                            self._refresh_explicit_source(db, source, replacement)
            retained = [r for r in original.results if r['tool'] not in affected and r.get('artifact_id') in nodes]
            job = ConsultationJob(company_id=cid, scope_id=scope_id, request_text=goal.request, options=options,
                                  steps=[r['tool'] for r in retained], results=retained, cursor=len(retained),
                                  status='na fila', automatic=True, replay_key=key)
            company = db.get(Company, cid)
            facts = planning_facts(goal, options, docs, options.get('planning_environment', {}),
                                   external_allowed=company.external_ai_allowed)
            update_plan(job, self.registry, facts)
            db.add(job)
            db.flush()
            event(db,cid,scope_id,'reexecutar dependências','trabalho',job.id,
                  f'Origem #{jid}, etapas: {", ".join(job.steps[job.cursor:])}')
            db.commit()
            new_id = job.id
        self.worker.wake.set()
        return new_id

    @staticmethod
    def _refresh_explicit_source(db, source, replacements):
        replacement = db.get(Document, replacements[source['document_id']])
        sid = source.get('id')
        if type(sid) is int and sid > 0:
            previous = db.get(DocumentPassage, sid)
            if previous is None:
                raise ValueError('Um trecho explícito perdeu sua origem. Revise a seleção.')
            matches = list(db.scalars(select(DocumentPassage).where(
                DocumentPassage.document_id == replacement.id, DocumentPassage.location == previous.location,
                DocumentPassage.body == previous.body,
            ).limit(2)))
            if len(matches) != 1:
                raise ValueError('Um trecho explícito mudou. Revise o vínculo antes de reexecutar.')
            source['id'] = matches[0].id
        elif any(key in source for key in ('location', 'page', 'sheet', 'row', 'cell', 'column', 'coordinates')):
            raise ValueError('Revise a localização da evidência explícita na nova versão antes de reexecutar.')
        source.update(document_id=replacement.id, sha256=replacement.sha256)
