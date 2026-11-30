"""Local, explicitly requested extended indexing. Bounded, no remote processing."""
from __future__ import annotations
import csv, io, shutil, subprocess, tempfile, os, importlib.util
from pathlib import Path
from pypdf import PdfReader
from docx import Document as Docx
from openpyxl import load_workbook
from pptx import Presentation
from .evidence import break_into_passages

MAX_PAGES=500
MAX_CHUNKS=12000
MAX_CHARS=4_000_000
MAX_ROWS=20000
MAX_OCR_PAGES=30


def tesseract_command():
    root=Path(__file__).resolve().parent.parent
    candidates=[os.environ.get('SGI_TESSERACT'),shutil.which('tesseract'),
                root/'.tools'/'Tesseract-OCR'/'tesseract.exe',
                Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Tesseract-OCR'/'tesseract.exe']
    return next((str(x) for x in candidates if x and Path(x).is_file()),None)

def local_tessdata():
    folder=Path(__file__).resolve().parent.parent/'.tools'/'tessdata'
    if importlib.util.find_spec('tesserocr') and all((folder/(lang+'.traineddata')).is_file() for lang in ('por','eng')):
        return folder
    return None

def ocr_available():
    return bool(local_tessdata() or tesseract_command())

def pdf_renderer_available():
    return bool(shutil.which('pdftoppm') or importlib.util.find_spec('pypdfium2'))

def render_pdf_page(source,n,target):
    if shutil.which('pdftoppm'):
        subprocess.run(['pdftoppm','-f',str(n),'-l',str(n),'-scale-to','2400','-singlefile','-png',str(source),str(target.with_suffix(''))],capture_output=True,timeout=35,check=True)
        return
    import pypdfium2 as pdfium
    doc=pdfium.PdfDocument(str(source))
    try:
        page=doc[n-1]
        try:
            width,height=page.get_size()
            if min(width,height)<=0: raise ValueError('invalid PDF page')
            bitmap=page.render(scale=min(3.0,2400/max(width,height)))
            try: bitmap.to_pil().convert('RGB').save(target)
            finally: bitmap.close()
        finally: page.close()
    finally: doc.close()


def _ocr(path):
    tessdata=local_tessdata()
    if tessdata:
        from PIL import Image
        from tesserocr import PyTessBaseAPI, PSM
        with Image.open(path) as image, PyTessBaseAPI(path=str(tessdata),lang='por+eng',psm=PSM.AUTO) as api:
            api.SetImage(image.convert('RGB'))
            if not api.Recognize(timeout=40000):
                raise ValueError('OCR excedeu limite ou falhou')
            return api.GetUTF8Text()
    if not ocr_available(): raise ValueError('Tesseract não instalado')
    result=subprocess.run([tesseract_command(),str(path),'stdout','-l','por+eng','--psm','3'],capture_output=True,timeout=45,check=False)
    if result.returncode: raise ValueError('OCR falhou; confira instalação e idiomas por/eng')
    return result.stdout.decode('utf-8',errors='replace')


def _extract_pptx_shape_lines(shape) -> list[str]:
    """Recursively extract visible text from PPTX text frames, tables and grouped shapes."""
    lines: list[str] = []
    if getattr(shape, 'has_text_frame', False) and shape.text_frame is not None:
        for paragraph in shape.text_frame.paragraphs:
            text = (paragraph.text or '').strip()
            if text:
                lines.append(text)
    if getattr(shape, 'has_table', False) and shape.table is not None:
        for row in shape.table.rows:
            row_text = ' | '.join((cell.text or '').strip() for cell in row.cells)
            if row_text.strip(' |'):
                lines.append(row_text)
    if hasattr(shape, 'shapes'):
        try:
            for child in shape.shapes:
                lines.extend(_extract_pptx_shape_lines(child))
        except Exception:
            pass
    return lines


def extended_index(filename, raw, use_ocr=False):
    ext=Path(filename).suffix.lower(); items=[]; issues=[]; chars=0; ocr_count=0
    def add(value, location):
        nonlocal chars
        if not value.strip(): return True
        if chars+len(value)>MAX_CHARS or len(items)>=MAX_CHUNKS:
            issues.append('limite de texto/trechos'); return False
        chunks=break_into_passages(value,location)
        if len(chunks)>=360: issues.append('limite por passagem')
        if len(items)+len(chunks)>MAX_CHUNKS:
            issues.append('limite de trechos'); return False
        items.extend(chunks); chars+=len(value); return True
    try:
        if ext=='.pdf':
            reader=PdfReader(io.BytesIO(raw),strict=False)
            if len(reader.pages)>MAX_PAGES: issues.append('limite de páginas')
            with tempfile.TemporaryDirectory() as td:
                source=Path(td)/'source.pdf'; source.write_bytes(raw)
                for n,page in enumerate(reader.pages[:MAX_PAGES],1):
                    try: value=page.extract_text() or ''
                    except Exception: value=''
                    # Pages with sparse text are flagged, including mixed scan/text cases.
                    if len(value.strip())<25:
                        if use_ocr and ocr_count<MAX_OCR_PAGES and pdf_renderer_available() and ocr_available():
                            ocr_count+=1
                            try:
                                target=Path(td)/'page'
                                render_pdf_page(source,n,target.with_suffix('.png'))
                                scanned=_ocr(target.with_suffix('.png'))
                                if scanned.strip(): value=scanned; location=f'página {n} (OCR, conferir)'
                                else: issues.append(f'página {n} sem texto'); location=f'página {n}'
                            except (ValueError,subprocess.SubprocessError,OSError):
                                issues.append(f'OCR falhou na página {n}'); location=f'página {n}'
                        else:
                            issues.append(f'página {n} escassa; OCR pendente'); location=f'página {n}'
                    else: location=f'página {n}'
                    if not add(value,location): break
        elif ext in ('.png','.jpg','.jpeg'):
            if not use_ocr: issues.append('OCR não solicitado')
            else:
                from PIL import Image
                with Image.open(io.BytesIO(raw)) as img:
                    if img.width*img.height>25_000_000: raise ValueError('Imagem excede limite de pixels')
                    img.thumbnail((3200,3200))
                    with tempfile.TemporaryDirectory() as td:
                        p=Path(td)/'image.png'; img.convert('RGB').save(p); value=_ocr(p)
                ocr_count=1; add(value,'imagem (OCR, conferir)')
                if not value.strip(): issues.append('OCR sem texto')
        elif ext=='.docx':
            d=Docx(io.BytesIO(raw))
            limit_hit=False
            for n,p in enumerate(d.paragraphs,1):
                if not add(p.text,f'parágrafo {n}'):
                    limit_hit=True
                    break
            if not limit_hit:
                for n,t in enumerate(d.tables,1):
                    for j,row in enumerate(t.rows,1):
                        if not add(' | '.join(c.text for c in row.cells),f'tabela {n}, linha {j}'):
                            limit_hit=True
                            break
                    if limit_hit: break
            if d.inline_shapes: issues.append('imagens incorporadas não analisadas')
        elif ext=='.pptx':
            prs=Presentation(io.BytesIO(raw))
            if len(prs.slides)>MAX_PAGES: issues.append('limite de slides')
            for n,slide in enumerate(list(prs.slides)[:MAX_PAGES],1):
                slide_lines=[]
                for shape in slide.shapes:
                    slide_lines.extend(_extract_pptx_shape_lines(shape))
                slide_text='\n'.join(line for line in slide_lines if line.strip())
                if slide_text and not add(slide_text,f'slide {n}'):
                    break
                if slide.has_notes_slide and slide.notes_slide and slide.notes_slide.notes_text_frame:
                    notes_text='\n'.join(
                        (p.text or '').strip()
                        for p in slide.notes_slide.notes_text_frame.paragraphs
                        if (p.text or '').strip()
                    )
                    if notes_text and not add(notes_text,f'slide {n} (notas)'):
                        break
        elif ext=='.xlsx':
            wb=load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
            try:
                count=0
                for ws in wb.worksheets:
                    if ws.max_column and ws.max_column>150: issues.append(f'colunas limitadas: {ws.title}')
                    for n,row in enumerate(ws.iter_rows(max_col=min(ws.max_column or 150,150),values_only=True),1):
                        count+=1
                        if count>MAX_ROWS: issues.append('limite de linhas'); break
                        if not add(' | '.join('' if x is None else str(x) for x in row),f'aba {ws.title}, linha {n}'): break
                    if count>MAX_ROWS or len(items)>=MAX_CHUNKS or chars>=MAX_CHARS: break
            finally: wb.close()
        elif ext=='.csv':
            value=raw.decode('utf-8-sig'); sample=value[:8192]
            try: dialect=csv.Sniffer().sniff(sample,delimiters=',;\t')
            except csv.Error: dialect=csv.excel
            for n,row in enumerate(csv.reader(io.StringIO(value),dialect),1):
                if n>MAX_ROWS: issues.append('limite de linhas'); break
                if not add(' | '.join(row),f'registro CSV {n}'): break
        elif ext in ('.txt','.md'):
            value=raw.decode('utf-8-sig')
            for n in range(0,len(value),100000):
                if not add(value[n:n+100000],f'texto, caracteres {n+1}–{min(n+100000,len(value))}'): break
        else: issues.append('formato não suportado')
    except Exception as exc:
        issues.append(f'falha: {type(exc).__name__}')
    if not items: issues.append('nenhum trecho extraído')
    for n,p in enumerate(items,1): p['position']=n
    return items, {'status':'parcial' if issues else 'indexado','issues':list(dict.fromkeys(issues))[:100], 'passages':len(items),'ocr_pages':ocr_count,'characters':chars}
