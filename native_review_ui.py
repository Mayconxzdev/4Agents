"""Native dialogs for consultant review, criteria, forms and model setup."""
from __future__ import annotations
import os, re, shutil, subprocess
from pathlib import Path
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QLineEdit,
    QPlainTextEdit,
    QComboBox,
    QCheckBox,
    QLabel,
    QMessageBox,
    QScrollArea,
    QWidget,
    QPushButton,
    QFileDialog,
    QTabWidget,
    QProgressBar,
    QFrame,
)
from PySide6.QtCore import QUrl, QThread, Signal
from PySide6.QtGui import QDesktopServices
from sgi import native_review as review
from sgi.adaptive_ai import recommendation, ram_gib, configure_cloud, installed

_ANSI_RE = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]')
_PCT_RE = re.compile(r'(\d{1,3})\s*%')
ALLOWED_LOCAL_MODELS = ('qwen3:1.7b', 'qwen3:4b', 'qwen3:8b')
EMBEDDING_MODEL = 'nomic-embed-text:latest'
ALLOWED_PULL_MODELS = ALLOWED_LOCAL_MODELS + (EMBEDDING_MODEL,)


def find_ollama_executable() -> str | None:
    exe = shutil.which('ollama')
    if exe and Path(exe).is_file():
        return exe
    fallback = Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs' / 'Ollama' / 'ollama.exe'
    if fallback.is_file():
        return str(fallback)
    return None


def parse_ollama_pull_line(raw_line: str) -> tuple[int | None, str]:
    """Parse a single line/fragment of `ollama pull` output into (percent, message)."""
    cleaned = _ANSI_RE.sub('', raw_line or '').strip()
    if not cleaned:
        return None, ''
    pct_match = _PCT_RE.search(cleaned)
    pct = max(0, min(100, int(pct_match.group(1)))) if pct_match else None
    low = cleaned.lower()
    if 'success' in low:
        return 100, 'Download concluído com sucesso.'
    if 'writing manifest' in low:
        return 98, 'Gravando manifesto do modelo...'
    if 'verifying sha256' in low:
        return 95, 'Verificando integridade (SHA-256)...'
    if 'pulling manifest' in low:
        return 2, 'Obtendo manifesto do modelo...'
    if pct is not None:
        return pct, cleaned[:140]
    return None, cleaned[:140]


