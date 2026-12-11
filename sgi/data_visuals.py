"""Pure-Python + Pillow visual BI Dashboards & Data Quality charts for Agent 03."""
from __future__ import annotations

from io import BytesIO
from typing import Any

from PIL import Image, ImageDraw

from .quality_visuals import (
    ACCENT,
    AMBER,
    AMBER_BG,
    BG_SOFT,
    BG_WHITE,
    BLUE_LINE,
    BORDER,
    GREEN,
    GREEN_BG,
    GRID,
    PRIMARY,
    PRIMARY_LIGHT,
    RED,
    RED_BG,
    TEXT_DARK,
    TEXT_MUTED,
    _draw_dashed_h_line,
    _load_font,
    _to_png,
)


def _dashboard_subtitle(
    measurements: list[dict[str, Any]], target: float | None, *, join_mode: str = 'period'
) -> str:
    if join_mode == 'key':
        goal = 'meta definida' if target is not None else 'meta não definida'
        return f'Comparação por categoria; evolução temporal não aplicável; {goal}.'
    periods = {
        str(item.get('period') or item.get('key') or '').strip()
        for item in measurements
    } - {''}
    latest_mom = measurements[-1].get('mom_pct') if measurements else None
    goal = 'meta definida' if target is not None else 'meta não definida'
    if len(periods) <= 1 and latest_mom is None:
        availability = 'Período único' if periods else 'Sem períodos disponíveis'
        return f'{availability}; tendência e variação MoM não calculáveis; {goal}.'
    if len(periods) > 1:
        trend = 'Tendência disponível'
    else:
        trend = 'Tendência não calculável'
    mom = 'variação MoM disponível' if latest_mom is not None else 'variação MoM não calculável'
    return f'{trend}; {mom}; {goal}.'


def _dashboard_axis_bounds(values: list[float]) -> tuple[float, float]:
    lower, upper = min(values), max(values)
    span = upper - lower
    tolerance = max(abs(lower), abs(upper), 1.0) * 1e-9
    if span <= tolerance:
        padding = max(abs(lower) * 0.05, 1e-6)
        return lower - padding, upper + padding
    padding = span * 0.14
    return lower - padding, upper + padding


def _dashboard_value_precision(lower: float, upper: float) -> int:
    """Keep close, small values legible without adding needless decimal noise."""
    step = abs(upper - lower) / 4
    if step >= 1 or step == 0:
        return 2
    import math
    return max(2, min(8, math.ceil(-math.log10(step)) + 1))


