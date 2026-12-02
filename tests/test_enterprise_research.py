from contextlib import closing
import time

import httpx

from sgi.native_service import Service


def test_lookup_distinguishes_similar_entities_and_establishments(monkeypatch):
    import sgi.company_lookup as lookup

    def get(url, params=None, **kwargs):
        if 'fichario' in url:
            return {'resultados': [{'cnpj': '11222333000181', 'razao_social': 'Arco Participações', 'uf': 'SP'}]}
        if 'datastone' in url:
            return {'resultados': [{'cnpj': '11222333000262', 'razao_social': 'Arco Participações', 'uf': 'PR'},
                                   {'cnpj': '19131243000197', 'razao_social': 'Arco Participações', 'uf': 'PR'}]}
        raise AssertionError(url)

    monkeypatch.setattr(lookup, 'get', get)
    results = lookup.search('Arco Participações', uf='PR', web=False)
    assert [x['cnpj'] for x in results] == ['11222333000262', '19131243000197', '11222333000181']
    assert [x['root'] for x in results] == ['11222333', '19131243', '11222333']
    assert results[0]['establishment'] == '0002'


def test_crawl_keeps_document_coordinates_and_recovers_when_home_fails(monkeypatch):
    from sgi import enterprise_web as research

    monkeypatch.setattr(research, 'public_url', lambda url: url)
    def handle(req):
        if req.url.path == '/':
            return httpx.Response(503)
        if req.url.path == '/robots.txt':
            return httpx.Response(404)
        if req.url.path == '/sitemap.xml':
            return httpx.Response(200, text='<urlset><url><loc>https://public.example/unidades</loc></url></urlset>')
        if req.url.path == '/unidades':
            return httpx.Response(200, headers={'content-type':'text/html'}, text='''
                <title>Unidades da Marca Aurora</title><h1>Unidades</h1>
                <table><tr><th>Nome</th><th>Local</th></tr><tr><td>Unidade Azul</td><td>Recife</td></tr></table>
                <a href="/catalogo/fichas.csv">Tabela de produtos</a>''')
        if req.url.path == '/catalogo/fichas.csv':
            return httpx.Response(200, headers={'content-type':'text/csv'}, text='Código;Produto\n42;Mesa Aurora')
        raise AssertionError(req.url)

    factory = lambda **kwargs: httpx.Client(transport=httpx.MockTransport(handle), **kwargs)
    sources, issues = research.crawl('https://public.example/', client_factory=factory, render=None)
    assert any(x['locator'] == 'tabela 1, linha 2' and 'Recife' in x['text'] for x in sources[0]['excerpts'])
    assert any(x['locator'] == 'linha 2' and 'Mesa Aurora' in x['text'] for x in sources[1]['excerpts'])
    assert issues


