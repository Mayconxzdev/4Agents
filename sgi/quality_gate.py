"""Conservative textual review gate: detects unsupported explicit reference versions.
It cannot prove factual correctness; candidate claims remain subject to human review.
"""
import re,json
from .evidence import normalize
VERSIONED=re.compile(r'\b(?:ABNT\s+NBR\s+)?(?:ISO(?:/IEC)?\s*\d{4,6}|(?:PORTARIA\s+)?INMETRO\s*(?:N[º°O.]\s*)?\d{1,5}|NR\s*[-–]?\s*\d{1,2})\s*[:/]\s*(?:19|20)\d{2}\b',re.I)
def key(value):
    return re.sub(r'[^a-z0-9]','',normalize(value).replace('portaria','').replace('abnt nbr',''))
def check_reference_versions(data,sources,authorized=''):
    corpus='\n'.join(str(s.get('text','')) for s in sources)+'\n'+authorized
    allowed={key(m.group()) for m in VERSIONED.finditer(corpus)}
    output=json.dumps(data,ensure_ascii=False)
    refs={m.group() for m in VERSIONED.finditer(output)}
    return sorted(r for r in refs if key(r) not in allowed)
def review_generated(data,sources,authorized=''):
    warnings=[]
    refs=check_reference_versions(data,sources,authorized)
    if refs:warnings.append('Referências com edição/ano não localizado nas fontes: '+', '.join(refs)+'. Não utilize sem confirmação.')
    if 'processes' in data and len(data['processes'])<3:warnings.append('Mapa contém menos de três processos distintos. Confirme se o escopo solicitado foi coberto.')
    if 'modules' in data:
        for m in data['modules']:
            if not m['source_ids']:warnings.append('Módulo sem referência localizada: '+m['title'])
    return warnings
