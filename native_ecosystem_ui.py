"""Windows desktop UI dialog for the Adaptive Technology Ecosystem & Discovery Lab."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)


def ecosystem_lab_dialog(win):
    """Build and return the Discovery Lab & Adaptive Ecosystem dialog."""
    d = QDialog(win)
    d.setWindowTitle('Ecossistema Tecnológico Adaptativo — Discovery Lab')
    d.resize(940, 660)
    outer = QVBoxLayout(d)
    outer.setSpacing(10)

    hdr = QLabel('Discovery Lab — Qualificação local, seleção contextual e controle de versões')
    hdr.setObjectName('cardtitle')
    hdr.setWordWrap(True)
    outer.addWidget(hdr)

    hw_lbl = QLabel('Carregando inventário de hardware e capacidades qualificadas...')
    hw_lbl.setObjectName('sub')
    hw_lbl.setWordWrap(True)
    outer.addWidget(hw_lbl)

    tabs = QTabWidget()
    outer.addWidget(tabs, 1)

    # Tab 1: Capacidades Qualificadas & Revisões
    t_reg = QWidget()
    tl_reg = QVBoxLayout(t_reg)
    reg_info = QLabel()
    reg_info.setObjectName('sub')
    reg_info.setWordWrap(True)
    tl_reg.addWidget(reg_info)

    tbl_approved = QTableWidget(0, 8)
    tbl_approved.setHorizontalHeaderLabels([
        'Capacidade', 'Implementação', 'Versão', 'Classe', 'Privacidade', 'Nota', 'Licença', 'Estado',
    ])
    tbl_approved.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    tbl_approved.horizontalHeader().setStretchLastSection(True)
    tbl_approved.setEditTriggers(QTableWidget.NoEditTriggers)
    tl_reg.addWidget(tbl_approved, 1)

    reg_btns = QHBoxLayout()
    btn_refresh = QPushButton('Atualizar status')
    btn_monitor = QPushButton('Verificar versões e vulnerabilidades')
    btn_rollback = QPushButton('Reverter revisão anterior (Rollback)')
    reg_btns.addWidget(btn_refresh)
    reg_btns.addWidget(btn_monitor)
    reg_btns.addWidget(btn_rollback)
    btn_enable = QPushButton('Habilitar')
    btn_disable = QPushButton('Desabilitar')
    btn_quarantine = QPushButton('Quarentena')
    btn_revoke = QPushButton('Revogar')
    reg_btns.addStretch()
    state_bar = QHBoxLayout()
    for button in (btn_enable,btn_disable,btn_quarantine,btn_revoke):
        state_bar.addWidget(button)
    tl_reg.addLayout(reg_btns)
    tl_reg.addLayout(state_bar)
    tabs.addTab(t_reg, 'Registro Versionado')

    # Tab 2: Descoberta e Taxonomia (Skills vs Instruções vs Capacidades)
    t_disc = QWidget()
    tl_disc = QVBoxLayout(t_disc)
    disc_bar = QHBoxLayout()
    q_edit = QLineEdit()
    q_edit.setPlaceholderText('Filtrar por capacidade, ferramenta ou modelo (ex.: lgpd, ocr, rerank, qwen)...')
    btn_scan = QPushButton('Pesquisar catálogo local')
    disc_bar.addWidget(q_edit, 1)
    disc_bar.addWidget(btn_scan)
    btn_public = QPushButton('Buscar MCP publico')
    btn_qualify = QPushButton('Qualificar componente local')
    disc_bar.addWidget(btn_public)
    tl_disc.addLayout(disc_bar)
    tl_disc.addWidget(btn_qualify)

    tax_lbl = QLabel(
        'Segurança: skills de desenvolvimento (dev_skill) e instruções (agent_instruction) '
        'são mantidas separadas e nunca são executadas como código arbitrário no produto.'
    )
    tax_lbl.setObjectName('sub')
    tax_lbl.setWordWrap(True)
    tl_disc.addWidget(tax_lbl)

    tbl_disc = QTableWidget(0, 6)
    tbl_disc.setHorizontalHeaderLabels(['ID', 'Nome', 'Capacidade', 'Ecossistema', 'Classe', 'Executável no Produto'])
    tbl_disc.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    tbl_disc.horizontalHeader().setStretchLastSection(True)
    tbl_disc.setEditTriggers(QTableWidget.NoEditTriggers)
    tl_disc.addWidget(tbl_disc, 1)
    tabs.addTab(t_disc, 'Descoberta e Taxonomia')

    # Tab 3: Inventário & Auditoria
    t_inv = QWidget()
    tl_inv = QVBoxLayout(t_inv)
    inv_box = QPlainTextEdit()
    inv_box.setReadOnly(True)
    tl_inv.addWidget(inv_box, 1)
    tabs.addTab(t_inv, 'Hardware, Ferramentas e Auditoria')

    def load_status():
        st = win.s.ecosystem_status(include_ollama=False)
        hw = st.get('hardware') or {}
        env = st.get('environment') or {}
        gpu_txt = f"{hw.get('gpu_name')} ({hw.get('vram_gib', 0)} GiB VRAM)" if hw.get('has_dedicated_gpu') else 'CPU dedicada (sem GPU)'
        hw_lbl.setText(
            f"Hardware: {hw.get('ram_gib', 0)} GiB RAM · {gpu_txt} · "
            f"CPU: {env.get('cpu_count', '-')} núcleos · Revisão ativa do registro: v{st.get('active_revision', 0)}"
        )
        approved = st.get('registered_capabilities') or []
        revs = st.get('revisions') or []
        reg_info.setText(
            f"{len(approved)} alternativa(s) qualificada(s) no registro ativo · "
            f"{len(revs)} revisão(ões) versionada(s) disponível(is) para rollback."
        )
        tbl_approved.setRowCount(len(approved))
        for r_idx, row in enumerate(approved):
            cand = row.get('candidate') or row
            qual = row.get('qualification') or {}
            metrics = qual.get('metrics') or {}
            score = metrics.get('composite_score', row.get('composite_score', '-'))
            vals = [
                str(cand.get('capability', '-')),
                str(cand.get('id', '-')),
                str(cand.get('version', '-')),
                str(cand.get('artifact_class', '-')),
                str(cand.get('privacy_scope', '-')),
                f"{score:.1f}" if isinstance(score, (int, float)) else str(score),
                str(cand.get('license_spdx', '-')),
                str(row.get('status','-')),
            ]
            for c_idx, val in enumerate(vals):
                item=QTableWidgetItem(val)
                item.setToolTip(val)
                tbl_approved.setItem(r_idx, c_idx, item)

        cli_map = env.get('cli_runtimes') or {}
        tools = sorted(k for k, v in cli_map.items() if isinstance(v, dict) and v.get('available'))
        audit_lines = [
            "=== Hardware & Ambiente ===",
            f"RAM: {hw.get('ram_gib', 0)} GiB | VRAM: {hw.get('vram_gib', 0)} GiB | OS: {env.get('os_platform', '-')} | Python: {env.get('python_version', '-')}",
            f"Disco livre: {env.get('disk_free_gib', '-')} GiB | Pacotes Python instalados: {env.get('installed_packages_count', 0)}",
            f"CLI locais disponíveis: {', '.join(tools) or 'nenhuma'}",
            "",
            "=== Trilha de Auditoria do Registro ===",
        ]
        for entry in (st.get('audit_log') or [])[-15:]:
            audit_lines.append(
                f"[{entry.get('timestamp', '-')}] rev={entry.get('revision', '-')} · "
                f"{entry.get('action', '-')} · {entry.get('actor', '-')} · {entry.get('note', entry.get('reason', ''))}"
            )
        audit_lines.extend(['','Lacunas locais (sem envio automatico):']+[f"{g['target']}: {g['count']}" for g in st.get('gaps',[])])
        inv_box.setPlainText('\n'.join(audit_lines))

    def show_discovery(res):
        rows = res.get('candidates') or []
        counts = res.get('taxonomy_counts') or {}
        tax_lbl.setText(
            f"Encontrados {res.get('total', 0)} candidato(s) — "
            + ', '.join(f"{k}: {v}" for k, v in sorted(counts.items()))
            + '. Apenas executable_capability / ai_model qualificados participam da execução.'
        )
        tbl_disc.setRowCount(len(rows))
        for r_idx, c in enumerate(rows):
            vals = [
                str(c.get('id', '')),
                str(c.get('name', '')),
                str(c.get('capability', '')),
                str(c.get('origin_ecosystem', '')),
                str(c.get('artifact_class', '')),
                'Candidato local' if c.get('origin_ecosystem')=='builtin' and c.get('executable_in_product') else 'Somente catalogo',
            ]
            for c_idx, val in enumerate(vals):
                item=QTableWidgetItem(val)
                item.setToolTip(val)
                tbl_disc.setItem(r_idx, c_idx, item)

    def run_scan():
        try:
            show_discovery(win.s.run_discovery_lab(q_edit.text().strip(), allow_network=False,compact=True,limit_per_ecosystem=20))
        except Exception as exc:
            tax_lbl.setText(str(exc))

    def run_public():
        query = q_edit.text().strip()
        if not query or QMessageBox.question(d,'Busca publica','Enviar somente este termo publico ao MCP Registry? Nao inclua dados da empresa.') != QMessageBox.Yes:
            return
        btn_public.setEnabled(False)
        def done(result):
            if d.isVisible():
                btn_public.setEnabled(True)
                show_discovery(result)
        def fail(message):
            if d.isVisible():
                btn_public.setEnabled(True)
                tax_lbl.setText(str(message))
        win.async_run(lambda: win.s.run_discovery_lab(query,ecosystems=['mcp_registry'],allow_network=True,compact=True,limit_per_ecosystem=20),done,'Consultando registro publico...',fail)

    def run_qualify():
        row = tbl_disc.currentRow()
        if row<0 or tbl_disc.item(row,3).text()!='builtin':
            tax_lbl.setText('Selecione um componente empacotado local. Descoberta externa nao concede execucao.')
            return
        cid=tbl_disc.item(row,0).text()
        if QMessageBox.question(d,'Qualificar','Executar benchmark local sintetico? A habilitacao sera separada.') != QMessageBox.Yes:
            return
        btn_qualify.setEnabled(False)
        def done(result):
            if d.isVisible():
                btn_qualify.setEnabled(True)
                tax_lbl.setText('Qualificado; habilite no registro.' if result.get('qualified') else 'Qualificacao rejeitada.')
                load_status()
        def fail(message):
            if d.isVisible():
                btn_qualify.setEnabled(True)
                tax_lbl.setText(str(message))
        win.async_run(lambda: win.s.qualify_ecosystem_candidate(cid,approve=True,enable=False),done,'Qualificando componente...',fail)

    def change_state(state):
        row=tbl_approved.currentRow()
        if row<0:
            return
        cid=tbl_approved.item(row,1).text()
        if QMessageBox.question(d,'Alterar capacidade',f'Confirmar {state} para {cid}?') != QMessageBox.Yes:
            return
        try:
            win.s.ecosystem_candidate_state(cid,state,reason='Acao explicita na interface')
            load_status()
        except Exception as exc:
            QMessageBox.warning(d,'Registro',str(exc))

    def run_monitor():
        rep = win.s.monitor_ecosystem()
        outdated = rep.get('outdated') or []
        vulnerable = rep.get('vulnerable') or []
        up_to_date = rep.get('up_to_date') or []
        QMessageBox.information(
            d,
            'Monitoramento de Versões e Vulnerabilidades',
            f"Componentes em dia: {len(up_to_date)}\n"
            f"Atualizações candidatas detectadas: {len(outdated)}\n"
            f"Alertas de vulnerabilidade: {len(vulnerable)}",
        )

    def run_rollback():
        try:
            res = win.s.rollback_ecosystem(reason='Reversão solicitada via Discovery Lab UI')
            QMessageBox.information(
                d,
                'Rollback concluído',
                f"Registro revertido para a revisão v{res.get('active_revision', '-')}.",
            )
            load_status()
        except Exception as exc:
            QMessageBox.warning(d, 'Rollback', str(exc))

    btn_refresh.clicked.connect(load_status)
    btn_scan.clicked.connect(run_scan)
    btn_public.clicked.connect(run_public)
    btn_qualify.clicked.connect(run_qualify)
    btn_enable.clicked.connect(lambda:change_state('enabled'))
    btn_disable.clicked.connect(lambda:change_state('disabled'))
    btn_quarantine.clicked.connect(lambda:change_state('quarantined'))
    btn_revoke.clicked.connect(lambda:change_state('revoked'))
    d.query_edit=q_edit
    d.discover_button=btn_scan
    d.public_button=btn_public
    d.qualify_button=btn_qualify
    d.enable_button=btn_enable
    d.disable_button=btn_disable
    d.registered_table=tbl_approved
    d.discovery_table=tbl_disc
    q_edit.returnPressed.connect(run_scan)
    btn_monitor.clicked.connect(run_monitor)
    btn_rollback.clicked.connect(run_rollback)

    load_status()
    run_scan()

    bb = QDialogButtonBox(QDialogButtonBox.Close)
    bb.button(QDialogButtonBox.Close).setText('Fechar')
    bb.rejected.connect(d.accept)
    outer.addWidget(bb)
    return d