def test_queued_profile_links_internal_evidence_and_reuses_valid_revision(tmp_path, monkeypatch):
    from sgi import enterprise_research as research

    def snapshot(identity, **kwargs):
        return {'registries': [], 'captures': [research.capture_record(
            'https://corp.example/servicos', 'Serviços',
            [{'locator':'Serviços, trecho 1', 'section':'Serviços', 'text':'Oferecemos manutenção e inspeção de sistemas.'}],
            'a'*64, 'institucional')], 'issues': [], 'candidates': []}

    monkeypatch.setattr(research, 'discover', snapshot)
    with closing(Service(tmp_path/'base')) as service:
        cid = service.add_company('Manutenção Aurora Inédita', website='corp.example')
        site = service.add_scope(cid, 'estabelecimento', 'Sede')
        unit = service.add_scope(cid, 'unidade', 'Oficina', parent_id=site)
        other = service.add_company('Outra Aurora')
        path = tmp_path/'registro.txt'
        path.write_text('Processo de calibração do instrumento C-22 executado em 04/01.', encoding='utf8')
        did = service.import_file(cid, path, scope_id=unit, execution_profile='simbolico')
        jid = service.create_job(cid, 'qualidade', 'Pesquise o processo e as instalações da unidade.', [did],
                                 research=True, deliverables=['pesquisa_empresa'], scope_id=unit)
        for _ in range(240):
            job = next(row for row in service.jobs(cid,scope_id=unit) if row['id']==jid)
            if job['status'] not in ('na fila','executando'):
                break
            time.sleep(.05)
        assert job['status']=='aguardando revisão' and job['results'], job
        result = job['results'][0]
        profile = result['data']['profile']
        claims = profile['claims']
        assert any(row['kind']=='declaração institucional' and row['scope']=='grupo não atribuído à unidade' for row in claims)
        assert any(row['kind']=='evidência documental' and row['scope']=='unidade selecionada' for row in claims)
        assert not any(row['kind']=='confirmada pela profissional' for row in claims)
        assert profile['questions'] and all(row['reason'] for row in profile['questions'])
        roots = service.evidence(cid,result['artifact_id'],scope_id=unit)['sources']
        assert any(row['kind']=='fonte externa' for row in roots)
        assert any(row['kind']=='trecho' for row in roots)
        cached = service.enterprise_profile(cid, scope_id=unit)
        assert cached['payload']['claims'] == claims
        assert service.enterprise_profile(other) is None
        assert service.enterprise_profile(cid) is None
        follow = service.create_job(cid,'qualidade','Prepare diagnóstico do processo.',[],scope_id=unit,
                                    deliverables=['diagnostico'],execution_profile='simbolico')
        for _ in range(240):
            job = next(row for row in service.jobs(cid,scope_id=unit) if row['id']==follow)
            if job['status'] not in ('na fila','executando'):
                break
            time.sleep(.05)
        reused = job['results'][0]['data']['perfil_empresarial_reutilizado']
        assert all('C-22' not in row['value'] for row in reused)
        assert any(row['kind']=='declaração institucional' for row in reused)
        exported = service.evidence(cid,job['results'][0]['artifact_id'],scope_id=unit)['sources']
        assert any(row['id']==cached['id'] for row in exported)


def test_research_cache_marks_stale_capture_when_refresh_fails(tmp_path,monkeypatch):
    from sgi import enterprise_research as research

    identity = {'name':'Pesquisa de cache'}
    capture = research.capture_record('https://empresa.example/','Snapshot',[], 'a'*64,'institucional')
    snapshots = iter([
        {'registries':[],'captures':[capture],'issues':[],'candidates':[]},
        {'registries':[],'captures':[],'issues':['indisponível'],'candidates':[]},
    ])
    monkeypatch.setattr(research,'discover',lambda _:next(snapshots))
    assert research.cached_discovery(tmp_path,identity)['cache']=='consulta nova'
    assert research.cached_discovery(tmp_path,identity)['cache']=='reutilizado'
    stale = research.cached_discovery(tmp_path,identity,refresh=True)
    assert stale['captures'][0]['retrieved_at']==capture['retrieved_at']
    assert stale['captures'][0]['previous_capture'] and 'indisponível' in stale['issues']


def test_registry_conflict_preserves_values_and_requires_local_evidence():
    from sgi.enterprise_research import build_profile

    cnpj='11222333000181'
    registry={'name':'Oficina Fictícia','cnpj':cnpj,'cnae_principal':{'codigo':'2511000','descricao':'Estruturas'},
              'cnaes_secundarios':[{'codigo':'2539001','descricao':'Serviços de usinagem'}],'retrieved_at':'2026-02-04T12:00:00Z'}
    registries=[dict(registry,source='https://dados-a.example/',city='Ibirama',status='Baixada',effective_at='2025-06-06'),
                dict(registry,source='https://dados-b.example/',city='Blumenau',status='Ativa',effective_at='2026-01-06')]
    snapshot={'registries':registries,'captures':[],'issues':[],'candidates':[]}
    data,sources=build_profile({'name':registry['name'],'cnpj':cnpj},snapshot,[],[],
                               'Verifique o processo local de usinagem e instalações',scoped=True)
    profile=data['profile']
    conflicts={row['field']:row for row in profile['conflicts']}
    assert conflicts['situação cadastral']['preferred']=='Ativa'
    assert conflicts['município']['preferred'] is None
    assert {q['key'] for q in profile['questions']}=={'operation','location'}
    secondary=next(row for row in profile['claims'] if row['topic']=='CNAE secundário')
    assert secondary['scope']=='estabelecimento cadastrado' and len(secondary['source_ids'])==2
    assert all(s['retrieved_at']==registry['retrieved_at'] for s in sources)
    professional = [{'id':12,'title':'Decisão registrada','kind':'contexto','digest':'a'*64,
                     'payload':{'campo':'município','valor':'Ibirama'}}]
    resolved,_ = build_profile({'name':registry['name'],'cnpj':cnpj},snapshot,[],professional,
                                'Verifique o processo local de usinagem e instalações',scoped=True)
    assert any(x['field']=='município' and x['preferred']=='Ibirama' for x in resolved['profile']['conflicts'])
    assert {q['key'] for q in resolved['profile']['questions']}=={'operation'}


