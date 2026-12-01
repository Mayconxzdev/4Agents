"""Local, explicitly requested extended indexing. Bounded, no remote processing."""
from __future__ import annotations
import base64, io, shutil, subprocess, tempfile, os, importlib.util, re
from pathlib import Path
from urllib.parse import urlparse
import httpx
from pypdf import PdfReader
from docx import Document as Docx
from openpyxl import load_workbook
from pptx import Presentation
from .documents import (
    extract_pdf_page_markdown,
    format_markdown_table,
    iter_markdown_table_chunks,
    parse_csv_rows,
)
from .evidence import break_into_passages

MAX_PAGES=500
MAX_CHUNKS=12000
MAX_CHARS=4_000_000
MAX_ROWS=20000
MAX_OCR_PAGES=30
MAX_VISION_PAGES=10
VISION_TEXT_THRESHOLD=40
DEFAULT_OLLAMA_URL='http://127.0.0.1:11434'
_CLOUD_OLLAMA_TAG=re.compile(r'(^|[:/-])cloud($|[-/])', re.I)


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


def _loopback_ollama_base(base_url: str | None) -> str | None:
    if not base_url:
        return None
    u = urlparse(str(base_url).strip())
    host = (u.hostname or '').lower()
    if u.scheme not in ('http', 'https') or host not in ('127.0.0.1', 'localhost', '::1'):
        return None
    if u.username or u.password or u.query or u.fragment:
        return None
    path = u.path.rstrip('/')
    if path not in ('', '/v1'):
        return None
    port = f':{u.port}' if u.port else ''
    host_fmt = f'[{host}]' if ':' in host else host
    return f'{u.scheme}://{host_fmt}{port}'


def _is_cloud_ollama_tag(model: str | None, tag: dict | None = None) -> bool:
    name = str(model or '')
    if _CLOUD_OLLAMA_TAG.search(name):
        return True
    if isinstance(tag, dict) and (tag.get('remote_host') or tag.get('remote_model')):
        return True
    return False


def _probe_ollama_vision_model(base_url: str, *, client_factory=httpx.Client) -> str | None:
    root = _loopback_ollama_base(base_url)
    if not root:
        return None
    try:
        with client_factory(timeout=httpx.Timeout(2.5, connect=0.8), trust_env=False, follow_redirects=False) as client:
            r = client.get(f'{root}/api/tags')
            r.raise_for_status()
            models = r.json().get('models') or []
            for tag in models:
                name = tag.get('name') or tag.get('model') or ''
                if not name or _is_cloud_ollama_tag(name, tag):
                    continue
                show = client.post(f'{root}/api/show', json={'model': name})
                if show.status_code != 200:
                    continue
                caps = show.json().get('capabilities') or []
                if 'vision' in caps:
                    return name
    except (httpx.HTTPError, ValueError, OSError, KeyError, TypeError):
        return None
    return None


def resolve_local_vision_model(
    data_dir=None,
    vision_model: str | None = None,
    *,
    client_factory=httpx.Client,
) -> tuple[str, str] | None:
    """Resolve an exclusively local loopback Ollama model with 'vision' capability.
    Never returns external/cloud endpoints or remote Ollama tags.
    """
    if os.environ.get('SGI_VISION_OCR', '1').strip() == '0':
        return None
    if vision_model:
        name = str(vision_model).strip()
        if not name or _is_cloud_ollama_tag(name):
            return None
        return DEFAULT_OLLAMA_URL, name

    has_env_providers = bool(
        os.environ.get('SGI_PROVIDERS_JSON')
        or (os.environ.get('SGI_AI_BASE_URL') and os.environ.get('SGI_AI_MODEL'))
    )
    has_file_providers = bool(data_dir is not None and (Path(data_dir) / 'providers.json').is_file())
    if has_env_providers or has_file_providers:
        try:
            from .consultation import configured_providers
            providers = configured_providers(data_dir)
        except ValueError:
            providers = []
        local_ollama = []
        for p in providers:
            if not p.get('local') or p.get('api_style', 'compatible') not in ('ollama', 'compatible'):
                continue
            root = _loopback_ollama_base(p.get('base_url'))
            model = str(p.get('model') or '')
            if not root or not model or _is_cloud_ollama_tag(model):
                continue
            caps = p.get('capabilities') or []
            if 'vision' in caps:
                return root, model
            local_ollama.append((root, model))
        # Check /api/show on local loopback Ollama providers if capabilities metadata wasn't cached.
        for root, model in local_ollama:
            try:
                with client_factory(timeout=httpx.Timeout(2.5, connect=0.8), trust_env=False, follow_redirects=False) as client:
                    show = client.post(f'{root}/api/show', json={'model': model})
                    if show.status_code == 200 and 'vision' in (show.json().get('capabilities') or []):
                        return root, model
            except (httpx.HTTPError, ValueError, OSError, KeyError, TypeError):
                continue
        return None

    detected = _probe_ollama_vision_model(DEFAULT_OLLAMA_URL, client_factory=client_factory)
    if detected:
        return DEFAULT_OLLAMA_URL, detected
    return None