class OllamaPullWorker(QThread):
    """Background worker that runs `ollama pull` and streams real progress."""
    progress = Signal(int, str)
    finished_ok = Signal(list)
    failed = Signal(str)

    def __init__(self, models: list[str], executable: str | None = None, parent=None):
        super().__init__(parent)
        self.models = list(models)
        self.executable = executable
        self._proc = None
        self._cancelled = False

    def cancel(self):
        self._cancelled = True
        proc = self._proc
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass

    def run(self):
        exe = self.executable or find_ollama_executable()
        if not exe or not Path(exe).is_file():
            self.failed.emit('Ollama não foi encontrado neste computador. Instale o Ollama pelo site oficial primeiro.')
            return
        for model in self.models:
            if model not in ALLOWED_PULL_MODELS:
                self.failed.emit(f'Modelo não permitido: {model}')
                return
        total_models = max(1, len(self.models))
        completed: list[str] = []
        flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        try:
            for idx, model in enumerate(self.models):
                if self._cancelled:
                    self.failed.emit('Download cancelado pelo usuário.')
                    return
                base_pct = int((idx / total_models) * 100)
                self.progress.emit(base_pct, f'Iniciando download de {model}...')
                proc = subprocess.Popen(
                    [exe, 'pull', model],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    bufsize=0,
                    creationflags=flags,
                )
                self._proc = proc
                buf = bytearray()
                last_msg = f'Baixando {model}...'
                assert proc.stdout is not None
                while True:
                    chunk = proc.stdout.read(256)
                    if not chunk:
                        break
                    if self._cancelled:
                        self.cancel()
                        break
                    buf.extend(chunk)
                    while True:
                        sep_pos = -1
                        for sep in (b'\r', b'\n'):
                            pos = buf.find(sep)
                            if pos != -1 and (sep_pos == -1 or pos < sep_pos):
                                sep_pos = pos
                        if sep_pos == -1:
                            break
                        raw = bytes(buf[:sep_pos]).decode('utf-8', errors='replace')
                        del buf[:sep_pos + 1]
                        pct, msg = parse_ollama_pull_line(raw)
                        if msg:
                            last_msg = msg
                        if pct is not None:
                            overall = int(((idx + (pct / 100.0)) / total_models) * 100)
                            self.progress.emit(min(99, overall), f'{model}: {last_msg}')
                        elif msg:
                            self.progress.emit(base_pct, f'{model}: {last_msg}')
                if buf:
                    raw = bytes(buf).decode('utf-8', errors='replace')
                    pct, msg = parse_ollama_pull_line(raw)
                    if msg:
                        last_msg = msg
                    if pct is not None:
                        overall = int(((idx + (pct / 100.0)) / total_models) * 100)
                        self.progress.emit(min(99, overall), f'{model}: {last_msg}')
                rc = proc.wait()
                self._proc = None
                if self._cancelled:
                    self.failed.emit('Download cancelado pelo usuário.')
                    return
                if rc != 0:
                    self.failed.emit(f'Falha ao baixar {model} (código {rc}): {last_msg}')
                    return
                completed.append(model)
            # Verify primary model is visible in Ollama tags if server is reachable
            try:
                names = {x.get('name', '') for x in installed()}
                primary = self.models[0]
                if names and primary not in names and f'{primary}:latest' not in names:
                    self.failed.emit(f'Modelo {primary} não apareceu na lista do Ollama após o download.')
                    return
            except Exception:
                pass
            self.progress.emit(100, 'Modelos prontos para uso local.')
            self.finished_ok.emit(completed)
        except OSError as exc:
            self.failed.emit(f'Erro ao executar Ollama: {exc}')
        finally:
            self._proc = None

def dialog(win,title):
    d=QDialog(win);d.setWindowTitle(title);d.resize(650,490);outer=QVBoxLayout(d)
    scroll=QScrollArea();scroll.setWidgetResizable(True);body=QWidget();form=QFormLayout(body);scroll.setWidget(body);outer.addWidget(scroll)
    b=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);outer.addWidget(b);b.rejected.connect(d.reject)
    return d,form,b
def perform(win,d,fn,refresh=None):
    try:fn();d.accept()
    except Exception as exc:QMessageBox.warning(d,'Confira os dados',str(exc));return
    if refresh:refresh()

def criterion_dialog(win):
    cid=win.cid;d,f,b=dialog(win,'Novo critério autorizado')
    ref=QLineEdit();edition=QLineEdit();code=QLineEdit();summary=QPlainTextEdit();origin=QPlainTextEdit();person=QLineEdit();allow=QCheckBox('Tenho autorização específica para uso por IA')
    for k,w in [('Referencial interno/licenciado',ref),('Edição',edition),('Código',code),('Critério / resumo autorizado',summary),('Origem e licença',origin),('Responsável',person),('Permissão de IA',allow)]:f.addRow(k,w)
    b.accepted.connect(lambda:perform(win,d,lambda:review.add_criterion(win.s,cid,ref.text(),edition.text(),code.text(),summary.toPlainText(),origin.toPlainText(),person.text(),allow.isChecked()),win.review_page));d.exec()

def audit_dialog(win,check):
    cid=win.cid;d,f,b=dialog(win,'Revisar verificação de auditoria');question=QLabel(check['question']);question.setWordWrap(True);f.addRow('Verificação',question)
    outcome=QComboBox();outcome.addItems(['não verificado','atendido','não atendido','não aplicável']);outcome.setCurrentText(check['outcome'])
    docs=QComboBox();docs.addItem('Nenhuma',None)
    for x in win.s.docs(cid):docs.addItem(x['title'],x['id'])
    docs.setCurrentIndex(max(0,docs.findData(check['document_id'])));note=QPlainTextEdit(check['evidence_note'] or '');name=QLineEdit(check['reviewed_by'] or '')
    for k,w in [('Resultado',outcome),('Evidência',docs),('Justificativa',note),('Responsável',name)]:f.addRow(k,w)
    b.accepted.connect(lambda:perform(win,d,lambda:review.review_check(win.s,cid,check['id'],outcome.currentText(),note.toPlainText(),name.text(),docs.currentData()),win.review_page));d.exec()

