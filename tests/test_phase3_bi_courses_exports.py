"""Comprehensive real-parser verification for Phase 3B (BI, Indexing, Forms, Resilient Courses & 8 Office Artifacts)."""
from __future__ import annotations
from datetime import datetime
from io import BytesIO
from types import SimpleNamespace
from zipfile import ZipFile

import pytest
from docx import Document as Docx
from openpyxl import Workbook, load_workbook
from pptx import Presentation
from pptx.util import Inches
from pypdf import PdfReader
import pypdfium2 as pdfium

from sgi.analytics import calculate, join_and_calculate
from sgi.course_builder import COURSE_NUM_CTX, Outline, Unit, build_course, select_unit_sources
from sgi.documents import course_package, extract_content, validate_office_container
from sgi.form_engine import export_submissions, schema_from_lines, validate_response
from sgi.indexing import extended_index
from sgi.job_export import COURSE_BUNDLE_FORMATS, export_bundle
from sgi.native_exports import bi_dashboard_xlsx, export_desktop, form_doc, plan_5w2h_xlsx


def _make_docx_with_multiple_tables_and_long_para() -> bytes:
    doc = Docx()
    # Long paragraph that stays below MAX_CHARS but triggers normal passage chunking
    doc.add_paragraph("Contexto operacional detalhado. " * 20)
    for t_idx in range(1, 4):
        tbl = doc.add_table(rows=2, cols=2)
        tbl.cell(0, 0).text = f"Cabecalho_{t_idx}"
        tbl.cell(0, 1).text = "Valor"
        tbl.cell(1, 0).text = f"Item_Tabela_{t_idx}"
        tbl.cell(1, 1).text = f"Evidencia_Unica_{t_idx}"
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_pptx_with_notes_and_table() -> bytes:
    prs = Presentation()
    s1 = prs.slides.add_slide(prs.slide_layouts[1])
    s1.shapes.title.text = "Treinamento NR-12 Segurança em Máquinas"
    s1.placeholders[1].text = "Bloqueio e etiquetagem (LOTO)\nDispositivos de intertravamento"
    s1.notes_slide.notes_text_frame.text = "Nota do apresentador slide 1: reforçar procedimento POP-012."

    s2 = prs.slides.add_slide(prs.slide_layouts[5])
    s2.shapes.title.text = "Matriz de Riscos Mecânicos"
    tbl_shape = s2.shapes.add_table(2, 2, Inches(1), Inches(2), Inches(6), Inches(2))
    tbl_shape.table.cell(0, 0).text = "Perigo"
    tbl_shape.table.cell(0, 1).text = "Controle"
    tbl_shape.table.cell(1, 0).text = "Esmagamento"
    tbl_shape.table.cell(1, 1).text = "Cortina de luz categoria 4"
    s2.notes_slide.notes_text_frame.text = "Nota do apresentador slide 2: validar categoria de segurança."

    buf = BytesIO()
    prs.save(buf)
    return buf.getvalue()


def _make_xlsx(headers: list[str], rows: list[list], sheet_name: str = "Dados") -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name
    ws.append(headers)
    for r in rows:
        ws.append(r)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 1. Indexing (.docx multi-table bugfix + .pptx slides & notes)
# ---------------------------------------------------------------------------

def test_indexing_docx_reads_all_tables_even_when_issue_recorded(monkeypatch):
    raw = _make_docx_with_multiple_tables_and_long_para()
    # Force an early non-fatal issue (e.g. a single long passage) to ensure tables 1, 2, 3 are NOT aborted
    from sgi import indexing as idx_mod
    orig_break = idx_mod.break_into_passages

    def fake_break(value, location, max_chars=1150):
        chunks = orig_break(value, location, max_chars)
        return chunks

    monkeypatch.setattr(idx_mod, "break_into_passages", fake_break)
    passages, report = extended_index("manual.docx", raw)
    joined = "\n".join(p["body"] for p in passages)
    locations = {p["location"] for p in passages}
    for t_idx in range(1, 4):
        assert f"| Cabecalho_{t_idx} | Valor |" in joined
        assert f"| Item_Tabela_{t_idx} | Evidencia_Unica_{t_idx} |" in joined
        assert f"tabela {t_idx}" in locations
    assert "| --- | --- |" in joined
    assert report["passages"] == 4