def _vision_describe_image(
    image_bytes: bytes,
    vision_target: tuple[str, str] | None,
    *,
    client_factory=httpx.Client,
) -> str:
    """Call local loopback Ollama /api/chat with base64 image; silent fallback on any failure."""
    if not vision_target or not image_bytes:
        return ''
    base_url, model = vision_target
    root = _loopback_ollama_base(base_url)
    if not root or _is_cloud_ollama_tag(model):
        return ''
    b64 = base64.b64encode(image_bytes).decode('ascii')
    payload = {
        'model': model,
        'messages': [
            {
                'role': 'user',
                'content': (
                    'Transcreva todo texto visível nesta imagem e descreva objetivamente tabelas, '
                    'valores, equipamentos, sinalizações ou registros técnicos para auditoria SGI/SST. '
                    'Não invente informações que não estejam visíveis.'
                ),
                'images': [b64],
            }
        ],
        'stream': False,
        'think': False,
        'options': {'temperature': 0.1, 'num_predict': 900},
    }
    try:
        with client_factory(timeout=httpx.Timeout(20.0, connect=1.5), trust_env=False, follow_redirects=False) as client:
            resp = client.post(f'{root}/api/chat', json=payload)
            resp.raise_for_status()
            data = resp.json()
            text = (data.get('message') or {}).get('content') or ''
            return str(text).strip()
    except (httpx.HTTPError, ValueError, OSError, KeyError, TypeError):
        return ''


def _extract_pptx_shape_lines(shape) -> list[str]:
    """Recursively extract visible text from PPTX text frames, tables and grouped shapes."""
    lines: list[str] = []
    if getattr(shape, 'has_text_frame', False) and shape.text_frame is not None:
        for paragraph in shape.text_frame.paragraphs:
            text = (paragraph.text or '').strip()
            if text:
                lines.append(text)
    if getattr(shape, 'has_table', False) and shape.table is not None:
        md = format_markdown_table([[c.text or '' for c in row.cells] for row in shape.table.rows])
        if md:
            lines.append(md)
    if hasattr(shape, 'shapes'):
        try:
            for child in shape.shapes:
                lines.extend(_extract_pptx_shape_lines(child))
        except Exception:
            pass
    return lines


