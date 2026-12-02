"""Windows desktop UI for Routine Automation, Watch Folders, Deadline Radar and Consolidated Review."""
from __future__ import annotations

from pathlib import Path
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)


def routine_page(win):
    """Render the unified Routine & Automation page inside Portal SGI."""
    from native_main import button, card, label

    if not win.cid:
        win.add_company()
        return
    cid = win.cid
    scope = win.scope_id
    win.page_start(
        'Rotina e Automação',
        'Acompanhe prazos, pastas monitoradas autorizadas, impactos de revisões e rotinas recorrentes dos quatro domínios.',
    )

    radar = win.s.routine_radar(cid, scope_id=scope)

    # 1) Radar de Pendências, Prazos e Impactos
    w, l = card()
    top = QHBoxLayout()
    top.addWidget(label('Radar de pendências, prazos e impactos', 'cardtitle'), 1)

    def _export_ics():
        path, _ = QFileDialog.getSaveFileName(
            win,
            'Exportar agenda de prazos (.ics)',
            str(Path.home() / 'Documents' / f'agenda-sgi-empresa-{cid}.ics'),
            'Calendário iCalendar (*.ics)',
        )
        if not path:
            return
        win.s.export_deadlines_ics(cid, path, scope_id=scope)
        win.status.setText(f'Agenda .ics salva em {path}')
        QMessageBox.information(win, 'Agenda exportada', f'Arquivo .ics salvo em:\n{path}')

    top.addWidget(button('Exportar agenda (.ics)', _export_ics, True))
    l.addLayout(top)

    summary_txt = (
        f"Alertas ativos: {radar['total_alerts']}  ·  "
        f"Ações vencidas: {len(radar['overdue_actions'])}  ·  "
        f"Auditorias pendentes: {radar['unverified_audits_count']}  ·  "
        f"Artefatos desatualizados: {len(radar['stale_artifacts'])}  ·  "
        f"Cursos aguardando validação: {len(radar['courses_pending_review'])}  ·  "
        f"Indicadores fora da meta: {len(radar['indicators_off_target'])}"
    )
    l.addWidget(label(summary_txt, 'sub', True))
    radar_rows = []
    for act in (radar.get('overdue_actions') or [])[:8]:
        radar_rows.append(('Ação vencida', f"{act['title']} (venceu em {act['due_date']})", f"Responsável: {act['owner'] or 'a definir'}"))
    for st in (radar.get('stale_artifacts') or [])[:8]:
        radar_rows.append(('Impacto de revisão', st['title'], 'Atualizar seletivamente no trabalho'))
    for ind in (radar.get('indicators_off_target') or [])[:8]:
        radar_rows.append(('Indicador fora da meta', f"{ind['name']} ({ind['period']}): {ind['value']} {ind['unit']}", f"Meta: {ind['target']}"))
    for crs in (radar.get('courses_pending_review') or [])[:6]:
        radar_rows.append(('Curso em rascunho', crs['title'], 'Validar e aprovar para aplicação'))
    if radar_rows:
        tbl_radar = QTableWidget(len(radar_rows), 3)
        tbl_radar.setHorizontalHeaderLabels(['Categoria', 'Item / Impacto', 'Próxima ação'])
        tbl_radar.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        tbl_radar.setEditTriggers(QTableWidget.NoEditTriggers)
        tbl_radar.setMinimumHeight(min(220, 44 + 30 * len(radar_rows)))
        for idx, (cat, item_txt, action_txt) in enumerate(radar_rows):
            tbl_radar.setItem(idx, 0, QTableWidgetItem(cat))
            tbl_radar.setItem(idx, 1, QTableWidgetItem(item_txt))
            tbl_radar.setItem(idx, 2, QTableWidgetItem(action_txt))
        l.addWidget(tbl_radar)
    else:
        l.addWidget(label('Nenhuma pendência crítica ou impacto pendente no momento.', 'sub', True))
    win.content.addWidget(w)

    # 2) Pastas Monitoradas Autorizadas
    w, l = card()
    whdr = QHBoxLayout()
    whdr.addWidget(label('Pastas monitoradas autorizadas (importação, deduplicação e revisões)', 'cardtitle'), 1)

    def _add_watch():
        folder = QFileDialog.getExistingDirectory(win, 'Selecionar pasta autorizada para monitoramento')
        if not folder:
            return
        win.s.register_watch_folder(cid, folder, scope_id=scope)
        win.status.setText(f'Pasta autorizada registrada: {folder}')
        routine_page(win)

    def _sync_watches():
        def _done(rep):
            msg = (
                f"Pastas verificadas: {rep['folders_checked']} · "
                f"Importados: {len(rep['imported'])} · "
                f"Novas revisões: {len(rep['revisions_detected'])} · "
                f"Duplicados ignorados: {len(rep['duplicates_skipped'])} · "
                f"Impactos detectados: {sum(i.get('total_impacts', 0) for i in rep['impacts'])}"
            )
            win.status.setText(msg)
            QMessageBox.information(win, 'Sincronização concluída', msg)
            routine_page(win)

        win.async_run(lambda: win.s.sync_watch_folders(cid, scope_id=scope), _done, 'Sincronizando pastas monitoradas...')

    whdr.addWidget(button('+ Autorizar pasta', _add_watch))
    whdr.addWidget(button('Sincronizar agora', _sync_watches, True))
    l.addLayout(whdr)

    watches = win.s.list_watch_folders(cid, scope_id=scope)
    if not watches:
        l.addWidget(label('Nenhuma pasta autorizada configurada. Adicione uma pasta local ou sincronizada (OneDrive/SharePoint/rede).', 'sub', True))
    for wf in watches:
        l.addWidget(label(f"• {wf['path']}  ·  última sincronização: {wf.get('last_sync_at') or 'pendente'}", 'sub', True))
    win.content.addWidget(w)

    # 3) Rotinas Recorrentes
    w, l = card()
    rhdr = QHBoxLayout()
    rhdr.addWidget(label('Rotinas recorrentes de consultoria', 'cardtitle'), 1)

    def _add_routine():
        d = QDialog(win)
        d.setWindowTitle('Nova rotina recorrente')
        d.resize(540, 320)
        lay = QVBoxLayout(d)
        form = QFormLayout()
        t_ed = QLineEdit()
        t_ed.setPlaceholderText('Ex.: Revisão mensal de indicadores e planos 5W2H')
        req_ed = QPlainTextEdit()
        req_ed.setPlaceholderText('Descreva o trabalho que o coordenador deve preparar automaticamente...')
        cad_sp = QSpinBox()
        cad_sp.setRange(1, 365)
        cad_sp.setValue(30)
        due_ed = QLineEdit(radar['reference_date'])
        form.addRow('Título', t_ed)
        form.addRow('Solicitação cooperativa', req_ed)
        form.addRow('Periodicidade (dias)', cad_sp)
        form.addRow('Próxima data (AAAA-MM-DD)', due_ed)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.rejected.connect(d.reject)

        def _save():
            try:
                win.s.add_recurring_routine(cid, t_ed.text(), req_ed.toPlainText(), cad_sp.value(), due_ed.text(), scope_id=scope)
                d.accept()
                routine_page(win)
            except Exception as exc:
                QMessageBox.warning(d, 'Rotina', str(exc))

        bb.accepted.connect(_save)
        lay.addWidget(bb)
        d.exec()

    rhdr.addWidget(button('+ Nova rotina recorrente', _add_routine))
    l.addLayout(rhdr)

    routines = radar.get('recurring_routines') or []
    if not routines:
        l.addWidget(label('Nenhuma rotina recorrente cadastrada para esta empresa.', 'sub', True))
    for rt in routines:
        rrow = QHBoxLayout()
        rrow.addWidget(label(f"{rt['title']}  ·  a cada {rt['cadence_days']} dia(s)  ·  próxima: {rt['next_due_date']}", 'sub', True), 1)

        def _prep(_, rid=rt['id']):
            def _done(started):
                if started.get('job_id'):
                    win.job(cid, started['job_id'])
                else:
                    QMessageBox.information(win, 'Rotina', 'A rotina requer anexos indispensáveis antes da execução.')

            win.async_run(lambda: win.s.prepare_recurring_routine(cid, rid, scope_id=scope), _done, 'Preparando trabalho recorrente...')

        rrow.addWidget(button('Preparar agora', _prep))
        l.addLayout(rrow)
    win.content.addWidget(w)

    # 4) Integrações Opcionais
    w, l = card()
    l.addWidget(label('Integrações opcionais e governança externa', 'cardtitle'))
    for integ in win.s.external_integrations():
        aprov = 'exige aprovação explícita' if integ['requires_external_approval'] else 'execução local'
        l.addWidget(label(f"• {integ['name']}  ·  [{integ['privacy']}; {aprov}]", 'sub', True))
    win.content.addWidget(w)
    win.content.addStretch()