def test_indexing_and_extract_pptx_slides_and_notes():
    raw = _make_pptx_with_notes_and_table()
    validate_office_container("treinamento.pptx", raw)

    passages, report = extended_index("treinamento.pptx", raw)
    assert report["status"] == "indexado"
    locations = {p["location"] for p in passages}
    assert "slide 1" in locations
    assert "slide 1 (notas)" in locations
    assert "slide 2" in locations
    assert "slide 2 (notas)" in locations

    all_text = "\n".join(p["body"] for p in passages)
    assert "Bloqueio e etiquetagem (LOTO)" in all_text
    assert "POP-012" in all_text
    assert "Cortina de luz categoria 4" in all_text
    assert "categoria de segurança" in all_text

    extracted, status = extract_content("treinamento.pptx", raw)
    assert status == "extraído"
    assert "POP-012" in extracted and "Cortina de luz categoria 4" in extracted


# ---------------------------------------------------------------------------
# 2. Analytics: join_and_calculate + MoM % + Target comparison
# ---------------------------------------------------------------------------

def test_analytics_join_and_calculate_by_period_mom_and_target():
    csv_a = (
        "Data;Conformes\n"
        "05/01/2026;40\n"
        "18/01/2026;40\n"
        "10/02/2026;90\n"
        "12/03/2026;96\n"
    ).encode("utf-8")
    xlsx_b = _make_xlsx(
        ["Competencia", "TotalInspecoes"],
        [
            ["2026-01", 100],
            ["2026-02", 100],
            ["2026-03", 100],
            ["2026-04", 120],
        ],
        sheet_name="Base",
    )

    res = join_and_calculate(
        csv_a,
        "conformes.csv",
        xlsx_b,
        "inspecoes.xlsx",
        sheet_b="Base",
        key_col_a="Data",
        key_col_b="Competencia",
        value_col_a="Conformes",
        value_col_b="TotalInspecoes",
        operation="percentual",
        target=90.0,
        higher_is_better=True,
    )
    assert res["matched_keys"] == 3
    assert res["unmatched_b"] == ["2026-04"]
    m1, m2, m3 = res["measurements"]

    assert m1["period"] == "2026-01" and m1["value"] == pytest.approx(80.0)
    assert m1["mom_pct"] is None
    assert m1["target_deviation"] == pytest.approx(-10.0)
    assert m1["target_status"] == "abaixo da meta"

    assert m2["period"] == "2026-02" and m2["value"] == pytest.approx(90.0)
    assert m2["mom_pct"] == pytest.approx(12.5)
    assert m2["target_status"] == "atingida"

    assert m3["period"] == "2026-03" and m3["value"] == pytest.approx(96.0)
    assert m3["mom_pct"] == pytest.approx(6.67, abs=0.01)
    assert m3["target_deviation"] == pytest.approx(6.0)
    assert m3["target_status"] == "atingida"
    assert res["summary"]["latest_target_status"] == "atingida"


def test_analytics_join_and_calculate_by_common_key_lower_is_better():
    csv_a = "Setor;Retrabalhos\nUsinagem;6\nMontagem;2\nPintura;5\n".encode("utf-8")
    csv_b = "Setor;Lotes\nUsinagem;100\nMontagem;100\n".encode("utf-8")

    res = join_and_calculate(
        csv_a, "retrabalho.csv",
        csv_b, "producao.csv",
        key_col_a="Setor", key_col_b="Setor",
        value_col_a="Retrabalhos", value_col_b="Lotes",
        operation="percentual",
        join_mode="key",
        target=3.0,
        higher_is_better=False,
    )
    assert res["unmatched_a"] == ["Pintura"]
    by_key = {m["key"]: m for m in res["measurements"]}
    assert by_key["Montagem"]["value"] == pytest.approx(2.0)
    assert by_key["Montagem"]["target_status"] == "atingida"
    assert by_key["Usinagem"]["value"] == pytest.approx(6.0)
    assert by_key["Usinagem"]["target_status"] == "acima da meta"


# ---------------------------------------------------------------------------
# 3. Form Engine: sections, signature field & consolidated CSV/XLSX export
# ---------------------------------------------------------------------------

