from pathlib import Path
import httpx
from sgi.semantic import rerank
from sgi.indexing import render_pdf_page
from reportlab.pdfgen import canvas
from PIL import Image

def test_semantic_local_and_fallback():
    docs=[{'text':'vendas'},{'text':'inspecao'}]
    def handler(request):
        assert request.url.host=='127.0.0.1'
        if request.url.path=='/api/tags':
            return httpx.Response(200,json={'models':[{'name':'modelo-local'}]})
        assert request.url.path=='/api/embed'
        return httpx.Response(200,json={'embeddings':[[1.,0.],[0.,1.],[1.,0.]]})
    def client(**kwargs):
        return httpx.Client(transport=httpx.MockTransport(handler),**kwargs)
    ranked,used=rerank('seguranca',docs,'modelo-local',client_factory=client)
    assert used and ranked==docs[::-1]
    def bad(request):return httpx.Response(503)
    def unavailable(**kwargs):
        return httpx.Client(transport=httpx.MockTransport(bad),**kwargs)
    assert rerank('seguranca',docs,'modelo-local',client_factory=unavailable)==(docs,False)

def test_pdfium_render_without_poppler(tmp_path,monkeypatch):
    import sgi.indexing as index
    monkeypatch.setattr(index.shutil,'which',lambda x:None)
    source=tmp_path/'source.pdf'
    c=canvas.Canvas(str(source));c.drawString(50,700,'Portal SGI');c.save()
    target=tmp_path/'render.png';render_pdf_page(source,1,target)
    with Image.open(target) as img:assert img.width>100 and img.height>100 and max(img.size)<=2400

def test_desktop_single_instance(tmp_path):
    from desktop_main import instance_lock
    with instance_lock(tmp_path) as first:
        assert first
        with instance_lock(tmp_path) as second:assert not second
    with instance_lock(tmp_path) as again:assert again