def fill_form(win,template):
    cid=win.cid;d,f,b=dialog(win,template['title']);widgets={}
    for field in template['schema']['fields']:
        typ=field['type'];key=field['key']
        if typ in ('yesno','choice','document'):
            w=QComboBox();w.addItem('', '')
            if typ=='document':
                for x in win.s.docs(cid):w.addItem(x['title'],str(x['id']))
            else:
                for x in (['sim','não'] if typ=='yesno' else field['options']):w.addItem(x,x)
        elif typ=='textarea':w=QPlainTextEdit()
        else:
            w=QLineEdit()
            if typ=='date':w.setPlaceholderText('AAAA-MM-DD')
        widgets[key]=w;f.addRow(field['label']+(' *' if field['required'] else ''),w)
    def values():
        return {k:w.currentData() if isinstance(w,QComboBox) else w.toPlainText() if isinstance(w,QPlainTextEdit) else w.text() for k,w in widgets.items()}
    def conditional():
        v=values()
        for field in template['schema']['fields']:
            c=field.get('condition');w=widgets[field['key']];enabled=not c or v.get(c['field'])==c['equals'];w.setEnabled(enabled)
    for w in widgets.values():
        if isinstance(w,QComboBox):w.currentIndexChanged.connect(conditional)
    conditional()
    b.accepted.connect(lambda:perform(win,d,lambda:review.submit_form(win.s,cid,template['id'],values()),win.review_page));d.exec()

def review_page(win):
    from native_main import card,label,button
    if not win.cid:win.add_company();return
    cid=win.cid;win.page_start('Revisão e acervo','Valide as evidências e incorpore os materiais elaborados. Nenhuma aprovação é automática.')
    w,l=card();l.addWidget(label('Acervo documental','cardtitle'))
    docs=win.s.docs(cid)
    if not docs:
        l.addWidget(label('Nenhum documento vigente cadastrado para esta empresa.','sub',True))
    for doc in docs:
        row=QHBoxLayout()
        conf=doc.get('confidentiality','local')
        rev=doc.get('revision_index',1)
        row.addWidget(label(f"{doc['title']}  ·  [{conf}]  ·  rev {rev}  ·  {doc['status']}",'sub',True),1)
        next_level='público' if conf!='público' else 'local'
        toggle_label='Tornar público' if next_level=='público' else 'Tornar local'
        def _toggle(_,did=doc['id'],lvl=next_level):
            try:
                win.s.set_document_confidentiality(cid,did,lvl)
                win.status.setText(f'Documento marcado como {lvl}.')
                win.review_page()
            except Exception as exc:
                QMessageBox.warning(win,'Portal SGI',str(exc))
        def _replace(_,did=doc['id']):
            path,_=QFileDialog.getOpenFileName(win,'Selecionar nova revisão','','Documentos (*.pdf *.docx *.pptx *.txt *.md *.csv *.xlsx *.png *.jpg *.jpeg)')
            if not path:return
            win.async_run(lambda:win.s.replace_document(cid,did,path),lambda _:(win.status.setText('Nova revisão salva.'),win.review_page()),'Importando nova revisão...')
        def _delete(_,did=doc['id'],title=doc['title']):
            if QMessageBox.question(win,'Remover documento',f'Remover permanentemente "{title}"?')!=QMessageBox.Yes:return
            try:
                win.s.delete_document(cid,did)
                win.status.setText('Documento removido.')
                win.review_page()
            except Exception as exc:
                QMessageBox.warning(win,'Portal SGI',str(exc))
        row.addWidget(button(toggle_label,_toggle))
        row.addWidget(button('Nova revisão',_replace))
        row.addWidget(button('Remover',_delete))
        l.addLayout(row)
    win.content.addWidget(w)
    w,l=card();l.addWidget(label('Critérios autorizados','cardtitle'));l.addWidget(button('+ Novo critério',lambda:criterion_dialog(win),True))
    for x in review.criteria(win.s,cid):l.addWidget(label(f"{x['reference']} · {x['edition']} · {x['code']} — {x['summary']}",'sub',True))
    win.content.addWidget(w)
    w,l=card();l.addWidget(label('Auditorias e verificações','cardtitle'))
    for p in review.audits(win.s,cid)[:12]:
        l.addWidget(label(p['title'],'cardtitle',True))
        for c in p['checks'][:60]:l.addWidget(button(c['outcome']+' · '+c['question'][:85],lambda _,c=c:audit_dialog(win,c)))
    win.content.addWidget(w)
    w,l=card();l.addWidget(label('Formulários incorporados','cardtitle'))
    for t in review.forms(win.s,cid):l.addWidget(button(t['title'],lambda _,t=t:fill_form(win,t)))
    win.content.addWidget(w);win.content.addStretch()