def test_form_engine_sections_signatures_and_submissions_export():
    schema = schema_from_lines(
        """
        [Identificação]
        Responsável | text | obrigatório
        Data da Inspeção | date | obrigatório
        [Verificação em Campo]
        Equipamento conforme? | yesno | obrigatório
        Desvio observado | textarea | opcional | | f_3=não
        [Validação]
        Assinatura do Inspetor | signature | obrigatório
        """
    )
    assert schema["sections"] == ["Identificação", "Verificação em Campo", "Validação"]
    assert schema["fields"][-1]["type"] == "signature"

    valid_payload = validate_response(
        schema,
        {
            "f_1": "Maria Souza",
            "f_2": "2026-11-30",
            "f_3": "não",
            "f_4": "Proteção lateral solta",
            "f_5": {"name": "Maria Souza", "role": "Técnica SST", "date": "2026-11-30"},
        },
        lambda doc_id: doc_id,
    )
    assert "Maria Souza" in valid_payload["f_5"] and "Técnica SST" in valid_payload["f_5"]

    with pytest.raises(ValueError, match="obrigatório"):
        validate_response(schema, {"f_1": "Maria", "f_2": "2026-11-30", "f_3": "sim", "f_5": ""}, lambda x: x)

    subs = [
        SimpleNamespace(id=1, created_at=datetime(2026, 11, 30, 10, 0), payload=valid_payload),
        {"id": 2, "created_at": "2026-11-30 14:30:00", "payload": {"f_1": "=SUM(A1:A2)", "f_2": "2026-11-30", "f_3": "sim", "f_4": "", "f_5": "Carlos Lima"}},
    ]
    csv_bytes, csv_mime = export_submissions(schema, subs, fmt="csv")
    assert "text/csv" in csv_mime
    csv_text = csv_bytes.decode("utf-8-sig")
    assert "Identificação — Responsável" in csv_text
    assert "'=SUM(A1:A2)" in csv_text

    xlsx_bytes, xlsx_mime = export_submissions(schema, subs, fmt="xlsx", title="Inspeções")
    assert "spreadsheetml" in xlsx_mime
    wb = load_workbook(BytesIO(xlsx_bytes))
    ws = wb["Inspeções"]
    assert ws.max_row == 3
    assert ws["C2"].value == "Maria Souza"
    assert ws["C3"].value == "'=SUM(A1:A2)"
    assert ws["G2"].value == valid_payload["f_5"]


# ---------------------------------------------------------------------------
# 4. Resilient Course Builder: always staged (< 3h), source filtering, num_ctx, checkpoints
# ---------------------------------------------------------------------------

def _rich_unit_response(src_id: int, topic: str) -> dict:
    return {
        "learning_objectives": [
            f"Compreender os fundamentos de {topic}.",
            f"Aplicar registros verificáveis em {topic}.",
        ],
        "content": (
            f"A unidade sobre {topic} detalha requisitos operacionais, responsabilidades, controle documental e "
            f"rastreabilidade de evidências para suporte às auditorias internas. " * 12
        ),
        "case_study": (
            f"Cenário hipotético: Na linha piloto, um operador identificou divergência em {topic} sem registro formal de revisão."
        ),
        "practical_exercise": (
            f"1. Mapeie os controles críticos de {topic}.\n"
            "2. Defina quais evidências documentais comprovam a execução.\n"
            "3. Preencha a ficha de verificação simulada."
        ),
        "exercise_rubric": "Resposta completa deve indicar responsável, critério verificável e periodicidade.",
        "key_takeaways": [
            f"Todo controle em {topic} requer critério claro e registro auditável.",
            "Desvios devem gerar tratamento formal com verificação de eficácia.",
        ],
        "source_ids": [src_id],
        "questions": [
            {
                "question": (
                    f"Sobre {topic}, qual prática garante rastreabilidade verificável?\n"
                    "A) Registro informal sem data\n"
                    "B) Registro identificado com código, revisão, data e responsável\n"
                    "C) Armazenamento sem controle de versão\n"
                    "D) Aprovação verbal sem evidência"
                ),
                "answer": "B) Registro identificado com código, revisão, data e responsável",
                "rationale": "A identificação formal permite rastrear vigência, autoria e integridade do registro.",
                "source_ids": [src_id],
            },
            {
                "question": f"[Dissertativa] Descreva como tratar uma divergência identificada em {topic}.",
                "answer": "Registrar o desvio, investigar a causa raiz, definir ação corretiva e verificar eficácia.",
                "rationale": "O ciclo estruturado evita recorrência e gera evidência auditável.",
                "source_ids": [src_id],
            },
        ],
    }


