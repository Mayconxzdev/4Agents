from __future__ import annotations

import pytest
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QPushButton

from native_main import Window
from native_ux_polish import apply_ux_theme, build_stylesheet
from sgi.native_service import Service


@pytest.mark.parametrize(
    ("website", "recent_request"),
    [
        ("", ""),
        ("https://" + "a" * 256 + ".example.org/" + "b" * 64, ""),
        ("", "x" * 500),
    ],
    ids=["empty-home", "long-company-url", "long-recent-request"],
)
@pytest.mark.parametrize("font_scale", [1.0, 1.3], ids=["normal-text", "large-text"])
def test_compact_home_fits_viewport_without_horizontal_scroll(
    tmp_path, monkeypatch, website, recent_request, font_scale
):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    previous_style = app.style().objectName()
    previous_stylesheet = app.styleSheet()
    previous_font = app.font()
    app.setStyleSheet(build_stylesheet(font_scale=font_scale))
    app.setFont(QFont("Segoe UI", max(9, round(10 * font_scale))))
    service = Service(tmp_path / "data")
    monkeypatch.setattr(service, "discover_ai", lambda: [])
    company_id = service.add_company(
        "Empresa Sintética QA Responsiva", website=website
    )
    jobs = []
    if recent_request:
        jobs = [{"id": 99, "company_id": company_id, "request": recent_request, "status": "paused"}]
    monkeypatch.setattr(service, "jobs", lambda cid, *, scope_id=None: jobs)
    window = Window(service)
    window.timer.stop()

    try:
        apply_ux_theme(window, {"font_scale": font_scale, "high_contrast": False})
        window.reload_companies(company_id)
        window.home()
        window.resize(890, 620)
        window.show()
        app.processEvents()

        assert window.scroll.horizontalScrollBar().maximum() == 0
        assert window.page.width() <= window.scroll.viewport().width()
        assert window.coop_input.width() >= 200

        overflowing = []
        for button in window.page.findChildren(QPushButton):
            if not button.isVisible():
                continue
            x = button.mapTo(window.page, button.rect().topLeft()).x()
            if x < 0 or x + button.width() > window.page.width():
                overflowing.append(button.text())
        assert overflowing == []
    finally:
        window.timer.stop()
        window.pool.waitForDone(5000)
        window.hide()
        service.close()
        app.setStyle(previous_style)
        app.setStyleSheet(previous_stylesheet)
        app.setFont(previous_font)


def test_theme_uses_a_real_windows_font_family_name():
    stylesheet = build_stylesheet()

    assert "font-family:'Segoe UI';" in stylesheet
    assert "'Segoe UI, system-ui, -apple-system, sans-serif'" not in stylesheet
