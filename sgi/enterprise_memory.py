"""Durable enterprise context and revision-level provenance."""

import hashlib
import json
import re
from datetime import datetime

from sqlalchemy import select, text

from .evidence import normalize
from .models import AuthorizedCriterion, Company, Document, DocumentPassage, EnterpriseScope, Event, KnowledgeEdge, KnowledgeNode, User


STATES = frozenset(('verificado', 'hipótese', 'declaração', 'contradição', 'pendente'))
MEMORY_KINDS = frozenset(('contexto', 'atividade', 'processo', 'responsável', 'requisito', 'afirmação',
                          'registro', 'indicador', 'formulário', 'auditoria', 'ação', 'treinamento'))


def digest(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def require_scope(db, company_id, scope_id):
    if scope_id is None:
        if db.get(Company, company_id) is None:
            raise ValueError('Empresa inexistente.')
        return
    scope = db.get(EnterpriseScope, scope_id)
    if scope is None or scope.company_id != company_id:
        raise ValueError('Unidade ou estabelecimento fora desta empresa.')
    return scope


def same_scope(obj, company_id, scope_id):
    return obj is not None and obj.company_id == company_id and obj.scope_id == scope_id


def event(db, cid, scope, action, entity, ident, details='', actor_id=None):
    if actor_id is not None and db.get(User, actor_id) is None:
        actor_id = None
    db.add(Event(company_id=cid, scope_id=scope, user_id=actor_id,
                 action=action, entity=entity, entity_id=ident, details=details))


def node_dict(node):
    return {key: getattr(node, key) for key in (
        'id', 'identity', 'revision', 'kind', 'title', 'state', 'digest', 'payload', 'provenance', 'stale',
    )}


def scope_nodes(cid, scope_id):
    return select(KnowledgeNode).where(KnowledgeNode.company_id == cid, KnowledgeNode.scope_key == (scope_id or 0))


def owned_node(db, cid, scope_id, node_id):
    node = db.get(KnowledgeNode, node_id)
    if not node or node.company_id != cid or node.scope_key != (scope_id or 0):
        raise ValueError('Evidência fora do escopo selecionado.')
    return node


def connect(db, dependent, source, relation='uses'):
    if dependent.id == source.id or (dependent.company_id, dependent.scope_key) != (source.company_id, source.scope_key):
        raise ValueError('Vínculo circular direto ou entre escopos distintos.')
    key = (dependent.id, source.id, relation)
    if db.get(KnowledgeEdge, key) is None and not any(
        isinstance(edge, KnowledgeEdge) and (edge.dependent_id, edge.source_id, edge.relation) == key
        for edge in db.new
    ):
        db.add(KnowledgeEdge(dependent_id=dependent.id, source_id=source.id, relation=relation,
                             company_id=dependent.company_id, scope_key=dependent.scope_key))


def put(db, cid, scope, identity, kind, title, payload, provenance, state, *, revision=None):
    version = scope_nodes(cid, scope).where(KnowledgeNode.identity == identity)
    if revision is None:
        previous = db.scalar(version.order_by(KnowledgeNode.revision.desc()).limit(1))
    else:
        previous = db.scalar(version.where(KnowledgeNode.revision == revision))
        if previous:
            return previous
    fingerprint = digest([payload, provenance, state])
    if previous and previous.digest == fingerprint and not previous.stale:
        return previous
    node = KnowledgeNode(company_id=cid, scope_key=scope or 0, identity=identity, kind=kind, title=title[:240],
                         payload=payload, provenance=provenance, state=state, digest=fingerprint,
                         revision=revision if revision is not None else (previous.revision + 1 if previous else 1))
    db.add(node)
    db.flush()
    if previous:
        connect(db, node, previous, 'supersedes')
        invalidate(db, previous)
    return node


def descendants(db, node):
    db.flush()
    rows = db.execute(text('''
        WITH RECURSIVE affected(id) AS (
          SELECT :root
          UNION
          SELECT edge.dependent_id FROM knowledge_edges AS edge JOIN affected ON edge.source_id=affected.id
          WHERE edge.company_id=:cid AND edge.scope_key=:scope AND edge.relation IN ('uses','contains','derived')
        ) SELECT id FROM affected
    '''), {'root': node.id, 'cid': node.company_id, 'scope': node.scope_key})
    return list(rows.scalars())


def invalidate(db, node):
    keys = descendants(db, node)
    for affected in db.scalars(select(KnowledgeNode).where(KnowledgeNode.id.in_(keys))):
        affected.stale = True
    return keys


def document_node(db, doc):
    node = put(db, doc.company_id, doc.scope_id, f'document:{doc.series_id or doc.id}', 'documento', doc.title,
               {'document_id': doc.id, 'series_id': doc.series_id or doc.id, 'sha256': doc.sha256},
               {'origin': 'interna', 'edition': doc.edition}, 'declaração', revision=doc.revision_index or 1)
    if (node.payload['document_id'], node.payload['sha256']) != (doc.id, doc.sha256):
        raise ValueError('Identidade documental diverge da revisão registrada.')
    if not doc.is_current:
        node.stale = True
    return node


def anchor(db, doc, locator):
    document = document_node(db, doc)
    identity = f'anchor:{doc.id}:{digest(locator)}'
    point = put(db, doc.company_id, doc.scope_id, identity, 'trecho', doc.title, locator,
                {'origin': 'interna', 'document_id': doc.id, 'sha256': doc.sha256}, 'declaração', revision=1)
    connect(db, point, document)
    if document.stale:
        point.stale = True
    return point


def source_node(db, job, source):
    cid, scope = job.company_id, job.scope_id
    if source.get('knowledge_id'):
        return owned_node(db, cid, scope, source['knowledge_id'])
    document_id = source.get('document_id')
    if document_id is not None:
        doc = db.get(Document, document_id)
        if (not same_scope(doc, cid, scope) or source.get('sha256') not in (None, doc.sha256)
                or doc.id not in job.options.get('document_ids', ())):
            raise ValueError('Referência documental fora do escopo ou revisão divergente.')
        location = str(source.get('location') or '')
        loc = {key: source[key] for key in ('page', 'sheet', 'row', 'cell', 'column', 'coordinates') if key in source}
        if location:
            loc['location'] = location
        sid = source.get('id')
        if type(sid) is int and sid > 0:
            passage = db.get(DocumentPassage, sid)
            if not passage or passage.document_id != doc.id or passage.company_id != cid:
                raise ValueError('Trecho não pertence à revisão citada.')
            loc.update(passage_id=sid, location=passage.location)
        page = re.match(r'página (\d+)', loc.get('location', ''))
        if page:
            loc['page'] = int(page.group(1))
        return anchor(db, doc, loc) if loc else document_node(db, doc)
    url = source.get('source_url') or source.get('url')
    if url:
        fingerprint = source.get('sha256') or source.get('sha256_html') or digest(source)
        location = [source.get('location')]
        if source.get('source_kind'):
            location.append(digest(source.get('text') or ''))
        return put(db, cid, scope, f'external:{digest([url, fingerprint, *location])}',
                   'fonte externa', str(source.get('title') or url),
                   {'location': source.get('location'), 'sha256': fingerprint,
                    **({'trecho': source['text'][:1150]} if source.get('location') and source.get('text') else {})},
                   {'origin': 'externa', 'url': url, 'retrieved_at': source.get('retrieved_at') or source.get('edition'),
                    'effective_at': source.get('effective_at'), 'classe': source.get('source_kind') or source.get('kind')},
                   'declaração', revision=1)


def verified_context(db, cid, scope, request):
    words = {w for w in normalize(request).split() if len(w) >= 4}
    query = scope_nodes(cid, scope).where(KnowledgeNode.kind.in_(MEMORY_KINDS),
                                         KnowledgeNode.state == 'verificado', KnowledgeNode.stale.is_(False))
    nodes = db.scalars(query.order_by(KnowledgeNode.id.desc()).limit(100))
    return [
        {'id': node.id, 'title': node.title, 'kind': node.kind, 'value': node.payload, 'revision': node.revision}
        for node in nodes
        if node.kind in ('contexto', 'atividade') or any(w in normalize(node.title + ' ' + str(node.payload)) for w in words)
    ][:16]


def scoped_context(db, job):
    records = (job.options.get('goal_spec') or {}).get('context', {}).get('enterprise_memory', [])
    return [node_dict(node) for item in records
            if (node := owned_node(db, job.company_id, job.scope_id, item['id'])).state == 'verificado'
            and not node.stale and node.revision == item['revision']]


_PARTS = frozenset(('modules', 'questions', 'fields', 'sections', 'measurements', 'series', 'rows', 'findings', 'claims', 'pages'))


def latest_enterprise_profile(db, cid, scope_id, *, include_stale=False):
    query = scope_nodes(cid,scope_id).where(KnowledgeNode.identity=='enterprise-profile')
    if not include_stale:
        query = query.where(KnowledgeNode.stale.is_(False))
    return db.scalar(query.order_by(KnowledgeNode.revision.desc()).limit(1))


def public_profile_summary(node):
    return [{'topic':row['topic'],'value':row['value'],'kind':row['kind'],'scope':row['scope']}
            for row in node.payload['claims'] if _public_claim(row)][:15]


def _public_claim(row):
    return row['kind'] in ('informação pública cadastral','informação pública','declaração institucional') and (
        row['scope'] != 'fonte com identidade divergente'
    )


def _objects(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _objects(child)
    elif isinstance(value, list):
        for child in value:
            yield from _objects(child)


def record_result(db, job, result):
    if result.get('execution_state') not in (None, 'fulfilled') or result.get('review_state') in (
        'pendente de insumo', 'requer_correcao',
    ):
        return
    cid, scope = job.company_id, job.scope_id
    data, tool = result.get('data', {}), result['tool']
    enterprise = data.get('profile') if tool == 'pesquisa_empresa' else None
    lineage = job.options.get('lineage_job_id', job.id)
    identity = f'artifact:{lineage}:{tool}'
    payload = {'tool': tool, 'result_sha256': digest(data)}
    for key in ('plan_id', 'indicator_id', 'materialized_id'):
        if key in data:
            payload[key] = data[key]
    # Execution identity is part of the revision history; reuses keep their existing graph IDs.
    root = put(db, cid, scope, identity, 'artefato', result.get('label', tool), payload,
               {'job_id': job.id, 'capability': result.get('capability')}, 'declaração')
    sources = {source.get('id'): source for source in result.get('sources', ())}
    source_cache = {}

    def link(node, source):
        key = digest(source)
        if key not in source_cache:
            source_cache[key] = source_node(db, job, source)
        if source_cache[key]:
            connect(db, node, source_cache[key])

    def link_data(node, value):
        for entry in _objects(value):
            for key in ('source_ids', 'candidate_source_ids'):
                for sid in entry.get(key) or ():
                    if type(sid) is int and sid in sources:
                        link(node, sources[sid])
            if type(entry.get('document_id')) is int:
                locator = {k: entry[k] for k in ('page', 'sheet', 'row', 'cell', 'column', 'coordinates') if k in entry}
                link(node, {'document_id': entry['document_id'], 'sha256': entry.get('sha256')})
                if locator:
                    doc = db.get(Document, entry['document_id'])
                    connect(db, node, anchor(db, doc, locator))
            criterion_id = entry.get('criterion_id')
            if type(criterion_id) is int:
                criterion = db.get(AuthorizedCriterion, criterion_id)
                if not criterion or criterion.company_id != cid or criterion_id not in job.options.get('criterion_ids', ()):
                    raise ValueError('Critério fora dos insumos autorizados deste trabalho.')
                item = put(db, cid, scope, f'criterion:{criterion_id}', 'requisito', criterion.code,
                           {'reference': criterion.reference, 'edition': criterion.edition, 'code': criterion.code},
                           {'origin': 'interna', 'reference': criterion.provenance}, 'declaração', revision=1)
                connect(db, node, item)

    parts = {}
    explicit = (job.options.get('evidence_links') or {}).get(tool, {})
    component_data = {**data,'claims':enterprise['claims']} if enterprise else data
    for section in sorted(_PARTS.intersection(component_data)) if isinstance(component_data, dict) else ():
        for index, item in enumerate(component_data[section] if isinstance(component_data[section], list) else ()):
            pointer = f'/{section}/{index}'
            citations = [sources[sid] for entry in _objects(item) for field in ('source_ids', 'candidate_source_ids')
                         for sid in (entry.get(field) or ()) if type(sid) is int and sid in sources]
            part = put(db, cid, scope, identity + pointer, 'componente', f'{tool} {pointer}',
                       {'tool': tool, 'path': pointer, 'sha256': digest(item)},
                       {'artifact_identity': identity, 'links_sha256': digest([citations, explicit.get(pointer, [])])},
                       'declaração')
            parts[pointer] = part.id
            connect(db, root, part, 'contains')
            link_data(part, item)
            for source in explicit.get(pointer, ()):
                link(part, source)

    if set(explicit) - {'', *parts}:
        raise ValueError('Uma referência indicada não corresponde a um componente do resultado.')
    link_data(root, {k: v for k, v in data.items() if k not in _PARTS} if isinstance(data, dict) else data)
    for source in explicit.get('', ()):
        link(root, source)
    for source in data.get('captures', ()) if isinstance(data, dict) else ():
        link(root, source)
    for document_id in result.get('documents_examined', ()):
        link(root, {'document_id': document_id})
    if tool == 'revisoes':
        for key in ('old', 'new'):
            connect(db, root, source_node(db, job, {'document_id': data[key]}), 'compares')
    # A checklist uses the evidence candidates as checklist items. Generative
    # tools without per-assertion references depend on the context they received.
    if tool == 'auditoria' or (result.get('model') and not any(
        entry.get('source_ids') for entry in _objects(data)
    )):
        for source in list(sources.values())[:12] if tool == 'auditoria' else sources.values():
            link(root, source)
    for key in result.get('context_used', ()):
        previous = next((row for row in job.results if row['tool'] == key), None)
        if previous and previous.get('artifact_id'):
            source = owned_node(db, cid, scope, previous['artifact_id'])
            if source.stale:
                raise ValueError('Um resultado de origem ficou desatualizado durante a execução.')
            connect(db, root, source, 'derived')
    for node_id in result.get('memory_used', ()):
        source = owned_node(db, cid, scope, node_id)
        if source.stale:
            raise ValueError('Uma informação da memória foi alterada durante a execução.')
        connect(db, root, source)
    if profile_id := result.get('profile_used'):
        profile = owned_node(db,cid,scope,profile_id)
        if profile.stale:
            raise ValueError('O perfil em uso mudou durante a execução; retome com a revisão atual.')
        connect(db,root,profile)
    if any(node.stale for node in source_cache.values() if node):
        raise ValueError('Uma evidência foi alterada durante a execução. Retome com a revisão vigente.')
    if enterprise and enterprise['claims']:
        previous = latest_enterprise_profile(db,cid,scope)
        payload = {key:enterprise[key] for key in ('identity','claims','conflicts','coverage','cache','issues')}
        if payload['cache'] in ('consulta nova','reutilizado'):
            payload['cache'] = 'captura atual ou dentro da validade'
        previous_sources = []
        if previous and not enterprise['coverage']['providers'] and not enterprise['coverage']['public_pages']:
            old_identity = previous.payload['identity']
            if all(old_identity.get(key)==payload['identity'].get(key) for key in ('name','cnpj','website','city')):
                payload['claims'] = [*[{**row,'source_ids':[]} for row in previous.payload['claims'] if _public_claim(row)],
                                     *payload['claims']]
                payload['conflicts'] = previous.payload['conflicts']
                payload['coverage'] = {**payload['coverage'], **{key:previous.payload['coverage'][key]
                                        for key in ('providers','public_pages')}}
                previous_sources = list(db.scalars(select(KnowledgeNode).join(
                    KnowledgeEdge, KnowledgeNode.id==KnowledgeEdge.source_id,
                ).where(KnowledgeEdge.dependent_id==previous.id, KnowledgeNode.kind=='fonte externa',
                        KnowledgeNode.stale.is_(False))))
        profile = put(db,cid,scope,'enterprise-profile','perfil empresarial',enterprise['identity']['name'],
                      payload,{'origin':'mista'},'declaração')
        for source in (*source_cache.values(),*previous_sources):
            if source:
                connect(db,profile,source)
        connect(db,root,profile)
    result.update(artifact_id=root.id, artifact_revision=root.revision, evidence_parts=parts)


def artifacts(db, job):
    identifiers = [key for result in job.results for key in
                   (result.get('artifact_id'), *result.get('evidence_parts', {}).values()) if key]
    if not identifiers:
        return {}
    return {
        node.id: node for node in db.scalars(scope_nodes(job.company_id, job.scope_id).where(
            KnowledgeNode.id.in_(identifiers)
        ))
    }
