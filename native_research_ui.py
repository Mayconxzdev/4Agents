"""Research controls and the persisted, source-backed desktop profile."""
from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QInputDialog, QLineEdit, QMessageBox, QPlainTextEdit, QVBoxLayout

from native_main import button, label


def profile_dialog(win):
    cid, scope = win.cid,win.scope_id
    saved = win.s.enterprise_profile(cid,scope_id=scope)
    dialog = QDialog(win)
    dialog.setWindowTitle('Perfil empresarial')
    dialog.resize(750,610)
    layout=QVBoxLayout(dialog)
    layout.addWidget(label(win.scope_combo.currentText(),'cardtitle',True))
    if saved:
        summary = QPlainTextEdit()
        summary.setReadOnly(True)
        lines = ['Revisão '+str(saved['revision'])+(' · origem alterada' if saved['stale'] else '')]
        if 'indisponibilidade' in saved['payload'].get('cache',''):
            lines.append('A consulta atual falhou em parte. O perfil inclui capturas públicas anteriores, com suas datas originais.')
        for item in saved['payload']['claims']:
            source = item.get('reference',{})
            locator = ' · '.join(str(value) for value in (source.get('source_url') or source.get('title'),
                                  source.get('location'),source.get('retrieved_at'),
                                  'captura anterior' if source.get('previous_capture') else '') if value)
            lines.append(f"{item['topic']} · {item['kind']} · {item['scope']}\n{item['value']}"+(f'\n{locator}' if locator else ''))
        for conflict in saved['payload'].get('conflicts',[]):
            lines.append(f"Divergência em {conflict['field']} · {conflict['resolution']}")
        summary.setPlainText('\n\n'.join(lines))
        layout.addWidget(summary,1)
        conflicts = [item for item in saved['payload'].get('conflicts',[]) if item['field']!='CNPJ da fonte']
        if conflicts:
            def confirm():
                field,ok=QInputDialog.getItem(dialog,'Divergência','Campo a confirmar',
                                              [item['field'] for item in conflicts],0,False)
                if not ok:return
                value,ok=QInputDialog.getText(dialog,'Decisão profissional','Valor confirmado e sustentado pela profissional')
                if not ok or not value.strip():return
                actor,ok=QInputDialog.getText(dialog,'Decisão profissional','Responsável pela confirmação')
                if not ok:return
                try:
                    win.s.record_memory(cid,scope,'contexto',f'Divergência empresarial: {field}',
                                        {'campo':field,'valor':value.strip()},state='verificado',actor=actor,
                                        provenance={'origin':'interna','reference':'confirmação profissional no perfil empresarial'})
                except ValueError as exc:
                    QMessageBox.warning(dialog,'Portal SGI',str(exc))
                    return
                QMessageBox.information(dialog,'Decisão registrada','Ela será considerada na próxima composição do perfil.')
            layout.addWidget(button('Registrar decisão sobre divergência',confirm))
        def lineage():
            from native_memory_ui import evidence_dialog
            evidence_dialog(win,cid,scope,saved['id'])
        layout.addWidget(button('Fontes do perfil',lineage))
    else:
        layout.addWidget(label('Ainda não há perfil coletado para este escopo.','sub',True))
    layout.addWidget(label('A consulta pública usa os dados de identificação da empresa. Anexos internos só entram quando você os seleciona em um trabalho.','sub',True))
    form=QFormLayout()
    city, website, additional=QLineEdit(),QLineEdit(),QLineEdit()
    city.setMaxLength(100)
    website.setPlaceholderText('https://empresa.com.br/')
    additional.setPlaceholderText('Até três endereços HTTPS, separados por espaços')
    form.addRow('Município (opcional)',city)
    form.addRow('Site indicado (opcional)',website)
    form.addRow('Outras fontes autorizadas',additional)
    layout.addLayout(form)
    refresh=QCheckBox('Consultar novamente mesmo com pesquisa recente')
    layout.addWidget(refresh)

    def start():
        dialog.accept()
        win.start_enterprise_research(cid,scope,website=website.text().strip(),city=city.text().strip(),
                                      public_urls=additional.text().split(),refresh=refresh.isChecked())

    layout.addWidget(button('Pesquisar fontes públicas',start,True))
    close=QDialogButtonBox(QDialogButtonBox.Close)
    close.rejected.connect(dialog.reject)
    layout.addWidget(close)
    dialog.exec()