def extended_index(
    filename,
    raw,
    use_ocr=False,
    *,
    use_vision=None,
    vision_model=None,
    data_dir=None,
    client_factory=httpx.Client,
):
    ext=Path(filename).suffix.lower(); items=[]; issues=[]; chars=0; ocr_count=0; vision_count=0
    vision_allowed = bool(use_vision) if use_vision is not None else bool(use_ocr)
    vision_checked = False
    resolved_vision: tuple[str, str] | None = None

    def get_vision_target() -> tuple[str, str] | None:
        nonlocal vision_checked, resolved_vision
        if not vision_allowed:
            return None
        if not vision_checked:
            vision_checked = True
            resolved_vision = resolve_local_vision_model(
                data_dir=data_dir,
                vision_model=vision_model,
                client_factory=client_factory,
            )
        return resolved_vision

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
                    value=extract_pdf_page_markdown(page)
                    location=f'página {n}'
                    # Pages with sparse text are flagged and optionally recovered via OCR or local vision.
                    if len(value.strip())<VISION_TEXT_THRESHOLD:
                        png_path=Path(td)/f'page_{n}.png'
                        rendered=False
                        if use_ocr and ocr_count<MAX_OCR_PAGES and pdf_renderer_available() and ocr_available():
                            ocr_count+=1
                            try:
                                render_pdf_page(source,n,png_path)
                                rendered=True
                                scanned=_ocr(png_path)
                                if scanned.strip():
                                    value=scanned
                                    location=f'página {n} (OCR, conferir)'
                            except (ValueError,subprocess.SubprocessError,OSError):
                                issues.append(f'OCR falhou na página {n}')
                        if len(value.strip())<VISION_TEXT_THRESHOLD and vision_allowed and vision_count<MAX_VISION_PAGES and pdf_renderer_available():
                            target=get_vision_target()
                            if target is not None:
                                try:
                                    if not rendered:
                                        render_pdf_page(source,n,png_path)
                                        rendered=True
                                    described=_vision_describe_image(png_path.read_bytes(),target,client_factory=client_factory)
                                    if described:
                                        vision_count+=1
                                        value=f'{value.strip()}\n{described}'.strip() if value.strip() else described
                                        location=f'página {n} (visão local, conferir)'
                                except (ValueError,subprocess.SubprocessError,OSError):
                                    pass
                        if not value.strip():
                            if not (use_ocr and ocr_available()) and not get_vision_target():
                                issues.append(f'página {n} escassa; OCR pendente')
                            elif len(value.strip())==0:
                                issues.append(f'página {n} sem texto')
                        elif len(value.strip())<25 and location==f'página {n}':
                            issues.append(f'página {n} escassa; OCR pendente')
                    if not add(value,location): break
        elif ext in ('.png','.jpg','.jpeg'):
            if not use_ocr and use_vision is not True:
                issues.append('OCR não solicitado')
            else:
                from PIL import Image
                with Image.open(io.BytesIO(raw)) as img:
                    if img.width*img.height>25_000_000: raise ValueError('Imagem excede limite de pixels')
                    img.thumbnail((3200,3200))
                    with tempfile.TemporaryDirectory() as td:
                        p=Path(td)/'image.png'; img.convert('RGB').save(p)
                        png_bytes=p.read_bytes()
                        value=''
                        location='imagem (OCR, conferir)'
                        if use_ocr and ocr_available():
                            try:
                                value=_ocr(p)
                                ocr_count=1
                            except (ValueError,subprocess.SubprocessError,OSError):
                                issues.append('OCR falhou na imagem')
                        if len(value.strip())<VISION_TEXT_THRESHOLD and vision_allowed:
                            target=get_vision_target()
                            if target is not None:
                                described=_vision_describe_image(png_bytes,target,client_factory=client_factory)
                                if described:
                                    vision_count=1
                                    value=f'{value.strip()}\n{described}'.strip() if value.strip() else described
                                    location='imagem (visão local, conferir)'
                        if value.strip():
                            add(value,location)
                        else:
                            issues.append('OCR sem texto' if ocr_available() else 'OCR/visão local indisponível')
        elif ext=='.docx':
            d=Docx(io.BytesIO(raw))
            limit_hit=False
            for n,p in enumerate(d.paragraphs,1):
                if not add(p.text,f'parágrafo {n}'):
                    limit_hit=True
                    break
            if not limit_hit:
                for n,t in enumerate(d.tables,1):
                    rows=[[c.text for c in row.cells] for row in t.rows]
                    chunks=iter_markdown_table_chunks(rows)
                    for part,chunk in enumerate(chunks,1):
                        loc=f'tabela {n}' if len(chunks)==1 else f'tabela {n}, parte {part}'
                        if not add(chunk,loc):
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
                    sheet_rows=[]
                    for row in ws.iter_rows(max_col=min(ws.max_column or 150,150),values_only=True):
                        count+=1
                        if count>MAX_ROWS:
                            issues.append('limite de linhas')
                            break
                        sheet_rows.append(list(row))
                    chunks=iter_markdown_table_chunks(sheet_rows)
                    for part,chunk in enumerate(chunks,1):
                        loc=f'aba {ws.title}' if len(chunks)==1 else f'aba {ws.title}, parte {part}'
                        if not add(chunk,loc): break
                    if count>MAX_ROWS or len(items)>=MAX_CHUNKS or chars>=MAX_CHARS: break
            finally: wb.close()
        elif ext=='.csv':
            rows=parse_csv_rows(raw)[:MAX_ROWS]
            if len(rows)==MAX_ROWS:
                issues.append('limite de linhas')
            chunks=iter_markdown_table_chunks(rows)
            for part,chunk in enumerate(chunks,1):
                loc='tabela CSV' if len(chunks)==1 else f'tabela CSV, parte {part}'
                if not add(chunk,loc): break
        elif ext in ('.txt','.md'):
            value=raw.decode('utf-8-sig')
            for n in range(0,len(value),100000):
                if not add(value[n:n+100000],f'texto, caracteres {n+1}–{min(n+100000,len(value))}'): break
        else: issues.append('formato não suportado')
    except Exception as exc:
        issues.append(f'falha: {type(exc).__name__}')
    if not items: issues.append('nenhum trecho extraído')
    for n,p in enumerate(items,1): p['position']=n
    return items, {'status':'parcial' if issues else 'indexado','issues':list(dict.fromkeys(issues))[:100], 'passages':len(items),'ocr_pages':ocr_count,'vision_pages':vision_count,'characters':chars}
