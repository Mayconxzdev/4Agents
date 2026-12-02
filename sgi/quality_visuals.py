"""Pure-Python + Pillow visual generators for Agent 01 quality deliverables.

Produces crisp, publication-ready PNG diagrams and control charts without
requiring heavy scientific/native binaries (matplotlib/graphviz):
- Process flowchart (BPMN-style boxes, start/end nodes, arrows, handoff labels)
- Ishikawa 6M fishbone diagram
- SPC dual-panel control chart (I-MR or X-bar/R with UCL/CL/LCL and OOC markers)
- FMEA Action Priority & RPN summary chart
"""
from __future__ import annotations

from io import BytesIO
import math
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

# Corporate Portal SGI palette
BG_WHITE = (255, 255, 255)
BG_SOFT = (248, 250, 252)
PRIMARY = (15, 76, 92)       # Deep Teal
PRIMARY_LIGHT = (230, 242, 244)
ACCENT = (14, 116, 144)
TEXT_DARK = (15, 23, 42)
TEXT_MUTED = (71, 85, 105)
BORDER = (203, 213, 225)
GRID = (226, 232, 240)
RED = (185, 28, 28)
RED_BG = (254, 226, 226)
AMBER = (180, 83, 9)
AMBER_BG = (254, 243, 199)
GREEN = (21, 128, 61)
GREEN_BG = (220, 252, 231)
BLUE_LINE = (37, 99, 235)


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            r'C:\Windows\Fonts\segoeuib.ttf',
            r'C:\Windows\Fonts\arialbd.ttf',
            r'C:\Windows\Fonts\calibrib.ttf',
            '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
        ]
        if bold
        else [
            r'C:\Windows\Fonts\segoeui.ttf',
            r'C:\Windows\Fonts\arial.ttf',
            r'C:\Windows\Fonts\calibri.ttf',
            '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
        ]
    )
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: Any, max_width: int, max_lines: int = 3) -> list[str]:
    words = (text or '').split()
    if not words:
        return ['']
    lines: list[str] = []
    cur = ''
    for word in words:
        trial = f'{cur} {word}'.strip()
        bbox = draw.textbbox((0, 0), trial, font=font)
        if bbox[2] - bbox[0] <= max_width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
            if len(lines) >= max_lines - 1:
                break
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
    if len(lines) == max_lines and len(' '.join(words)) > len(' '.join(lines)):
        if len(lines[-1]) > 3:
            lines[-1] = lines[-1][:-3].rstrip() + '...'
    return lines


def _draw_arrow(draw: ImageDraw.ImageDraw, x1: float, y1: float, x2: float, y2: float, color=PRIMARY, width: int = 3) -> None:
    draw.line([(x1, y1), (x2, y2)], fill=color, width=width)
    angle = math.atan2(y2 - y1, x2 - x1)
    head_len = 11
    a1 = angle + math.radians(150)
    a2 = angle - math.radians(150)
    p1 = (x2 + head_len * math.cos(a1), y2 + head_len * math.sin(a1))
    p2 = (x2 + head_len * math.cos(a2), y2 + head_len * math.sin(a2))
    draw.polygon([(x2, y2), p1, p2], fill=color)


def _draw_dashed_h_line(draw: ImageDraw.ImageDraw, x1: int, x2: int, y: int, color, dash: int = 8, gap: int = 6, width: int = 2) -> None:
    x = x1
    while x < x2:
        draw.line([(x, y), (min(x + dash, x2), y)], fill=color, width=width)
        x += dash + gap


def _to_png(img: Image.Image) -> bytes:
    buf = BytesIO()
    img.save(buf, format='PNG', optimize=True)
    return buf.getvalue()


