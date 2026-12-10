"""Aceite do pacote profissional, preservando a exportação técnica."""
import hashlib
import io
import json
from types import SimpleNamespace
from zipfile import ZipFile, ZIP_DEFLATED

from docx import Document
import pytest

from sgi.professional_package import professional_package


def _job():
    return SimpleNamespace(
        id=12,
        request_text="Analise os indicadores e prepare um treinamento com apostila.",
        status="aguardando revisão",
        cursor=2,
        steps=["bi_auto", "curso"],
        results=[
            {"tool": "bi_auto", "label": "Indicadores", "data": {}},
            {"tool": "curso", "label": "Capacitação", "data": {
                "pedagogical_audit": {"depth_status": "insuficiente"}},
                "quality_warnings": ["Faltam fontes do conteúdo"]},
        ],
    )


def _zip():
    f = io.BytesIO()
    with ZipFile(f, "w", ZIP_DEFLATED) as z:
        for name in [
            "resultados.json", "relatorio-geral.docx",
            "01-bi_auto/estatisticas.xlsx", "01-bi_auto/serie-01.xlsx",
            "01-bi_auto/painel-bi.xlsx", "01-bi_auto/relatorio-bi.docx",
            "02-curso/apostila.pdf", "02-curso/apostila.docx",
            "02-curso/slides.pptx", "02-curso/avaliacao.docx",
            "02-curso/gabarito.docx", "02-curso/pacote-interativo-scorm12.zip",
        ]:
            z.writestr(name, b"dummy bytes")
    return f.getvalue()


def test_client_package_hides_intermediates_and_retains_core():
    job = _job()
    raw = professional_package(_zip(), job, SimpleNamespace(name="Empresa Teste"))
    with ZipFile(io.BytesIO(raw)) as z:
        assert z.testzip() is None
        files = z.namelist()
        assert "RESUMO-PARA-REVISAO.docx" in files
        assert "Materiais/01-bi_auto/painel-bi.xlsx" in files
        assert "Materiais/02-curso/apostila.pdf" in files
        assert "Materiais/02-curso/avaliacao.docx" in files
        assert not any("serie-01" in f or "resultados.json" in f or "scorm12" in f for f in files)
        assert not any("relatorio-geral" in f for f in files)
        manifest = json.loads(z.read("MANIFESTO-ARQUIVOS.json"))
        assert manifest["aprovacao_automatica"] is False
        for item in manifest["arquivos"]:
            assert hashlib.sha256(z.read(item["arquivo"])).hexdigest() == item["sha256"]
        report = Document(io.BytesIO(z.read("RESUMO-PARA-REVISAO.docx")))
        txt = "\n".join(p.text for p in report.paragraphs)
        assert "Faltam fontes do conteúdo" in txt
        assert "profundidade pedagógica insuficiente" in txt
        assert "não" in z.read("LEIA-ME.txt").decode().lower() or "NAO" in z.read("LEIA-ME.txt").decode()


def test_does_not_approve_empty_work_or_ship_technical_raw():
    job = _job()
    job.results = [{"tool": "perfil_dados", "label": "Interno", "data": {}}]
    with pytest.raises(ValueError, match="Nenhum material"):
        professional_package(_zip(), job, SimpleNamespace(name="Empresa"))


def test_broken_zip_is_rejected():
    with pytest.raises(Exception):
        professional_package(b"not a zip", _job(), SimpleNamespace(name="Empresa"))