def test_course_builder_short_course_staged_source_filter_and_checkpoint_resume():
    sources = [
        {"id": i, "document_id": (i % 5) + 1, "title": f"Doc {i}", "location": f"p.{i}", "text": f"Conteúdo sobre bloqueio eletrico {i}" if i in (2, 7, 14) else f"Texto generico {i}"}
        for i in range(1, 21)
    ]

    # 1) Short course (2h) must STILL use Outline -> Unit_i, filter <= 8 sources and set num_ctx=8192
    seen_calls = []
    seen_source_counts = []
    seen_num_ctx = []
    checkpoints = []

    def failing_call(schema, prompt, srcs, opts, company):
        seen_calls.append(schema.__name__)
        seen_source_counts.append(len(srcs))
        seen_num_ctx.append(opts.get("num_ctx"))
        if schema is Outline:
            return {
                "title": "Capacitação em Bloqueio e Controle Operacional",
                "audience": "Equipe de Manutenção e Operação",
                "objectives": "Capacitar a equipe para aplicar controles operacionais e manter registros verificáveis.",
                "prerequisites": "Integração básica de segurança",
                "topics": ["Bloqueio Eletrico e Energias", "Registros e Evidencias de Campo"],
                "promotional_text": "Programa prático para fortalecimento de controles operacionais e rastreabilidade documental.",
                "uncertainties": ["Confirmar procedimentos locais específicos da planta."],
            }, {"model": "mock-local"}
        if schema is Unit:
            if seen_calls.count("Unit") == 2:
                raise RuntimeError("Falha simulada de conexão na unidade 2")
            return _rich_unit_response(srcs[0]["id"], "Bloqueio Eletrico"), {"model": "mock-local"}
        raise AssertionError(schema)

    with pytest.raises(RuntimeError, match="Falha simulada"):
        build_course("Curso de 2 horas sobre bloqueio eletrico", sources, {}, None, failing_call, on_checkpoint=checkpoints.append)

    assert seen_calls == ["Outline", "Unit", "Unit"]
    assert all(c <= 8 for c in seen_source_counts)
    assert all(ctx == COURSE_NUM_CTX for ctx in seen_num_ctx)
    assert len(checkpoints) == 2  # Outline + Unit 0 saved before Unit 1 failed

    # 2) Resume from last checkpoint: must NOT re-call Outline or Unit 0
    resume_calls = []

    def resume_call(schema, prompt, srcs, opts, company):
        resume_calls.append(schema.__name__)
        assert len(srcs) <= 8
        assert opts.get("num_ctx") == 8192
        return _rich_unit_response(srcs[0]["id"], "Registros e Evidencias"), {"model": "mock-local"}

    draft, meta = build_course(
        "Curso de 2 horas sobre bloqueio eletrico",
        sources,
        {},
        None,
        resume_call,
        checkpoint=checkpoints[-1],
    )
    assert resume_calls == ["Unit"]
    assert meta["resumed_units"] == 1
    assert meta["num_ctx"] == 8192
    assert draft["duration_hours"] == 2.0
    assert len(draft["modules"]) == 2
    assert len(draft["questions"]) == 4


