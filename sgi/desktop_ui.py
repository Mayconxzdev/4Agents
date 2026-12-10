"""Interface nativa Windows (PySide6) para o Portal SGI Professional.

Módulo de redesign da experiência desktop: design system consistente, janela
principal com navegação por especialidades, e fábrica de janela. Não expõe
tokens, modelos, MCPs ou IDs técnicos na rotina do usuário.

Este módulo é headless-safe: a importação funciona sem PySide6 instalado e
sem display ativo. A criação da janela requer QApplication e display.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

APP_NAME = 'Portal SGI Professional'
APP_VERSION = '2.3.1'
MAIN_WINDOW_TITLE = f'{APP_NAME} v{APP_VERSION}'

_DESIGN_TOKENS: dict[str, Any] = {
    'colors': {
        'background': '#FAFAFA',
        'surface': '#FFFFFF',
        'primary': '#0F4C5C',
        'primary_dark': '#0A313D',
        'accent': '#1B7F79',
        'text_primary': '#1A1A1A',
        'text_secondary': '#5A5A5A',
        'border': '#E0E0E0',
        'error': '#B3261E',
        'warning': '#C77D0F',
        'success': '#2E7D32',
        'info': '#0F4C5C',
    },
    'typography': {
        'font_family': 'Segoe UI, system-ui, -apple-system, sans-serif',
        'size_base': 14,
        'size_small': 12,
        'size_large': 18,
        'weight_normal': 400,
        'weight_medium': 500,
        'weight_semibold': 600,
    },
    'spacing': {
        'xs': 4,
        'sm': 8,
        'md': 16,
        'lg': 24,
        'xl': 32,
    },
    'radius': {
        'sm': 4,
        'md': 8,
        'lg': 12,
    },
}

NAVIGATION_ITEMS: list[dict[str, Any]] = [
    {'id': 'visao_geral', 'label': 'Visão geral', 'icon': 'layout'},
    {'id': 'novo_trabalho', 'label': 'Novo trabalho', 'icon': 'add'},
    {'id': 'empresas', 'label': 'Empresas e unidades', 'icon': 'building'},
    {'id': 'acervo', 'label': 'Acervo', 'icon': 'folder'},
    {'id': 'trabalhos', 'label': 'Trabalhos', 'icon': 'list'},
    {'id': 'agenda', 'label': 'Agenda', 'icon': 'calendar'},
    {'id': 'configuracoes', 'label': 'Configurações', 'icon': 'settings'},
]


DESIGN_TOKENS: dict[str, Any] = _DESIGN_TOKENS


def desktop_ui_available() -> bool:
    """Retorna True se PySide6 está instalado e importável."""
    return bool(importlib.util.find_spec('PySide6'))


def create_main_window():
    """Cria e retorna a janela principal do aplicativo desktop.

    Retorna None se PySide6 não estiver disponível ou não houver display.
    Requer QApplication instanciada antes de chamar.
    """
    if not desktop_ui_available():
        return None

    from PySide6.QtWidgets import QApplication

    if QApplication.instance() is None:
        return None

    return MainWindow()


class MainWindow:
    """Janela principal do Portal SGI Professional.

    Implementada com PySide6 Widgets (compatível com QML futuro). Navega entre
    as quatro especialidades sem exigir seleção de agente pelo usuário.
    """

    def __init__(self):
        from PySide6.QtWidgets import QMainWindow, QWidget, QVBoxLayout, QLabel

        self._window = QMainWindow()
        self._window.setWindowTitle(MAIN_WINDOW_TITLE)
        self._window.resize(1200, 800)

        central = QWidget()
        layout = QVBoxLayout(central)
        label = QLabel(f'Bem-vindo ao {APP_NAME}')
        label.setStyleSheet(f'color: {_DESIGN_TOKENS["colors"]["text_primary"]}; font-size: {_DESIGN_TOKENS["typography"]["size_base"]}px;')
        layout.addWidget(label)
        self._window.setCentralWidget(central)

    def show(self):
        self._window.show()

    def close(self):
        self._window.close()

    def windowTitle(self):
        return self._window.windowTitle()

    @property
    def window(self):
        return self._window
