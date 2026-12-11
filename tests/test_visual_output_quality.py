from __future__ import annotations

from io import BytesIO
from types import SimpleNamespace

from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from sgi import data_visuals
from sgi.course_pedagogy import resolve_course_branding
from sgi.course_visuals import (
    _fit_text_to_width,
    _load_font as _course_font,
    render_learning_graph_png,
    render_learning_graph_pages,
    render_course_flyer_png,
    render_workload_chart_png,
)
from sgi.documents import course_package


def _single_period_dashboard() -> Image.Image:
    png = data_visuals.render_bi_dashboard_png(
        [{"period": "2026-11", "value": 408.0, "mom_pct": None}],
        title="Indicador de produção",
        company_name="Empresa de teste",
    )
    return Image.open(BytesIO(png)).convert("RGB")


def test_single_period_dashboard_describes_unavailable_trend_and_target():
    image = _single_period_dashboard()
    expected_text = (
        "Período único; tendência e variação MoM não calculáveis; "
        "meta não definida."
    )
    expected = Image.new("RGB", (1296, 22), data_visuals.PRIMARY)
    ImageDraw.Draw(expected).text(
        (0, 0),
        expected_text,
        fill=data_visuals.PRIMARY_LIGHT,
        font=data_visuals._load_font(13),
    )

    actual = image.crop((24, 44, 1320, 66))
    assert actual.tobytes() == expected.tobytes()


def test_single_period_dashboard_uses_distinct_axis_labels():
    image = _single_period_dashboard()
    top, bottom = 220, 660
    crops = []
    for index in range(5):
        y = bottom - int((index / 4) * (bottom - top))
        crops.append(image.crop((16, y - 8, 84, y + 9)).tobytes())

    assert len(set(crops)) == 5


def test_small_values_keep_distinct_axis_precision():
    png = data_visuals.render_bi_dashboard_png(
        [
            {"period": "2026-01", "value": 0.001},
            {"period": "2026-02", "value": 0.002},
        ],
        title="Taxa pequena",
    )
    image = Image.open(BytesIO(png)).convert("RGB")
    top, bottom = 220, 660
    crops = []
    for index in range(5):
        y = bottom - int((index / 4) * (bottom - top))
        crops.append(image.crop((16, y - 8, 84, y + 9)).tobytes())

    assert len(set(crops)) == 5


def test_categorical_dashboard_is_not_presented_as_a_time_trend():
    measurements = [
        {"period": "Montagem", "key": "Montagem", "value": 2.0, "target_status": "atingida"},
        {"period": "Usinagem", "key": "Usinagem", "value": 6.0, "target_status": "acima da meta"},
    ]
    png = data_visuals.render_bi_dashboard_png(
        measurements,
        title="Desvio por setor",
        unit="%",
        target=3.0,
        higher_is_better=False,
        join_mode="key",
    )
    image = Image.open(BytesIO(png)).convert("RGB")
    expected_text = "Comparação por categoria; evolução temporal não aplicável; meta definida."
    expected = Image.new("RGB", (1296, 22), data_visuals.PRIMARY)
    ImageDraw.Draw(expected).text(
        (0, 0), expected_text, fill=data_visuals.PRIMARY_LIGHT,
        font=data_visuals._load_font(13),
    )

    assert image.crop((24, 44, 1320, 66)).tobytes() == expected.tobytes()
    assert image.getpixel((650, 410)) != data_visuals.BLUE_LINE


def test_learning_graph_keeps_complete_title_when_it_fits():
    palette = resolve_course_branding(
        {"name": "Empresa de teste", "sector": "indústria"}, "operacional"
    )
    title = (
        "[Rascunho] Capacitação Técnica — Procedimento de montagem "
        "e inspeção — Fundamentos"
    )
    png = render_learning_graph_png({}, title, "Empresa de teste", palette)
    actual = Image.open(BytesIO(png)).convert("RGB").crop((38, 44, 1400, 80))
    expected = Image.new("RGB", actual.size, palette["primary_dark_rgb"])
    ImageDraw.Draw(expected).text(
        (0, 0), title, fill=(255, 255, 255), font=_course_font(26, bold=True)
    )

    assert len(title) > 78
    assert ImageDraw.Draw(expected).textbbox(
        (0, 0), title, font=_course_font(26, bold=True)
    )[2] < actual.width
    assert actual.tobytes() == expected.tobytes()