def render_process_flowchart_png(
    sipoc_rows: list[dict[str, Any]],
    relationships: list[dict[str, Any]] | None = None,
    *,
    company_name: str = '',
) -> bytes:
    """Render a clean multi-row BPMN-style process flowchart as PNG bytes."""
    rows = sipoc_rows[:12]
    rels = relationships or []
    per_row = 4
    n_rows = max(1, math.ceil(len(rows) / per_row))

    box_w, box_h = 240, 108
    gap_x, gap_y = 66, 92
    margin_x, top_y = 110, 115

    cols = min(per_row, max(1, len(rows)))
    width = max(1120, margin_x * 2 + cols * box_w + (cols - 1) * gap_x + 120)
    height = max(360, top_y + n_rows * box_h + (n_rows - 1) * gap_y + 110)

    img = Image.new('RGB', (width, height), BG_WHITE)
    draw = ImageDraw.Draw(img)

    f_title = _load_font(24, bold=True)
    f_sub = _load_font(14)
    f_box = _load_font(15, bold=True)
    f_small = _load_font(12)
    f_badge = _load_font(11, bold=True)

    # Header bar
    draw.rectangle([(0, 0), (width, 76)], fill=PRIMARY)
    draw.text((28, 16), f'FLUXOGRAMA DE PROCESSOS (SIPOC / BPMN) — {company_name or "Portal SGI"}', fill=BG_WHITE, font=f_title)
    draw.text((28, 48), 'Macrofluxo derivado das fontes documentais autorizadas. Validar sequências e interdependências na revisão técnica.', fill=PRIMARY_LIGHT, font=f_sub)

    if not rows:
        draw.text((40, 140), 'Nenhum processo mapeado para renderização.', fill=TEXT_MUTED, font=f_box)
        return _to_png(img)

    coords: dict[str, tuple[int, int, int, int]] = {}
    ordered_names: list[str] = []

    for idx, proc in enumerate(rows):
        r_idx = idx // per_row
        c_idx = idx % per_row
        # Serpentine layout for clean flow across rows
        if r_idx % 2 == 1:
            c_idx = (cols - 1) - c_idx
        x = margin_x + c_idx * (box_w + gap_x)
        y = top_y + r_idx * (box_h + gap_y)
        name = str(proc.get('process') or proc.get('name') or f'Processo {idx + 1}')
        owner = str(proc.get('owner') or proc.get('responsible_hypothesis') or 'Responsável a confirmar')
        coords[name] = (x, y, x + box_w, y + box_h)
        ordered_names.append(name)

        # Card shadow + rounded rectangle
        draw.rounded_rectangle([(x + 3, y + 4), (x + box_w + 3, y + box_h + 4)], radius=12, fill=GRID)
        draw.rounded_rectangle([(x, y), (x + box_w, y + box_h)], radius=12, fill=PRIMARY_LIGHT, outline=PRIMARY, width=2)

        # Step badge
        badge = f'P{idx + 1}'
        draw.rounded_rectangle([(x + 10, y + 10), (x + 42, y + 30)], radius=6, fill=PRIMARY)
        draw.text((x + 18, y + 13), badge, fill=BG_WHITE, font=f_badge)

        # Title wrapped
        lines = _wrap_text(draw, name, f_box, box_w - 64, max_lines=2)
        ty = y + 12
        for line in lines:
            draw.text((x + 50, ty), line, fill=TEXT_DARK, font=f_box)
            ty += 19

        # Owner footer
        draw.line([(x + 12, y + box_h - 32), (x + box_w - 12, y + box_h - 32)], fill=BORDER, width=1)
        owner_lines = _wrap_text(draw, f'Dono: {owner}', f_small, box_w - 24, max_lines=1)
        draw.text((x + 12, y + box_h - 24), owner_lines[0], fill=TEXT_MUTED, font=f_small)

    # Start & End BPMN events
    first_box = coords[ordered_names[0]]
    sx, sy = first_box[0] - 52, (first_box[1] + first_box[3]) // 2
    draw.ellipse([(sx - 20, sy - 20), (sx + 20, sy + 20)], fill=GREEN_BG, outline=GREEN, width=3)
    draw.text((sx - 14, sy + 24), 'Início', fill=GREEN, font=f_badge)
    _draw_arrow(draw, sx + 20, sy, first_box[0] - 2, sy, color=GREEN, width=2)

    last_box = coords[ordered_names[-1]]
    ex = last_box[2] + 52 if (len(ordered_names) - 1) // per_row % 2 == 0 else last_box[0] - 52
    ey = (last_box[1] + last_box[3]) // 2
    if ex > last_box[2]:
        _draw_arrow(draw, last_box[2] + 2, ey, ex - 22, ey, color=RED, width=2)
    else:
        _draw_arrow(draw, last_box[0] - 2, ey, ex + 22, ey, color=RED, width=2)
    draw.ellipse([(ex - 20, ey - 20), (ex + 20, ey + 20)], fill=RED_BG, outline=RED, width=4)
    draw.text((ex - 10, ey + 24), 'Fim', fill=RED, font=f_badge)

    # Connect edges (explicit relationships or sequential)
    edges: list[tuple[str, str, str]] = []
    for rel in rels:
        src = rel.get('from_process', '')
        dst = rel.get('to_process', '')
        if src in coords and dst in coords and src != dst:
            edges.append((src, dst, str(rel.get('item') or '')[:26]))
    if not edges and len(ordered_names) >= 2:
        for i in range(len(ordered_names) - 1):
            edges.append((ordered_names[i], ordered_names[i + 1], ''))

    for src, dst, lbl in edges:
        x1, y1, x2, y2 = coords[src]
        dx1, dy1, dx2, dy2 = coords[dst]
        cx1, cy1 = (x1 + x2) // 2, (y1 + y2) // 2
        cx2, cy2 = (dx1 + dx2) // 2, (dy1 + dy2) // 2

        if abs(cy1 - cy2) < 20:
            # Same row
            if cx2 > cx1:
                _draw_arrow(draw, x2 + 2, cy1, dx1 - 2, cy2, color=ACCENT, width=2)
                mx, my = (x2 + dx1) // 2, cy1 - 18
            else:
                _draw_arrow(draw, x1 - 2, cy1, dx2 + 2, cy2, color=ACCENT, width=2)
                mx, my = (x1 + dx2) // 2, cy1 - 18
        else:
            # Across rows
            if cy2 > cy1:
                _draw_arrow(draw, cx1, y2 + 2, cx2, dy1 - 2, color=ACCENT, width=2)
                mx, my = (cx1 + cx2) // 2 + 8, (y2 + dy1) // 2 - 8
            else:
                _draw_arrow(draw, cx1, y1 - 2, cx2, dy2 + 2, color=ACCENT, width=2)
                mx, my = (cx1 + cx2) // 2 + 8, (y1 + dy2) // 2 - 8
        if lbl:
            draw.text((mx - 40, my), lbl, fill=TEXT_MUTED, font=f_small)

    # Footer
    draw.text((28, height - 30), 'Portal SGI — Agente 01 (Qualidade e ISO) · Diagrama determinístico gerado automaticamente', fill=TEXT_MUTED, font=f_small)
    return _to_png(img)