def consolidated_review_dialog(win, cid: int, jid: int):
    """Unified single-screen consolidated review for all 4 cooperating domains of a job."""
    scope = win.scope_id
    d = QDialog(win)
    d.setWindowTitle(f'Revisão Consolidada — Trabalho #{jid}')
    d.resize(940, 640)
    outer = QVBoxLayout(d)
    outer.setSpacing(10)

    hdr = QLabel()
    hdr.setObjectName('cardtitle')
    hdr.setWordWrap(True)
    outer.addWidget(hdr)

    sub = QLabel()
    sub.setObjectName('sub')
    sub.setWordWrap(True)
    outer.addWidget(sub)

    tabs = QTabWidget()
    outer.addWidget(tabs, 1)

    # Tab 1: Entregas por Domínio & Incorporação em Lote
    t1 = QWidget()
    tl1 = QVBoxLayout(t1)
    tbl_deliv = QTableWidget(0, 4)
    tbl_deliv.setHorizontalHeaderLabels(['Domínio', 'Entregável', 'Situação', 'Alertas'])
    tbl_deliv.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    tbl_deliv.setEditTriggers(QTableWidget.NoEditTriggers)
    tl1.addWidget(tbl_deliv, 1)

    inc_bar = QHBoxLayout()
    reviewer_ed = QLineEdit()
    reviewer_ed.setPlaceholderText('Responsável pela revisão consolidada (ex.: Consultora Ana)')
    btn_batch_inc = QPushButton('Incorporar todos os rascunhos prontos')
    btn_batch_inc.setObjectName('primary')
    btn_organize = QPushButton('Organizar entregas (+ ICS + EML)')
    btn_editorial = QPushButton('Pacote editorial (PDF, Slides, Painel)')
    inc_bar.addWidget(reviewer_ed, 1)
    inc_bar.addWidget(btn_batch_inc)
    inc_bar.addWidget(btn_organize)
    inc_bar.addWidget(btn_editorial)
    tl1.addLayout(inc_bar)
    tabs.addTab(t1, 'Entregas e Incorporação em Lote')

    # Tab 2: Cooperação entre os 4 Domínios
    t2 = QWidget()
    tl2 = QVBoxLayout(t2)
    tbl_links = QTableWidget(0, 4)
    tbl_links.setHorizontalHeaderLabels(['Origem', 'Destino', 'Relação', 'Como alimentou'])
    tbl_links.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    tbl_links.setEditTriggers(QTableWidget.NoEditTriggers)
    tl2.addWidget(tbl_links, 1)
    tabs.addTab(t2, 'Vínculos entre Agentes')

    # Tab 3: Diagnóstico Operacional e Recuperação
    t3 = QWidget()
    tl3 = QVBoxLayout(t3)
    diag_box = QPlainTextEdit()
    diag_box.setReadOnly(True)
    tl3.addWidget(diag_box, 1)
    btn_recover = QPushButton('Recuperar e retomar trabalho preservando etapas concluídas')
    tl3.addWidget(btn_recover)
    tabs.addTab(t3, 'Diagnóstico e Recuperação')

    def load():
        rev = win.s.consolidated_review(cid, jid, scope_id=scope)
        hdr.setText(f"Revisão Consolidada — {rev['company_name']} · Trabalho #{jid}")
        sub.setText(
            f"Gatilho: {rev['trigger']} · Status: {rev['status']} · "
            f"Domínios cooperando: {rev['domains_count']} · "
            f"Vínculos cruzados: {len(rev['cross_domain_links'])} · "
            f"Prontos para incorporação: {len(rev['pending_incorporations'])}"
        )
        rows = []
        for dom, items in (rev.get('deliverables_by_domain') or {}).items():
            for it in items:
                rows.append((dom, it['label'], it['review_state'], str(it['warnings_count'])))
        tbl_deliv.setRowCount(len(rows))
        for r_idx, row in enumerate(rows):
            for c_idx, val in enumerate(row):
                tbl_deliv.setItem(r_idx, c_idx, QTableWidgetItem(val))

        links = rev.get('cross_domain_links') or []
        tbl_links.setRowCount(len(links))
        for r_idx, lk in enumerate(links):
            for c_idx, val in enumerate((lk['from_domain'], lk['to_domain'], lk['relation'], lk['summary'])):
                tbl_links.setItem(r_idx, c_idx, QTableWidgetItem(str(val)))

        diag = rev.get('operational_diagnosis') or {}
        diag_lines = [
            f"Saúde operacional: {'OK' if diag.get('healthy') else 'Atenção'}",
            f"Etapas concluídas: {diag.get('completed_steps', 0)} / {diag.get('total_steps', 0)}",
            f"Último erro: {diag.get('last_error') or 'nenhum'}",
            f"Checkpoint de curso ativo: {'sim' if diag.get('has_course_checkpoint') else 'não'}",
            f"Recomendação: {diag.get('recommended_recovery')}",
            "",
            "Alertas de qualidade consolidados:",
            *([f"• {w}" for w in (rev.get('quality_warnings') or [])] or ['• Nenhum alerta']),
        ]
        diag_box.setPlainText('\n'.join(diag_lines))
        btn_recover.setEnabled(bool(diag.get('recoverable')))
        btn_batch_inc.setEnabled(bool(rev.get('pending_incorporations')))

    def do_batch_inc():
        try:
            rep = win.s.batch_incorporate(cid, jid, reviewer_ed.text(), scope_id=scope)
            QMessageBox.information(
                d,
                'Incorporação em lote',
                f"Incorporados: {len(rep['incorporated'])} · Ignorados: {len(rep['skipped'])}",
            )
            load()
        except Exception as exc:
            QMessageBox.warning(d, 'Revisão consolidada', str(exc))

    def do_organize():
        rep = win.s.organize_job_deliverables(cid, jid, scope_id=scope)
        QMessageBox.information(
            d,
            'Entregas organizadas',
            f"{rep['total_files']} arquivo(s) organizados em:\n{rep['organized_folder']}",
        )

    def do_editorial():
        folder = QFileDialog.getExistingDirectory(d, 'Escolher pasta para o pacote editorial', str(Path.home() / 'Documents'))
        if not folder:
            return
        rep = win.s.export_editorial_suite(cid, jid, Path(folder) / f'Pacote-Editorial-Trabalho-{jid}', scope_id=scope)
        QMessageBox.information(
            d,
            'Pacote editorial gerado',
            f"{len(rep['files'])} material(is) editoriais gerados em:\n{rep['output_dir']}",
        )

    def do_recover():
        rep = win.s.recover_job(cid, jid, scope_id=scope)
        QMessageBox.information(d, 'Recuperação operacional', str(rep.get('action') or rep.get('reason')))
        load()

    btn_batch_inc.clicked.connect(do_batch_inc)
    btn_organize.clicked.connect(do_organize)
    btn_editorial.clicked.connect(do_editorial)
    btn_recover.clicked.connect(do_recover)
    load()

    bb = QDialogButtonBox(QDialogButtonBox.Close)
    bb.rejected.connect(d.accept)
    outer.addWidget(bb)
    return d
