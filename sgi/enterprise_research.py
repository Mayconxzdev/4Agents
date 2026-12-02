"""Public discovery and scoped, source-backed enterprise profiles."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

import httpx

from .company_lookup import (_identity_words, _normalize_website, lookup, lookup_records,
                             normalize_cnpj, valid_cnpj)
from .enterprise_memory import digest
from .enterprise_web import capture_record, crawl, search_web
from .evidence import normalize

CONCLA = 'https://concla.ibge.gov.br/busca-online-cnae.html'
_CNPJ = re.compile(r'(?<![\dA-Z])(?:[\dA-Z]{2}\.[\dA-Z]{3}\.[\dA-Z]{3}/[\dA-Z]{4}-\d{2}|[\dA-Z]{12}\d{2})(?![\dA-Z])', re.I)
_DIRECTORIES = ('consultacnpj','casadosdados','econodata','fichario','datastone','cnpj.biz','cnpja.',
                'receitaws','empresaqui','cnpj.info','facebook.','linkedin.','instagram.','maps.google.','reclameaqui.')
_TOPICS = {
    'produto': r'\b(produt\w*|catalog\w*|portfolio|products?|models?|equipamentos?)\b',
    'serviço': r'\b(servic\w*|services?|assistencia|suporte|atendimento|consultoria|locacao|rental)\b',
    'processo divulgado': r'\b(process\w*|manufactur\w*|fabric\w*|produ[cç]\w*|operacao|operacoes|workflow|procedimento\w*)\b',
    'instalação ou unidade divulgada': r'\b(unidad\w*|matriz|filia[li]\w*|instala\w*|fabri\w*|escritorio\w*|facilit\w*|branch\w*|locations?)\b',
    'estrutura empresarial': r'\b(grupo|controlad\w*|organiz\w*|estrutura|departament\w*|rede|subsidiar\w*)\b',
    'atividade divulgada': r'\b(atividade\w*|atuacao|atuamos|segmento\w*|mercado\w*|industr\w*|comerci\w*|specializ\w*)\b',
}
_FIELD_NAMES = {'name':'razão social','fantasy':'nome fantasia','type':'tipo cadastral','city':'município',
                'uf':'UF','status':'situação cadastral','address':'endereço cadastral','porte':'porte cadastral'}


def _locality(value):
    return re.sub(r'\W+', ' ', normalize(value)).strip()


def _cnpjs(text):
    return {normalize_cnpj(value) for value in _CNPJ.findall(text) if valid_cnpj(value)}


def _declared_cnpjs(excerpts):
    for item in excerpts:
        # Identify the register named by the document, not any unlabelled number in its text.
        for match in re.finditer(r'\bcnpj\s*[:n.º°º \-]{0,14}([\dA-Z]{2}(?:\.[\dA-Z]{3}){2}/[\dA-Z]{4}-\d{2}|[\dA-Z]{12}\d{2})\b',
                                 item['text'],re.I):
            if valid_cnpj(match[1]):
                yield normalize_cnpj(match[1]),item


def directory_candidates(name, *, city='', uf='', client_factory=httpx.Client):
    hits = search_web(f'"{name}" {city} {uf} CNPJ', client_factory=client_factory)
    candidates = {}
    terms = _identity_words(name)
    for hit in hits:
        for code in sorted(_cnpjs(' '.join(hit[k] for k in ('title','url','preview')))):
            if code in candidates or len(candidates) >= 6:
                continue
            try:
                data = lookup(code, client_factory=client_factory)
            except ValueError:
                continue
            words = _identity_words(data['name']+' '+data['fantasy'])
            if terms and len(terms & words) / len(terms) >= .7:
                candidates[code] = data
    return list(candidates.values())


def _candidate_sites(hits, name):
    candidates = {}
    for hit in hits:
        url = urlsplit(hit['url'])
        host = (url.hostname or '').removeprefix('www.')
        if not host or any(token in host for token in _DIRECTORIES) or host.endswith(('.gov.br','.leg.br')):
            continue
        root = urlunsplit(('https',url.hostname,'/','',''))
        candidates.setdefault(host, {'url':root, 'title':hit['title'], 'provider':hit['provider'], 'landing':hit['url']})
    words = _identity_words(name)
    return sorted(candidates.values(),key=lambda item: (
        sum(word in (urlsplit(item['url']).hostname or '') for word in words if len(word)>3),
        len(words & _identity_words(item['title'])),
    ),reverse=True)[:6]


def _recognizes(identity, record, candidate, captures):
    text = ' '.join(source['title']+' '+source['text'] for source in captures)
    codes = _cnpjs(text)
    if record.get('cnpj') and record['cnpj'] in codes:
        return 'CNPJ completo publicado'
    if record.get('root') and any(code.startswith(record['root']) for code in codes):
        return 'raiz cadastral publicada, estabelecimento não identificado'
    if record.get('cnpj') and codes:
        return ''
    brand_options = [record.get('fantasy') or '', identity.get('name') or '', record.get('name') or '']
    host = (urlsplit(candidate['url']).hostname or '').removeprefix('www.').split('.')[0].replace('-', '')
    headings = [_locality(x['title']) for x in captures] + [_locality(candidate['title'])]
    locale = _locality(record.get('city') or identity.get('city') or '')
    corpus = _locality(text)
    for brand in brand_options:
        words = [w for w in _locality(brand).split() if w in _identity_words(brand) and len(w) > 2]
        if not words:
            continue
        exact_heading = any(f' {" ".join(words)} ' in f' {heading} ' for heading in headings)
        if exact_heading and len(host) >= 4 and locale and re.search(r'\b'+re.escape(locale)+r'\b',corpus):
            if words[0] in host or host in ''.join(words):
                return 'marca, domínio e município compatíveis, associação candidata'
    return ''


def discover(identity, *, client_factory=httpx.Client, render=True, lookup_public=True):
    """Queries use only the public identity. Attachments and goal text never leave the device here."""
    registries, captures, issues, candidates = [], [], [], []
    code = identity.get('cnpj')
    if lookup_public and valid_cnpj(code):
        try:
            registries = lookup_records(code,client_factory=client_factory)
        except ValueError as exc:
            issues.append(str(exc))
    elif lookup_public and identity.get('name') and not identity.get('website'):
        from .company_lookup import search
        try:
            candidates = search(identity['name'],city=identity.get('city',''),uf=identity.get('uf',''),
                                client_factory=client_factory)
        except ValueError as exc:
            issues.append(str(exc))
    record = registries[0] if registries else {}
    explicit = _normalize_website(identity.get('website'))
    registered = _normalize_website(record.get('website'))
    for address, association in dict((x,y) for x,y in ((registered,'endereço no provedor cadastral'),
                                                       (explicit,'site indicado pela profissional')) if x).items():
        try:
            pages, warnings = crawl(address,client_factory=client_factory,render=render)
            captures.extend({**row,'association':association} for row in pages)
            issues.extend(warnings)
        except (ValueError,OSError) as exc:
            issues.append(f'{address}: {type(exc).__name__}.')
    if not captures and (name := record.get('fantasy') or identity.get('name') or record.get('name')):
        place = record.get('city') or identity.get('city') or ''
        query = f'"{name}" {place} {record.get("uf") or identity.get("uf") or ""} site oficial'
        hits = search_web(query,client_factory=client_factory)
        sites = _candidate_sites(hits,name)
        candidates.extend(sites)
        for item in sites[:3]:
            if item['url'] in (explicit,registered):
                continue
            try:
                pages, warnings = crawl(item['url'],client_factory=client_factory,render=False,max_pages=3,
                                        seed=item['landing'])
            except (ValueError,OSError):
                continue
            confidence = _recognizes(identity,record,item,pages) if pages else ''
            if confidence:
                captures.extend({**source,'association':confidence} for source in pages)
                issues.extend(warnings)
                break
        if not captures:
            issues.append('A busca pública não sustentou associação suficiente com um site institucional.')
    for ext in identity.get('authorized_urls',())[:3]:
        try:
            extra,warnings = crawl(ext,client_factory=client_factory,render=False,max_pages=1,kind='público autorizado')
            captures.extend(extra[:1])
            issues.extend(warnings)
        except (ValueError,OSError) as exc:
            issues.append(f'Fonte pública autorizada indisponível: {type(exc).__name__}.')
    return {'registries':registries,'captures':captures,'issues':issues,'candidates':candidates}


def cached_discovery(folder, identity, *, refresh=False):
    path = Path(folder)/'research-cache'/f'{digest([1,identity])}.json'
    old = None
    try:
        if path.stat().st_size <= 4_000_000:
            envelope = json.loads(path.read_text(encoding='utf8'))
            created = datetime.fromisoformat(envelope['created_at'])
            if created.tzinfo and all(isinstance(envelope['snapshot'][key],list) for key in ('registries','captures','issues','candidates')):
                old = envelope
    except (OSError,ValueError,TypeError,KeyError):
        pass
    now = datetime.now(timezone.utc)
    if old and not refresh and now-datetime.fromisoformat(old['created_at']) < timedelta(hours=48):
        return {**old['snapshot'],'cache':'reutilizado'}
    fresh = discover(identity)
    reused = False
    if old:
        for collection in ('registries','captures'):
            if not fresh[collection] and old['snapshot'][collection]:
                fresh[collection] = [{**row,'previous_capture':True} for row in old['snapshot'][collection]]
                reused = True
    if (fresh['registries'] or fresh['captures']) and not reused:
        try:
            path.parent.mkdir(exist_ok=True)
            pending = path.with_suffix(f'.{uuid4().hex}.tmp')
            try:
                pending.write_text(json.dumps({'created_at':now.isoformat(),'snapshot':fresh},ensure_ascii=False),encoding='utf8')
                os.replace(pending,path)
            finally:
                pending.unlink(missing_ok=True)
        except OSError:
            fresh['issues'].append('Resultados obtidos, mas não foi possível salvar a cópia temporária da pesquisa.')
    return {**fresh,'cache':'captura anterior após indisponibilidade' if reused else 'consulta nova'}


def _registry_capture(record):
    public = {name:record.get(name) for name in (*_FIELD_NAMES,'cnpj','cnae_principal','cnaes_secundarios')}
    rows = [{'locator':key, 'section':'Cadastro do estabelecimento', 'text':f'{key}: {value}'}
            for key,value in public.items() if value]
    capture = capture_record(record['source'], 'Cadastro público do estabelecimento', rows, digest(public),
                             'cadastro público', effective_at=record.get('effective_at'))
    return {**capture,'retrieved_at':record['retrieved_at'], 'previous_capture':bool(record.get('previous_capture'))}


def build_profile(identity, snapshot, documents, confirmed, request, *, scoped=False):
    declared_scope = 'grupo não atribuído à unidade' if scoped else 'escopo empresarial declarado'
    local_scope = 'unidade selecionada' if scoped else 'contexto empresarial'
    stage_sources, claims, existing = {}, [], {}
    public_pages = [{**item} for item in snapshot['captures']]
    captures = [*public_pages, *[_registry_capture(row) for row in snapshot['registries']]]

    def source_for(capture, locator, *, quote=None):
        skey = (capture['url'],capture['sha256_html'],locator,digest(quote or ''))
        if skey not in stage_sources:
            stage_sources[skey] = {'id':-(1_300_000_000+len(stage_sources)), 'source_url':capture['url'],
                                   'title':capture['title'],'sha256':capture['sha256_html'],'location':locator,
                                   'retrieved_at':capture['retrieved_at'],'effective_at':capture.get('effective_at'),
                                   'source_kind':capture['kind'],'previous_capture':bool(capture.get('previous_capture')),
                                   'text':quote or ''}
        return stage_sources[skey]

    def add(topic, value, kind, scope, support, source=None, code=None, classification=None):
        value = str(value).strip()[:750]
        key = (topic,_locality(value),kind,scope,code)
        if not value:
            return
        if key in existing:
            identifiers = existing[key]['source_ids']
            if source and source['id'] not in identifiers:
                identifiers.append(source['id'])
            return
        row = {'topic':topic,'value':value,'kind':kind,'scope':scope,'support':support,
               'source_ids':[source['id']] if source else []}
        if source:
            ref = {k:source[k] for k in ('source_url','document_id','knowledge_id','location','title','sha256',
                                        'retrieved_at','effective_at','previous_capture') if source.get(k) is not None}
            row['reference'] = ref
        if code:
            row['cnpj'] = code
        if classification:
            row['classificacao_ibge'] = classification
        existing[key] = row
        claims.append(row)

    registries = snapshot['registries']
    for row, capture in zip(registries,captures[len(public_pages):],strict=True):
        for key,title in _FIELD_NAMES.items():
            if row.get(key):
                add(title,row[key],'informação pública cadastral','estabelecimento cadastrado',
                    'registro cadastral reportado pelo provedor',source_for(capture,key), row['cnpj'])
        for key,title,items in (('cnae_principal','CNAE principal',[row.get('cnae_principal') or {}]),
                                ('cnaes_secundarios','CNAE secundário',row.get('cnaes_secundarios',[]))):
            for cnae in items:
                if cnae.get('codigo') and cnae['codigo'] != '0000000':
                    value = f"{cnae['codigo']} — {cnae.get('descricao','')}".rstrip(' —')
                    add(title,value,'informação pública cadastral','estabelecimento cadastrado',
                        'classificação econômica declarada no cadastro',source_for(capture,key),row['cnpj'],
                        classification=CONCLA)
    focus = _identity_words(request)
    source_conflicts = []
    selected_code = normalize_cnpj(identity.get('cnpj') or '')
    for capture in public_pages:
        kind = 'informação pública' if capture['kind']=='público autorizado' else 'declaração institucional'
        scope = 'fonte pública sem atribuição à unidade' if kind == 'informação pública' else declared_scope
        labeled = dict(_declared_cnpjs(capture.get('excerpts',())))
        if valid_cnpj(selected_code) and labeled and selected_code not in labeled:
            capture['identity_mismatch']=True
            kind,scope='informação pública','fonte com identidade divergente'
            observations = [{'value':selected_code,'source':'identificação selecionada no Portal'}]
            for code, item in labeled.items():
                source = source_for(capture,item['locator'],quote=item['text'])
                observations.append({'value':code,'source':capture['url'],'source_id':source['id']})
                add('CNPJ publicado pela fonte',code,kind,scope,'identificador divergente do cadastro selecionado',source,code)
            source_conflicts.append({'field':'CNPJ da fonte','observations':observations,'preferred':None,
                                     'resolution':'confirmar a entidade e o alcance do documento antes de reutilizar a fonte'})
        candidates = sorted(capture.get('excerpts',()),
                            key=lambda item: len(focus & _identity_words(item['text'])),reverse=True)
        count = 0
        for item in candidates:
            text = item['text'].strip()
            signals = normalize(item['section']+' '+text)
            if len(text) < 9 or len(text.split()) < 2:
                continue
            topics = [topic for topic,pattern in _TOPICS.items() if re.search(pattern,signals)]
            if not topics and len(text) < 55:
                continue
            source = source_for(capture,item['locator'],quote=text)
            add(topics[0] if topics else 'descrição publicada',text,kind,scope,
                capture.get('association','trecho publicado pela fonte'),source)
            count += 1
            if count == 5:
                break

    for entry in documents[:14]:
        stage_sources[('document',entry['id'])] = entry
        text = entry['text']
        topics = [topic for topic,pattern in _TOPICS.items() if re.search(pattern,normalize(text))]
        add(topics[0] if topics else 'registro documental',text,'evidência documental',local_scope,
            'trecho de anexo autorizado para este trabalho, interpretação sujeita à revisão',entry)
    decisions = {}
    for entry in confirmed[:12]:
        source = {'id':-(1_400_000_000+entry['id']),'knowledge_id':entry['id'],'title':entry['title'],
                  'location':'Memória verificada','sha256':entry['digest']}
        stage_sources[('memory',entry['id'])] = source
        add(entry['kind'],entry['payload'].get('texto') or json.dumps(entry['payload'],ensure_ascii=False),
            'confirmada pela profissional',local_scope,'decisão vigente registrada no Portal',source)
        if entry['payload'].get('campo') and entry['payload'].get('valor'):
            decisions.setdefault(entry['payload']['campo'],(entry['payload']['valor'],entry['id']))

    conflicts = source_conflicts
    for field,label in (*_FIELD_NAMES.items(),('cnae_principal','CNAE principal')):
        distinct = {}
        for row in registries:
            value = row.get(field)
            if isinstance(value,dict):
                value = value.get('codigo')
            if value:
                distinct.setdefault(_locality(value),[]).append({'value':value,'source':row['source'],
                                                                 'effective_at':row.get('effective_at')})
        if len(distinct)>1:
            observed = [one for group in distinct.values() for one in group]
            dated = [one for one in observed if re.fullmatch(r'\d{4}-\d{2}-\d{2}',str(one.get('effective_at')))]
            newest = max((one['effective_at'] for one in dated),default='')
            newest_variants = {one['value'] for one in dated if one['effective_at']==newest}
            preferred = next(iter(newest_variants)) if field=='status' and len(dated)==len(observed) and len(newest_variants)==1 else None
            reason = 'situação com data cadastral explícita mais recente' if preferred else 'divergência sem resolução automática'
            if decision := decisions.get(label):
                preferred = decision[0]
                reason = f'decisão da profissional registrada na memória #{decision[1]}'
            conflicts.append({'field':label,'observations':observed,'preferred':preferred,
                              'resolution':reason})
    questions = _questions(identity, snapshot, claims, conflicts, request)
    for question in questions:
        if question['key']=='operation':
            add('aplicabilidade local','A operação pertinente ao pedido pode ocorrer no local, mas falta sustentação para atribuí-la.',
                'hipótese de investigação',local_scope,'lacuna relevante para o objetivo')
    public_identity = {k:identity.get(k) or '' for k in ('name','cnpj','website','city','uf','cnpj_context')}
    profile = {'identity':public_identity, 'claims':claims,'conflicts':conflicts,'questions':questions,
               'candidates':snapshot['candidates'],'issues':snapshot['issues'],'cache':snapshot.get('cache','consulta nova'),
               'coverage':{'providers':len(registries),'public_pages':len(snapshot['captures']),'internal_passages':len(documents),
                           'confirmed':len(confirmed)}}
    return {'profile':profile,'captures':captures},list(stage_sources.values())


def _questions(identity,snapshot,claims,conflicts,request):
    text = normalize(request)
    local_goal = re.search(r'\b(unidad\w*|estabelecimento\w*|instala\w*|operac\w*|process\w*|auditor\w*|nr\s*\d*|risco\w*)\b',text)
    site_candidates = [item for item in snapshot['candidates'] if item.get('cnpj')]
    questions = []
    if not identity.get('cnpj') and len({item['cnpj'] for item in site_candidates})>1:
        questions.append({'key':'identity','question':'Qual é o CNPJ ou município do estabelecimento deste atendimento?',
                          'reason':'Há mais de um estabelecimento cadastral candidato para o nome informado.'})
    specific = _identity_words(request) - {'unidade','estabelecimento','processo','processos','instalações',
                                           'identifique','verifique','pesquise','avalie','local','para'}
    supported = any(row['kind']=='confirmada pela profissional' and row['topic'] in ('processo','atividade')
                    for row in claims)
    documented = any(row['kind']=='evidência documental' and row['scope']=='unidade selecionada'
                     and re.search(r'\b(executad\w*|realizad\w*|concluid\w*)\b',normalize(row['value']))
                     and len(specific & _identity_words(row['value']))>0 for row in claims)
    if local_goal and not (supported or documented):
        questions.append({'key':'operation','question':'Qual operação ocorre no estabelecimento atendido e qual registro a demonstra?',
                          'reason':'O pedido depende de atividades locais. Cadastro e divulgação não comprovam sua execução no local.'})
    if local_goal and any(not row['preferred'] and row['field'] in ('município','UF','endereço cadastral') for row in conflicts):
        questions.append({'key':'location','question':'Qual endereço corresponde à unidade atendida?',
                          'reason':'Os provedores divergem sobre a localização do estabelecimento.'})
    if any(row['field']=='CNPJ da fonte' for row in conflicts):
        questions.append({'key':'source_identity','question':'A fonte com outro CNPJ se aplica à empresa selecionada?',
                          'reason':'O documento cita um identificador cadastral diferente; as observações ficaram separadas.'})
    return questions[:4]