def test_dynamic_rendering_handles_a_completely_empty_static_page(monkeypatch):
    from sgi import enterprise_web as web

    monkeypatch.setattr(web,'public_url',lambda url:url)
    def response(request):
        if request.url.path!='/':return httpx.Response(404)
        return httpx.Response(200,text='<script>load()</script>',headers={'Content-Type':'text/html'})
    factory=lambda **kwargs:httpx.Client(transport=httpx.MockTransport(response),**kwargs)
    def render(url,*,max_pages,allow_path):
        assert max_pages==2 and allow_path(url)
        return [{'url':url,'title':'Conteúdo renderizado','text':'Atividade declarada em página carregada pelo navegador',
                 'sha256_html':'b'*64}]
    pages,_=web.crawl('https://recepcao.example/',client_factory=factory,render=render)
    assert pages[0]['excerpts'][0]['locator']=='linha da captura renderizada 1'


def test_desktop_starts_research_of_a_company_with_just_a_name(tmp_path,monkeypatch):
    from PySide6.QtWidgets import QApplication, QDialog, QPushButton
    from native_main import Window
    from sgi import enterprise_research as research

    identity_seen = []
    def public(identity):
        identity_seen.append(identity)
        return {'registries':[],'captures':[research.capture_record('https://marca.example/','Empresa pública',
            [{'locator':'Sobre, trecho 1','section':'Sobre a atuação','text':'Prestamos serviços de verificação de instrumentos.'}],
            'a'*64,'institucional')],'issues':[],'candidates':[]}
    monkeypatch.setattr(research,'discover',public)
    app=QApplication.instance() or QApplication([])
    with closing(Service(tmp_path/'base')) as service:
        cid=service.add_company('Empresa de ensaio sem site conhecido')
        window=Window(service)
        window.show()
        try:
            window.reload_companies(cid)
            window.home()
            def execute(dialog):
                control=next(item for item in dialog.findChildren(QPushButton) if item.text()=='Pesquisar fontes públicas')
                control.click()
                return QDialog.Accepted
            monkeypatch.setattr(QDialog,'exec',execute)
            button=next(item for item in window.findChildren(QPushButton) if item.text()=='Perfil empresarial')
            button.click()
            until=time.monotonic()+10
            while time.monotonic()<until:
                app.processEvents()
                if service.enterprise_profile(cid):break
                time.sleep(.025)
            assert service.enterprise_profile(cid)['payload']['claims']
            assert len(identity_seen)==1 and not identity_seen[0]['website'] and not identity_seen[0]['cnpj']
        finally:
            window.pool.waitForDone(12000)
            app.processEvents()
            window.pending.clear()
            window.close()