def render_bi_dashboard_png(
    measurements: list[dict[str, Any]],
    *,
    title: str = 'Painel Executivo de Indicadores (BI)',
    company_name: str = '',
    unit: str = '',
    target: float | None = None,
    higher_is_better: bool = True,
    join_mode: str = 'period',
) -> bytes:
    """Render an executive BI KPI + trend line chart PNG with target line and MoM% cards."""
    width, height = 1320, 740
    img = Image.new('RGB', (width, height), BG_WHITE)
    draw = ImageDraw.Draw(img)

    f_title = _load_font(22, bold=True)
    f_sub = _load_font(13)
    f_card_lbl = _load_font(12, bold=True)
    f_card_val = _load_font(22, bold=True)
    f_axis = _load_font(11)

    draw.rectangle([(0, 0), (width, 72)], fill=PRIMARY)
    draw.text((24, 14), f'{title[:70]} — {company_name or "Portal SGI"}', fill=BG_WHITE, font=f_title)
    draw.text((24, 44), _dashboard_subtitle(measurements, target, join_mode=join_mode), fill=PRIMARY_LIGHT, font=f_sub)

    vals = [float(m.get('value', 0)) for m in measurements]
    periods = [str(m.get('period') or m.get('key') or '') for m in measurements]
    latest = measurements[-1] if measurements else {}
    latest_val = latest.get('value')
    mom = latest.get('mom_pct')
    avg_val = (sum(vals) / len(vals)) if vals else None
    t_status = latest.get('target_status') or ('Meta não definida' if target is None else '-')

    # Top KPI cards (4 cards)
    if join_mode == 'key':
        within_target = sum(
            1 for value in vals if target is not None and (
                value >= target if higher_is_better else value <= target
            )
        )
        meta_card = f'{within_target}/{len(vals)} dentro' if target is not None and vals else ('—' if target is None else 'Sem dados')
        cards = [
            ('CATEGORIAS', f'{len(vals)}', PRIMARY_LIGHT, PRIMARY),
            ('META POR CATEGORIA', meta_card, GREEN_BG if target is not None and within_target == len(vals) else (RED_BG if target is not None else BG_SOFT), GREEN if target is not None and within_target == len(vals) else (RED if target is not None else TEXT_MUTED)),
            ('MÉDIA DAS CATEGORIAS', f'{avg_val:,.2f} {unit}'.strip() if avg_val is not None else '-', BG_SOFT, TEXT_DARK),
            ('META', f'{target:,.2f} {unit}'.strip() if target is not None else 'Não definida', BG_SOFT, TEXT_MUTED),
        ]
    else:
        cards = [
            ('ÚLTIMO VALOR', f'{latest_val:,.2f} {unit}'.strip() if latest_val is not None else '-', PRIMARY_LIGHT, PRIMARY),
            ('VARIAÇÃO MoM', (f'{mom:+.2f}%' if mom is not None else '—'), BG_SOFT, ACCENT),
            ('MÉDIA DO PERÍODO', f'{avg_val:,.2f} {unit}'.strip() if avg_val is not None else '-', BG_SOFT, TEXT_DARK),
            (
                'STATUS DA META',
                str(t_status).upper(),
                GREEN_BG if 'atingida' in str(t_status) else (RED_BG if target is not None else BG_SOFT),
                GREEN if 'atingida' in str(t_status) else (RED if target is not None else TEXT_MUTED),
            ),
        ]
    cw = 292
    for idx, (clbl, cval, bg, fg) in enumerate(cards):
        cx1 = 28 + idx * (cw + 22)
        cy1 = 92
        draw.rounded_rectangle([(cx1, cy1), (cx1 + cw, cy1 + 88)], radius=10, fill=bg, outline=BORDER, width=1)
        draw.text((cx1 + 14, cy1 + 12), clbl, fill=TEXT_MUTED, font=f_card_lbl)
        draw.text((cx1 + 14, cy1 + 38), str(cval)[:22], fill=fg, font=f_card_val)

    # Chart box
    left, right, top, bottom = 95, width - 110, 220, 660
    draw.rectangle([(left, top), (right, bottom)], fill=BG_SOFT, outline=BORDER, width=1)
    if not vals:
        draw.text((left + 20, (top + bottom) // 2), 'Sem pontos numéricos para plotar.', fill=TEXT_MUTED, font=f_sub)
        return _to_png(img)

    scale_vals = list(vals)
    if target is not None:
        scale_vals.append(float(target))
    vmin, vmax = _dashboard_axis_bounds(scale_vals)
    decimals = _dashboard_value_precision(vmin, vmax)

    def y_of(v: float) -> int:
        return int(bottom - ((v - vmin) / (vmax - vmin)) * (bottom - top))

    for i in range(5):
        gv = vmin + (vmax - vmin) * (i / 4.0)
        gy = y_of(gv)
        draw.line([(left, gy), (right, gy)], fill=GRID, width=1)
        draw.text((16, gy - 7), f'{gv:,.{decimals}f}', fill=TEXT_MUTED, font=f_axis)

    if target is not None:
        yt = y_of(float(target))
        _draw_dashed_h_line(draw, left, right, yt, RED, width=2)
        draw.text((right + 8, yt - 7), f'Meta={target:,.{decimals}f}', fill=RED, font=f_axis)

    n = len(vals)
    pts = []
    for idx, v in enumerate(vals):
        px = left + 26 + int((idx / max(1, n - 1)) * max(1, (right - left - 52)))
        py = y_of(v)
        pts.append((px, py))
    if join_mode == 'key':
        category_width = max(1, (right - left - 52) // max(1, n))
        bar_width = min(48, max(10, int(category_width * 0.62)))
        for idx, (px, py) in enumerate(pts):
            draw.rectangle(
                [(px - bar_width // 2, py), (px + bar_width // 2, bottom - 1)],
                fill=PRIMARY,
            )
    elif len(pts) >= 2:
        draw.line(pts, fill=BLUE_LINE, width=3)

    step_x = max(1, n // 12)
    for idx, (px, py) in enumerate(pts):
        draw.ellipse([(px - 5, py - 5), (px + 5, py + 5)], fill=PRIMARY, outline=BG_WHITE, width=2)
        draw.text((px - 24, py - 20), f'{vals[idx]:,.{decimals}f}', fill=TEXT_DARK, font=f_axis)
        if idx == 0 or idx == n - 1 or idx % step_x == 0:
            draw.text((px - 22, bottom + 8), periods[idx][:10], fill=TEXT_MUTED, font=f_axis)

    draw.text((24, height - 30), 'Portal SGI — Agente 03 (BI e Indicadores) · Cálculos rastreáveis até as células/registros de origem', fill=TEXT_MUTED, font=f_axis)
    return _to_png(img)


def render_data_quality_png(datasets_quality: list[dict[str, Any]], *, company_name: str = '') -> bytes:
    """Render a visual data-quality audit chart per dataset/sheet."""
    items = list(datasets_quality or [])
    width = 1240
    row_h = 54
    height = max(340, 145 + len(items) * row_h + 55)
    img = Image.new('RGB', (width, height), BG_WHITE)
    draw = ImageDraw.Draw(img)

    f_title = _load_font(22, bold=True)
    f_sub = _load_font(13)
    f_lbl = _load_font(12, bold=True)
    f_val = _load_font(12)

    draw.rectangle([(0, 0), (width, 72)], fill=PRIMARY)
    draw.text((24, 14), f'AUDITORIA DE QUALIDADE DE DADOS (ETL) — {company_name or "Portal SGI"}', fill=BG_WHITE, font=f_title)
    draw.text((24, 44), 'Diagnóstico automático por planilha/aba: faltantes, duplicidades, conflitos de unidade e contradições.', fill=PRIMARY_LIGHT, font=f_sub)

    if not items:
        draw.text((24, 120), 'Nenhuma fonte tabular auditada.', fill=TEXT_MUTED, font=f_lbl)
        return _to_png(img)

    for idx, ds in enumerate(items):
        y = 104 + idx * row_h
        qi = ds.get('quality_issues') or {}
        miss = int(qi.get('missing_count') or 0)
        dups = len(qi.get('duplicate_rows') or [])
        units = len(qi.get('unit_conflicts') or [])
        contra = len(qi.get('contradictory_records') or [])
        total_issues = miss + dups + units + contra

        lbl = f"{ds.get('filename', '')} [{ds.get('sheet') or 'principal'}] (cab. linha {ds.get('header_row', 1)}, {ds.get('rows_count', 0)} lin.)"
        if draw.textbbox((0, 0), lbl, font=f_lbl)[2] > 490:
            candidate = lbl
            while candidate and draw.textbbox((0, 0), candidate + '…', font=f_lbl)[2] > 490:
                candidate = candidate[:-1]
            lbl = candidate.rstrip() + '…'
        draw.text((24, y + 12), lbl, fill=TEXT_DARK, font=f_lbl)

        bg = RED_BG if (units > 0 or contra > 0) else (AMBER_BG if total_issues > 0 else GREEN_BG)
        fg = RED if (units > 0 or contra > 0) else (AMBER if total_issues > 0 else GREEN)
        badge_txt = f'Faltantes: {miss}  |  Duplicadas: {dups}  |  Unidades: {units}  |  Contradições: {contra}'
        draw.rounded_rectangle([(540, y + 6), (width - 28, y + 38)], radius=8, fill=bg, outline=fg, width=1)
        draw.text((556, y + 14), badge_txt, fill=fg, font=f_val)

    draw.text((24, height - 28), 'Portal SGI — Agente 03 · Qualidade de dados verificada antes dos cálculos cruzados', fill=TEXT_MUTED, font=f_sub)
    return _to_png(img)