def test_workload_chart_uses_distinct_colors_for_each_category():
    palette = resolve_course_branding(
        {"name": "Empresa de teste", "sector": "indústria"}, "operacional"
    )
    palette["accent_rgb"] = (217, 119, 6)
    png = render_workload_chart_png(
        {
            "title": "Treinamento operacional",
            "duration_hours": 1.0,
            "modules": [{"title": "Módulo 1", "content": "Conteúdo da unidade."}],
        },
        "Empresa de teste",
        palette,
    )
    image = Image.open(BytesIO(png)).convert("RGB")
    y = 172
    chart_x = 390
    theory_end = chart_x + 432
    practice_end = theory_end + 202
    colors = {
        image.getpixel((chart_x + 100, y)),
        image.getpixel((theory_end + 100, y)),
        image.getpixel((practice_end + 40, y)),
    }

    assert colors == {palette["primary_rgb"]}


def test_learning_graph_pages_cover_all_modules_and_report_page_range():
    count = 16
    graph = {
        "prerequisites": ["Conhecer a rotina da área"],
        "modules": [
            {"order": index, "label": f"Unidade {index:02d}", "minutes": 30,
             "bloom_level": "Aplicar", "has_case": True, "has_practice": True}
            for index in range(1, count + 1)
        ],
        "traceability_matrix": [
            {"module_order": index, "objective": f"Executar a etapa {index:02d}",
             "question_indices": [index], "covered": True, "bloom_level": "Aplicar"}
            for index in range(1, count + 1)
        ],
        "nodes": [{"kind": "assessment"} for _ in range(24)],
    }
    pages = render_learning_graph_pages(
        graph, "Plano de capacitação", "Empresa de teste",
        resolve_course_branding({"name": "Empresa de teste"}, "operacional"),
    )

    assert len(pages) == 2
    first = Image.open(BytesIO(pages[0])).convert("RGB")
    second = Image.open(BytesIO(pages[1])).convert("RGB")
    expected_footer = Image.new("RGB", (1324, 22), (244, 247, 249))
    footer_font = _course_font(13)
    footer_draw = ImageDraw.Draw(expected_footer)
    footer_draw.text(
        (0, 12),
        "Exibindo módulos 1–8 de 16 • 24 questões no curso • Validação pedagógica humana obrigatória antes da aplicação.",
        fill=(82, 96, 109), font=footer_font,
    )
    actual_first = first.crop((38, 780, 1362, 802))
    assert actual_first.tobytes() == expected_footer.tobytes()
    assert pages[0] != pages[1]


def test_workload_chart_shows_all_16_modules_and_duration_with_long_title():
    palette = resolve_course_branding(
        {"name": "Empresa de teste", "sector": "indústria"}, "operacional"
    )
    title = "Treinamento corporativo de rastreabilidade documental e validação de evidências por unidade " * 3
    data = {
        "title": title,
        "duration_hours": 8.0,
        "modules": [
            {"title": f"Unidade {index:02d}", "content": "Plano de tempo: 30 min. Atividade prática guiada."}
            for index in range(1, 17)
        ],
    }
    image = Image.open(BytesIO(render_workload_chart_png(data, "Empresa de teste", palette))).convert("RGB")
    font = _course_font(24, bold=True)
    duration = "(8h)"
    duration_width = ImageDraw.Draw(image).textbbox((0, 0), duration, font=font)[2]
    available = 1208 - duration_width - 12
    fitted = _fit_text_to_width(ImageDraw.Draw(image), title, font, available)

    assert image.height >= 748
    assert fitted.endswith("…")
    assert ImageDraw.Draw(image).textbbox((0, 0), fitted + " " + duration, font=font)[2] <= 1208
    suffix_x = 36 + ImageDraw.Draw(image).textbbox((0, 0), fitted, font=font)[2] + 14
    suffix_box = image.crop((suffix_x, 42, suffix_x + duration_width, 76))
    assert any(
        suffix_box.getpixel((x, y)) == (255, 255, 255)
        for x in range(suffix_box.width)
        for y in range(suffix_box.height)
    )
    assert image.getpixel((400, 670)) == palette["primary_rgb"]


