"""Downloader local, explícito, de corpus público para revisão do consultor.

Não encaminha documentos a modelos, não cria laudos, não faz crawling.
"""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from sgi.evidence import extract_passages

ROOT=Path(__file__).resolve().parent.parent
MANIFEST=ROOT/'docs/FONTES_PUBLICAS_HOMOLOGACAO.json'


def main():
    parser=argparse.ArgumentParser(description='Homologação com PDFs públicos; requer conexão na máquina local.')
    parser.add_argument('--download',action='store_true',help='Baixar PDFs públicos listados no manifesto')
    parser.add_argument('--pasta',type=Path,default=ROOT/'fontes_publicas_locais')
    parser.add_argument('--report',type=Path,default=ROOT/'docs/RELATORIO_FONTES_LOCAIS.json')
    args=parser.parse_args()
    sources=json.loads(MANIFEST.read_text(encoding='utf-8'))['fontes']
    args.pasta.mkdir(parents=True,exist_ok=True)
    results=[]
    for source in sources:
        file=args.pasta/(source['id']+'.pdf')
        status='não baixado';error=None
        if args.download:
            try:
                # Escopo proposital: apenas endereços governamentais documentados.
                url=source['url']
                if urlparse(url).hostname!='www.gov.br' or urlparse(url).scheme!='https':
                    raise ValueError('Host não autorizado')
                req=Request(url,headers={'User-Agent':'Portal SGI Homologacao/0.3'})
                with urlopen(req,timeout=35) as response:
                    size_header=int(response.headers.get('Content-Length') or '0')
                    if size_header>15*1024*1024:raise ValueError('Arquivo acima de 15 MB')
                    raw=response.read(15*1024*1024+1)
                if not raw.startswith(b'%PDF-') or len(raw)>15*1024*1024:
                    raise ValueError('Resposta não é PDF ou ultrapassa 15 MB')
                file.write_bytes(raw);status='baixado'
            except Exception as exc:
                error=f'{type(exc).__name__}: {str(exc)[:160]}'
        item={'id':source['id'],'url':source['url'],'status':status}
        if file.is_file():
            raw=file.read_bytes()
            passages,index_status=extract_passages(file.name,raw)
            item.update({'status':'arquivo local avaliado' if not args.download else status,
                         'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),
                         'trechos_indexados':len(passages),'indice_status':index_status,
                         'amostra_de_localizacoes':list(dict.fromkeys(p['location'] for p in passages[:8]))})
        if error:item['erro']=error
        results.append(item)
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps({'resultado':results,'ressalva':
       'Indexação não garante correspondência com norma nem conferência de tabelas; verificar manualmente.'},ensure_ascii=False,indent=2),encoding='utf-8')
    print(args.report)
    for r in results:print(r['id'],r['status'],r.get('trechos_indexados',0),r.get('erro',''))

if __name__=='__main__':main()
