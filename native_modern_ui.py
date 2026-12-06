"""Componentes visuais modernos para Portal SGI Professional 2.1.0.

Fornece estados vazios elegantes, indicadores de carregamento,
tratamento de erros humanizado, cards modernos e visualizadores.
Headless-safe: a importação funciona sem PySide6 instalado.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import importlib.util

_PYSIDE6 = bool(importlib.util.find_spec('PySide6'))

if _PYSIDE6:
    from PySide6.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve, QPoint
    from PySide6.QtGui import QColor, QPainter, QPen, QBrush, QFont, QPixmap
    from PySide6.QtWidgets import (
        QApplication, QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel,
        QPushButton, QProgressBar, QSizePolicy, QSpacerItem, QGraphicsDropShadowEffect,
        QFileDialog, QMessageBox, QScrollArea, QStackedWidget, QDialog,
        QDialogButtonBox, QGridLayout, QLineEdit, QPlainTextEdit,
    )


# ---------------------------------------------------------------------------
# Design tokens v2.1.0 — compartilhados com sgi/desktop_ui.py
# ---------------------------------------------------------------------------
_DESIGN_COLORS = {
    'background': '#FAFAFA',
    'surface': '#FFFFFF',
    'primary': '#0F4C5C',
    'primary_dark': '#0A313D',
    'accent': '#1B7F79',
    'text_primary': '#1A1A1A',
    'text_secondary': '#5A5A5A',
    'text_muted': '#8A8A8A',
    'border': '#E0E0E0',
    'error': '#B3261E',
    'error_bg': '#FDECEA',
    'warning': '#C77D0F',
    'warning_bg': '#FDF6EC',
    'success': '#2E7D32',
    'success_bg': '#EAF4EA',
    'info': '#0F4C5C',
    'info_bg': '#E7F3F3',
}
_DESIGN_TYPOGRAPHY = {
    'font_family': 'Segoe UI, system-ui, -apple-system, sans-serif',
    'size_base': 14,
    'size_small': 12,
    'size_large': 18,
    'size_heading': 24,
    'weight_normal': 400,
    'weight_medium': 500,
    'weight_semibold': 600,
}
_DESIGN_SPACING = {'xs': 4, 'sm': 8, 'md': 16, 'lg': 24, 'xl': 32, 'xxl': 48}
_DESIGN_RADIUS = {'sm': 4, 'md': 8, 'lg': 12}


# ---------------------------------------------------------------------------
# Utilitários
# ---------------------------------------------------------------------------

def _color(name: str) -> str:
    return _DESIGN_COLORS[name]


def shadow(widget, blur: int = 16, offset_y: int = 2, color: str = '#00000026'):
    """Adiciona uma sombra suave a um widget."""
    if not _PYSIDE6:
        return
    effect = QGraphicsDropShadowEffect()
    effect.setBlurRadius(blur)
    effect.setOffset(0, offset_y)
    effect.setColor(QColor(color))
    widget.setGraphicsEffect(effect)


# ---------------------------------------------------------------------------
# Estado vazio elegante
# ---------------------------------------------------------------------------

class EmptyState(QFrame):
    """Tela de estado vazio com ilustração textual, título, descrição e ação primária."""

    def __init__(
        self,
        title: str,
        subtitle: str,
        action_label: str | None = None,
        action_callback: Callable[[], None] | None = None,
        icon_emoji: str = '📭',
        parent=None,
    ):
        super().__init__(parent)
        self.setObjectName('empty_state')
        self.setMinimumHeight(320)
        self.setStyleSheet(f'''
            QFrame#empty_state {{background: transparent; border: none;}}
            QLabel#empty_title {{color: {_color("text_primary")}; font-size: {_DESIGN_TYPOGRAPHY["size_heading"]}px; font-weight: {_DESIGN_TYPOGRAPHY["weight_semibold"]};}}
            QLabel#empty_subtitle {{color: {_color("text_secondary")}; font-size: {_DESIGN_TYPOGRAPHY["size_base"]}px;}}
            QLabel#empty_icon {{font-size: 48px;}}
        ''')
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(_DESIGN_SPACING['md'])
        lay.setAlignment(Qt.AlignCenter)

        icon = QLabel(icon_emoji)
        icon.setObjectName('empty_icon')
        icon.setAlignment(Qt.AlignCenter)
        lay.addWidget(icon)

        title_lbl = QLabel(title)
        title_lbl.setObjectName('empty_title')
        title_lbl.setAlignment(Qt.AlignCenter)
        title_lbl.setWordWrap(True)
        title_lbl.setMinimumHeight(72)
        title_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        lay.addWidget(title_lbl)

        sub = QLabel(subtitle)
        sub.setObjectName('empty_subtitle')
        sub.setAlignment(Qt.AlignCenter)
        sub.setWordWrap(True)
        sub.setMaximumWidth(520)
        sub.setMinimumHeight(84)
        sub.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        lay.addWidget(sub)

        if action_label and action_callback:
            btn = QPushButton(action_label)
            btn.setObjectName('primary')
            btn.clicked.connect(action_callback)
            btn.setFixedWidth(220)
            lay.addWidget(btn, alignment=Qt.AlignCenter)


# ---------------------------------------------------------------------------
# Indicador de carregamento (spinner)
# ---------------------------------------------------------------------------

class LoadingSpinner(QWidget):
    """Spinner animado simples desenhado com QPainter."""

    def __init__(self, size: int = 32, color: str | None = None, parent=None):
        super().__init__(parent)
        self._angle = 0
        self._size = size
        self._color = QColor(color or _color('primary'))
        self.setFixedSize(size, size)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)

    def _tick(self):
        self._angle = (self._angle + 12) % 360
        self.update()

    def paintEvent(self, event):
        if not _PYSIDE6:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        pen = QPen(self._color, 3)
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        center = self._size // 2
        radius = center - 6
        painter.translate(center, center)
        painter.rotate(self._angle)
        painter.drawArc(-radius, -radius, radius * 2, radius * 2, 0, 270 * 16)

    def start(self):
        self._timer.start()
        self.show()

    def stop(self):
        self._timer.stop()
        self.hide()


class LoadingIndicator(QFrame):
    """Card de carregamento com spinner e mensagem."""

    def __init__(self, message: str = 'Carregando…', parent=None):
        super().__init__(parent)
        self.setObjectName('loading_indicator')
        self.setFixedWidth(300)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(_DESIGN_SPACING['md'])
        lay.setAlignment(Qt.AlignCenter)

        self.spinner = LoadingSpinner(size=36)
        lay.addWidget(self.spinner, alignment=Qt.AlignCenter)

        msg = QLabel(message)
        msg.setObjectName('loading_message')
        msg.setStyleSheet(f'''
            QLabel#loading_message {{color: {_color("text_primary")}; font-size: {_DESIGN_TYPOGRAPHY["size_base"]}px; font-weight: {_DESIGN_TYPOGRAPHY["weight_medium"]};}}
        ''')
        msg.setAlignment(Qt.AlignCenter)
        msg.setWordWrap(True)
        lay.addWidget(msg)

    def set_message(self, text: str):
        for child in self.findChildren(QLabel):
            if child.objectName() == 'loading_message':
                child.setText(text)


# ---------------------------------------------------------------------------
# Estado de erro humanizado
# ---------------------------------------------------------------------------

class ErrorState(QFrame):
    """Tela de erro com mensagem amigável, código de erro e ações de recuperação."""

    def __init__(
        self,
        title: str,
        message: str,
        error_code: str | None = None,
        actions: list[tuple[str, Callable[[], None]]] | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setObjectName('error_state')
        self.setStyleSheet(f'''
            QFrame#error_state {{background: {_color("error_bg")}; border: 1px solid {_color("error")}; border-radius: {_DESIGN_RADIUS["md"]}px;}}
            QLabel#error_title {{color: {_color("error")}; font-size: {_DESIGN_TYPOGRAPHY["size_large"]}px; font-weight: {_DESIGN_TYPOGRAPHY["weight_semibold"]};}}
            QLabel#error_message {{color: {_color("text_primary")}; font-size: {_DESIGN_TYPOGRAPHY["size_base"]}px;}}
            QLabel#error_code {{color: {_color("text_secondary")}; font-size: {_DESIGN_TYPOGRAPHY["size_small"]}px;}}
        ''')
        lay = QVBoxLayout(self)
        lay.setContentsMargins(_DESIGN_SPACING['lg'], _DESIGN_SPACING['lg'], _DESIGN_SPACING['lg'], _DESIGN_SPACING['lg'])
        lay.setSpacing(_DESIGN_SPACING['md'])

        icon = QLabel('⚠')
        icon.setStyleSheet(f'font-size: 32px; color: {_color("error")};')
        lay.addWidget(icon, alignment=Qt.AlignCenter)

        title_lbl = QLabel(title)
        title_lbl.setObjectName('error_title')
        title_lbl.setAlignment(Qt.AlignCenter)
        title_lbl.setWordWrap(True)
        lay.addWidget(title_lbl)

        msg = QLabel(message)
        msg.setObjectName('error_message')
        msg.setAlignment(Qt.AlignCenter)
        msg.setWordWrap(True)
        msg.setMaximumWidth(520)
        lay.addWidget(msg)

        if error_code:
            code = QLabel(f'Código: {error_code}')
            code.setObjectName('error_code')
            code.setAlignment(Qt.AlignCenter)
            lay.addWidget(code)

        if actions:
            btn_lay = QHBoxLayout()
            btn_lay.setSpacing(_DESIGN_SPACING['sm'])
            btn_lay.setAlignment(Qt.AlignCenter)
            for label, callback in actions:
                btn = QPushButton(label)
                btn.setFixedWidth(150)
                btn.clicked.connect(callback)
                btn_lay.addWidget(btn)
            lay.addLayout(btn_lay)


# ---------------------------------------------------------------------------
# Card moderno com sombra
# ---------------------------------------------------------------------------

class ModernCard(QFrame):
    """Card com sombra suave, borda arredondada e preenchimento consistente."""

    def __init__(self, title: str | None = None, subtitle: str | None = None, parent=None):
        super().__init__(parent)
        self.setObjectName('modern_card')
        self.setStyleSheet(f'''
            QFrame#modern_card {{background: {_color("surface")}; border: 1px solid {_color("border")}; border-radius: {_DESIGN_RADIUS["lg"]}px;}}
        ''')
        shadow(self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(_DESIGN_SPACING['lg'], _DESIGN_SPACING['lg'], _DESIGN_SPACING['lg'], _DESIGN_SPACING['lg'])
        lay.setSpacing(_DESIGN_SPACING['sm'])

        if title:
            t = QLabel(title)
            t.setStyleSheet(f'color: {_color("text_primary")}; font-size: {_DESIGN_TYPOGRAPHY["size_large"]}px; font-weight: {_DESIGN_TYPOGRAPHY["weight_semibold"]};')
            lay.addWidget(t)

        if subtitle:
            s = QLabel(subtitle)
            s.setStyleSheet(f'color: {_color("text_secondary")}; font-size: {_DESIGN_TYPOGRAPHY["size_base"]}px;')
            s.setWordWrap(True)
            lay.addWidget(s)

        self.content_layout = lay

    def add_widget(self, widget):
        self.content_layout.addWidget(widget)

    def add_layout(self, layout):
        self.content_layout.addLayout(layout)


# ---------------------------------------------------------------------------
# Botão primário com estado
# ---------------------------------------------------------------------------

class PrimaryButton(QPushButton):
    """Botão primário com hover, foco visível e estados de carregamento."""

    def __init__(self, text: str, callback: Callable[[], None] | None = None, parent=None):
        super().__init__(text, parent)
        self.setObjectName('primary_btn')
        self.setMinimumHeight(40)
        self._original_text = text
        if callback:
            self.clicked.connect(callback)

    def set_loading(self, loading: bool, message: str = 'Processando…'):
        self.setEnabled(not loading)
        self.setText(message if loading else self._original_text)


# ---------------------------------------------------------------------------
# Visualizador de documento (texto/imagem/PDF placeholder)
# ---------------------------------------------------------------------------

class DocumentViewer(QFrame):
    """Visualizador simples de documentos: texto, imagem ou placeholder de PDF."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('document_viewer')
        self.setStyleSheet(f'''
            QFrame#document_viewer {{background: {_color("surface")}; border: 1px solid {_color("border")}; border-radius: {_DESIGN_RADIUS["md"]}px;}}
        ''')
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet('QScrollArea {border: none; background: transparent;}')
        lay.addWidget(self.scroll)

        self.content = QLabel()
        self.content.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.content.setWordWrap(True)
        self.content.setStyleSheet(f'color: {_color("text_primary")}; font-size: {_DESIGN_TYPOGRAPHY["size_base"]}px; line-height: 1.6;')
        self.content.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.scroll.setWidget(self.content)

    def set_text(self, text: str):
        self.content.setText(text)

    def set_image_path(self, path: Path):
        if not _PYSIDE6:
            return
        pixmap = QPixmap(str(path))
        if not pixmap.isNull():
            self.content.setPixmap(pixmap.scaledToWidth(700, Qt.SmoothTransformation))
        else:
            self.content.setText(f'Imagem não pôde ser carregada: {path.name}')

    def set_pdf_placeholder(self, filename: str, size_bytes: int):
        self.content.setText(
            f'📄 {filename}\n\n'
            f'Documento PDF ({size_bytes / 1024:.1f} KB)\n'
            'Abra este arquivo em seu leitor de PDF padrão para visualizar.'
        )