def test_pptx_visuals_fit_inside_slide_and_clear_the_footer():
    palette = resolve_course_branding({"name": "Empresa de teste"}, "operacional")
    modules = [
        {"title": f"Unidade {index:02d}", "content": "Tempo planejado: 30 min. Objetivo: executar a tarefa."}
        for index in range(1, 17)
    ]
    graph = {
        "prerequisites": ["Conhecer a rotina"],
        "modules": [
            {"order": index, "label": f"Unidade {index:02d}", "minutes": 30,
             "bloom_level": "Aplicar", "has_case": True, "has_practice": True}
            for index in range(1, 17)
        ],
        "traceability_matrix": [
            {"module_order": index, "objective": f"Executar a unidade {index:02d}",
             "question_indices": [index], "covered": True, "bloom_level": "Aplicar"}
            for index in range(1, 17)
        ],
        "nodes": [{"kind": "assessment"} for _ in range(24)],
    }
    course = SimpleNamespace(
        title="Capacitação completa de validação documental",
        duration_hours=8.0,
        modules=modules,
        questions=[],
        audience="Equipe operacional",
        objectives="Executar as rotinas",
        prerequisites="Conhecimento básico",
        promotional_text="",
        references=[],
        _extra={"learning_graph": graph},
    )
    company = SimpleNamespace(name="Empresa de teste")
    raw, _ = course_package(course, company, "pptx")
    deck = Presentation(BytesIO(raw))
    slide_width = deck.slide_width
    slide_height = deck.slide_height
    pictures = [
        shape
        for slide in deck.slides
        for shape in slide.shapes
        if shape.shape_type == MSO_SHAPE_TYPE.PICTURE
    ]

    assert len(pictures) == 3  # Two complete graph pages and the workload chart.
    assert all(0 <= shape.left and shape.left + shape.width <= slide_width for shape in pictures)
    assert all(shape.top >= 1.32 * 914400 for shape in pictures)
    assert all(shape.top + shape.height <= 6.87 * 914400 for shape in pictures)
    assert all(shape.top + shape.height < slide_height - 0.6 * 914400 for shape in pictures)


def test_course_flyer_contains_all_modules_without_overwriting_its_footer():
    palette = resolve_course_branding({"name": "Empresa de teste"}, "operacional")
    modules = [{"title": f"Unidade {index:02d}"} for index in range(1, 17)]
    flyer = Image.open(BytesIO(render_course_flyer_png(
        {"title": "Capacitação completa", "duration_hours": 8.0, "modules": modules},
        "Empresa de teste",
        palette,
    ))).convert("RGB")

    assert flyer.height >= 1034 + 16 * 44 + 160
    assert flyer.getpixel((62, 1696)) == palette["primary_rgb"]
    assert flyer.getpixel((1, flyer.height - 94)) == palette["bg_light_rgb"]


def test_course_flyer_marks_missing_objectives_instead_of_leaving_an_empty_card():
    palette = resolve_course_branding({"name": "Empresa de teste"}, "operacional")
    flyer = Image.open(BytesIO(render_course_flyer_png(
        {"title": "Curso", "duration_hours": 1, "modules": []},
        "Empresa de teste",
        palette,
    ))).convert("RGB")
    objective_copy = flyer.crop((90, 480, 1110, 550))

    assert any(
        objective_copy.getpixel((x, y)) == palette["text_rgb"]
        for x in range(objective_copy.width)
        for y in range(objective_copy.height)
    )


def test_data_quality_chart_keeps_all_audited_sources():
    sources = [
        {"filename": f"planilha-{index:02d}.csv", "sheet": "Aba", "header_row": 1, "rows_count": 20}
        for index in range(1, 13)
    ]
    image = Image.open(BytesIO(data_visuals.render_data_quality_png(sources))).convert("RGB")
    last_row_y = 104 + 11 * 54

    assert image.height >= 145 + 12 * 54 + 55
    assert image.getpixel((550, last_row_y + 10)) == data_visuals.GREEN_BG
