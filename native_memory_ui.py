"""Native dialogs for scope, professional memory and provenance."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout

from native_main import button, label, readable
from sgi.enterprise_memory import MEMORY_KINDS, STATES


def _dialog(win, title, width, height):
    dialog = QDialog(win)
    dialog.setWindowTitle(title)
    dialog.resize(width, height)
    return dialog, QVBoxLayout(dialog)


def _close(dialog, layout):
    close = QDialogButtonBox(QDialogButtonBox.Close)
    close.rejected.connect(dialog.reject)
    layout.addWidget(close)


def scopes_dialog(win):
    dialog, layout = _dialog(win, 'Estabelecimentos e unidades', 540, 330)
    listing = QListWidget()
    layout.addWidget(listing)
    fields = QFormLayout()
    kind, parent, name, identifier = QComboBox(), QComboBox(), QLineEdit(), QLineEdit()
    kind.addItems(['Estabelecimento', 'Unidade'])
    for caption, field in (('Tipo', kind), ('Estabelecimento', parent), ('Nome', name), ('Identificador', identifier)):
        fields.addRow(caption, field)
    layout.addLayout(fields)
    status = label('', 'sub', True)
    layout.addWidget(status)
    selected = win.scope_id

    def load():
        scopes = win.s.scopes(win.cid)
        parents = {row['id']: row['name'] for row in scopes if row['kind'] == 'estabelecimento'}
        listing.clear()
        parent.clear()
        for key, title in parents.items():
            parent.addItem(title, key)
        for row in scopes:
            origin = parents.get(row['parent_id'])
            listing.addItem(f"{origin} / {row['name']}" if origin else row['name'])

    def save():
        nonlocal selected
        try:
            selected = win.s.add_scope(win.cid, kind.currentText().lower(), name.text(),
                                       parent_id=parent.currentData() if kind.currentIndex() else None,
                                       identifier=identifier.text())
        except ValueError as exc:
            status.setText(str(exc))
            return
        name.clear()
        identifier.clear()
        load()
        status.setText('Escopo registrado.')

    parent.setEnabled(False)
    kind.currentIndexChanged.connect(lambda index: parent.setEnabled(index == 1))
    layout.addWidget(button('Registrar', save, True))
    _close(dialog, layout)
    load()
    dialog.exec()
    if selected != win.scope_id:
        win.reload_scopes(selected)
        win.scope_changed()


def memory_dialog(win):
    company, scope = win.cid, win.scope_id
    dialog, layout = _dialog(win, 'Memória · ' + win.scope_combo.currentText(), 690, 560)
    listing = QListWidget()
    layout.addWidget(listing)
    fields = QFormLayout()
    kind, state, origin = QComboBox(), QComboBox(), QComboBox()
    kind.addItems(sorted(MEMORY_KINDS))
    state.addItems(sorted(STATES))
    state.setCurrentText('declaração')
    origin.addItems(['interna', 'externa'])
    name, value, actor, reference = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
    related, document = QComboBox(), QComboBox()
    document.addItem('Nenhum',None)
    for doc in win.s.docs(company,scope_id=scope):
        document.addItem(doc['title'],doc['id'])
    for caption, field in (('Categoria', kind), ('Título', name), ('Informação', value), ('Situação', state),
                           ('Responsável pela decisão', actor), ('Origem', origin), ('Referência', reference),
                           ('Informação relacionada', related), ('Documento de evidência', document)):
        fields.addRow(caption, field)
    layout.addLayout(fields)
    status = label('Use o mesmo título e categoria para registrar uma nova revisão.', 'sub', True)
    layout.addWidget(status)

    def load():
        listing.clear()
        related.clear()
        related.addItem('Nenhuma',None)
        for row in win.s.memory(company, scope_id=scope, history=True):
            suffix = ' · desatualizado' if row['stale'] else ''
            item = QListWidgetItem(f"{row['title']} · rev. {row['revision']} · {row['state']}{suffix}")
            item.setToolTip(readable(row['payload'])+'\n'+readable(row['provenance']))
            item.setData(Qt.UserRole,row['id'])
            listing.addItem(item)
            if not row['stale']:
                related.addItem(row['title'],row['id'])

    def save():
        try:
            if not value.text().strip():
                raise ValueError('Preencha a informação.')
            sources=[]
            if related.currentData():
                sources.append(related.currentData())
            if document.currentData():
                evidence=win.s.document_evidence(company,document.currentData(),scope_id=scope)
                sources.append(evidence['id'])
            win.s.record_memory(company, scope, kind.currentText(), name.text(), {'texto': value.text()},
                                state=state.currentText(), actor=actor.text(),
                                provenance={'origin':origin.currentText(),'reference':reference.text()},source_ids=sources)
        except ValueError as exc:
            status.setText(str(exc))
            return
        status.setText('Decisão registrada.')
        load()

    layout.addWidget(button('Salvar informação', save, True))
    listing.itemDoubleClicked.connect(lambda item:evidence_dialog(win,company,scope,item.data(Qt.UserRole)))
    _close(dialog, layout)
    load()
    dialog.exec()


def evidence_dialog(win, cid, scope, node_id):
    dialog, layout = _dialog(win, 'Evidências e dependências', 720, 470)
    heading = label('', 'cardtitle', True)
    entries = QListWidget()
    layout.addWidget(heading)
    layout.addWidget(entries)
    visited = [node_id]

    def load(key):
        entry = win.s.evidence(cid, key, scope_id=scope)
        heading.setText(f"{entry['title']} · revisão {entry['revision']}"+(' · desatualizada' if entry['stale'] else ''))
        entries.clear()
        for source in entry['sources']:
            locator = source['payload'].get('location') or source['payload'].get('path') or ''
            item=QListWidgetItem(f"{source['title']} · rev. {source['revision']}"+(f' · {locator}' if locator else ''))
            item.setToolTip(readable(source['payload'])+'\n'+readable(source['provenance']))
            item.setData(Qt.UserRole,source['id'])
            entries.addItem(item)

    def follow(item):
        key=item.data(Qt.UserRole)
        visited.append(key)
        load(key)

    def back():
        if len(visited)>1:
            visited.pop()
            load(visited[-1])

    entries.itemDoubleClicked.connect(follow)
    layout.addWidget(button('Voltar à evidência anterior',back))
    _close(dialog, layout)
    load(node_id)
    dialog.exec()