def incorporate_dialog(win,cid,jid):
    j=next(x for x in win.s.jobs(cid) if x['id']==jid)
    candidates=[(i,r) for i,r in enumerate(j['results']) if r.get('tool') in ('curso','formulario') and r.get('review_state')=='aguardando revisão']
    if not candidates:QMessageBox.information(win,'Revisão','Não há curso ou formulário aguardando incorporação.');return
    d,f,b=dialog(win,'Incorporar rascunho revisado');choice=QComboBox()
    for i,r in candidates:choice.addItem(r['label'],i)
    who=QLineEdit();confirm=QCheckBox('Conferi o conteúdo e autorizo incorporar como rascunho')
    f.addRow('Material',choice);f.addRow('Responsável',who);f.addRow(confirm)
    def commit():
        if not confirm.isChecked():raise ValueError('Confirme a revisão.')
        review.incorporate(win.s,cid,jid,choice.currentData(),who.text())
    b.accepted.connect(lambda:perform(win,d,commit,lambda:win.job(cid,jid)));d.exec()

def cloud_dialog(win):
    d,f,b=dialog(win,'Provedor externo autorizado')
    presets=win.s.cloud_providers()
    base=QComboBox()
    for p in presets:
        base.addItem(p['name'],p['base_url'])
    model=QComboBox();model.setEditable(True)
    secret=QLineEdit();secret.setEchoMode(QLineEdit.Password)
    status=QLabel('Selecione o provedor, escolha ou digite o modelo e teste a conexão antes de salvar.');status.setWordWrap(True)
    def sync_models(*_):
        idx=base.currentIndex()
        preset=presets[idx] if 0<=idx<len(presets) else None
        model.clear()
        if preset:
            for m in preset['models']:model.addItem(m)
            model.setCurrentText(preset['default_model'])
    base.currentIndexChanged.connect(sync_models)
    sync_models()
    test_btn=QPushButton('Testar conexão')
    def run_test():
        test_btn.setEnabled(False)
        status.setText('Testando conexão com o provedor...')
        url=base.currentData();mdl=model.currentText().strip();key=secret.text().strip()
        def ok(res):
            try:
                test_btn.setEnabled(True)
                status.setText(f"Conexão validada: {res['model']} ({res['latency_ms']} ms).")
            except RuntimeError:pass
        def fail(msg):
            try:
                test_btn.setEnabled(True)
                status.setText('Falha no teste: '+msg)
            except RuntimeError:pass
        win.async_run(lambda:win.s.test_cloud_connection(url,mdl,key),ok,'Testando provedor em nuvem...',fail)
    test_btn.clicked.connect(run_test)
    f.addRow('Provedor',base);f.addRow('Identificador do modelo',model);f.addRow('Chave própria',secret)
    f.addRow('',test_btn);f.addRow('Status',status)
    info=QLabel('Chave guardada no cofre do Windows. A nuvem só é usada quando autorizada por trabalho e não recebe arquivos privados. Tarifas e retenção dependem do provedor.');info.setWordWrap(True);f.addRow(info)
    b.accepted.connect(lambda:perform(win,d,lambda:configure_cloud(win.s.folder,base.currentData(),model.currentText().strip(),secret.text().strip()),win.settings));d.exec()

