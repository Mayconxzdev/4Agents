"""Missão 20A — Autoria educacional.

Valida composição de cursos a partir de documentos, branding pedagógico,
grafo de aprendizagem, cobertura pedagógica, guia do instrutor, roteiro de
narração, legendas/transcrição, áudio WAV, pacote SCORM 1.2 e artefatos
completos (XLSX/DOCX/ZIP).
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from sgi.course_builder import (
    compose_course_from_documents,
    hours_requested,
    unit_count_for_hours,
)
from sgi.course_pedagogy import (
    resolve_course_branding,
    classify_bloom_level,
    build_learning_graph,
    evaluate_pedagogical_coverage,
    build_instructor_guide_and_support,
    build_narration_script,
)
from sgi.course_exports import (
    course_schedule_xlsx,
    instructor_guide_docx,
    support_guide_docx,
    promotional_kit_docx,
    build_full_course_artifacts,
)
from sgi.course_multimedia import (
    generate_subtitles_and_transcript,
    synthesize_wav_segment,
    build_scorm12_package,
)


_COMPANY = SimpleNamespace(name='Acme Indústria Ltda')


# ---------------------------------------------------------------------------
# Composição de curso
# ---------------------------------------------------------------------------

def test_hours_requested():
    assert hours_requested('curso de 8 horas') == 8.0
    assert hours_requested('capacitação de 16h') == 16.0
    assert hours_requested('treinamento de duas horas com apostila') == 2.0
    assert hours_requested('curso de oito horas para operadores') == 8.0
    assert hours_requested('treinamento de meia hora') == 0.5
    assert hours_requested('treinamento rápido') is None


def test_unit_count_for_hours():
    assert unit_count_for_hours(8.0) >= 1
    assert unit_count_for_hours(0.5) >= 1


def test_compose_course_from_documents_requires_authorized_material(tmp_path):
    # Nenhum material didático estruturado na pasta → deve levantar CourseMaterialError
    from sgi.course_builder import CourseMaterialError
    with pytest.raises(CourseMaterialError):
        compose_course_from_documents(
            prompt='curso de 4 horas sobre NR-12 para operadores',
            docs=[],
            folder=tmp_path,
        )


# ---------------------------------------------------------------------------
# Pedagogia
# ---------------------------------------------------------------------------

def test_resolve_course_branding():
    palette = resolve_course_branding(_COMPANY, 'operacional')
    assert 'primary_rgb' in palette
    assert 'accent_rgb' in palette
    assert 'bg_light_rgb' in palette


def test_classify_bloom_level():
    assert classify_bloom_level('definir o conceito de risco') in ('Lembrar', 'Entender')
    assert classify_bloom_level('aplicar o procedimento de bloqueio') in ('Aplicar', 'Analisar')
    assert classify_bloom_level('avaliar a eficácia da ação corretiva') in ('Avaliar', 'Criar')


def test_build_learning_graph():
    course = {
        'title': 'Curso Teste',
        'units': [
            {'title': 'Módulo 1', 'bloom_level': 'Aplicar', 'minutes': 120},
            {'title': 'Módulo 2', 'bloom_level': 'Analisar', 'minutes': 120},
        ],
        'prerequisites': ['NR-10'],
        'objectives': ['Operar com segurança'],
    }
    graph = build_learning_graph(course, sources=[])
    assert graph is not None


def test_evaluate_pedagogical_coverage():
    course_data = {
        'title': 'Curso Teste',
        'duration_hours': 4.0,
        'modules': [
            {'title': 'M1', 'minutes': 120, 'has_practice': True, 'has_rubric': True, 'source_ids': [1], 'word_count': 300, 'content': 'teoria da unidade 1'},
            {'title': 'M2', 'minutes': 120, 'has_case': True, 'source_ids': [2], 'word_count': 300, 'content': 'teoria da unidade 2'},
        ],
        'questions': [
            {'question': 'O que é NR-12?', 'source_ids': [1]},
        ],
    }
    coverage = evaluate_pedagogical_coverage(course_data, sources=[], learning_graph=None)
    assert 'coverage' in coverage or 'score' in coverage or 'units' in coverage or 'module_count' in coverage


def test_build_instructor_guide_and_support():
    course_data = {
        'title': 'Curso Teste',
        'duration_hours': 2.0,
        'audience': 'operacional',
        'modules': [
            {'title': 'M1', 'content': 'teoria da unidade 1 com pontos chave para praticar.', 'minutes': 60},
        ],
    }
    lg = build_learning_graph(course_data, sources=[])
    guide = build_instructor_guide_and_support(course_data, lg, _COMPANY)
    assert guide is not None


def test_build_narration_script():
    course_data = {
        'title': 'Curso Teste',
        'duration_hours': 2.0,
        'audience': 'operacional',
        'modules': [{'title': 'M1', 'minutes': 60}],
    }
    script = build_narration_script(course_data, _COMPANY)
    assert isinstance(script, list)


# ---------------------------------------------------------------------------
# Exports educacionais
# ---------------------------------------------------------------------------

def test_course_schedule_xlsx():
    course_data = {
        'title': 'Curso Teste',
        'duration_hours': 4.0,
        'modules': [{'title': 'M1', 'minutes': 120}],
    }
    lg = build_learning_graph(course_data, sources=[])
    audit = evaluate_pedagogical_coverage(course_data, sources=[], learning_graph=lg)
    xlsx = course_schedule_xlsx(course_data, _COMPANY, learning_graph=lg, pedagogical_audit=audit)
    assert xlsx[:2] == b'PK'


def test_instructor_guide_docx():
    course_data = {
        'title': 'Curso Teste',
        'duration_hours': 2.0,
        'audience': 'operacional',
        'modules': [{'title': 'M1', 'minutes': 60}],
    }
    lg = build_learning_graph(course_data, sources=[])
    docx = instructor_guide_docx(course_data, _COMPANY, learning_graph=lg)
    assert docx[:2] == b'PK'


def test_support_guide_docx():
    course_data = {
        'title': 'Curso Teste',
        'duration_hours': 2.0,
        'audience': 'operacional',
        'modules': [{'title': 'M1', 'minutes': 60}],
    }
    docx = support_guide_docx(course_data, _COMPANY)
    assert docx[:2] == b'PK'


def test_promotional_kit_docx():
    course_data = {
        'title': 'Curso Teste',
        'duration_hours': 2.0,
        'audience': 'operacional',
        'modules': [{'title': 'M1', 'minutes': 60}],
    }
    docx = promotional_kit_docx(course_data, _COMPANY)
    assert docx[:2] == b'PK'


def test_build_full_course_artifacts():
    class SimpleCourse:
        def __init__(self):
            self.title = 'Curso Teste'
            self.duration_hours = 4.0
            self.audience = 'operacional'
            self.modules = [{'title': 'M1', 'minutes': 120}]
            self.questions = []
            self.objectives = 'Operar com segurança'
            self.prerequisites = ''
            self.promotional_text = ''
            self.references = ''
            self._extra = None

    course_data = SimpleCourse()
    artifacts, meta = build_full_course_artifacts(course_data, _COMPANY, allow_tts=False)
    assert isinstance(artifacts, dict)
    assert len(artifacts) >= 1
    assert 'apostila.pdf' in artifacts and 'slides.pptx' in artifacts
    assert not any(name.endswith(('.mp4', '.srt', '.vtt')) for name in artifacts)
    assert 'video-status.txt' not in artifacts
    assert meta['video']['available'] is False


# ---------------------------------------------------------------------------
# Multimídia (legendas, áudio, SCORM)
# ---------------------------------------------------------------------------

def test_generate_subtitles_and_transcript():
    segments = [
        {'start_sec': 0.0, 'end_sec': 5.0, 'duration_sec': 5.0, 'spoken_text': 'Bem-vindo ao treinamento NR-12.', 'visual_description': 'Slide de abertura', 'slide_title': 'Abertura'},
        {'start_sec': 5.0, 'end_sec': 10.0, 'duration_sec': 5.0, 'spoken_text': 'Vamos falar sobre proteção de máquinas.', 'visual_description': 'Máquina com proteção', 'slide_title': 'Máquinas'},
    ]
    result = generate_subtitles_and_transcript(segments, 'Curso NR-12')
    assert '-->' in result['srt']
    assert '-->' in result['vtt']
    assert 'Bem-vindo' in result['transcript_txt']


def test_synthesize_wav_segment():
    path = Path('.sgi_test_data') / 'test_segment.wav'
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        dur, engine = synthesize_wav_segment('Teste de áudio', path, min_duration_sec=3.0, allow_tts=False)
        assert dur > 0
        assert engine == 'silent_timed_wav'
        assert path.exists()
        assert path.read_bytes()[:4] == b'RIFF'
    finally:
        if path.exists():
            path.unlink()


def test_build_scorm12_package():
    course_data = {
        'title': 'Curso Teste',
        'audience': 'operacional',
        'duration_hours': 1.0,
        'objectives': 'Operar com segurança',
        'modules': [{'title': 'M1', 'minutes': 60}],
        'questions': [],
    }
    lg = build_learning_graph(course_data, sources=[])
    narration = build_narration_script(course_data, _COMPANY)
    palette = resolve_course_branding(_COMPANY, 'operacional')
    zip_bytes = build_scorm12_package(course_data, lg, narration, 'Acme Indústria Ltda', palette)
    assert zip_bytes[:2] == b'PK'


def test_requested_hours_in_words_does_not_complete_course_with_insufficient_sources(tmp_path):
    """A UI não pode aprovar um curso de 30 min como um curso solicitado de 2h."""
    import time
    from sgi.native_service import Service
    from sgi.goals import ExecutionProfile

    svc = Service(tmp_path / "dados")
    try:
        cid = svc.add_company(
            "Empresa Didática Fictícia", sector="Montagem industrial",
            description="Bancadas de montagem e prensa de peças",
        )
        pop = tmp_path / "procedimento.md"
        pop.write_text(
            "# Montagem industrial\n"
            "Conferir proteção da máquina e o checklist antes da montagem.\n"
            "Registrar lote, inspeção e eventual não conformidade.\n"
            "Documentar falhas e não liberar peças até uma nova verificação.\n",
            encoding="utf-8",
        )
        docid = svc.import_file(cid, pop, execution_profile=ExecutionProfile.SYMBOLIC)
        jid = svc.create_job(
            cid, "treinamento",
            "Crie um treinamento de duas horas sobre montagem industrial com apostila, "
            "slides, exercícios, avaliação e gabarito revisáveis.",
            [docid], research=False, execution_profile=ExecutionProfile.SYMBOLIC,
        )
        deadline = time.monotonic() + 40.0
        job = None
        while time.monotonic() < deadline:
            job = next(j for j in svc.jobs(cid) if j["id"] == jid)
            if job["status"] in ("aguardando revisão", "pausado", "cancelado"):
                break
            time.sleep(0.15)
        assert job and job["status"] == "aguardando revisão"
        course = next(r for r in job["results"] if r["tool"] == "curso")
        assert course["data"]["duration_hours"] < 2.0
        assert any(q["key"] == "course_extra_sources" for q in job.get("missing_questions", []))
        assert job["goal_met"] is False
        assert any("incompleto" in n.lower() for n in job.get("planning_notes", []))
    finally:
        svc.close()