# ---------------------------------------------------------------------------
# Página de erro geral (dialog)
# ---------------------------------------------------------------------------

def show_error_dialog(parent, title: str, message: str, details: str | None = None):
    """Exibe um diálogo de erro humanizado."""
    if not _PYSIDE6:
        return
    d = QDialog(parent)
    d.setWindowTitle(title)
    d.setMinimumWidth(500)
    lay = QVBoxLayout(d)

    icon = QLabel('⚠')
    icon.setStyleSheet(f'font-size: 32px; color: {_color("error")};')
    icon.setAlignment(Qt.AlignCenter)
    lay.addWidget(icon)

    t = QLabel(title)
    t.setStyleSheet(f'color: {_color("error")}; font-size: {_DESIGN_TYPOGRAPHY["size_large"]}px; font-weight: {_DESIGN_TYPOGRAPHY["weight_semibold"]};')
    t.setWordWrap(True)
    lay.addWidget(t)

    m = QLabel(message)
    m.setWordWrap(True)
    m.setStyleSheet(f'color: {_color("text_primary")}; font-size: {_DESIGN_TYPOGRAPHY["size_base"]}px;')
    lay.addWidget(m)

    if details:
        from PySide6.QtWidgets import QTextEdit
        details_edit = QTextEdit(details)
        details_edit.setReadOnly(True)
        details_edit.setMaximumHeight(150)
        details_edit.setStyleSheet(f'background: {_color("background")}; border: 1px solid {_color("border")};')
        lay.addWidget(QLabel('Detalhes:'))
        lay.addWidget(details_edit)

    bb = QDialogButtonBox(QDialogButtonBox.Ok)
    bb.accepted.connect(d.accept)
    lay.addWidget(bb)
    d.exec()