def test_research_consent_and_unit_identity_and_inconclusive_goal(tmp_path,monkeypatch):
    from sgi import enterprise_research as research

    requests=[]
    def discover(identity):
        requests.append(identity)
        return {'registries':[],'captures':[],'issues':['fonte pública indisponível'],'candidates':[]}
    monkeypatch.setattr(research,'discover',discover)
    with closing(Service(tmp_path/'base')) as service:
        cid=service.add_company('Empresa de ensaio','11222333000181')
        site=service.add_scope(cid,'estabelecimento','Matriz',identifier='11222333000181')
        unit=service.add_scope(cid,'unidade','Filial operada',parent_id=site,identifier='11222333000262')

        def queue(consent):
            jid=service.create_job(cid,'seguranca','Investigue os processos desta unidade e as condições operacionais.',[],
                                   research=True,company_research=consent,scope_id=unit,deliverables=['pesquisa_empresa'])
            deadline=time.monotonic()+10
            while time.monotonic()<deadline:
                job=next(row for row in service.jobs(cid,scope_id=unit) if row['id']==jid)
                if job['status'] not in ('na fila','executando'):
                    return job
                time.sleep(.04)
            raise AssertionError('A fila não terminou')

        assert queue(False)['goal_met'] is False
        assert not requests
        public=queue(True)
        assert requests[0]['cnpj']=='11222333000262'
        assert public['goal_met'] is False
        assert public['results'][0]['review_state']=='pesquisa inconclusiva'
        assert public['results'][0]['data']['profile']['issues']==['fonte pública indisponível']
        assert service.enterprise_profile(cid,scope_id=unit) is None


def test_claims_from_the_same_public_page_keep_their_exact_excerpts():
    from sgi.enterprise_research import build_profile, capture_record

    excerpts = [
        {'locator':'página 1','section':'Produtos','text':'Produtos de medição para laboratórios.'},
        {'locator':'página 1','section':'Serviços','text':'Serviços de calibração de instrumentos.'},
    ]
    item=capture_record('https://public.example/catalogo.pdf','Catálogo',excerpts,'b'*64,'institucional')
    profile,sources=build_profile({'name':'Empresa de ensaio independente'},
        {'captures':[item],'registries':[],'issues':[],'candidates':[]},[],[],'Organize os serviços e os produtos.')
    by_id={source['id']:source['text'] for source in sources}
    assert len(by_id)==2
    assert all(by_id[row['source_ids'][0]]==row['value'] for row in profile['profile']['claims'])


def test_public_document_citing_another_company_is_not_attributed_to_the_selected_one():
    from sgi.enterprise_research import build_profile,capture_record

    capture=capture_record('https://catalogo.example/ficha.pdf','Catálogo externo',[
        {'locator':'página 1','section':'Rodapé','text':'CNPJ: 19.131.243/0001-97'},
        {'locator':'página 2','section':'Serviços','text':'Serviços de testes de equipamentos em campo.'},
    ],'0'*64,'institucional')
    profile,sources=build_profile({'name':'Empresa selecionada','cnpj':'11222333000181'},
         {'captures':[capture],'registries':[],'issues':[],'candidates':[]},[],[],
         'Avalie atividades e processos do estabelecimento selecionado.',scoped=True)
    result=profile['profile']
    divergence=next(row for row in result['conflicts'] if row['field']=='CNPJ da fonte')
    assert divergence['preferred'] is None
    assert {item['value'] for item in divergence['observations']}=={'11222333000181','19131243000197'}
    assert any(row['key']=='source_identity' for row in result['questions'])
    assert any(row['kind']=='informação pública' and row['scope']=='fonte com identidade divergente' for row in result['claims'])
    assert not any(row['kind']=='declaração institucional' for row in result['claims'])


def test_html_fallback_is_not_registered_as_a_public_pdf(monkeypatch):
    from sgi import enterprise_web as web
    monkeypatch.setattr(web,'public_url',lambda url:url)

    def response(request):
        if request.url.path.endswith('.pdf'):
            return httpx.Response(200,text='<h1>Página institucional</h1><p>Serviços apresentados na página inicial.</p>',
                                  headers={'Content-Type':'text/html'})
        return httpx.Response(404)

    factory=lambda **kwargs:httpx.Client(transport=httpx.MockTransport(response),**kwargs)
    pages,issues=web.crawl('https://catalogo.example/arquivo.pdf',client_factory=factory,render=False,max_pages=1)
    assert not pages
    assert any('HTML' in warning and 'arquivo.pdf' in warning for warning in issues)