def render_ishikawa_png(
    effect_title: str,
    ishikawa_6m: dict[str, list[str]],
    *,
    company_name: str = '',
) -> bytes:
    """Render a crisp 6M Ishikawa (Fishbone) cause-and-effect diagram as PNG bytes."""
    width, height = 1400, 820
    img = Image.new('RGB', (width, height), BG_WHITE)
    draw = ImageDraw.Draw(img)

    f_title = _load_font(24, bold=True)
    f_sub = _load_font(14)
    f_cat = _load_font(15, bold=True)
    f_item = _load_font(12)
    f_eff = _load_font(15, bold=True)

    # Header
    draw.rectangle([(0, 0), (width, 76)], fill=PRIMARY)
    draw.text((28, 16), f'DIAGRAMA DE ISHIKAWA (6M) — {company_name or "Portal SGI"}', fill=BG_WHITE, font=f_title)
    draw.text((28, 48), 'Causas candidatas classificadas em 6M a partir das evidências e achados. Confirmar causa raiz com a equipe.', fill=PRIMARY_LIGHT, font=f_sub)

    # Main spine
    spine_y = 445
    spine_x1 = 70
    spine_x2 = 1090
    _draw_arrow(draw, spine_x1, spine_y, spine_x2, spine_y, color=PRIMARY, width=5)

    # Effect head box (right)
    head_box = (1096, spine_y - 68, 1368, spine_y + 68)
    draw.rounded_rectangle([(head_box[0] + 3, head_box[1] + 4), (head_box[2] + 3, head_box[3] + 4)], radius=14, fill=GRID)
    draw.rounded_rectangle(head_box, radius=14, fill=RED_BG, outline=RED, width=3)
    draw.text((head_box[0] + 16, head_box[1] + 12), 'EFEITO / PROBLEMA', fill=RED, font=f_cat)
    eff_lines = _wrap_text(draw, effect_title or 'Não conformidade em investigação', f_eff, 240, max_lines=4)
    ey = head_box[1] + 38
    for ln in eff_lines:
        draw.text((head_box[0] + 16, ey), ln, fill=TEXT_DARK, font=f_eff)
        ey += 20

    top_cats = ['Método', 'Mão de obra', 'Máquina']
    bot_cats = ['Material', 'Medição', 'Meio ambiente']
    x_anchors = [250, 560, 870]

    def draw_branch(cat: str, anchor_x: int, is_top: bool) -> None:
        tip_x = anchor_x - 95
        tip_y = 140 if is_top else 745
        # Diagonal bone
        draw.line([(tip_x, tip_y), (anchor_x, spine_y)], fill=ACCENT, width=3)
        # Category header pill
        pill_w, pill_h = 164, 34
        px1 = tip_x - pill_w // 2
        py1 = (tip_y - pill_h - 4) if is_top else (tip_y + 4)
        draw.rounded_rectangle([(px1, py1), (px1 + pill_w, py1 + pill_h)], radius=8, fill=PRIMARY)
        draw.text((px1 + 14, py1 + 8), cat, fill=BG_WHITE, font=f_cat)

        items = list(ishikawa_6m.get(cat) or [])[:4]
        if not items:
            items = ['Sem causa registrada nas fontes']
        for idx, text in enumerate(items):
            frac = 0.22 + idx * 0.21
            bx = int(tip_x + (anchor_x - tip_x) * frac)
            by = int(tip_y + (spine_y - tip_y) * frac)
            # Horizontal sub-bone pointing left
            draw.line([(bx - 165, by), (bx, by)], fill=BORDER, width=2)
            lines = _wrap_text(draw, text, f_item, 175, max_lines=2)
            ly = by - 16 if len(lines) == 1 else by - 26
            for ln in lines:
                draw.text((max(18, bx - 178), ly), ln, fill=TEXT_DARK if 'Sem causa' not in text else TEXT_MUTED, font=f_item)
                ly += 14

    for cat, ax in zip(top_cats, x_anchors):
        draw_branch(cat, ax, is_top=True)
    for cat, ax in zip(bot_cats, x_anchors):
        draw_branch(cat, ax, is_top=False)

    draw.text((28, height - 28), 'Portal SGI — Agente 01 · Ferramenta 6M (Ishikawa) com rastreabilidade às não conformidades', fill=TEXT_MUTED, font=f_item)
    return _to_png(img)


