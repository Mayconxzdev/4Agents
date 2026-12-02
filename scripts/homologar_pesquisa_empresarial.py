"""Measure the frozen research engine with a separately supplied public corpus."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from sgi.company_lookup import search
from sgi.evidence import normalize
from sgi.native_service import Service


def assess(profile, expected):
    def evaluate(field, items):
        values = sorted(set(items))
        target = expected.get(field)
        return {'expected':target,'observed':values,'status':
                'correto' if target and any(normalize(target)==normalize(value) for value in values) else
                'divergente' if target and values else 'ausente' if target else 'sem referência'}

    claims = profile.get('claims',[])
    codes = [one['cnpj'] for one in claims if one.get('cnpj') and one['kind']=='informação pública cadastral']
    locality = [one['value'] for one in claims if one['topic']=='município']
    descriptions = normalize(' '.join(one['value'] for one in claims if one['kind']=='declaração institucional'))
    return {'cnpj':evaluate('cnpj',codes),'municipio':evaluate('city',locality),
            'termos':{term:normalize(term) in descriptions for term in expected.get('terms',[])},
            'claims_sem_sustentacao':sum(not item.get('source_ids') and item['kind']!='hipótese de investigação' for item in claims),
            'confirmacoes_indevidas':sum(item['kind']=='confirmada pela profissional' for item in claims)}


def run(case):
    start = monotonic()
    with TemporaryDirectory(prefix='sgi-pesquisa-homologacao-') as isolated, closing(Service(isolated)) as service:
        details = case['input']
        candidates = []
        if case.get('lookup'):
            try:
                candidates = search(details['name'],city=details.get('city',''),uf=details.get('uf',''))
            except ValueError:
                pass
        cid = service.add_company(details['name'],details.get('cnpj',''),website=details.get('website',''),uf=details.get('uf',''))
        scope = service.add_scope(cid,'estabelecimento','Escopo de conferência',identifier=details.get('cnpj','')) if case.get('local_scope') else None
        jid = service.create_job(cid,'qualidade','Componha um perfil empresarial. Quais processos e instalações têm fontes para este estabelecimento?',[],
                             research=True,deliverables=['pesquisa_empresa'],scope_id=scope,city_hint=details.get('city',''),
                             authorized_urls=details.get('public_urls',()))
        deadline=monotonic()+220
        while monotonic()<deadline:
            job=service.jobs(cid,scope_id=scope)[0]
            if job['status'] not in ('na fila','executando'):
                break
            sleep(.1)
        else:
            service.stop_job(cid,jid)
        job=service.jobs(cid,scope_id=scope)[0]
        row=job['results'][0] if job['results'] else {}
        data=row.get('data',{})
        profile=data.get('profile',{})
        snapshot = {'case':case['case'],'input':details,'reference_urls':case.get('reference_urls',[]),
                    'status':job['status'],'error':job['error'],'seconds':round(monotonic()-start,2),
                    'implementation':row.get('capability'),'profile':profile,'assessment':assess(profile,case.get('expected',{})),
                    'source_urls':list(dict.fromkeys(c['url'] for c in data.get('captures',[]))),
                    'name_candidates':[{key:item.get(key) for key in ('name','cnpj','root','type','city','uf')}
                                       for item in candidates[:8]],'questions':profile.get('questions',[])}
        print(f"{case['case']}: {job['status']} · {profile.get('coverage',{})}",flush=True)
        return snapshot


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--corpus',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--workers',type=int,default=4,choices=range(1,5))
    args=parser.parse_args()
    cases=json.loads(args.corpus.read_text(encoding='utf-8-sig'))
    revision=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
    if subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],text=True).strip():
        parser.error('O código rastreado precisa estar limpo antes da homologação.')
    with ThreadPoolExecutor(args.workers) as pool:
        results=list(pool.map(run,cases))
    payload={'revision':revision,'observed_at':datetime.now(timezone.utc).isoformat(),'cases':results}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n',encoding='utf8')


if __name__=='__main__':
    main()
