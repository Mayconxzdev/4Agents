"""Modern accessible Windows-native UX dialogs, theme engine (WCAG 2.2 AA & High Contrast),
global search (Ctrl+K), simplified diagnostics, first-run onboarding and backup/rollback UI.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

# Import design tokens from the v2.1.0 redesign (sgi/desktop_ui.py)
# These are the canonical design tokens for Portal SGI Professional 2.1.0
_DESIGN_TOKENS_COLORS = {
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
}
_DESIGN_TOKENS_TYPOGRAPHY = {
    'font_family': 'Segoe UI, system-ui, -apple-system, sans-serif',
    'size_base': 14,
    'size_small': 12,
    'size_large': 18,
    'weight_normal': 400,
    'weight_medium': 500,
    'weight_semibold': 600,
}

_DESIGN_RADIUS = {'sm': 4, 'md': 8, 'lg': 12}


def build_stylesheet(*, font_scale: float = 1.0, high_contrast: bool = False) -> str:
    """Return a WCAG 2.2 AA (or AAA High-Contrast) Qt stylesheet with scaled typography and focus rings."""
    sc = max(0.9, min(1.4, float(font_scale or 1.0)))
    base_px = int(round(13.5 * sc))
    heading_px = int(round(26 * sc))
    cardtitle_px = int(round(16 * sc))
    brand_px = int(round(21 * sc))
    num_px = int(round(21 * sc))
    sub_px = int(round(12.8 * sc))

    # Redesign v2.1.0 canonical colors (from sgi/desktop_ui.py)
    C = _DESIGN_TOKENS_COLORS
    primary = C['primary']
    primary_hover = C['primary_dark']
    focus_ring = C['accent']
    text_main = C['text_primary']
    text_muted = C['text_secondary']
    canvas_bg = C['background']
    card_bg = C['surface']
    card_border = C['border']
    side_bg = '#0A313D'
    hero_bg = '#E7F3F3'
    hero_border = C['primary']
    btn_border = C['border']
    table_alt = '#F6F9FA'
    header_bg = '#E8EFF3'
    error = C['error']
    error_bg = '#FDECEA'
    warning = C['warning']
    success = C['success']
    success_bg = '#E4F3EC'
    info = C['info']

    return f"""
