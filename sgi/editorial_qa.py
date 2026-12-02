"""Real-Render Visual QA engine for Portal SGI editorial deliverables.

Renders PDFs via pypdfium2 (no Poppler needed), audits blank pages, safe-margin bleed,
PPTX shape overlaps / text overflow, WCAG 2.2 AA profile contrast, and optionally
renders HTML dashboards, SVG diagrams and PPTX slide previews to PNG for human/visual inspection.
"""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, ImageStat
from pptx import Presentation

from .editorial_design import EditorialProfile, render_pptx_preview_html


def render_pdf_to_pngs(pdf_bytes: bytes, output_dir: str | Path | None = None, *, prefix: str = 'page', scale: float = 1.6) -> list[dict[str, Any]]:
    """Render every page of a PDF using pypdfium2 into PIL Images (and optionally PNG files)."""
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(pdf_bytes)
    out_path = Path(output_dir) if output_dir else None
    if out_path:
        out_path.mkdir(parents=True, exist_ok=True)
    rendered: list[dict[str, Any]] = []
    try:
        for idx in range(len(doc)):
            page = doc[idx]
            bitmap = page.render(scale=scale)
            img = bitmap.to_pil().convert('RGB')
            saved_path = None
            if out_path:
                saved_path = out_path / f'{prefix}_{idx + 1:02d}.png'
                img.save(str(saved_path))
            rendered.append({
                'page': idx + 1,
                'width': img.width,
                'height': img.height,
                'image': img,
                'path': str(saved_path) if saved_path else None,
            })
            page.close()
    finally:
        doc.close()
    return rendered


def audit_pdf_visual_quality(
    pdf_bytes: bytes,
    *,
    output_dir: str | Path | None = None,
    prefix: str = 'pdf_page',
    min_pages: int = 1,
    max_pages: int = 40,
    safe_margin_px: int = 14,
) -> dict[str, Any]:
    """Render every PDF page and inspect blank pages, outer-edge bleed and whitespace balance."""
    pages = render_pdf_to_pngs(pdf_bytes, output_dir=output_dir, prefix=prefix)
    issues: list[str] = []
    page_metrics: list[dict[str, Any]] = []

    if len(pages) < min_pages:
        issues.append(f'Número de páginas ({len(pages)}) abaixo do mínimo esperado ({min_pages}).')
    if len(pages) > max_pages:
        issues.append(f'Número de páginas ({len(pages)}) acima do orçamento máximo ({max_pages}).')

    for p in pages:
        img: Image.Image = p['image']
        w, h = img.size
        stat = ImageStat.Stat(img)
        stddev = round(sum(stat.stddev) / 3.0, 2)
        is_blank = stddev < 2.2
        if is_blank:
            issues.append(f'Página {p["page"]} parece vazia ou quase em branco (desvio padrão {stddev}).')

        # Check outer edge strip (safe_margin_px) for unintentional text/table bleed
        gray = img.convert('L')
        strips = [
            ('top', gray.crop((0, 0, w, safe_margin_px))),
            ('bottom', gray.crop((0, h - safe_margin_px, w, h))),
            ('left', gray.crop((0, 0, safe_margin_px, h))),
            ('right', gray.crop((w - safe_margin_px, 0, w, h))),
        ]
        bleed_edges = []
        for edge_name, strip in strips:
            pixels = list(strip.get_flattened_data() if hasattr(strip, 'get_flattened_data') else strip.getdata())
            dark_ratio = sum(1 for px in pixels if px < 220) / max(1, len(pixels))
            if dark_ratio > 0.08:
                bleed_edges.append(f'{edge_name} ({dark_ratio * 100:.1f}%)')
        if bleed_edges:
            issues.append(f'Página {p["page"]}: possível corte ou invasão de margem em {", ".join(bleed_edges)}.')

        # Measure non-white content coverage to catch overcrowded or nearly empty pages
        all_px = list(gray.get_flattened_data() if hasattr(gray, 'get_flattened_data') else gray.getdata())
        ink_ratio = round(sum(1 for px in all_px if px < 245) / max(1, len(all_px)), 3)
        page_metrics.append({
            'page': p['page'],
            'width': w,
            'height': h,
            'stddev': stddev,
            'ink_ratio': ink_ratio,
            'bleed_edges': bleed_edges,
            'path': p['path'],
        })

    return {
        'passed': len(issues) == 0,
        'page_count': len(pages),
        'issues': issues,
        'pages': page_metrics,
    }