def test_queue_resumes_course_from_checkpoint_after_reopen(tmp_path, monkeypatch):
    import time
    from sgi import consultation
    from sgi.models import ConsultationJob
    from sgi.native_service import Service

    topic_calls = []
    def generate(schema, prompt, sources, opts, company):
        if schema is Outline:
            topic_calls.append('outline')
            return {
                'title': 'Capacitação de registros de inspeção', 'audience': 'Equipe de qualidade',
                'objectives': 'Identificar e aplicar controles de registros verificáveis.',
                'prerequisites': 'Noções de inspeção', 'topics': ['Recebimento', 'Rastreabilidade'],
                'promotional_text': 'Capacitação prática para organização dos registros de inspeção.',
                'uncertainties': [],
            }, {'model': 'local de teste'}
        topic = 'Recebimento' if 'unidade 1 de' in prompt else 'Rastreabilidade'
        topic_calls.append(topic)
        if topic == 'Rastreabilidade' and topic_calls.count(topic) == 1:
            raise ValueError('Conexão interrompida durante a segunda unidade')
        return _rich_unit_response(sources[0]['id'], topic), {'model': 'local de teste'}

    monkeypatch.setenv('SGI_AI_BASE_URL', 'http://127.0.0.1:11434/v1')
    monkeypatch.setenv('SGI_AI_MODEL', 'modelo-de-teste')
    monkeypatch.delenv('SGI_PROVIDERS_JSON', raising=False)
    monkeypatch.setattr(consultation, 'call_model', generate)
    monkeypatch.setattr('sgi.quality_gate.review_generated', lambda *args: [])
    source = tmp_path / 'registro.txt'
    source.write_text('Conferir identificação, data, revisão, lote, responsável e resultado de cada inspeção.', encoding='utf-8')

    def wait(service, company):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            job = service.jobs(company)[0]
            if job['status'] in ('pausado', 'aguardando revisão'):
                return job
            time.sleep(.03)
        pytest.fail('Fila não concluiu nem pausou o trabalho no prazo do teste.')

    service = Service(tmp_path / 'data')
    try:
        company = service.add_company('Oficina de teste')
        document = service.import_file(company, source)
        job_id = service.create_job(company, 'treinamento', 'Prepare um curso de 2 horas sobre inspeções.', [document], ai=True)
        assert wait(service, company)['status'] == 'pausado'
    finally:
        service.close()

    service = Service(tmp_path / 'data')
    try:
        service.resume(company, job_id)
        assert wait(service, company)['status'] == 'aguardando revisão'
        assert topic_calls == ['outline', 'Recebimento', 'Rastreabilidade', 'Rastreabilidade']
        with service.factory() as db:
            job = db.get(ConsultationJob, job_id)
            assert job.results[0]['model']['resumed_units'] == 1
            assert 'course_checkpoints' not in job.options
    finally:
        service.close()


def test_select_unit_sources_prioritizes_relevant_passages():
    sources = [
        {"id": i, "document_id": i, "title": f"Manual {i}", "location": "p.1", "text": "Assunto administrativo geral"}
        for i in range(1, 16)
    ]
    sources[11]["text"] = "Calibração de instrumentos de medição e incerteza laboratorial"
    sources[13]["text"] = "Certificado de calibração rastreável RBC e periodicidade"
    chosen = select_unit_sources(sources, "Calibração de instrumentos", "Curso metrologia", limit=6)
    assert len(chosen) == 6
    chosen_ids = {s["id"] for s in chosen}
    assert 12 in chosen_ids and 14 in chosen_ids


# ---------------------------------------------------------------------------
# 5. All 8 Corporate Course Artifacts + ZIP Bundle (Real Parsers Validation)
# ---------------------------------------------------------------------------