def render_spc_chart_png(spc: dict[str, Any], *, company_name: str = '') -> bytes:
    """Render a dual-panel SPC Control Chart (I/MR or X-bar/R) with UCL/CL/LCL and OOC markers."""
    width, height = 1320, 760
    img = Image.new('RGB', (width, height), BG_WHITE)
    draw = ImageDraw.Draw(img)

    f_title = _load_font(22, bold=True)
    f_sub = _load_font(13)
    f_panel = _load_font(15, bold=True)
    f_axis = _load_font(11)
    f_kpi = _load_font(13, bold=True)

    label = str(spc.get('label') or 'Série SPC')
    ctype = str(spc.get('chart_type') or 'I-MR')
    cap = spc.get('capability') or {}
    cpk = cap.get('cpk')
    cp = cap.get('cp')

    # Header
    draw.rectangle([(0, 0), (width, 72)], fill=PRIMARY)
    draw.text((24, 14), f'CARTA DE CONTROLE ESTATÍSTICO ({ctype}) — {label[:68]}', fill=BG_WHITE, font=f_title)
    kpi_text = (
        f'Empresa: {company_name or "-"}  |  n={spc.get("sample_count", 0)}  |  '
        f'Média={spc.get("mean", 0):.4f}  |  σ(within)={spc.get("sigma_within", 0):.4f}'
    )
    if cp is not None:
        kpi_text += f'  |  Cp={cp:.2f}'
    if cpk is not None:
        kpi_text += f'  |  Cpk={cpk:.2f}'
    draw.text((24, 44), kpi_text, fill=PRIMARY_LIGHT, font=f_sub)

    # Status badge top-right
    stable = bool(spc.get('stable'))
    badge_bg = GREEN_BG if stable else RED_BG
    badge_fg = GREEN if stable else RED
    badge_txt = 'ESTÁVEL' if stable else 'CAUSA ESPECIAL DETECTADA'
    draw.rounded_rectangle([(width - 250, 18), (width - 20, 52)], radius=8, fill=badge_bg, outline=badge_fg, width=2)
    draw.text((width - 236, 27), badge_txt, fill=badge_fg, font=f_kpi)

    def draw_panel(
        title: str,
        series: list[float],
        cl: float,
        ucl: float,
        lcl: float,
        ooc_indices: list[int],
        top: int,
        bottom: int,
        lsl: float | None = None,
        usl: float | None = None,
    ) -> None:
        left, right = 95, width - 135
        draw.rectangle([(left, top), (right, bottom)], fill=BG_SOFT, outline=BORDER, width=1)
        draw.text((left, top - 24), title, fill=PRIMARY, font=f_panel)
        if not series:
            draw.text((left + 20, (top + bottom) // 2), 'Sem pontos suficientes.', fill=TEXT_MUTED, font=f_sub)
            return

        vals_for_scale = list(series) + [cl, ucl, lcl]
        if lsl is not None:
            vals_for_scale.append(lsl)
        if usl is not None:
            vals_for_scale.append(usl)
        vmin, vmax = min(vals_for_scale), max(vals_for_scale)
        span = max(vmax - vmin, 1e-6)
        vmin -= span * 0.12
        vmax += span * 0.12

        def y_of(v: float) -> int:
            return int(bottom - ((v - vmin) / (vmax - vmin)) * (bottom - top))

        # Horizontal grid lines (5 ticks)
        for i in range(5):
            gv = vmin + (vmax - vmin) * (i / 4.0)
            gy = y_of(gv)
            draw.line([(left, gy), (right, gy)], fill=GRID, width=1)
            draw.text((16, gy - 7), f'{gv:.3f}', fill=TEXT_MUTED, font=f_axis)

        # Control limits
        y_ucl = y_of(ucl)
        y_cl = y_of(cl)
        y_lcl = y_of(lcl)
        _draw_dashed_h_line(draw, left, right, y_ucl, RED, width=2)
        draw.line([(left, y_cl), (right, y_cl)], fill=GREEN, width=2)
        _draw_dashed_h_line(draw, left, right, y_lcl, RED, width=2)

        draw.text((right + 8, y_ucl - 7), f'LSC={ucl:.3f}', fill=RED, font=f_axis)
        draw.text((right + 8, y_cl - 7), f'LC={cl:.3f}', fill=GREEN, font=f_axis)
        draw.text((right + 8, y_lcl - 7), f'LIC={lcl:.3f}', fill=RED, font=f_axis)

        if usl is not None:
            y_usl = y_of(usl)
            _draw_dashed_h_line(draw, left, right, y_usl, AMBER, dash=4, gap=4, width=2)
            draw.text((right + 8, max(top, y_usl - 18)), f'LSE={usl:.3f}', fill=AMBER, font=f_axis)
        if lsl is not None:
            y_lsl = y_of(lsl)
            _draw_dashed_h_line(draw, left, right, y_lsl, AMBER, dash=4, gap=4, width=2)
            draw.text((right + 8, min(bottom - 12, y_lsl + 4)), f'LIE={lsl:.3f}', fill=AMBER, font=f_axis)

        # Data polyline + markers
        n = len(series)
        pts = []
        for idx, v in enumerate(series):
            px = left + 20 + int((idx / max(1, n - 1)) * max(1, (right - left - 40)))
            py = y_of(v)
            pts.append((px, py))
        if len(pts) >= 2:
            draw.line(pts, fill=BLUE_LINE, width=2)

        ooc_set = set(ooc_indices or [])
        step_x = max(1, n // 15)
        for idx, (px, py) in enumerate(pts, 1):
            is_ooc = idx in ooc_set
            r = 5 if is_ooc else 3
            fill_c = RED if is_ooc else BLUE_LINE
            draw.ellipse([(px - r, py - r), (px + r, py + r)], fill=fill_c, outline=BG_WHITE, width=1)
            if idx == 1 or idx == n or idx % step_x == 0:
                draw.text((px - 6, bottom + 5), str(idx), fill=TEXT_MUTED, font=f_axis)

    x_title = 'Carta de Valores Individuais (I)' if ctype == 'I-MR' else f'Carta de Médias (X-barra, n={spc.get("subgroup_size", 1)})'
    r_title = 'Carta de Amplitude Móvel (MR)' if ctype == 'I-MR' else 'Carta de Amplitudes (R)'

    draw_panel(
        x_title,
        list(spc.get('series_x') or []),
        float(spc.get('cl_x', 0.0)),
        float(spc.get('ucl_x', 0.0)),
        float(spc.get('lcl_x', 0.0)),
        list(spc.get('out_of_control_x') or []),
        top=115,
        bottom=380,
        lsl=spc.get('lsl'),
        usl=spc.get('usl'),
    )
    draw_panel(
        r_title,
        list(spc.get('series_r') or []),
        float(spc.get('cl_r', 0.0)),
        float(spc.get('ucl_r', 0.0)),
        float(spc.get('lcl_r', 0.0)),
        list(spc.get('out_of_control_r') or []),
        top=445,
        bottom=685,
    )

    interp = str(spc.get('interpretation') or '')[:150]
    draw.text((24, height - 30), interp, fill=TEXT_DARK, font=f_axis)
    return _to_png(img)


def render_fmea_summary_png(fmea_rows: list[dict[str, Any]], *, company_name: str = '') -> bytes:
    """Render a horizontal bar chart of top FMEA risks colored by AIAG-VDA Action Priority."""
    top_rows = list(fmea_rows or [])[:10]
    width = 1240
    row_h = 44
    height = max(320, 145 + len(top_rows) * row_h + 50)
    img = Image.new('RGB', (width, height), BG_WHITE)
    draw = ImageDraw.Draw(img)

    f_title = _load_font(22, bold=True)
    f_sub = _load_font(13)
    f_lbl = _load_font(13)
    f_val = _load_font(12, bold=True)

    draw.rectangle([(0, 0), (width, 72)], fill=PRIMARY)
    draw.text((24, 14), f'PRIORIZAÇÃO DE RISCOS FMEA (AIAG-VDA) — {company_name or "Portal SGI"}', fill=BG_WHITE, font=f_title)
    draw.text((24, 44), 'Top modos de falha ordenados por Action Priority (AP) e NPR (S x O x D). Vermelho=Alta · Âmbar=Média · Verde=Baixa.', fill=PRIMARY_LIGHT, font=f_sub)

    if not top_rows:
        draw.text((28, 120), 'Nenhum modo de falha registrado.', fill=TEXT_MUTED, font=f_lbl)
        return _to_png(img)

    max_rpn = max(1, max(int(r.get('rpn') or 1) for r in top_rows))
    bar_left = 470
    bar_max_w = width - bar_left - 150

    for idx, row in enumerate(top_rows):
        y = 104 + idx * row_h
        label = f"{row.get('process_step', '')}: {row.get('failure_mode', '')}"[:60]
        rpn = int(row.get('rpn') or 0)
        ap = str(row.get('action_priority') or 'Média')
        color = RED if ap == 'Alta' else (AMBER if ap == 'Média' else GREEN)

        draw.text((24, y + 10), label, fill=TEXT_DARK, font=f_lbl)
        bw = max(16, int((rpn / max_rpn) * bar_max_w))
        draw.rounded_rectangle([(bar_left, y + 6), (bar_left + bw, y + 32)], radius=6, fill=color)
        draw.text(
            (bar_left + bw + 10, y + 11),
            f'AP: {ap} | NPR {rpn} (S={row.get("severity")} O={row.get("occurrence")} D={row.get("detection")})',
            fill=TEXT_DARK,
            font=f_val,
        )

    draw.text((24, height - 28), 'Portal SGI — Agente 01 · FMEA AIAG-VDA determinístico (calibração S/O/D sujeita à revisão técnica)', fill=TEXT_MUTED, font=f_sub)
    return _to_png(img)