# ---------------------------------------------------------------------------
# Página de sucesso
# ---------------------------------------------------------------------------

class SuccessState(QFrame):
    """Tela de sucesso com ícone, título, descrição e ação opcional."""

    def __init__(
        self,
        title: str,
        subtitle: str,
        action_label: str | None = None,
        action_callback: Callable[[], None] | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setObjectName('success_state')
        self.setStyleSheet(f'''
            QFrame#success_state {{background: {_color("success_bg")}; border: 1px solid {_color("success")}; border-radius: {_DESIGN_RADIUS["md"]}px;}}
            QLabel#success_title {{color: {_color("success")}; font-size: {_DESIGN_TYPOGRAPHY["size_large"]}px; font-weight: {_DESIGN_TYPOGRAPHY["weight_semibold"]};}}
            QLabel#success_subtitle {{color: {_color("text_primary")}; font-size: {_DESIGN_TYPOGRAPHY["size_base"]}px;}}
        ''')
        lay = QVBoxLayout(self)
        lay.setContentsMargins(_DESIGN_SPACING['lg'], _DESIGN_SPACING['lg'], _DESIGN_SPACING['lg'], _DESIGN_SPACING['lg'])
        lay.setSpacing(_DESIGN_SPACING['md'])
        lay.setAlignment(Qt.AlignCenter)

        icon = QLabel('✓')
        icon.setStyleSheet(f'font-size: 48px; color: {_color("success")};')
        lay.addWidget(icon)

        t = QLabel(title)
        t.setObjectName('success_title')
        t.setAlignment(Qt.AlignCenter)
        t.setWordWrap(True)
        lay.addWidget(t)

        s = QLabel(subtitle)
        s.setObjectName('success_subtitle')
        s.setAlignment(Qt.AlignCenter)
        s.setWordWrap(True)
        s.setMaximumWidth(520)
        lay.addWidget(s)

        if action_label and action_callback:
            btn = QPushButton(action_label)
            btn.setObjectName('primary')
            btn.clicked.connect(action_callback)
            btn.setFixedWidth(220)
            lay.addWidget(btn, alignment=Qt.AlignCenter)


__all__ = [
    'EmptyState', 'LoadingSpinner', 'LoadingIndicator', 'ErrorState',
    'ModernCard', 'PrimaryButton', 'DocumentViewer', 'SuccessState',
    'show_error_dialog',
]
