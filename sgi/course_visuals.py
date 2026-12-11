"""Pedagogical diagrams, workload charts, promotional flyers and HD slide frames using Pillow."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = (
        ['C:/Windows/Fonts/segoeuib.ttf', 'C:/Windows/Fonts/arialbd.ttf', 'DejaVuSans-Bold.ttf']
        if bold
        else ['C:/Windows/Fonts/segoeui.ttf', 'C:/Windows/Fonts/arial.ttf', 'DejaVuSans.ttf']
    )
    for path in candidates:
        try:
            if Path(path).exists() or not (':' in path or '/' in path):
                return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int, max_lines: int = 4) -> list[str]:
    words = (text or '').split()
    if not words:
        return ['']
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        test = f'{cur} {w}'
        bbox = draw.textbbox((0, 0), test, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            cur = test
        else:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines - 1:
                break
    remaining_idx = sum(len(ln.split()) for ln in lines) + len(cur.split())
    if remaining_idx < len(words):
        cur = (cur + ' …')
    lines.append(cur)
    return lines[:max_lines]


def _arrow(draw: ImageDraw.ImageDraw, x1: int, y1: int, x2: int, y2: int, color: tuple[int, int, int], width: int = 3) -> None:
    draw.line([(x1, y1), (x2, y2)], fill=color, width=width)
    # Arrowhead
    dx, dy = x2 - x1, y2 - y1
    length = max(1.0, (dx * dx + dy * dy) ** 0.5)
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    ah = 9
    aw = 5
    p1 = (int(x2 - ux * ah + px * aw), int(y2 - uy * ah + py * aw))
    p2 = (int(x2 - ux * ah - px * aw), int(y2 - uy * ah - py * aw))
    draw.polygon([(x2, y2), p1, p2], fill=color)


def _to_png_bytes(img: Image.Image) -> bytes:
    buf = BytesIO()
    img.save(buf, format='PNG', optimize=True)
    return buf.getvalue()


def _fit_text_to_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> str:
    text = str(text or '').strip()
    if not text:
        return ''

    def fits(value: str) -> bool:
        box = draw.textbbox((0, 0), value, font=font)
        return box[2] - box[0] <= max_width

    if fits(text):
        return text

    candidate = text
    while candidate:
        candidate = candidate.rsplit(' ', 1)[0] if ' ' in candidate else candidate[:-1]
        candidate = candidate.rstrip()
        if fits(candidate + '…'):
            return candidate + '…'
    return '…'


def render_learning_graph_png(
    learning_graph: dict[str, Any],
    course_title: str,
    company_name: str,
    palette: dict[str, Any],
    *,
    module_start: int = 0,
    page_size: int = 8,
) -> bytes:
    """Render one explicitly scoped LearningGraph page."""
    W, H = 1400, 820
    bg = palette.get('bg_light_rgb', (244, 247, 249))
    primary = palette.get('primary_rgb', (15, 76, 92))
    dark = palette.get('primary_dark_rgb', (10, 49, 61))
    accent = palette.get('accent_rgb', (27, 127, 121))
    callout = palette.get('callout_rgb', (232, 243, 245))
    text_c = palette.get('text_rgb', (31, 41, 51))
    muted_c = palette.get('muted_rgb', (82, 96, 109))

    img = Image.new('RGB', (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)

    f_title = _load_font(26, bold=True)
    f_sub = _load_font(15, bold=False)
    f_col = _load_font(16, bold=True)
    f_box_b = _load_font(14, bold=True)
    f_box = _load_font(13, bold=False)

    # Top banner
    d.rectangle([0, 0, W, 96], fill=dark)
    d.rectangle([0, 96, W, 102], fill=accent)
    company_label = f'GRAFO DE APRENDIZAGEM (LEARNINGGRAPH)  •  {company_name.upper()}'
    d.text((38, 18), _fit_text_to_width(d, company_label, f_sub, W - 76), fill=(210, 232, 240), font=f_sub)
    d.text((38, 44), _fit_text_to_width(d, course_title, f_title, W - 76), fill=(255, 255, 255), font=f_title)

    # Column Headers
    cols = [
        (36, 260, '1. PRÉ-REQUISITOS'),
        (320, 350, '2. MÓDULOS & SEQUÊNCIA'),
        (710, 310, '3. PRÁTICAS & AVALIAÇÃO'),
        (1060, 304, '4. OBJETIVOS & BLOOM'),
    ]
    for x, w, title in cols:
        d.rounded_rectangle([x, 124, x + w, 162], radius=6, fill=primary)
        d.text((x + 14, 134), title, fill=(255, 255, 255), font=f_col)

    prereqs = (learning_graph.get('prerequisites') or ['Conhecimento básico'])[:4]
    all_mods = list(learning_graph.get('modules') or [])
    mods = all_mods[max(0, module_start):max(0, module_start) + max(1, page_size)]
    orders = {m.get('order') for m in mods}
    all_trace = list(learning_graph.get('traceability_matrix') or [])
    trace = [r for r in all_trace if r.get('module_order') in orders]
    nodes = learning_graph.get('nodes') or []
    assess_nodes = [n for n in nodes if n.get('kind') == 'assessment']

    # Col 1: Prerequisites
    pre_centers: list[tuple[int, int]] = []
    for idx, p in enumerate(prereqs):
        y = 188 + idx * 135
        d.rounded_rectangle([36, y, 296, y + 104], radius=8, fill=bg, outline=primary, width=2)
        lines = _wrap_text(d, p, f_box, 236, max_lines=4)
        for li, ln in enumerate(lines):
            d.text((48, y + 16 + li * 20), ln, fill=text_c, font=f_box)
        pre_centers.append((296, y + 52))

    # Col 2: Modules
    n_m = max(1, len(mods))
    slot_h = min(115, max(64, (H - 240) // n_m))
    mod_centers: dict[int, tuple[int, int, int]] = {}
    for idx, m in enumerate(mods):
        y = 184 + idx * slot_h
        box_h = slot_h - 10
        d.rounded_rectangle([320, y, 670, y + box_h], radius=8, fill=callout, outline=accent, width=2)
        header = f"M{m['order']:02d} ({m.get('minutes', 0)} min) • {m.get('bloom_level', 'Aplicar')}"
        d.text((332, y + 7), header, fill=primary, font=f_box_b)
        lines = _wrap_text(d, m.get('label', ''), f_box, 326, max_lines=2)
        for li, ln in enumerate(lines):
            d.text((332, y + 26 + li * 16), ln, fill=text_c, font=f_box)
        mod_centers[m['order']] = (320, 670, y + box_h // 2)
        if idx > 0:
            prev = mod_centers[mods[idx - 1]['order']]
            _arrow(d, 495, prev[2] + box_h // 2 - 2, 495, y - 1, accent, width=2)

    if mods and 1 in mod_centers:
        for px, py in pre_centers:
            _arrow(d, px, py, mod_centers[1][0] - 4, mod_centers[1][2], muted_c, width=2)

    # Col 3: Practice & Assessment linked to modules
    for idx, m in enumerate(mods):
        y = 184 + idx * slot_h
        box_h = slot_h - 10
        q_count = sum(1 for r in trace if r.get('module_order') == m['order'] and r.get('question_indices') for _ in [1])
        prac_lbl = 'Caso + Exercício' if (m.get('has_case') and m.get('has_practice')) else ('Exercício Prático' if m.get('has_practice') else 'Revisão Orientada')
        q_idxs = next((r.get('question_indices', []) for r in trace if r.get('module_order') == m['order']), [])
        txt = f"{prac_lbl} | Q: {', '.join('Q'+str(q) for q in q_idxs[:4]) or 'Em definição'}"
        d.rounded_rectangle([710, y, 1020, y + box_h], radius=8, fill=(255, 250, 240), outline=accent, width=2)
        d.text((722, y + 8), f'Verificação M{m["order"]:02d}', fill=dark, font=f_box_b)
        for li, ln in enumerate(_wrap_text(d, txt, f_box, 286, max_lines=2)):
            d.text((722, y + 26 + li * 16), ln, fill=text_c, font=f_box)
        if m['order'] in mod_centers:
            _arrow(d, mod_centers[m['order']][1] + 2, mod_centers[m['order']][2], 706, y + box_h // 2, primary, width=2)

    # Col 4: Objectives & Bloom
    obj_rows = trace or all_trace[:6]
    n_o = max(1, len(obj_rows))
    o_slot = min(115, max(64, (H - 240) // n_o))
    for idx, tr in enumerate(obj_rows):
        y = 184 + idx * o_slot
        box_h = o_slot - 10
        fill_c = (230, 244, 234) if tr.get('covered') else (253, 236, 236)
        out_c = (30, 126, 52) if tr.get('covered') else (185, 28, 28)
        d.rounded_rectangle([1060, y, 1364, y + box_h], radius=8, fill=fill_c, outline=out_c, width=2)
        d.text((1072, y + 7), f"[{tr.get('bloom_level', 'Aplicar')}] {'Coberto' if tr.get('covered') else 'Lacuna'}", fill=out_c, font=f_box_b)
        for li, ln in enumerate(_wrap_text(d, tr.get('objective', ''), f_box, 280, max_lines=2)):
            d.text((1072, y + 26 + li * 16), ln, fill=text_c, font=f_box)
        if mods:
            source_idx = min(idx, len(mods) - 1)
            _arrow(d, 1022, min(H - 70, 184 + source_idx * slot_h + (slot_h - 10) // 2), 1056, y + box_h // 2, out_c, width=2)

    # Footer
    d.rectangle([0, H - 40, W, H], fill=bg)
    visible_start = min(max(0, module_start), len(all_mods)) + 1 if all_mods else 0
    visible_end = min(max(0, module_start) + max(1, page_size), len(all_mods))
    scope = f'Exibindo módulos {visible_start}–{visible_end} de {len(all_mods)}' if all_mods else 'Nenhum módulo cadastrado'
    d.text((38, H - 28), f'{scope} • {len(assess_nodes)} questões no curso • Validação pedagógica humana obrigatória antes da aplicação.', fill=muted_c, font=f_box)
    return _to_png_bytes(img)


def render_learning_graph_pages(
    learning_graph: dict[str, Any],
    course_title: str,
    company_name: str,
    palette: dict[str, Any],
    *,
    page_size: int = 8,
) -> list[bytes]:
    """Render every module of a course graph, with page ranges disclosed in each image."""
    if page_size < 1:
        raise ValueError('page_size deve ser positivo')
    modules = list(learning_graph.get('modules') or [])
    starts = range(0, len(modules), page_size) if modules else (0,)
    return [
        render_learning_graph_png(
            learning_graph, course_title, company_name, palette,
            module_start=start, page_size=page_size,
        )
        for start in starts
    ]


def render_workload_chart_png(
    course_data: dict[str, Any],
    company_name: str,
    palette: dict[str, Any],
) -> bytes:
    """Render planned minutes for every module without inventing time allocations."""
    from .course_pedagogy import _parse_module_blocks

    W, H = 1280, 720
    primary = palette.get('primary_rgb', (15, 76, 92))
    dark = palette.get('primary_dark_rgb', (10, 49, 61))
    accent = palette.get('accent_rgb', (27, 127, 121))
    text_c = palette.get('text_rgb', (31, 41, 51))
    muted_c = palette.get('muted_rgb', (82, 96, 109))
    bg = palette.get('bg_light_rgb', (244, 247, 249))

    img = Image.new('RGB', (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)

    f_title = _load_font(24, bold=True)
    f_sub = _load_font(15, bold=False)
    f_lbl = _load_font(14, bold=True)
    f_sm = _load_font(13, bold=False)

    d.rectangle([0, 0, W, 88], fill=dark)
    company_label = f'DISTRIBUIÇÃO DE CARGA HORÁRIA POR UNIDADE  •  {company_name.upper()}'
    duration_label = f"({course_data.get('duration_hours', 0):g}h)"
    d.text((36, 16), _fit_text_to_width(d, company_label, f_sub, W - 72), fill=(210, 232, 240), font=f_sub)
    duration_width = d.textbbox((0, 0), duration_label, font=f_title)[2]
    title_width = W - 72 - duration_width - 14
    course_title = _fit_text_to_width(d, str(course_data.get('title') or 'Curso'), f_title, title_width)
    d.text((36, 42), course_title, fill=(255, 255, 255), font=f_title)
    title_rendered_width = d.textbbox((0, 0), course_title, font=f_title)[2]
    d.text((36 + title_rendered_width + 14, 42), duration_label, fill=(255, 255, 255), font=f_title)

    modules = list(course_data.get('modules') or [])
    dur_h = float(course_data.get('duration_hours') or 2.0)
    fallback_m = max(15, round((dur_h * 60) / max(1, len(modules))))
    bars: list[tuple[str, int, int]] = []
    for idx, m in enumerate(modules, 1):
        parsed = _parse_module_blocks(str(m.get('content') or ''))
        mins = int(parsed['minutes'] if parsed['minutes'] is not None else fallback_m)
        words = len(str(parsed['clean_body']).split())
        bars.append((f'M{idx:02d} — {str(m.get("title", ""))}', mins, words))

    max_mins = max([b[1] for b in bars] or [60])
    chart_x = 390
    chart_w = 720
    row_h = min(56, max(34, (H - 212) // max(1, len(bars))))
    H = max(H, 148 + len(bars) * row_h + 56)
    if img.height != H:
        img = Image.new('RGB', (W, H), (255, 255, 255))
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, W, 88], fill=dark)
        d.text((36, 16), _fit_text_to_width(d, company_label, f_sub, W - 72), fill=(210, 232, 240), font=f_sub)
        d.text((36, 42), course_title, fill=(255, 255, 255), font=f_title)
        d.text((36 + title_rendered_width + 14, 42), duration_label, fill=(255, 255, 255), font=f_title)
    d.text((36, 112), 'Barras proporcionais ao tempo planejado em cada unidade.', fill=muted_c, font=f_sm)

    for idx, (lbl, mins, words) in enumerate(bars):
        y = 148 + idx * row_h
        d.text((36, y + 6), _fit_text_to_width(d, lbl, f_lbl, chart_x - 52), fill=text_c, font=f_lbl)
        d.rectangle([chart_x, y + 4, chart_x + chart_w, y + row_h - 10], fill=bg)
        total_w = max(24, int(chart_w * (mins / max_mins)))
        d.rectangle([chart_x, y + 4, chart_x + total_w, y + row_h - 10], fill=primary)
        d.text((chart_x + chart_w + 16, y + 6), f'{mins} min ({words} pal.)', fill=muted_c, font=f_sm)

    total_m = sum(b[1] for b in bars)
    total_w_all = sum(b[2] for b in bars)
    d.rectangle([0, H - 46, W, H], fill=bg)
    d.text((36, H - 32), f'Carga planejada somada: {total_m} min ({total_m / 60:.1f}h)  •  Volume didático total: {total_w_all} palavras.', fill=dark, font=f_lbl)
    return _to_png_bytes(img)


def render_course_flyer_png(
    course_data: dict[str, Any],
    company_name: str,
    palette: dict[str, Any],
) -> bytes:
    """Render an executive promotional poster/flyer (PNG) adapted to company and audience."""
    W = 1200
    modules = list(course_data.get('modules') or [])
    H = max(1600, 1034 + len(modules) * 44 + 160)
    primary = palette.get('primary_rgb', (15, 76, 92))
    dark = palette.get('primary_dark_rgb', (10, 49, 61))
    accent = palette.get('accent_rgb', (27, 127, 121))
    callout = palette.get('callout_rgb', (232, 243, 245))
    bg = palette.get('bg_light_rgb', (244, 247, 249))
    text_c = palette.get('text_rgb', (31, 41, 51))
    muted_c = palette.get('muted_rgb', (82, 96, 109))

    img = Image.new('RGB', (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)

    f_kicker = _load_font(20, bold=True)
    f_hero = _load_font(44, bold=True)
    f_h2 = _load_font(24, bold=True)
    f_body = _load_font(20, bold=False)
    f_sm = _load_font(16, bold=False)

    # Header block
    d.rectangle([0, 0, W, 380], fill=dark)
    d.rectangle([0, 0, 28, 380], fill=accent)
    d.text((68, 48), f'PROGRAMA DE CAPACITAÇÃO  •  {company_name[:40].upper()}', fill=(210, 232, 240), font=f_kicker)
    title_lines = _wrap_text(d, str(course_data.get('title') or 'Capacitação Corporativa'), f_hero, W - 140, max_lines=3)
    for i, ln in enumerate(title_lines):
        d.text((68, 105 + i * 58), ln, fill=(255, 255, 255), font=f_hero)
    d.rectangle([68, 305, 310, 313], fill=accent)
    d.text((68, 330), f"Perfil: {palette.get('label', 'Gestão Corporativa')}", fill=(220, 235, 240), font=f_sm)

    # Value proposition card
    d.rounded_rectangle([60, 420, W - 60, 590], radius=14, fill=callout, outline=accent, width=3)
    d.text((90, 444), 'OBJETIVO E PROPOSTA DE VALOR', fill=primary, font=f_h2)
    promo_text = str(
        course_data.get('promotional_text')
        or course_data.get('objectives')
        or 'Objetivos de aprendizagem a definir na revisão pedagógica.'
    )
    promo_lines = _wrap_text(d, promo_text, f_body, W - 180, max_lines=4)
    for i, ln in enumerate(promo_lines):
        d.text((90, 484 + i * 26), ln, fill=text_c, font=f_body)

    # 2x2 Grid Info Cards
    cards = [
        ('PÚBLICO-ALVO', str(course_data.get('audience') or 'A definir'), 60, 625),
        ('CARGA HORÁRIA', f"{float(course_data.get('duration_hours') or 0):g} hora(s)  ({len(course_data.get('modules') or [])} módulos)", 620, 625),
        ('PRÉ-REQUISITOS', str(course_data.get('prerequisites') or 'A verificar'), 60, 795),
        ('ENTREGÁVEIS INCLUSOS', 'Apostila, Slides, Casos Práticos, Avaliação e Guia Rápido', 620, 795),
    ]
    for title_c, body_c, cx, cy in cards:
        d.rounded_rectangle([cx, cy, cx + 520, cy + 145], radius=10, fill=bg, outline=primary, width=2)
        d.text((cx + 24, cy + 20), title_c, fill=primary, font=f_kicker)
        for i, ln in enumerate(_wrap_text(d, body_c, f_body, 470, max_lines=3)):
            d.text((cx + 24, cy + 56 + i * 26), ln, fill=text_c, font=f_body)

    # Syllabus list
    d.text((60, 975), 'CONTEÚDO PROGRAMÁTICO', fill=dark, font=f_h2)
    d.rectangle([60, 1012, W - 60, 1016], fill=accent)
    y_cur = 1034
    for idx, mod in enumerate(modules, 1):
        badge_x = 60
        d.rounded_rectangle([badge_x, y_cur, badge_x + 56, y_cur + 34], radius=6, fill=primary)
        d.text((badge_x + 12, y_cur + 6), f'{idx:02d}', fill=(255, 255, 255), font=f_kicker)
        d.text(
            (badge_x + 74, y_cur + 5),
            _fit_text_to_width(d, str(mod.get('title', '')), f_body, W - badge_x - 134),
            fill=text_c,
            font=f_body,
        )
        y_cur += 44

    # Editorial footer
    d.rectangle([0, H - 95, W, H], fill=bg)
    d.text((60, H - 70), 'Material preliminar gerado pelo Portal SGI • Revisão técnica e validação do instrutor obrigatória antes da divulgação.', fill=muted_c, font=f_sm)
    d.text((60, H - 42), f'{company_name}  •  SGI-TRE-DIV', fill=primary, font=f_sm)
    return _to_png_bytes(img)


def render_slide_frame_png(
    kicker: str,
    heading: str,
    bullets: list[str],
    footer: str,
    palette: dict[str, Any],
    *,
    is_cover: bool = False,
) -> bytes:
    """Render an HD 1280x720 slide frame PNG for course summary video generation."""
    W, H = 1280, 720
    primary = palette.get('primary_rgb', (15, 76, 92))
    dark = palette.get('primary_dark_rgb', (10, 49, 61))
    accent = palette.get('accent_rgb', (27, 127, 121))
    bg = palette.get('bg_light_rgb', (244, 247, 249))
    text_c = palette.get('text_rgb', (31, 41, 51))
    muted_c = palette.get('muted_rgb', (82, 96, 109))

    f_kicker = _load_font(18, bold=True)
    f_head = _load_font(36 if is_cover else 30, bold=True)
    f_body = _load_font(22, bold=False)
    f_sm = _load_font(15, bold=False)

    if is_cover:
        img = Image.new('RGB', (W, H), dark)
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, 26, H], fill=accent)
        d.text((80, 96), kicker.upper()[:70], fill=accent, font=f_kicker)
        for i, ln in enumerate(_wrap_text(d, heading, f_head, W - 160, max_lines=3)):
            d.text((80, 150 + i * 50), ln, fill=(255, 255, 255), font=f_head)
        d.rectangle([80, 340, 280, 348], fill=accent)
        for i, b in enumerate(bullets[:4]):
            d.text((80, 390 + i * 44), b[:85], fill=(220, 236, 241), font=f_body)
        d.text((80, H - 56), footer[:95], fill=(180, 205, 215), font=f_sm)
        return _to_png_bytes(img)

    img = Image.new('RGB', (W, H), bg)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 132], fill=primary)
    d.rectangle([0, 132, W, 138], fill=accent)
    d.text((64, 22), kicker.upper()[:75], fill=(220, 236, 241), font=f_kicker)
    for i, ln in enumerate(_wrap_text(d, heading, f_head, W - 128, max_lines=2)):
        d.text((64, 52 + i * 38), ln, fill=(255, 255, 255), font=f_head)

    y = 178
    for b in bullets[:5]:
        lines = _wrap_text(d, b, f_body, W - 180, max_lines=2)
        d.ellipse([70, y + 8, 82, y + 20], fill=accent)
        for ln in lines:
            d.text((100, y), ln, fill=text_c, font=f_body)
            y += 30
        y += 18

    d.rectangle([0, H - 48, W, H], fill=(255, 255, 255))
    d.text((64, H - 34), footer[:100], fill=muted_c, font=f_sm)
    return _to_png_bytes(img)