def _sample_course_result():
    src = {"id": 10, "document_id": 1, "title": "POP-001 Controle Documental", "location": "p. 2", "edition": "Rev 3", "sha256": "a" * 64, "text": "Controle de documentos e registros."}
    u1 = _rich_unit_response(10, "Fundamentos do Controle Documental")
    u2 = _rich_unit_response(10, "Auditoria de Registros e Evidências")
    data = {
        "title": "Gestão Documental e Rastreabilidade SGI",
        "audience": "Analistas da Qualidade e Supervisores",
        "objectives": "Padronizar elaboração, revisão, distribuição e auditoria de documentos e registros do SGI.",
        "prerequisites": "Conhecimento básico dos processos internos",
        "duration_hours": 4.0,
        "promotional_text": "Capacite sua equipe com metodologia prática para garantir integridade documental e prontidão em auditorias.",
        "uncertainties": ["Validar codificação interna vigente com o gestor da qualidade."],
        "modules": [
            {
                "title": "Fundamentos do Controle Documental",
                "content": (
                    "Plano de tempo: 120 min (estimativa a validar pelo instrutor).\n\n"
                    "Objetivos da unidade:\n- Identificar requisitos de controle documental.\n\n"
                    + u1["content"]
                    + "\n\nEstudo de caso hipotético:\n" + u1["case_study"]
                    + "\n\nExercício prático:\n" + u1["practical_exercise"]
                    + "\n\nCritérios de correção e gabarito do exercício:\n" + u1["exercise_rubric"]
                    + "\n\nSíntese da unidade:\n- " + "\n- ".join(u1["key_takeaways"])
                ),
                "source_ids": [10],
            },
            {
                "title": "Auditoria de Registros e Evidências",
                "content": (
                    "Plano de tempo: 120 min (estimativa a validar pelo instrutor).\n\n"
                    "Objetivos da unidade:\n- Conduzir verificação de evidências rastreáveis.\n\n"
                    + u2["content"]
                    + "\n\nEstudo de caso hipotético:\n" + u2["case_study"]
                    + "\n\nExercício prático:\n" + u2["practical_exercise"]
                    + "\n\nCritérios de correção e gabarito do exercício:\n" + u2["exercise_rubric"]
                    + "\n\nSíntese da unidade:\n- " + "\n- ".join(u2["key_takeaways"])
                ),
                "source_ids": [10],
            },
        ],
        "questions": u1["questions"] + u2["questions"],
    }
    return {
        "tool": "curso",
        "label": "Desenvolver curso e materiais (IA)",
        "data": data,
        "sources": [src],
        "model": {"provider": "local", "model": "qwen3:4b", "local": True},
        "disclaimer": "Rascunho de apoio; requer revisão profissional.",
    }


def _docx_full_text(raw: bytes) -> str:
    d = Docx(BytesIO(raw))
    chunks = [p.text for p in d.paragraphs]
    for tbl in d.tables:
        for row in tbl.rows:
            chunks.append(" | ".join(c.text for c in row.cells))
    for sec in d.sections:
        chunks.extend(p.text for p in sec.header.paragraphs)
        chunks.extend(p.text for p in sec.footer.paragraphs)
    return "\n".join(chunks)


def _assert_valid_pdf_with_pypdfium2(raw: bytes, min_pages: int = 1) -> str:
    assert raw.startswith(b"%PDF-")
    reader = PdfReader(BytesIO(raw))
    assert len(reader.pages) >= min_pages
    text = "\n".join((p.extract_text() or "") for p in reader.pages)
    # Render page 1 via pypdfium2 to guarantee valid PDF rendering
    pdf = pdfium.PdfDocument(raw)
    try:
        assert len(pdf) >= min_pages
        page = pdf[0]
        try:
            bitmap = page.render(scale=1.0)
            try:
                pil_img = bitmap.to_pil()
                assert pil_img.width > 200 and pil_img.height > 200
            finally:
                bitmap.close()
        finally:
            page.close()
    finally:
        pdf.close()
    return text