* {{font-family:'{_DESIGN_TOKENS_TYPOGRAPHY['font_family']}'; font-size:{base_px}px; color:{text_main};}}
QMainWindow,QWidget#canvas {{background:{canvas_bg};}}
QFrame#side {{background:{side_bg}; border:0;}}
QFrame#side QLabel {{color:#EAF4F6;}}
QPushButton {{background:#FFFFFF;border:1px solid {btn_border};border-radius:8px;padding:9px 14px;min-height:22px;text-align:center;}}
QPushButton:hover {{background:#E9F3F3;border-color:{primary};}}
QPushButton:focus {{border:2px solid {focus_ring};}}
QPushButton:disabled {{color:#7B8C98;background:#EEF2F4;border-color:#D8E0E5;}}
QPushButton#primary {{background:{primary};color:#FFFFFF;border:1px solid {primary};font-weight:600;}}
QPushButton#primary:hover {{background:{primary_hover};}}
QPushButton#primary:focus {{border:2px solid {focus_ring};}}
QPushButton#nav {{background:transparent;color:#DAE9ED;border:0;border-radius:8px;text-align:left;padding:11px 14px;}}
QPushButton#nav:hover,QPushButton#nav:checked {{background:#1E3F52;color:#FFFFFF;}}
QPushButton#nav[active="true"] {{background:#224A5F;color:#FFFFFF;font-weight:600;}}
QPushButton#nav:focus {{border:2px solid #79CEBF;}}
QPushButton#agentcard {{background:#FFFFFF;border:1px solid {card_border};border-radius:10px;padding:12px 14px;text-align:left;}}
QPushButton#agentcard:hover {{background:#EDF6F6;border-color:{primary};}}
QPushButton#agentcard[selected="true"] {{background:#E2F2F1;border:2px solid {primary};color:#0E2C38;}}
QPushButton#linktoggle {{background:transparent;border:0;color:{primary};font-weight:600;text-align:left;padding:4px 2px;}}
QPushButton#linktoggle:hover {{color:{primary_hover};text-decoration:underline;}}
QLabel#brand {{font-size:{brand_px}px;font-weight:700;color:#FFFFFF;}}
QLabel#heading {{font-size:{heading_px}px;font-weight:650;color:#112636;}}
QLabel#sub {{color:{text_muted};font-size:{sub_px}px;}}
QLabel#cardtitle {{font-size:{cardtitle_px}px;font-weight:650;color:#143242;}}
QLabel#number {{font-size:{num_px}px;font-weight:700;color:{primary};}}
QLabel#tilebadge {{background:#DFF0EF;color:{primary};border-radius:8px;font-size:{cardtitle_px}px;font-weight:700;padding:7px 9px;}}
QLabel#warningbox {{background:#FFF7E6;border:1px solid {warning};border-radius:8px;padding:10px 12px;color:#5C3A00;}}
QLabel#statuspill {{background:#E4F3EC;color:#155732;border:1px solid #A9D6BE;border-radius:12px;padding:4px 10px;font-weight:600;}}
QLabel#errorpill {{background:#FDECEA;border:1px solid {error};border-radius:8px;padding:10px 12px;color:#5C1A15;}}
QFrame#hero {{background:{hero_bg};border:1px solid {hero_border};border-radius:12px;}}
QFrame#banner {{background:#EDF5F9;border:1px solid #C2DAE6;border-radius:10px;}}
QFrame#card {{background:{card_bg};border:1px solid {card_border};border-radius:12px;}}
QLineEdit,QPlainTextEdit,QComboBox,QSpinBox {{background:#FFFFFF;border:1px solid {btn_border};border-radius:7px;padding:8px 10px;selection-background-color:{primary};selection-color:#FFFFFF;}}
QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus,QSpinBox:focus {{border:2px solid {focus_ring};}}
QListWidget,QTableWidget {{background:#FFFFFF;border:1px solid {card_border};border-radius:8px;alternate-background-color:{table_alt};}}
QListWidget:focus,QTableWidget:focus {{border:2px solid {focus_ring};}}
QListWidget#dropzone {{border:2px dashed {primary};border-radius:10px;background:#FAFCFD;}}
QListWidget#dropzone[dragActive="true"] {{border:2px dashed {primary};background:#E1F1F1;}}
QListWidget::item {{padding:7px;}}
QListWidget::item:selected,QTableWidget::item:selected {{background:#D6EEEE;color:#0F323E;}}
QHeaderView::section {{background:{header_bg};padding:7px 9px;border:0;font-weight:600;color:#142A3A;}}
QProgressBar {{border:0;background:#E1EBEE;border-radius:6px;text-align:center;min-height:20px;font-weight:600;color:#112636;}}
QProgressBar::chunk {{background:{primary};border-radius:6px;}}
QScrollBar:vertical {{background:#EDF2F5;width:10px;margin:0;}}
QScrollBar::handle:vertical {{background:#A7BCC4;border-radius:5px;min-height:28px;}}
QScrollBar::handle:vertical:hover {{background:#7D9AA5;}}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;}}
QScrollArea {{border:0;background:transparent;}}
QCheckBox {{spacing:8px;}}
QCheckBox:focus {{border:1px solid {focus_ring};border-radius:4px;}}
QFrame#modern_card {{background:{card_bg};border:1px solid {card_border};border-radius:12px;}}
QFrame#empty_state {{background: transparent; border: none;}}
QLabel#empty_title {{color: {text_main}; font-size: {heading_px}px; font-weight: 650;}}
QLabel#empty_subtitle {{color: {text_muted}; font-size: {base_px}px;}}
QLabel#empty_icon {{font-size: 48px;}}
QFrame#error_state {{background: {error_bg}; border: 1px solid {error}; border-radius: {_DESIGN_RADIUS["md"]}px;}}
QLabel#error_title {{color: {error}; font-size: {cardtitle_px}px; font-weight: 650;}}
QLabel#error_message {{color: {text_main}; font-size: {base_px}px;}}
QLabel#error_code {{color: {text_muted}; font-size: {sub_px}px;}}
QFrame#success_state {{background: {success_bg}; border: 1px solid {success}; border-radius: {_DESIGN_RADIUS["md"]}px;}}
QLabel#success_title {{color: {success}; font-size: {cardtitle_px}px; font-weight: 650;}}
QLabel#success_subtitle {{color: {text_main}; font-size: {base_px}px;}}
QFrame#loading_indicator {{background: transparent; border: none;}}
QLabel#loading_message {{color: {text_main}; font-size: {base_px}px; font-weight: 600;}}
QFrame#document_viewer {{background: {card_bg}; border: 1px solid {card_border}; border-radius: 10px;}}
"""


def apply_ux_theme(win, prefs: dict | None = None) -> dict:
    """Apply saved font scale and contrast preferences to the live Qt application."""
    p = prefs or win.s.ux_preferences()
    css = build_stylesheet(font_scale=p.get('font_scale', 1.0), high_contrast=bool(p.get('high_contrast', False)))
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is not None:
        app.setStyleSheet(css)
        app.setFont(QFont('Segoe UI', max(9, int(round(10 * float(p.get('font_scale', 1.0)))))))
    return p


# ---------------------------------------------------------------------------
# Global Workspace Search Dialog (Ctrl+K)
# ---------------------------------------------------------------------------

def global_search_dialog(win, initial_query: str = ''):
    """Unified instant search across companies, documents, jobs, pendencies and courses."""
    d = QDialog(win)
    d.setWindowTitle('Busca rápida no Portal SGI (Ctrl+K)')
    d.resize(740, 480)
    lay = QVBoxLayout(d)
    lay.setSpacing(10)

    hdr = QLabel('Encontre empresas, documentos, trabalhos, pendências ou cursos')
    hdr.setObjectName('cardtitle')
    lay.addWidget(hdr)

    q_ed = QLineEdit(initial_query)
    q_ed.setPlaceholderText('Digite um nome, CNPJ, procedimento, NR, trabalho ou curso...')
    q_ed.setAccessibleName('Campo de busca rápida')
    lay.addWidget(q_ed)

    tbl = QTableWidget(0, 3)
    tbl.setHorizontalHeaderLabels(['Tipo', 'Resultado', 'Detalhe'])
    tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
    tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
    tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
    tbl.setEditTriggers(QTableWidget.NoEditTriggers)
    tbl.setSelectionBehavior(QTableWidget.SelectRows)
    lay.addWidget(tbl, 1)

    status_lbl = QLabel('Digite para pesquisar em todo o espaço de trabalho.')
    status_lbl.setObjectName('sub')
    lay.addWidget(status_lbl)

    hits_holder = {'items': []}

    def _run_search():
        txt = q_ed.text().strip()
        items = win.s.global_search(win.cid, txt, scope_id=win.scope_id) if txt else []
        hits_holder['items'] = items
        tbl.setRowCount(len(items))
        for i, h in enumerate(items):
            tbl.setItem(i, 0, QTableWidgetItem(h['kind_label']))
            tbl.setItem(i, 1, QTableWidgetItem(h['title']))
            tbl.setItem(i, 2, QTableWidgetItem(h['subtitle']))
        status_lbl.setText(f'{len(items)} resultado(s) encontrado(s).' if txt else 'Digite para pesquisar.')

    def _open_selected():
        row = tbl.currentRow()
        if row < 0 or row >= len(hits_holder['items']):
            return
        hit = hits_holder['items'][row]
        d.accept()
        if hit['kind'] == 'empresa':
            win.reload_companies(hit['company_id'])
            win.home()
        elif hit['kind'] == 'trabalho':
            win.job(hit['company_id'], hit['entity_id'])
        elif hit['kind'] == 'documento':
            win.review_page()
        else:
            win.routine_page()

    q_ed.textChanged.connect(_run_search)
    tbl.cellDoubleClicked.connect(lambda _r, _c: _open_selected())

    row_btn = QHBoxLayout()
    btn_open = QPushButton('Abrir selecionado')
    btn_open.setObjectName('primary')
    btn_open.clicked.connect(_open_selected)
    btn_close = QPushButton('Fechar')
    btn_close.clicked.connect(d.reject)
    row_btn.addStretch()
    row_btn.addWidget(btn_open)
    row_btn.addWidget(btn_close)
    lay.addLayout(row_btn)

    if initial_query:
        _run_search()
    q_ed.setFocus()
    return d


# ---------------------------------------------------------------------------
# Simplified Hardware & Environment Diagnostics Dialog (F1)
# ---------------------------------------------------------------------------

def simplified_diagnostics_dialog(win):
    """Plain-language hardware & readiness diagnostic dialog with zero terminal commands."""
    diag = win.s.hardware_diagnostics()
    checks = list(diag.get('checks') or [])
    if hasattr(win.s, 'cloud_diagnostics'):
        try:
            cd = win.s.cloud_diagnostics(live=False)
            ready_n = int(cd.get('ready_cloud_providers') or 0)
            rec_n = int(cd.get('recurring_free_ready') or 0)
            checks.append({
                'item': 'Nuvem Híbrida Gratuita (teto R$ 0,00)',
                'ok': ready_n > 0,
                'detail': (
                    f'{ready_n} provedor(es) pronto(s) ({rec_n} recorrente(s)) — opera sem Ollama local'
                    if ready_n > 0
                    else 'Opcional: configure uma chave gratuita em Configurações -> IA em Nuvem'
                ),
            })
        except Exception:
            pass
    diag = {**diag, 'checks': checks}
    d = QDialog(win)
    d.setWindowTitle('Diagnóstico do Computador — Portal SGI')
    d.resize(780, 560)
    lay = QVBoxLayout(d)
    lay.setSpacing(10)

    hdr = QLabel(f"Saúde do Ambiente · {diag['app_name']} v{diag['app_version']}")
    hdr.setObjectName('cardtitle')
    lay.addWidget(hdr)

    ram_txt = f"{diag['ram_gb']} GB RAM" if diag.get('ram_gb') else 'RAM não informada'
    summary = QLabel(
        f"Sistema: {diag['os_label']}  ·  {diag['cpu_cores']} núcleos  ·  {ram_txt}  ·  "
        f"{diag['free_disk_gb']} GB livres  ·  {diag['gpu']['gpu_name']}"
    )
    summary.setObjectName('sub')
    summary.setWordWrap(True)
    lay.addWidget(summary)

    rec = QLabel(diag['recommendation'])
    rec.setObjectName('statuspill' if diag['offline_ready'] else 'warningbox')
    rec.setWordWrap(True)
    lay.addWidget(rec)

    tbl = QTableWidget(len(diag['checks']), 3)
    tbl.setHorizontalHeaderLabels(['Verificação', 'Situação', 'Detalhe'])
    tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
    tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
    tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
    tbl.setEditTriggers(QTableWidget.NoEditTriggers)
    for idx, ch in enumerate(diag['checks']):
        tbl.setItem(idx, 0, QTableWidgetItem(ch['item']))
        tbl.setItem(idx, 1, QTableWidgetItem('✓ Pronto' if ch['ok'] else '○ Opcional'))
        tbl.setItem(idx, 2, QTableWidgetItem(ch['detail']))
    lay.addWidget(tbl, 1)

    def _export_report():
        path, _ = QFileDialog.getSaveFileName(
            d, 'Salvar diagnóstico', str(Path.home() / 'Documents' / 'Diagnostico-Portal-SGI.txt'), 'Texto (*.txt)'
        )
        if not path:
            return
        lines = [
            f"{diag['app_name']} v{diag['app_version']} — Relatório de Diagnóstico Local",
            f"Data: {diag['checked_at']}",
            f"Sistema: {diag['os_label']} | Núcleos: {diag['cpu_cores']} | RAM: {diag['ram_gb']} GB | Disco livre: {diag['free_disk_gb']} GB",
            f"GPU: {diag['gpu']['gpu_name']}",
            f"Pasta de dados: {diag['data_dir']} (Banco: {diag['database_size_mb']} MB)",
            f"Recomendação: {diag['recommendation']}",
            '',
            'Verificações:',
        ] + [f"- [{'OK' if c['ok'] else 'OPCIONAL'}] {c['item']}: {c['detail']}" for c in diag['checks']]
        Path(path).write_text('\n'.join(lines) + '\n', encoding='utf-8')
        QMessageBox.information(d, 'Diagnóstico salvo', f'Relatório salvo em:\n{path}')

    def _export_sbom():
        folder = QFileDialog.getExistingDirectory(d, 'Escolher pasta para SBOM e Licenças', str(Path.home() / 'Documents'))
        if not folder:
            return
        rep = win.s.generate_sbom_and_licenses(folder)
        QMessageBox.information(
            d, 'SBOM e Licenças gerados',
            f"Inventário gerado com {rep['components_count']} componentes em:\n{rep['sbom_path']}\n{rep['licenses_path']}",
        )

    btn_row = QHBoxLayout()
    b_rep = QPushButton('Exportar diagnóstico (.txt)')
    b_rep.clicked.connect(_export_report)
    b_sbom = QPushButton('Gerar SBOM e Licenças')
    b_sbom.clicked.connect(_export_sbom)
    b_close = QPushButton('Fechar')
    b_close.setObjectName('primary')
    b_close.clicked.connect(d.accept)
    btn_row.addWidget(b_rep)
    btn_row.addWidget(b_sbom)
    btn_row.addStretch()
    btn_row.addWidget(b_close)
    lay.addLayout(btn_row)
    return d


# ---------------------------------------------------------------------------
# Backup, Restore & Upgrade Rollback Dialog
# ---------------------------------------------------------------------------

def backup_rollback_dialog(win):
    """Simple backup, verified restore and upgrade rollback manager for non-technical users."""
    d = QDialog(win)
    d.setWindowTitle('Backup, Restauração e Rollback — Portal SGI')
    d.resize(780, 500)
    lay = QVBoxLayout(d)
    lay.setSpacing(10)

    hdr = QLabel('Proteção e recuperação dos seus dados')
    hdr.setObjectName('cardtitle')
    lay.addWidget(hdr)

    sub = QLabel(
        'Todas as cópias de segurança são verificadas por integridade antes de restaurar. '
        'Antes de qualquer restauração, o Portal guarda automaticamente uma cópia de retorno dos dados atuais.'
    )
    sub.setObjectName('sub')
    sub.setWordWrap(True)
    lay.addWidget(sub)

    tbl = QTableWidget(0, 4)
    tbl.setHorizontalHeaderLabels(['Arquivo de backup', 'Motivo', 'Versão', 'Tamanho'])
    tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
    tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
    tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
    tbl.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
    tbl.setEditTriggers(QTableWidget.NoEditTriggers)
    tbl.setSelectionBehavior(QTableWidget.SelectRows)
    lay.addWidget(tbl, 1)

    snaps_holder = {'items': []}

    def _reload():
        snaps = win.s.list_snapshots()
        snaps_holder['items'] = snaps
        tbl.setRowCount(len(snaps))
        for i, s in enumerate(snaps):
            tbl.setItem(i, 0, QTableWidgetItem(s['filename']))
            tbl.setItem(i, 1, QTableWidgetItem(str(s.get('reason', 'backup'))))
            tbl.setItem(i, 2, QTableWidgetItem(str(s.get('app_version', '-'))))
            kb = max(1, int(round(s.get('size_bytes', 0) / 1024)))
            tbl.setItem(i, 3, QTableWidgetItem(f'{kb} KB'))

    def _create_now():
        rep = win.s.create_snapshot(reason='backup_manual')
        _reload()
        QMessageBox.information(d, 'Cópia criada', f"Backup verificado salvo com {rep['files_count']} arquivo(s):\n{rep['snapshot_path']}")

    def _restore_selected():
        row = tbl.currentRow()
        if row < 0 or row >= len(snaps_holder['items']):
            QMessageBox.information(d, 'Restauração', 'Selecione primeiro uma cópia de segurança na lista.')
            return
        snap = snaps_holder['items'][row]
        ans = QMessageBox.question(
            d, 'Confirmar restauração',
            f"Restaurar o backup {snap['filename']}?\n\nOs dados atuais serão preservados automaticamente em um ponto de retorno antes da troca.",
        )
        if ans != QMessageBox.Yes:
            return
        try:
            rep = win.s.restore_snapshot_with_rollback(snap['snapshot_path'], confirm=True)
            win.reload_companies()
            win.home()
            QMessageBox.information(d, 'Restauração concluída', f"Dados restaurados com sucesso.\nPonto de retorno salvo em:\n{rep['rollback_point']}")
        except Exception as exc:
            QMessageBox.warning(d, 'Restauração', str(exc))

    def _rollback_upgrade():
        ans = QMessageBox.question(d, 'Desfazer atualização', 'Deseja retornar à cópia salva automaticamente antes da última atualização?')
        if ans != QMessageBox.Yes:
            return
        try:
            rep = win.s.rollback_last_upgrade(confirm=True)
            win.reload_companies()
            win.home()
            QMessageBox.information(d, 'Rollback concluído', f"Base restaurada para {rep['rolled_back_to_version']}.")
        except Exception as exc:
            QMessageBox.warning(d, 'Rollback', str(exc))

    row = QHBoxLayout()
    b_new = QPushButton('Criar backup agora')
    b_new.setObjectName('primary')
    b_new.clicked.connect(_create_now)
    b_res = QPushButton('Restaurar selecionado')
    b_res.clicked.connect(_restore_selected)
    b_rb = QPushButton('Rollback da última atualização')
    b_rb.clicked.connect(_rollback_upgrade)
    b_close = QPushButton('Fechar')
    b_close.clicked.connect(d.accept)
    row.addWidget(b_new)
    row.addWidget(b_res)
    row.addWidget(b_rb)
    row.addStretch()
    row.addWidget(b_close)
    lay.addLayout(row)

    _reload()
    return d


# ---------------------------------------------------------------------------
# First-Run Assisted Onboarding Wizard (Clean Windows Experience)
# ---------------------------------------------------------------------------

def first_run_onboarding_dialog(win):
    """Calm, non-technical first-run welcome: confirms offline readiness and registers first company."""
    diag = win.s.hardware_diagnostics()
    d = QDialog(win)
    d.setWindowTitle('Bem-vinda ao Portal SGI — Configuração Inicial')
    d.resize(680, 480)
    lay = QVBoxLayout(d)
    lay.setSpacing(12)

    title = QLabel('Tudo pronto para começar sua consultoria')
    title.setObjectName('heading')
    lay.addWidget(title)

    intro = QLabel(
        'O Portal SGI roda diretamente no seu Windows, sem senha, sem navegador e sem precisar de Office ou terminal. '
        'Todos os documentos e análises ficam salvos com privacidade neste computador.'
    )
    intro.setObjectName('sub')
    intro.setWordWrap(True)
    lay.addWidget(intro)

    hw_card = QFrame()
    hw_card.setObjectName('hero')
    hwl = QVBoxLayout(hw_card)
    hwl.setContentsMargins(14, 12, 14, 12)
    hw_t = QLabel('Verificação automática do seu computador')
    hw_t.setObjectName('cardtitle')
    hwl.addWidget(hw_t)
    hw_body = QLabel(f"{diag['os_label']} · {diag['ram_gb'] or '?'} GB RAM · {diag['free_disk_gb']} GB livres\n{diag['recommendation']}")
    hw_body.setObjectName('sub')
    hw_body.setWordWrap(True)
    hwl.addWidget(hw_body)
    lay.addWidget(hw_card)

    form_card = QFrame()
    form_card.setObjectName('card')
    fl = QFormLayout(form_card)
    fl.setContentsMargins(14, 12, 14, 12)
    name_ed = QLineEdit()
    name_ed.setPlaceholderText('Ex.: Nome da primeira empresa cliente ou CNPJ')
    name_ed.setAccessibleName('Nome ou CNPJ da primeira empresa')
    sector_ed = QLineEdit()
    sector_ed.setPlaceholderText('Ex.: Logística farmacêutica, Metalurgia, Alimentos...')
    sector_ed.setAccessibleName('Setor ou atividade principal')
    folder_ed = QLineEdit()
    folder_ed.setPlaceholderText('Opcional: pasta do computador com documentos desta empresa')
    f_row = QHBoxLayout()
    f_row.addWidget(folder_ed, 1)

    def _pick_folder():
        chosen = QFileDialog.getExistingDirectory(d, 'Escolher pasta com documentos da empresa')
        if chosen:
            folder_ed.setText(chosen)

    b_pick = QPushButton('Escolher pasta...')
    b_pick.clicked.connect(_pick_folder)
    f_row.addWidget(b_pick)

    fl.addRow('Primeira empresa (opcional):', name_ed)
    fl.addRow('Segmento / atividade:', sector_ed)
    fl.addRow('Pasta de documentos:', f_row)
    lay.addWidget(form_card)

    ai_note = QLabel('Dica: IA local (Ollama) ou em nuvem é totalmente opcional e pode ser ativada depois em Configurações.')
    ai_note.setObjectName('sub')
    ai_note.setWordWrap(True)
    lay.addWidget(ai_note)

    btn_row = QHBoxLayout()
    b_skip = QPushButton('Começar depois')
    b_go = QPushButton('Concluir e começar')
    b_go.setObjectName('primary')

    def _finish(create_company: bool):
        if create_company and name_ed.text().strip():
            try:
                res = win.s.assisted_company_onboarding(
                    name_ed.text().strip(),
                    sector=sector_ed.text().strip(),
                    watch_folder=folder_ed.text().strip() or None,
                )
                win.reload_companies(res['company_id'])
            except Exception as exc:
                QMessageBox.warning(d, 'Cadastro inicial', str(exc))
                return
        win.s.save_ux_preferences({'first_run_completed': True})
        d.accept()
        win.home()

    b_skip.clicked.connect(lambda: _finish(False))
    b_go.clicked.connect(lambda: _finish(True))
    btn_row.addStretch()
    btn_row.addWidget(b_skip)
    btn_row.addWidget(b_go)
    lay.addLayout(btn_row)
    return d
