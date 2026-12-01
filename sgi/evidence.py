"""Extração de passagens local com origem verificável, sem IA/serviço externo.

Trechos não são prova de atendimento a norma: são candidatos para revisão.
"""
from __future__ import annotations
import re
import unicodedata
from io import BytesIO
from pathlib import Path
from pypdf import PdfReader
from docx import Document as Docx
from openpyxl import load_workbook
from sqlalchemy import select

MAX_PASSAGES = 360
MAX_PAGE_TEXT = 14000


def normalize(text: str) -> str:
    normalized = unicodedata.normalize('NFKD', text or '')
    return ''.join(c for c in normalized if not unicodedata.combining(c)).casefold()


def break_into_passages(text: str, location: str, max_chars: int = 1150):
    # Repartição por tamanho preserva um pequeno contexto na fronteira.
    clean = re.sub(r'[\t\u0000]+', ' ', text).strip()
    if not clean:
        return []
    items=[]
    pos=0
    while pos < len(clean):
        chunk=clean[pos:pos + max_chars]
        if pos + max_chars < len(clean) and len(chunk)>300:
            cut=max(chunk.rfind('\n',400),chunk.rfind('. ',400))
            if cut>=400:chunk=chunk[:cut+1]
        if not chunk.strip():break
        items.append({'location': location, 'body': chunk.strip(), 'position': len(items) + 1})
        if len(items)>=MAX_PASSAGES:break
        new_pos=pos+len(chunk)
        if new_pos<=pos:break
        pos=max(pos+1,new_pos-100) if new_pos<len(clean) else len(clean)
    return items


def extract_passages(filename: str, content: bytes) -> tuple[list[dict], str]:
    ext=Path(filename).suffix.lower()
    entries=[]
    truncated=False
    try:
        if ext=='.pdf':
            reader=PdfReader(BytesIO(content), strict=False)
            for index,page in enumerate(reader.pages[:60],1):
                value=page.extract_text() or ''
                truncated |= len(value)>MAX_PAGE_TEXT or not bool(value.strip())
                entries.extend(break_into_passages(value[:MAX_PAGE_TEXT],f'página {index}'))
                if len(entries)>=MAX_PASSAGES:break
            status=('parcial: somente 60 páginas iniciais' if len(reader.pages)>60 else 'indexado por página') if entries else 'PDF sem texto: OCR necessário'
        elif ext=='.docx':
            doc=Docx(BytesIO(content))
            truncated |= len(doc.paragraphs)>2500 or len(doc.tables)>70 or any(len(t.rows)>500 for t in doc.tables[:70])
            for i,p in enumerate(doc.paragraphs[:2500],1):
                if p.text.strip():entries.extend(break_into_passages(p.text,f'parágrafo {i}'))
                if len(entries)>=MAX_PASSAGES:break
            for i,t in enumerate(doc.tables[:70],1):
                if len(entries)>=MAX_PASSAGES:break
                for j,row in enumerate(t.rows[:500],1):
                    entries.extend(break_into_passages(' | '.join(c.text for c in row.cells),f'tabela {i}, linha {j}'))
                    if len(entries)>=MAX_PASSAGES:break
            status='indexado por parágrafo/tabela' if entries else 'documento sem texto'
        elif ext=='.xlsx':
            wb=load_workbook(BytesIO(content),read_only=True,data_only=True)
            try:
                truncated |= len(wb.worksheets)>12 or any((ws.max_row or 0)>1200 or (ws.max_column or 0)>40 for ws in wb.worksheets[:12])
                for ws in wb.worksheets[:12]:
                    for index,row in enumerate(ws.iter_rows(max_row=1200,max_col=40,values_only=True),1):
                        value=' | '.join('' if v is None else str(v) for v in row)
                        if value.strip(' |'):entries.extend(break_into_passages(value,f'aba {ws.title}, linha {index}'))
                        if len(entries)>=MAX_PASSAGES:break
                    if len(entries)>=MAX_PASSAGES:break
            finally:wb.close()
            status='indexado por planilha/linha' if entries else 'planilha sem valores disponíveis'
        elif ext=='.csv':
            decoded=content.decode('utf-8-sig',errors='replace')
            truncated |= len(decoded)>200000
            txt=decoded[:200000]
            rows=txt.splitlines()
            for idx,line in enumerate(rows[:MAX_PASSAGES],1):
                entries.extend(break_into_passages(line[:MAX_PAGE_TEXT],f'linha {idx}'))
            status=('parcial: somente 360 linhas' if len(rows)>MAX_PASSAGES else 'indexado por linha') if entries else 'sem conteúdo de texto'
        elif ext in ('.txt','.md'):
            decoded=content.decode('utf-8-sig',errors='replace')
            truncated |= len(decoded)>200000
            txt=decoded[:200000]
            entries=break_into_passages(txt,'texto')
            status='indexado' if entries else 'sem conteúdo de texto'
        else:
            status='imagem sem OCR: não indexada' if ext in ('.png','.jpg','.jpeg') else 'formato não indexável'
    except Exception as error:
        return [], f'falha de indexação: {type(error).__name__}'
    # Evita centenas de milhares de linhas e textos muito grandes num único arquivo.
    if len(entries)>=MAX_PASSAGES or truncated:
        status='parcial: limite de extração'
    return entries[:MAX_PASSAGES],status


def search_passages(db, company_id: int, query: str, limit: int=35, *, scope_id=None):
    from .models import Document, DocumentPassage
    words=[w for w in re.findall(r'[^\W_]+',normalize(query),flags=re.UNICODE) if len(w)>=2][:8]
    if not words:return []
    # Consulta limitada à empresa e à revisão atual, inclusive nas buscas por páginas antigas.
    rows=db.execute(select(DocumentPassage,Document).join(Document,DocumentPassage.document_id==Document.id)
      .where(DocumentPassage.company_id==company_id,Document.company_id==company_id,
             Document.scope_id == scope_id, Document.is_current.is_(True)).order_by(Document.id.desc(),DocumentPassage.id).execution_options(yield_per=500))
    matches=[]
    for p,doc in rows:
        normalized=normalize(p.body)
        if all(w in normalized for w in words):
            center=normalized.find(words[0]); start=max(0,center-110)
            # normalização não preserva offsets com acentos combinados; só é usado para o destaque aproximado.
            snippet=p.body[start:start+620]
            matches.append({'document_id':doc.id, 'passage_id':p.id, 'title':doc.title,
                            'location':p.location, 'snippet':snippet, 'sha256':doc.sha256,
                            'edition':doc.edition,'confidentiality':doc.confidentiality})
            if len(matches)>=limit:break
    return matches
