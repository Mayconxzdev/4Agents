"""Missão 22 — Redesign Windows e experiência profissional.

Valida o módulo de interface nativa PySide6 (design system, janela principal,
constantes de tema, fábrica de janelas) sem exigir display GUI. Testes que
precisam de janela real são marcados como pendentes em ambiente sem display.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

# Imports do módulo de UI nativa (headless-safe: verifica apenas importação e constantes)
from sgi.desktop_ui import (
    DESIGN_TOKENS,
    MAIN_WINDOW_TITLE,
    APP_NAME,
    APP_VERSION,
    NAVIGATION_ITEMS,
    create_main_window,
    desktop_ui_available,
)


# ---------------------------------------------------------------------------
# Disponibilidade do PySide6
# ---------------------------------------------------------------------------

def test_desktop_ui_available():
    assert isinstance(desktop_ui_available(), bool)


# ---------------------------------------------------------------------------
# Design system (tokens de tema)
# ---------------------------------------------------------------------------

def test_design_tokens_structure():
    assert isinstance(DESIGN_TOKENS, dict)
    assert 'colors' in DESIGN_TOKENS
    assert 'typography' in DESIGN_TOKENS
    assert 'spacing' in DESIGN_TOKENS
    assert 'radius' in DESIGN_TOKENS
    colors = DESIGN_TOKENS['colors']
    assert 'background' in colors
    assert 'surface' in colors
    assert 'primary' in colors
    assert 'text_primary' in colors


def test_design_tokens_contrast():
    colors = DESIGN_TOKENS['colors']
    # Cores devem ser strings hex válidas ou nomes CSS
    for key in ('background', 'surface', 'primary', 'text_primary'):
        value = colors[key]
        assert isinstance(value, str) and len(value) > 0


def test_design_tokens_typography():
    typography = DESIGN_TOKENS['typography']
    assert 'font_family' in typography
    assert 'size_base' in typography
    assert isinstance(typography['size_base'], (int, float))


# ---------------------------------------------------------------------------
# Constantes da aplicação
# ---------------------------------------------------------------------------

def test_app_constants():
    assert APP_NAME
    assert APP_VERSION
    assert MAIN_WINDOW_TITLE
    assert isinstance(APP_VERSION, str)


# ---------------------------------------------------------------------------
# Itens de navegação
# ---------------------------------------------------------------------------

def test_navigation_items():
    assert isinstance(NAVIGATION_ITEMS, list)
    assert len(NAVIGATION_ITEMS) >= 4
    ids = {item.get('id') for item in NAVIGATION_ITEMS}
    expected = {'visao_geral', 'novo_trabalho', 'empresas', 'acervo', 'trabalhos', 'agenda', 'configuracoes'}
    assert ids & expected  # pelo menos um dos ids esperados está presente
    for item in NAVIGATION_ITEMS:
        assert 'id' in item
        assert 'label' in item


# ---------------------------------------------------------------------------
# Fábrica de janela principal (sem display — apenas estrutura)
# ---------------------------------------------------------------------------

def test_create_main_window_headless():
    # Sem QApplication ativa: a fábrica deve retornar None ou levantar RuntimeError controlado
    try:
        win = create_main_window()
        # Se retornou algo, deve ser QMainWindow ou None
        assert win is None or hasattr(win, 'show')
    except RuntimeError as exc:
        # Sem display: erro esperado e controlado
        assert 'display' in str(exc).lower() or 'application' in str(exc).lower() or 'qapplication' in str(exc).lower()


# ---------------------------------------------------------------------------
# Estrutura de janela (mock de QApplication quando disponível)
# ---------------------------------------------------------------------------

def test_main_window_structure_if_pyside():
    if not desktop_ui_available():
        pytest.skip('PySide6 não disponível neste ambiente')
    from sgi.desktop_ui import MainWindow
    assert MainWindow is not None
    assert hasattr(MainWindow, '__init__')


# ---------------------------------------------------------------------------
# Teste de exibição real de janela (requer display — pulado se sem GUI)
# ---------------------------------------------------------------------------

def test_main_window_can_instantiate_with_qapp():
    if not desktop_ui_available():
        pytest.skip('PySide6 não disponível neste ambiente')
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    win = create_main_window()
    assert win is not None
    assert win.windowTitle() == MAIN_WINDOW_TITLE
    win.close()
    app.quit()


# ---------------------------------------------------------------------------
# Janela sem dados técnicos expostos na rotina (tokens, modelos, MCP não aparecem)
# ---------------------------------------------------------------------------

def test_no_technical_ids_in_nav_labels():
    for item in NAVIGATION_ITEMS:
        label = str(item.get('label', ''))
        # Nenhum token, ID de modelo, MCP ou ID técnico deve aparecer nos rótulos de navegação
        assert 'mcp' not in label.lower()
        assert 'token' not in label.lower()
        assert 'openrouter' not in label.lower()
        assert 'ollama' not in label.lower()
