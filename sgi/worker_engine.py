"""CPU-heavy PDF rasterization used by both the worker and the local fallback."""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from .worker_protocol import Artifact, WorkerCancelled, WorkerError, file_checksum

MAX_PAGE_PIXELS = 40_000_000


def page_count(path: Path) -> int:
    import pypdfium2 as pdfium
    document = pdfium.PdfDocument(str(path))
    try:
        return len(document)
    finally:
        document.close()


def render_pdf(input_path: Path, output_dir: Path, *, dpi: int = 144, max_pages: int = 30,
               on_progress: Callable[[str, int, int], None] | None = None,
               is_cancelled: Callable[[], bool] | None = None) -> list[Artifact]:
    """Render up to ``max_pages`` pages to PNG and return their checksums."""
    import pypdfium2 as pdfium

    input_path, output_dir = Path(input_path), Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    document = pdfium.PdfDocument(str(input_path))
    artifacts: list[Artifact] = []
    try:
        total = len(document)
        pages = min(total, max_pages)
        if pages == 0:
            raise WorkerError('invalid_input', 'PDF sem paginas.')
        scale = dpi / 72.0
        for index in range(pages):
            if is_cancelled is not None and is_cancelled():
                raise WorkerCancelled()
            page = document[index]
            try:
                width, height = page.get_size()
                if width * scale * height * scale > MAX_PAGE_PIXELS:
                    raise WorkerError('page_too_large', f'Pagina {index + 1} acima do limite de pixels.')
                bitmap = page.render(scale=scale)
                image = bitmap.to_pil()
                name = f'pagina-{index + 1:03d}.png'
                target = output_dir / name
                image.save(target, format='PNG')
                image.close()
            finally:
                page.close()
            artifacts.append(Artifact(name=name, sha256=file_checksum(target),
                                      bytes=target.stat().st_size))
            if on_progress is not None:
                on_progress('renderizando', 5 + int(90 * (index + 1) / pages), index + 1)
    finally:
        document.close()
    return artifacts