def test_all_8_course_artifacts_in_bundle_open_cleanly():
    company = SimpleNamespace(id=1, name="Vesper Indústria Teste")
    course_res = _sample_course_result()
    job = SimpleNamespace(
        id=42,
        status="concluído",
        request_text="Criar curso completo de 4 horas sobre gestão documental",
        steps=["curso"],
        cursor=1,
        results=[course_res],
        options={},
    )

    bundle_bytes = export_bundle(job, company)
    with ZipFile(BytesIO(bundle_bytes)) as z:
        names = set(z.namelist())
        for artifact in COURSE_BUNDLE_FORMATS:
            assert f"01-curso/{artifact}" in names, f"Faltando artefato: {artifact}"

        # 1) plano-de-aula.docx
        plano_txt = _docx_full_text(z.read("01-curso/plano-de-aula.docx"))
        assert "SGI-TRE-PLA" in plano_txt
        assert "Cronograma Minuto a Minuto" in plano_txt
        assert "Rubrica de Avaliação" in plano_txt
        assert "Apêndice Técnico" in plano_txt

        # 2) apostila.docx
        apo_txt = _docx_full_text(z.read("01-curso/apostila.docx"))
        assert "SGI-TRE-APO" in apo_txt
        assert "Sumário do Programa" in apo_txt
        assert "Estudo de Caso Hipotético" in apo_txt
        assert "Apêndice Técnico" in apo_txt

        # 3) apostila.pdf
        apo_pdf_txt = _assert_valid_pdf_with_pypdfium2(z.read("01-curso/apostila.pdf"), min_pages=2)
        assert "Gestão Documental" in apo_pdf_txt
        assert "SGI-TRE-APO" in apo_pdf_txt

        # 4) slides.pptx
        prs = Presentation(BytesIO(z.read("01-curso/slides.pptx")))
        assert len(prs.slides) >= 6  # cover + agenda + 2*(module + activity) + closing
        slide_texts = []
        for s in prs.slides:
            txts = [sh.text_frame.text for sh in s.shapes if getattr(sh, "has_text_frame", False)]
            slide_texts.append("\n".join(txts))
        assert "PROGRAMA DE CAPACITAÇÃO" in slide_texts[0]
        assert "AGENDA DA FORMAÇÃO" in slide_texts[1]
        assert any("▪" in t for t in slide_texts[2:-1])  # synthesized bullets
        assert "Síntese Final e Avaliação" in slide_texts[-1]

        # 5) caderno-exercicios.docx
        exe_txt = _docx_full_text(z.read("01-curso/caderno-exercicios.docx"))
        assert "SGI-TRE-EXE" in exe_txt
        assert "Estudo de Caso Hipotético" in exe_txt
        assert "Registro da Resposta" in exe_txt

        # 6) avaliacao.docx
        ava_txt = _docx_full_text(z.read("01-curso/avaliacao.docx"))
        assert "SGI-TRE-AVA" in ava_txt
        assert "Folha de Rosto do Avaliado" in ava_txt
        assert "Quadro de Pontuação" in ava_txt
        assert "☐  A)" in ava_txt and "☐  B)" in ava_txt and "☐  C)" in ava_txt and "☐  D)" in ava_txt
        assert "Espaço para Resposta Dissertativa" in ava_txt

        # 7) gabarito.docx (1:1 parity with avaliacao)
        gab_txt = _docx_full_text(z.read("01-curso/gabarito.docx"))
        assert "SGI-TRE-GAB" in gab_txt
        assert "Paridade 1:1" in gab_txt
        for q_num in ("Questão 01", "Questão 02", "Questão 03", "Questão 04"):
            assert q_num in ava_txt and q_num in gab_txt
        assert "Justificativa técnica:" in gab_txt

        # 8) divulgacao.pdf
        div_pdf_txt = _assert_valid_pdf_with_pypdfium2(z.read("01-curso/divulgacao.pdf"), min_pages=1)
        assert "PROGRAMA DE CAPACITAÇÃO" in div_pdf_txt
        assert "Conteúdo Programático" in div_pdf_txt


# ---------------------------------------------------------------------------
# 6. Native Exports: plano-5w2h.xlsx, painel-bi.xlsx, formulario-preenchivel.docx
# ---------------------------------------------------------------------------