def ai_setup_wizard(win, initial_tab: int = 0):
    """Friendly AI configuration wizard supporting local Ollama pull with real progress and cloud providers."""
    d = QDialog(win)
    d.setWindowTitle('Assistente de configuração de IA')
    d.resize(700, 560)
    outer = QVBoxLayout(d)
    outer.setSpacing(12)

    memory = ram_gib()
    recommended = recommendation(memory)
    summary = win.s.configured_ai_summary()
    ollama_exe = find_ollama_executable()

    header = QFrame()
    header.setObjectName('hero')
    hl = QVBoxLayout(header)
    hl.setContentsMargins(16, 12, 16, 12)
    hl.setSpacing(4)
    title_lbl = QLabel('Configure a inteligência do Portal SGI')
    title_lbl.setObjectName('cardtitle')
    hl.addWidget(title_lbl)
    ram_text = f'RAM detectada: {memory:.1f} GiB · Modelo local recomendado: {recommended}' if memory > 0 else f'Modelo local recomendado: {recommended}'
    hl.addWidget(QLabel(ram_text))
    active_parts = []
    if summary['local']:
        active_parts.append('Local: ' + ', '.join(summary['local']))
    if summary['cloud']:
        active_parts.append('Nuvem: ' + ', '.join(summary['cloud']))
    active_lbl = QLabel('Configuração atual: ' + (' | '.join(active_parts) if active_parts else 'Nenhuma IA configurada ainda'))
    active_lbl.setObjectName('sub')
    active_lbl.setWordWrap(True)
    hl.addWidget(active_lbl)
    outer.addWidget(header)

    tabs = QTabWidget()
    outer.addWidget(tabs, 1)

    # --- Tab 1: Local AI (Ollama) ---
    local_tab = QWidget()
    lt = QVBoxLayout(local_tab)
    lt.setSpacing(10)
    lt.addWidget(QLabel('A IA local roda no seu computador sem custos por uso e mantém documentos confidenciais 100% privados.'))

    local_form = QFormLayout()
    local_model = QComboBox()
    model_descriptions = {
        'qwen3:1.7b': 'qwen3:1.7b — Leve (recomendado até 12 GiB de RAM)',
        'qwen3:4b': 'qwen3:4b — Equilibrado (recomendado entre 12 e 24 GiB de RAM)',
        'qwen3:8b': 'qwen3:8b — Mais capaz (recomendado acima de 24 GiB de RAM)',
    }
    for m in ALLOWED_LOCAL_MODELS:
        local_model.addItem(model_descriptions[m], m)
    rec_idx = local_model.findData(recommended)
    if rec_idx >= 0:
        local_model.setCurrentIndex(rec_idx)
    local_form.addRow('Modelo principal', local_model)

    include_embed = QCheckBox(f'Baixar também busca semântica local ({EMBEDDING_MODEL})')
    include_embed.setChecked(True)
    local_form.addRow('Busca semântica', include_embed)
    lt.addLayout(local_form)

    ollama_status = QLabel(
        'Ollama detectado neste computador.' if ollama_exe else 'Ollama não detectado. Clique em "Baixar Ollama" abaixo para instalar primeiro.'
    )
    ollama_status.setObjectName('sub')
    ollama_status.setWordWrap(True)
    lt.addWidget(ollama_status)

    pull_bar = QProgressBar()
    pull_bar.setRange(0, 100)
    pull_bar.setValue(0)
    pull_bar.setFormat('%p%')
    lt.addWidget(pull_bar)

    pull_status = QLabel('Pronto para baixar e ativar o modelo selecionado.')
    pull_status.setObjectName('sub')
    pull_status.setWordWrap(True)
    lt.addWidget(pull_status)

    local_actions = QHBoxLayout()
    pull_btn = QPushButton('Baixar e ativar modelo local')
    pull_btn.setObjectName('primary')
    cancel_pull_btn = QPushButton('Cancelar download')
    cancel_pull_btn.setEnabled(False)
    download_ollama_btn = QPushButton('Baixar Ollama (site oficial)')
    download_ollama_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl('https://ollama.com/download/windows')))
    local_actions.addWidget(pull_btn)
    local_actions.addWidget(cancel_pull_btn)
    local_actions.addStretch()
    local_actions.addWidget(download_ollama_btn)
    lt.addLayout(local_actions)
    lt.addStretch()

    worker_holder: dict[str, OllamaPullWorker | None] = {'worker': None}

    def start_pull():
        models_to_pull = [local_model.currentData()]
        if include_embed.isChecked():
            models_to_pull.append(EMBEDDING_MODEL)
        pull_btn.setEnabled(False)
        cancel_pull_btn.setEnabled(True)
        local_model.setEnabled(False)
        include_embed.setEnabled(False)
        pull_bar.setValue(0)
        pull_status.setText('Conectando ao Ollama...')

        worker = OllamaPullWorker(models_to_pull, parent=d)
        worker_holder['worker'] = worker

        def on_progress(pct: int, msg: str):
            pull_bar.setValue(pct)
            pull_status.setText(msg)

        def on_done(downloaded: list):
            worker_holder['worker'] = None
            pull_btn.setEnabled(True)
            cancel_pull_btn.setEnabled(False)
            local_model.setEnabled(True)
            include_embed.setEnabled(True)
            pull_bar.setValue(100)
            pull_status.setText('Download concluído: ' + ', '.join(downloaded) + '. Ativando no Portal...')

            def after_detect(models):
                win.ai_ready(models)
                try:
                    pull_status.setText('IA local ativada: ' + (', '.join(models) or ', '.join(downloaded)))
                    active_lbl.setText('Configuração atual: Local: ' + (', '.join(models) or ', '.join(downloaded)))
                except RuntimeError:
                    pass
            win.async_run(win.s.discover_ai, after_detect, 'Detectando IA local...')

        def on_fail(msg: str):
            worker_holder['worker'] = None
            pull_btn.setEnabled(True)
            cancel_pull_btn.setEnabled(False)
            local_model.setEnabled(True)
            include_embed.setEnabled(True)
            pull_status.setText('Não concluído: ' + msg)

        worker.progress.connect(on_progress)
        worker.finished_ok.connect(on_done)
        worker.failed.connect(on_fail)
        worker.start()

    def cancel_pull():
        w = worker_holder.get('worker')
        if w is not None and w.isRunning():
            w.cancel()
            pull_status.setText('Cancelando download...')

    pull_btn.clicked.connect(start_pull)
    cancel_pull_btn.clicked.connect(cancel_pull)
    tabs.addTab(local_tab, 'IA Local (Ollama)')

    # --- Tab 2: Cloud AI ---
    cloud_tab = QWidget()
    ct = QVBoxLayout(cloud_tab)
    ct.setSpacing(10)
    ct.addWidget(QLabel('Configure um ou mais provedores externos (Gemini, Groq, OpenAI ou OpenRouter). A chave fica salva no cofre do Windows.'))

    presets = win.s.cloud_providers()
    cloud_form = QFormLayout()
    base = QComboBox()
    for p in presets:
        base.addItem(p['name'], p['base_url'])
    model = QComboBox()
    model.setEditable(True)
    secret = QLineEdit()
    secret.setEchoMode(QLineEdit.Password)
    secret.setPlaceholderText('Cole sua chave de API aqui')
    cloud_status = QLabel('Selecione o provedor, escolha o modelo e clique em "Testar conexão" antes de salvar.')
    cloud_status.setObjectName('sub')
    cloud_status.setWordWrap(True)

    def sync_models(*_):
        idx = base.currentIndex()
        preset = presets[idx] if 0 <= idx < len(presets) else None
        model.clear()
        if preset:
            for m in preset['models']:
                model.addItem(m)
            model.setCurrentText(preset['default_model'])

    base.currentIndexChanged.connect(sync_models)
    sync_models()

    cloud_form.addRow('Provedor', base)
    cloud_form.addRow('Modelo', model)
    cloud_form.addRow('Chave de API', secret)
    ct.addLayout(cloud_form)
    ct.addWidget(cloud_status)

    cloud_actions = QHBoxLayout()
    test_btn = QPushButton('Testar conexão')
    save_cloud_btn = QPushButton('Salvar provedor em nuvem')
    save_cloud_btn.setObjectName('primary')
    cloud_actions.addWidget(test_btn)
    cloud_actions.addWidget(save_cloud_btn)
    cloud_actions.addStretch()
    ct.addLayout(cloud_actions)

    cloud_note = QLabel('A nuvem só é usada quando autorizada por trabalho e nunca recebe documentos marcados como "local".')
    cloud_note.setObjectName('sub')
    cloud_note.setWordWrap(True)
    ct.addWidget(cloud_note)
    ct.addStretch()

    def run_cloud_test():
        test_btn.setEnabled(False)
        cloud_status.setText('Testando conexão com o provedor...')
        url = base.currentData()
        mdl = model.currentText().strip()
        key = secret.text().strip()

        def ok(res):
            try:
                test_btn.setEnabled(True)
                cloud_status.setText(f"Conexão validada: {res['model']} ({res['latency_ms']} ms).")
            except RuntimeError:
                pass

        def fail(msg):
            try:
                test_btn.setEnabled(True)
                cloud_status.setText('Falha no teste: ' + msg)
            except RuntimeError:
                pass

        win.async_run(lambda: win.s.test_cloud_connection(url, mdl, key), ok, 'Testando provedor em nuvem...', fail)

    def save_cloud():
        try:
            saved = configure_cloud(win.s.folder, base.currentData(), model.currentText().strip(), secret.text().strip())
            cloud_status.setText(f"Provedor salvo: {saved['name']} ({saved['model']}).")
            refreshed = win.s.configured_ai_summary()
            parts = []
            if refreshed['local']:
                parts.append('Local: ' + ', '.join(refreshed['local']))
            if refreshed['cloud']:
                parts.append('Nuvem: ' + ', '.join(refreshed['cloud']))
            active_lbl.setText('Configuração atual: ' + ' | '.join(parts))
            win.ai_ready(refreshed['local'])
        except Exception as exc:
            QMessageBox.warning(d, 'Confira os dados', str(exc))

    test_btn.clicked.connect(run_cloud_test)
    save_cloud_btn.clicked.connect(save_cloud)
    tabs.addTab(cloud_tab, 'IA em Nuvem')

    if initial_tab in (0, 1):
        tabs.setCurrentIndex(initial_tab)

    # Expose useful widgets on dialog for inspection/testing
    d.tabs = tabs
    d.local_model = local_model
    d.include_embed = include_embed
    d.pull_bar = pull_bar
    d.pull_status = pull_status
    d.pull_btn = pull_btn
    d.cloud_base = base
    d.cloud_model = model
    d.cloud_secret = secret
    d.cloud_test_btn = test_btn
    d.cloud_save_btn = save_cloud_btn
    d.cloud_status = cloud_status

    close_box = QDialogButtonBox(QDialogButtonBox.Close)
    close_box.button(QDialogButtonBox.Close).setText('Concluir')
    close_box.rejected.connect(d.accept)
    outer.addWidget(close_box)

    def cleanup():
        w = worker_holder.get('worker')
        if w is not None and w.isRunning():
            w.cancel()
            w.wait(2000)

    d.finished.connect(cleanup)
    return d


def model_install_dialog(win):
    d = ai_setup_wizard(win, initial_tab=0)
    d.exec()
    win.settings()