def audit_pptx_visual_quality(pptx_bytes: bytes) -> dict[str, Any]:
    """Audit PPTX slides for text-box collisions, out-of-bounds shapes, empty slides and text-wall overflow."""
    prs = Presentation(BytesIO(pptx_bytes))
    sw = int(prs.slide_width)
    sh = int(prs.slide_height)
    issues: list[str] = []
    slide_reports: list[dict[str, Any]] = []

    for s_idx, slide in enumerate(prs.slides, 1):
        text_boxes: list[tuple[str, int, int, int, int]] = []
        total_chars = 0
        has_notes = False
        try:
            if slide.has_notes_slide and (slide.notes_slide.notes_text_frame.text or '').strip():
                has_notes = True
        except Exception:
            pass

        for sh_obj in slide.shapes:
            left, top, width, height = int(sh_obj.left), int(sh_obj.top), int(sh_obj.width), int(sh_obj.height)
            # Ignore full-slide background shapes when checking text-box bounds & overlaps
            is_bg = width >= sw * 0.95 and height >= sh * 0.95
            if not is_bg and (left < -10000 or top < -10000 or left + width > sw + 25000 or top + height > sh + 25000):
                issues.append(f'Slide {s_idx}: forma "{sh_obj.name}" ultrapassa os limites da tela.')

            if sh_obj.has_text_frame and not is_bg:
                txt = (sh_obj.text_frame.text or '').strip()
                if txt:
                    total_chars += len(txt)
                    text_boxes.append((sh_obj.name, left, top, left + width, top + height))
                    # Estimate vertical capacity to catch real text overflow
                    h_in = height / 914400.0
                    w_in = max(0.5, width / 914400.0)
                    paras = [p for p in sh_obj.text_frame.paragraphs if (p.text or '').strip()]
                    pad_in = ((sh_obj.text_frame.margin_top or 0) + (sh_obj.text_frame.margin_bottom or 0)) / 914400.0
                    est_height_in = pad_in
                    for pi, p in enumerate(paras):
                        pt = p.font.size.pt if p.font.size else 16.0
                        chars_per_line = max(10, int((w_in * 72.0) / (pt * 0.56)))
                        lines = max(1, (len(p.text.strip()) + chars_per_line - 1) // chars_per_line)
                        est_height_in += lines * (pt * 1.32 / 72.0) + (0.08 if pi > 0 else 0.0)
                    if est_height_in > h_in * 1.25:
                        issues.append(
                            f'Slide {s_idx}: caixa "{sh_obj.name}" pode estourar altura ({est_height_in:.2f}" estimados em {h_in:.2f}").'
                        )

        # Pairwise overlap check between text-bearing shapes
        for i in range(len(text_boxes)):
            n1, x1a, y1a, x1b, y1b = text_boxes[i]
            for j in range(i + 1, len(text_boxes)):
                n2, x2a, y2a, x2b, y2b = text_boxes[j]
                ox = max(0, min(x1b, x2b) - max(x1a, x2a))
                oy = max(0, min(y1b, y2b) - max(y1a, y2a))
                if ox > 50000 and oy > 50000:
                    issues.append(f'Slide {s_idx}: sobreposição detectada entre "{n1}" e "{n2}".')

        if total_chars == 0:
            issues.append(f'Slide {s_idx}: slide sem texto visível.')
        if total_chars > 950:
            issues.append(f'Slide {s_idx}: densidade excessiva ({total_chars} caracteres — risco de parede de texto).')

        slide_reports.append({
            'slide': s_idx,
            'text_boxes': len(text_boxes),
            'total_chars': total_chars,
            'has_speaker_notes': has_notes,
        })

    return {
        'passed': len(issues) == 0,
        'slide_count': len(prs.slides),
        'issues': issues,
        'slides': slide_reports,
    }


def audit_editorial_profile_wcag(profile: EditorialProfile) -> dict[str, Any]:
    """Verify WCAG 2.2 AA contrast thresholds across every color pair in an EditorialProfile."""
    failures: list[str] = []
    for pair_name, ratio in profile.wcag_checks.items():
        if ratio < 4.5:
            failures.append(f'{pair_name}: contraste {ratio}:1 abaixo do mínimo WCAG AA (4.5:1)')
    return {
        'passed': len(failures) == 0,
        'checks': dict(profile.wcag_checks),
        'failures': failures,
    }


def render_html_artifacts_to_pngs(
    items: list[tuple[str, str, tuple[int, int]]],
    output_dir: str | Path,
) -> list[str]:
    """Render standalone HTML documents (dashboards, SVGs, PPTX slide previews) to PNGs using Playwright."""
    from playwright.sync_api import sync_playwright

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            for filename, html_content, (vw, vh) in items:
                page = browser.new_page(viewport={'width': vw, 'height': vh})
                page.set_content(html_content, wait_until='load')
                target = out_dir / filename
                page.screenshot(path=str(target), full_page=True)
                saved.append(str(target))
                page.close()
        finally:
            browser.close()
    return saved


def render_pptx_to_preview_pngs(pptx_bytes: bytes, output_dir: str | Path, *, prefix: str = 'slide') -> list[str]:
    """Render every PPTX slide preview HTML to a 1280x720 PNG for real visual inspection."""
    html_pages = render_pptx_preview_html(pptx_bytes)
    items = [(f'{prefix}_{idx:02d}.png', html, (1280, 720)) for idx, html in enumerate(html_pages, 1)]
    return render_html_artifacts_to_pngs(items, output_dir)