def test_native_exports_5w2h_bi_dashboard_and_tabular_form():
    company = SimpleNamespace(id=1, name="Vesper Indústria Teste")
    nc_result = {
        "tool": "nc_5w2h",
        "label": "Plano de Ação 5W2H",
        "data": {
            "scope": "Tratativa de não conformidades da auditoria interna",
            "actions": [
                {
                    "code": "AC-01",
                    "nonconformity": "Falta de calibração em paquímetro P-12",
                    "root_cause": "Ausência de alerta automático de vencimento",
                    "what": "Calibrar paquímetro em laboratório RBC e cadastrar alerta",
                    "why": "Garantir confiabilidade metrológica das inspeções",
                    "where": "Laboratório de Metrologia",
                    "when": "2026-12-15",
                    "who": "Eng. Qualidade",
                    "how": "Envio a laboratório acreditado e atualização de planilha mestre",
                    "how_much": 450.0,
                    "status": "em andamento",
                    "efficacy": "Certificado emitido e zero instrumentos vencidos em 60 dias",
                }
            ],
        },
        "sources": [],
        "disclaimer": "Rascunho de apoio.",
    }
    bi_result = {
        "tool": "bi_auto",
        "label": "Estatísticas mensais automáticas",
        "data": {
            "series": [
                {
                    "document_id": 1,
                    "filename": "indicadores.xlsx",
                    "sheet": "Mensal",
                    "sha256": "b" * 64,
                    "column": "Conformidade",
                    "operation": "média",
                    "target": 90.0,
                    "measurements": [
                        {"period": "2026-01", "value": 85.0, "rows": 10},
                        {"period": "2026-02", "value": 91.5, "rows": 12},
                        {"period": "2026-03", "value": 94.0, "rows": 11},
                    ],
                },
                {
                    "document_id": 2,
                    "filename": "producao.csv",
                    "sheet": "",
                    "sha256": "c" * 64,
                    "column": "Volume",
                    "operation": "soma",
                    "measurements": [
                        {"period": "2026-01", "value": 1200.0, "rows": 20},
                        {"period": "2026-02", "value": 1350.0, "rows": 22},
                        {"period": "2026-03", "value": 1410.0, "rows": 21},
                    ],
                },
            ]
        },
        "sources": [],
        "disclaimer": "Rascunho de apoio.",
    }
    form_result = {
        "tool": "formulario",
        "label": "Formulário de Inspeção",
        "data": {
            "title": "Checklist de Liberação de Equipamento",
            "fields": [
                {"key": "f_1", "label": "Equipamento", "type": "text", "required": True, "section": "Identificação"},
                {"key": "f_2", "label": "Proteções íntegras?", "type": "yesno", "required": True, "section": "Segurança"},
                {"key": "f_3", "label": "Assinatura do Operador", "type": "signature", "required": True, "section": "Validação"},
                {"key": "f_4", "label": "Assinatura do Supervisor", "type": "signature", "required": True, "section": "Validação"},
            ],
        },
        "sources": [],
        "disclaimer": "Rascunho de apoio.",
    }

    job = SimpleNamespace(
        id=99,
        status="concluído",
        request_text="Pacote completo BI + 5W2H + Formulário",
        steps=["nc_5w2h", "bi_auto", "formulario"],
        cursor=3,
        results=[nc_result, bi_result, form_result],
        options={},
    )

    desktop_zip = export_desktop(None, job, company)
    with ZipFile(BytesIO(desktop_zip)) as z:
        names = set(z.namelist())
        assert "01-nc_5w2h/plano-5w2h.xlsx" in names
        assert "02-bi_auto/painel-bi.xlsx" in names
        assert "03-formulario/formulario-preenchivel.docx" in names

        # Validate plano-5w2h.xlsx
        wb5 = load_workbook(BytesIO(z.read("01-nc_5w2h/plano-5w2h.xlsx")))
        assert "Plano 5W2H" in wb5.sheetnames and "Linhagem" in wb5.sheetnames
        ws5 = wb5["Plano 5W2H"]
        headers5 = [ws5.cell(4, c).value for c in range(1, 13)]
        assert "O quê (What)" in headers5 and "Quanto (How Much)" in headers5
        assert ws5.cell(5, 1).value == "AC-01"
        assert ws5.cell(5, 10).value == 450.0

        # Validate painel-bi.xlsx
        wbi = load_workbook(BytesIO(z.read("02-bi_auto/painel-bi.xlsx")))
        assert set(wbi.sheetnames) == {"Resumo Executivo", "Séries Mensais", "Linhagem"}
        ws_exec = wbi["Resumo Executivo"]
        assert ws_exec.cell(5, 1).value == "Conformidade (média)"
        assert ws_exec.cell(5, 9).value == "atingida"
        assert len(ws_exec._charts) == 1  # BarChart below KPI table

        ws_ser = wbi["Séries Mensais"]
        assert len(ws_ser._charts) == 2  # Non-overlapping LineCharts
        anchors = [ch.anchor for ch in ws_ser._charts]
        assert len(set(anchors)) == 2  # Distinct anchors

        ws_lin = wbi["Linhagem"]
        assert ws_lin.cell(2, 7).value == "b" * 64
        assert ws_lin.cell(3, 7).value == "c" * 64

        # Validate formulario-preenchivel.docx
        frm_raw = z.read("03-formulario/formulario-preenchivel.docx")
        frm_doc = Docx(BytesIO(frm_raw))
        frm_txt = _docx_full_text(frm_raw)
        assert "SGI-FRM-099" in frm_txt
        assert "Identificação" in frm_txt and "Segurança" in frm_txt
        assert "Assinaturas e Validação" in frm_txt
        assert "Assinatura do Operador" in frm_txt
        assert len(frm_doc.tables) >= 4  # Identification + 2 sections + Signatures
