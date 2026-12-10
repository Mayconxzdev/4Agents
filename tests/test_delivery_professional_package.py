"""Entrega profissional reduzida, sem perder o pacote técnico de auditoria."""
from io import BytesIO
from types import SimpleNamespace
from zipfile import ZipFile, ZIP_DEFLATED

from docx import Document

from sgi.native_exports import professional_delivery_package


def make_sample_zip():
    bio = BytesIO()
    with ZipFile(bio, "w", ZIP_DEFLATED) as z:
        for name in (
            "LEIA-ME.txt", "relatorio-geral.docx", "resultados.json", "rastreabilidade.json",
            "01-diagnostico/relatorio.docx", "02-nrs/relatorio.docx",
            "02-nrs/matriz-nrs.xlsx", "03-bi_auto/relatorio.docx",
            "03-bi_auto/painel-bi.xlsx", "03-bi_auto/serie-01.xlsx",
            "04-curso/apostila.docx", "04-curso/slides.pptx",
            "04-curso/avaliacao.docx", "04-curso/gabarito.docx",
            "04-curso/pacote-interativo-scorm12.zip",
            "04-curso/kit-divulgacao-multicanal.docx",
            "05-perfil_dados/relatorio.docx",
        ):
            z.writestr(name, b"arquivo de teste")
    return bio.getvalue()


def make_job():
    return SimpleNamespace(
        id=123, status="aguardando revisão",
        request_text="Realizar auditoria, verificar NR e preparar curso.",
        options={"goal_met": True},
        results=[
            {"tool": "curso", "missing_questions": [{"key": "course_audience"}],
             "quality_warnings": [],
             "pedagogical_audit": {"depth_status": "insuficiente"}},
        ],
    )


def test_professional_package_retains_useful_files_and_excludes_technical_noise():
    data = professional_delivery_package(make_sample_zip(), make_job(), SimpleNamespace(name="Empresa Teste"))
    with ZipFile(BytesIO(data)) as z:
        names = set(z.namelist())
        assert "00-RESUMO-PARA-REVISAO.docx" in names
        assert "01-diagnostico/relatorio.docx" in names
        assert "02-nrs/matriz-nrs.xlsx" in names
        assert "03-bi_auto/painel-bi.xlsx" in names
        assert "04-curso/apostila.docx" in names
        assert "04-curso/slides.pptx" in names
        assert "04-curso/avaliacao.docx" in names
        assert "04-curso/gabarito.docx" in names
        assert "02-nrs/relatorio.docx" not in names
        assert "03-bi_auto/serie-01.xlsx" not in names
        assert "05-perfil_dados/relatorio.docx" not in names
        assert not any(n.endswith(".json") or n.endswith(".zip") for n in names)
        doc = Document(BytesIO(z.read("00-RESUMO-PARA-REVISAO.docx")))
        rendered = "\n".join(p.text for p in doc.paragraphs)
        assert "Empresa Teste" in rendered
        assert "não" in rendered.lower()
        assert "Capacitação: profundidade pedagógica insuficiente" in rendered
        assert "course_audience" in rendered


def test_professional_package_does_not_mutate_the_original_technical_package():
    original = make_sample_zip()
    professional_delivery_package(original, make_job(), SimpleNamespace(name="Empresa Teste"))
    with ZipFile(BytesIO(original)) as z:
        assert "resultados.json" in z.namelist()
        assert "04-curso/pacote-interativo-scorm12.zip" in z.namelist()
