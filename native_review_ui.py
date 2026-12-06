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
    QInputDialog,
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
    QRadioButton,
    QButtonGroup,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QAbstractItemView,
    QGroupBox,
)
from PySide6.QtCore import Qt, QTimer, QUrl, QThread, Signal
from PySide6.QtGui import QDesktopServices
from sgi import native_review as review
from sgi.adaptive_ai import ram_gib, installed, model_inventory, validate_local_model_id

_CAPABILITY_LABELS = {
    'completion': 'texto',
    'thinking': 'raciocínio',
    'vision': 'visão',
    'tools': 'ferramentas',
    'embedding': 'embedding',
}


def _format_capabilities(caps) -> str:
    """Translate Ollama capability tokens into readable Portuguese tags."""
    items = []
    for cap in (caps or []):
        label = _CAPABILITY_LABELS.get(str(cap).lower(), str(cap))
        if label and label not in items:
            items.append(label)
    return ', '.join(items) or '—'


def _format_size(size_bytes, param_size: str = '') -> str:
    """Format model disk size and optional parameter count."""
    parts = []
    if param_size:
        parts.append(str(param_size))
    if size_bytes and size_bytes > 0:
        gib = size_bytes / (2 ** 30)
        if gib >= 1.0:
            parts.append(f'{gib:.1f} GiB')
        else:
            parts.append(f'{size_bytes / (2 ** 20):.0f} MiB')
    return ' · '.join(parts) or '—'


def _format_context_length(ctx) -> str:
    """Format integer context window size for display."""
    if not ctx or not isinstance(ctx, (int, float)) or ctx <= 0:
        return '—'
    return f'{int(ctx):,}'.replace(',', '.')


def _format_hardware_summary(service) -> str:
    """Build hardware summary string using hardware_profile() with ram_gib() fallback."""
    profile = None
    if hasattr(service, 'hardware_profile'):
        try:
            profile = service.hardware_profile()
        except Exception:
            profile = None
    if isinstance(profile, dict):
        ram = float(profile.get('ram_gib') or ram_gib() or 0.0)
        gpus = profile.get('gpus') or []
        gpu_parts = []
        for g in gpus:
            if isinstance(g, dict):
                gname = (g.get('name') or 'GPU').strip()
                vram = g.get('vram_gib')
                if vram is None and g.get('memory_mb'):
                    vram = float(g['memory_mb']) / 1024.0
                if vram and float(vram) > 0:
                    gpu_parts.append(f'{gname} ({float(vram):.1f} GiB VRAM)')
                else:
                    gpu_parts.append(gname)
            elif g:
                gpu_parts.append(str(g))
        if not gpu_parts and profile.get('gpu_name'):
            vram = float(profile.get('vram_gib') or 0.0)
            gpu_parts.append(f"{profile['gpu_name']} ({vram:.1f} GiB VRAM)" if vram > 0 else str(profile['gpu_name']))
        elif not gpu_parts and float(profile.get('vram_gib') or 0.0) > 0:
            gpu_parts.append(f"GPU ({float(profile['vram_gib']):.1f} GiB VRAM)")
        gpu_txt = ', '.join(gpu_parts) if gpu_parts else 'Integrada / CPU (sem VRAM dedicada)'
        ram_txt = f'{ram:.1f} GiB' if ram > 0 else 'Não informada'
        return f'Hardware detectado: RAM {ram_txt} · GPU: {gpu_txt}'
    memory = ram_gib()
    return f'Memória deste computador: {memory:.1f} GiB' if memory else 'Hardware: verificação indisponível'

_ANSI_RE = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]')
_PCT_RE = re.compile(r'(\d{1,3})\s*%')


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
        try:
            self.models = [validate_local_model_id(model) for model in self.models]
        except ValueError as exc:
            self.failed.emit(str(exc))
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
    for x in win.s.docs(cid,scope_id=win.scope_id):docs.addItem(x['title'],x['id'])
    docs.setCurrentIndex(max(0,docs.findData(check['document_id'])));note=QPlainTextEdit(check['evidence_note'] or '');name=QLineEdit(check['reviewed_by'] or '')
    for k,w in [('Resultado',outcome),('Evidência',docs),('Justificativa',note),('Responsável',name)]:f.addRow(k,w)
    b.accepted.connect(lambda:perform(win,d,lambda:review.review_check(win.s,cid,check['id'],outcome.currentText(),note.toPlainText(),name.text(),docs.currentData(),scope_id=win.scope_id),win.review_page));d.exec()

def fill_form(win,template):
    from sgi.form_engine import evaluate_formula
    cid=win.cid;d,f,b=dialog(win,template['title']);widgets={}
    calc_fields=[]
    for field in template['schema']['fields']:
        typ=field['type'];key=field['key']
        if typ in ('yesno','choice','document'):
            w=QComboBox();w.addItem('', '')
            if typ=='document':
                for x in win.s.docs(cid,scope_id=win.scope_id):w.addItem(x['title'],str(x['id']))
            else:
                for x in (['sim','não'] if typ=='yesno' else field['options']):w.addItem(x,x)
        elif typ=='textarea':w=QPlainTextEdit()
        elif typ=='calculated':
            w=QLineEdit();w.setReadOnly(True)
            w.setPlaceholderText(f"Calculado: {field.get('formula', '')}")
            calc_fields.append(field)
        else:
            w=QLineEdit()
            if typ=='date':w.setPlaceholderText('AAAA-MM-DD')
            elif typ=='number':
                hints=[]
                if field.get('min_value') is not None: hints.append(f"mín {field['min_value']}")
                if field.get('max_value') is not None: hints.append(f"máx {field['max_value']}")
                if hints: w.setPlaceholderText(' · '.join(hints))
        widgets[key]=w;f.addRow(field['label']+(' *' if field['required'] else ''),w)
    def values():
        return {k:w.currentData() if isinstance(w,QComboBox) else w.toPlainText() if isinstance(w,QPlainTextEdit) else w.text() for k,w in widgets.items()}
    def refresh_calc():
        v=values()
        for cf in calc_fields:
            res=evaluate_formula(cf.get('formula',''), v)
            widgets[cf['key']].setText('' if res is None else str(res))
    def conditional():
        refresh_calc()
        v=values()
        for field in template['schema']['fields']:
            c=field.get('condition');w=widgets[field['key']];enabled=not c or v.get(c['field'])==c['equals'];w.setEnabled(enabled)
    for w in widgets.values():
        if isinstance(w,QComboBox):w.currentIndexChanged.connect(conditional)
        elif isinstance(w,QLineEdit) and not w.isReadOnly():w.textChanged.connect(refresh_calc)
    conditional()
    b.accepted.connect(lambda:perform(win,d,lambda:review.submit_form(win.s,cid,template['id'],values(),scope_id=win.scope_id),win.review_page));d.exec()

def document_search_dialog(win):
    cid=win.cid;d=QDialog(win);d.setWindowTitle('Pesquisar no acervo e verificar duplicidades');d.resize(760,540)
    lay=QVBoxLayout(d)
    top=QHBoxLayout();q=QLineEdit();q.setPlaceholderText('Digite termos, norma, equipamento ou assunto...');btn=QPushButton('Pesquisar');top.addWidget(q,1);top.addWidget(btn);lay.addLayout(top)
    out=QPlainTextEdit();out.setReadOnly(True);lay.addWidget(out,1)
    def run_search():
        txt=q.text().strip()
        parts=[]
        if txt:
            res=win.s.search_documents(cid,txt,scope_id=win.scope_id)
            parts.append(f"Busca ({res['mode']}) — {len(res['hits'])} trecho(s) encontrado(s):")
            for h in res['hits']:
                parts.append(f"• {h['title']} [{h['location']}] (score {h['score']}): {h['snippet'][:240]}")
        dups=win.s.find_company_duplicates(cid,scope_id=win.scope_id)
        parts.append(f"\nDuplicidades detectadas: {dups['total_alerts']} (exatas={len(dups['exact_duplicates'])}, textuais={len(dups['near_duplicates'])})")
        for ed in dups['exact_duplicates']:
            parts.append('  - Arquivo idêntico: ' + ', '.join(x['title'] for x in ed['documents']))
        for nd in dups['near_duplicates']:
            parts.append(f"  - Conteúdo similar ({nd['similarity']:.0%}): {nd['doc_a']['title']} <-> {nd['doc_b']['title']}")
        out.setPlainText('\n'.join(parts))
    btn.clicked.connect(run_search);q.returnPressed.connect(run_search);run_search()
    bb=QDialogButtonBox(QDialogButtonBox.Close);bb.rejected.connect(d.accept);lay.addWidget(bb);d.exec()

def bind_indicator_dialog(win,template):
    cid=win.cid;d,f,b=dialog(win,f"Vincular indicador — {template['title']}")
    existing=dict((template.get('schema') or {}).get('indicator_binding') or {})
    name=QLineEdit(existing.get('indicator_name', template['title'][:120]))
    unit=QLineEdit(existing.get('unit','%'))
    op=QComboBox();op.addItems(['média','soma','contagem','percentual'])
    if existing.get('operation'): op.setCurrentText(existing['operation'])
    fields=template.get('schema',{}).get('fields',[])
    per_c=QComboBox();val_c=QComboBox();den_c=QComboBox();den_c.addItem('(nenhum / yesno)','')
    for fld in fields:
        per_c.addItem(f"{fld['key']} — {fld['label']}", fld['key'])
        val_c.addItem(f"{fld['key']} — {fld['label']}", fld['key'])
        den_c.addItem(f"{fld['key']} — {fld['label']}", fld['key'])
    if existing.get('period_field'): per_c.setCurrentIndex(max(0,per_c.findData(existing['period_field'])))
    if existing.get('value_field'): val_c.setCurrentIndex(max(0,val_c.findData(existing['value_field'])))
    if existing.get('denominator_field'): den_c.setCurrentIndex(max(0,den_c.findData(existing['denominator_field'])))
    tgt=QLineEdit('' if existing.get('target') is None else str(existing['target']))
    for k,w in [('Nome do indicador',name),('Unidade',unit),('Operação',op),('Campo de data',per_c),('Campo de valor',val_c),('Campo denominador',den_c),('Meta (opcional)',tgt)]:
        f.addRow(k,w)
    def commit():
        binding={
            'indicator_name': name.text(),
            'unit': unit.text(),
            'operation': op.currentText(),
            'period_field': per_c.currentData(),
            'value_field': val_c.currentData(),
            'denominator_field': den_c.currentData(),
            'target': float(tgt.text().replace(',','.')) if tgt.text().strip() else None,
            'higher_is_better': True,
        }
        review.bind_form_indicator(win.s,cid,template['id'],binding,scope_id=win.scope_id)
    b.accepted.connect(lambda:perform(win,d,commit,win.review_page));d.exec()

def review_page(win):
    from native_main import card,label,button
    if not win.cid:win.add_company();return
    cid=win.cid;win.page_start('Revisão e acervo','Valide as evidências e incorpore os materiais elaborados. Nenhuma aprovação é automática.')
    w,l=card()
    doc_hdr=QHBoxLayout();doc_hdr.addWidget(label('Acervo documental','cardtitle'),1)
    def _batch_import():
        paths,_=QFileDialog.getOpenFileNames(win,'Importar documentos em lote','','Documentos (*.pdf *.docx *.pptx *.txt *.md *.csv *.xlsx *.png *.jpg *.jpeg)')
        if not paths: return
        def _done(rep):
            msg=f"Importados: {len(rep['imported'])} · Duplicados: {len(rep['duplicates'])} · Erros: {len(rep['errors'])}"
            win.status.setText(msg)
            QMessageBox.information(win,'Importação em lote',msg)
            win.review_page()
        win.async_run(lambda:win.s.import_files(cid,paths,scope_id=win.scope_id),_done,'Importando lote de documentos...')
    doc_hdr.addWidget(button('Importar em lote',_batch_import,True))
    doc_hdr.addWidget(button('Pesquisar no acervo',lambda:document_search_dialog(win)))
    l.addLayout(doc_hdr)
    docs=win.s.docs(cid,scope_id=win.scope_id)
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
    for p in review.audits(win.s,cid,scope_id=win.scope_id)[:12]:
        l.addWidget(label(p['title'],'cardtitle',True))
        for c in p['checks'][:60]:l.addWidget(button(c['outcome']+' · '+c['question'][:85],lambda _,c=c:audit_dialog(win,c)))
    win.content.addWidget(w)
    w,l=card();l.addWidget(label('Não conformidades, CAPA e verificação de eficácia','cardtitle'))
    acts=review.corrective_actions(win.s,cid,scope_id=win.scope_id)
    if not acts:
        l.addWidget(label('Nenhuma ação corretiva incorporada neste escopo. Incorpore um plano 5W2H ou 8D a partir de um trabalho concluído.','sub',True))
    for act in acts[:30]:
        eff_tag='Eficaz' if act['efficacy_verified'] else 'Eficácia pendente'
        l.addWidget(button(f"[{act['status']} · {eff_tag}] {act['finding_title'][:55]} — {act['title'][:55]}",lambda _,a=act:action_effectiveness_dialog(win,a)))
    win.content.addWidget(w)
    w,l=card();l.addWidget(label('Decisões profissionais SST / NRs e prazos','cardtitle'));l.addWidget(button('+ Registrar decisão NR',lambda:nr_decision_dialog(win),True))
    decisions=review.nr_decisions(win.s,cid,scope_id=win.scope_id)
    if not decisions:
        l.addWidget(label('Nenhuma decisão profissional de aplicabilidade NR registrada neste estabelecimento.','sub',True))
    for dec in decisions[:30]:
        stale_tag=' [reavaliar]' if dec['stale'] else ''
        due_tag=f" · prazo {dec['due_date']}" if dec['due_date'] else ''
        l.addWidget(label(f"{dec['nr_code']} · {dec['decision']}{due_tag}{stale_tag} — {dec['reviewer']}: {dec['justification'][:140]}",'sub',True))
    win.content.addWidget(w)
    w,l=card();l.addWidget(label('Formulários incorporados','cardtitle'))
    forms_list=review.forms(win.s,cid,scope_id=win.scope_id)
    if not forms_list:
        l.addWidget(label('Nenhum formulário incorporado neste escopo.','sub',True))
    for t in forms_list:
        frow=QHBoxLayout()
        frow.addWidget(button(t['title'],lambda _,t=t:fill_form(win,t)),1)
        def _export_subs(_,t=t):
            path,_=QFileDialog.getSaveFileName(win,'Exportar submissões',f"respostas-form-{t['id']}.xlsx",'Planilha XLSX (*.xlsx)')
            if not path: return
            raw,_=review.export_form_submissions_file(win.s,cid,t['id'],'xlsx',scope_id=win.scope_id)
            Path(path).write_bytes(raw)
            win.status.setText('Respostas exportadas para XLSX.')
        def _reimport_subs(_,t=t):
            path,_=QFileDialog.getOpenFileName(win,'Reimportar submissões preenchidas','','Planilhas (*.xlsx *.csv)')
            if not path: return
            rep=review.import_form_submissions(win.s,cid,t['id'],path,scope_id=win.scope_id)
            QMessageBox.information(win,'Reimportação concluída',f"Inseridos: {rep['inserted']} · Duplicados ignorados: {rep['duplicates']} · Erros: {len(rep['errors'])}")
            win.review_page()
        frow.addWidget(button('Exportar XLSX',_export_subs))
        frow.addWidget(button('Reimportar planilha',_reimport_subs))
        frow.addWidget(button('Vincular indicador',lambda _,t=t:bind_indicator_dialog(win,t)))
        l.addLayout(frow)
    win.content.addWidget(w)
    w,l=card();l.addWidget(label('Indicadores e medições (BI)','cardtitle'))
    inds=review.indicators(win.s,cid,scope_id=win.scope_id)
    if not inds:
        l.addWidget(label('Nenhum indicador calculado ou alimentado por formulários neste escopo.','sub',True))
    for ind in inds[:20]:
        lat=ind.get('latest')
        lat_txt=f"{lat['period']}: {lat['value']:,.2f} {ind['unit']} ({lat['source']})" if lat else 'Sem medições ainda'
        meta_txt=f" · Meta: {ind['target']}" if ind.get('target') is not None else ''
        l.addWidget(label(f"{ind['name']}{meta_txt} — {lat_txt}",'sub',True))
    win.content.addWidget(w)

    w,l=card();l.addWidget(label('Cursos e capacitações incorporados','cardtitle'))
    course_list=review.courses(win.s,cid,scope_id=win.scope_id)
    if not course_list:
        l.addWidget(label('Nenhum curso incorporado neste escopo.','sub',True))
    for crs in course_list[:20]:
        crow=QHBoxLayout()
        dur_txt=f"{crs['duration_hours']:g}h" if crs.get('duration_hours') else '-'
        rev_tag=f"{crs['pedagogical_status']}" + (f" ({crs['reviewer']})" if crs.get('reviewer') else '')
        crow.addWidget(
            label(
                f"{crs['title']}  ·  {dur_txt}  ·  {crs['modules_count']} mód. / {crs['questions_count']} q.  ·  "
                f"Profundidade: {crs['depth_status']}  ·  Validação: {rev_tag}",
                'sub', True,
            ),
            1,
        )
        def _export_kit(_,crs=crs):
            path,_=QFileDialog.getSaveFileName(win,'Exportar kit completo do curso',f"kit-curso-{crs['id']}.zip",'Arquivo ZIP (*.zip)')
            if not path: return
            win.async_run(
                lambda:review.export_course_kit(win.s,cid,crs['id'],path,scope_id=win.scope_id),
                lambda _:(win.status.setText(f'Kit completo salvo em {path}'),QMessageBox.information(win,'Kit do curso','Pacote pedagógico salvo: apostila, slides editáveis, plano de aula, exercícios, avaliações, gabarito e SCORM. Vídeo narrado não faz parte do freela.')),
                'Gerando kit completo do curso...',
            )
        crow.addWidget(button('Exportar kit completo (ZIP)',_export_kit))
        crow.addWidget(button('Registrar revisão pedagógica',lambda _,crs=crs:course_review_dialog(win,crs)))
        l.addLayout(crow)
    win.content.addWidget(w);win.content.addStretch()

def course_review_dialog(win,course_item):
    cid=win.cid;d,f,b=dialog(win,f"Revisão pedagógica — {course_item['title'][:50]}")
    f.addRow('Curso',QLabel(course_item['title']))
    f.addRow('Cobertura / Profundidade',QLabel(f"{course_item['objectives_covered_pct']}% objetivos · {course_item['depth_status']}"))
    status=QComboBox();status.addItems(['aprovado pelo instrutor','ajustes pedagógicos solicitados','pendente de validação externa'])
    if course_item.get('pedagogical_status') in ('aprovado pelo instrutor','ajustes pedagógicos solicitados','pendente de validação externa'):
        status.setCurrentText(course_item['pedagogical_status'])
    notes=QPlainTextEdit(course_item.get('review_notes') or '')
    who=QLineEdit(course_item.get('reviewer') or '')
    who.setPlaceholderText('Nome do instrutor / pedagogo responsável')
    for k,w in [('Status pedagógico',status),('Parecer / observações',notes),('Instrutor responsável',who)]:
        f.addRow(k,w)
    b.accepted.connect(lambda:perform(win,d,lambda:review.record_course_review(
        win.s,cid,course_item['id'],status.currentText(),notes.toPlainText(),who.text(),scope_id=win.scope_id
    ),win.review_page))
    d.exec()

def action_effectiveness_dialog(win,action):
    cid=win.cid;d,f,b=dialog(win,'Acompanhamento de ação corretiva e eficácia')
    f.addRow('Não conformidade',QLabel(f"{action['finding_title']} ({action['finding_severity']})"))
    f.addRow('Ação corretiva',QLabel(action['title']))
    f.addRow('Responsável / Prazo',QLabel(f"{action['owner'] or '-'}  ·  {action['due_date'] or '-'}"))
    status=QComboBox();status.addItems(['planejada','em andamento','concluída','ineficaz','encerrada']);status.setCurrentText(action['status'])
    ev_note=QPlainTextEdit(action['evidence_note'] or '')
    eff_chk=QCheckBox('Eficácia verificada com evidência objetiva')
    eff_chk.setChecked(bool(action['efficacy_verified']))
    ver_note=QPlainTextEdit(action['verification_note'] or '')
    who=QLineEdit(action['verified_by'] or '')
    for k,w in [('Status da ação',status),('Evidência de implantação',ev_note),('Verificação de eficácia',eff_chk),('Evidência / parecer de eficácia',ver_note),('Verificado por',who)]:
        f.addRow(k,w)
    b.accepted.connect(lambda:perform(win,d,lambda:review.verify_action_effectiveness(
        win.s,cid,action['id'],status.currentText(),ev_note.toPlainText(),eff_chk.isChecked(),ver_note.toPlainText(),who.text(),scope_id=win.scope_id
    ),win.review_page))
    d.exec()

def nr_decision_dialog(win):
    cid=win.cid;d,f,b=dialog(win,'Registrar decisão profissional SST / NR')
    code=QLineEdit();code.setPlaceholderText('Ex.: NR-12, NR-31, NR-32')
    dec=QComboBox();dec.addItems(['aplicável — confirmado','não aplicável — exceção validada','contradição esclarecida','pendente de vistoria'])
    due=QLineEdit();due.setPlaceholderText('Prazo opcional (AAAA-MM-DD)')
    just=QPlainTextEdit()
    who=QLineEdit();who.setPlaceholderText('Nome e registro (CREA / CRM / MTE)')
    for k,w in [('Norma (NR)',code),('Decisão profissional',dec),('Prazo de adequação',due),('Justificativa técnica / evidência',just),('Profissional habilitado',who)]:
        f.addRow(k,w)
    b.accepted.connect(lambda:perform(win,d,lambda:review.record_nr_decision(
        win.s,cid,code.text(),dec.currentText(),just.toPlainText(),who.text(),due_date=due.text(),scope_id=win.scope_id
    ),win.review_page))
    d.exec()

def incorporate_dialog(win,cid,jid):
    j=next(x for x in win.s.jobs(cid,scope_id=win.scope_id) if x['id']==jid)
    candidates=[(i,r) for i,r in enumerate(j['results']) if r.get('tool') in ('curso','formulario','nc_5w2h','capa_8d','gro_pgr','incidente_sst') and r.get('review_state')=='aguardando revisão']
    if not candidates:QMessageBox.information(win,'Revisão','Não há curso, formulário, 5W2H, 8D, GRO/PGR ou incidente aguardando incorporação.');return
    d,f,b=dialog(win,'Incorporar rascunho revisado');choice=QComboBox()
    for i,r in candidates:choice.addItem(r['label'],i)
    who=QLineEdit();confirm=QCheckBox('Conferi o conteúdo e autorizo incorporar como rascunho')
    f.addRow('Material',choice);f.addRow('Responsável',who);f.addRow(confirm)
    def commit():
        if not confirm.isChecked():raise ValueError('Confirme a revisão.')
        review.incorporate(win.s,cid,jid,choice.currentData(),who.text(),scope_id=win.scope_id)
    b.accepted.connect(lambda:perform(win,d,commit,lambda:win.job(cid,jid)));d.exec()

def cloud_dialog(win):
    ai_setup_wizard(win, initial_tab=1).exec()


def ai_setup_wizard(win, initial_tab: int = 0):
    """Unified wizard for local Ollama models, live catalog discovery, and cloud/custom APIs."""
    d = QDialog(win)
    d.setWindowTitle('Assistente de configuração de IA')
    d.resize(880, 680)
    outer = QVBoxLayout(d)
    outer.setSpacing(10)
    closed = False
    worker = None
    syncing_mode = False

    header = QFrame()
    header.setObjectName('hero')
    hl = QVBoxLayout(header)
    hl.setContentsMargins(16, 12, 16, 12)
    title = QLabel('Modelos de inteligência artificial')
    title.setObjectName('cardtitle')
    hl.addWidget(title)
    hardware_label = QLabel(_format_hardware_summary(win.s))
    hardware_label.setWordWrap(True)
    hl.addWidget(hardware_label)
    active = QLabel()
    active.setObjectName('sub')
    active.setWordWrap(True)
    hl.addWidget(active)
    outer.addWidget(header)

    def refresh_status():
        summary = win.s.configured_ai_summary()
        parts = []
        if summary['local']:
            mode_tag = f" [fixo: {summary['preferred_model']}]" if summary.get('local_mode') == 'pinned' and summary.get('preferred_model') else ' [automático]'
            parts.append('Local: ' + ', '.join(summary['local']) + mode_tag)
        if summary['cloud']:
            parts.append('Nuvem: ' + ', '.join(summary['cloud']))
        active.setText(' · '.join(parts) or 'Configure um modelo para redação, análise técnica e cursos.')

    refresh_status()
    tabs = QTabWidget()
    outer.addWidget(tabs, 1)

    # ── Aba 0: IA Local (Ollama) ─────────────────────────────────────────────
    local_scroll = QScrollArea()
    local_scroll.setWidgetResizable(True)
    local_tab = QWidget()
    lt = QVBoxLayout(local_tab)
    lt.setSpacing(10)
    local_scroll.setWidget(local_tab)

    local_status = QLabel('Verificando os modelos instalados no Ollama…')
    local_status.setWordWrap(True)
    lt.addWidget(local_status)

    refresh_btn = QPushButton('Detectar instalados')
    catalog_btn = QPushButton('Abrir no navegador')
    catalog_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl('https://ollama.com/search')))
    download_ollama = QPushButton('Instalar Ollama')
    download_ollama.clicked.connect(lambda: QDesktopServices.openUrl(QUrl('https://ollama.com/download/windows')))
    local_actions = QHBoxLayout()
    for action in (refresh_btn, catalog_btn, download_ollama):
        local_actions.addWidget(action)
    local_actions.addStretch()
    lt.addLayout(local_actions)

    # Installed models table with real capabilities
    local_table = QTableWidget(0, 6)
    local_table.setHorizontalHeaderLabels(['Modelo', 'Papel', 'Capacidades', 'Contexto', 'Tamanho', 'Compatível'])
    local_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    local_table.setSelectionBehavior(QAbstractItemView.SelectRows)
    local_table.setSelectionMode(QAbstractItemView.SingleSelection)
    local_table.verticalHeader().setVisible(False)
    local_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
    local_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
    local_table.setMinimumHeight(130)
    local_table.setMaximumHeight(190)
    lt.addWidget(local_table)

    # Explicit mode selector: Auto vs Pinned preferred model
    mode_box = QGroupBox('Modo de escolha do modelo local')
    ml = QVBoxLayout(mode_box)
    mode_group = QButtonGroup(d)
    mode_auto_radio = QRadioButton('Automático (escolhe o melhor modelo para cada tarefa)')
    mode_pinned_radio = QRadioButton('Fixar modelo preferido')
    mode_group.addButton(mode_auto_radio)
    mode_group.addButton(mode_pinned_radio)
    pinned_row = QHBoxLayout()
    pinned_row.addWidget(mode_pinned_radio)
    pinned_model_combo = QComboBox()
    pinned_model_combo.setMinimumWidth(220)
    apply_mode_btn = QPushButton('Aplicar modo')
    pinned_row.addWidget(pinned_model_combo, 1)
    pinned_row.addWidget(apply_mode_btn)
    ml.addWidget(mode_auto_radio)
    ml.addLayout(pinned_row)
    lt.addWidget(mode_box)

    def sync_mode_controls():
        nonlocal syncing_mode
        syncing_mode = True
        try:
            mode_info = win.s.local_mode() if hasattr(win.s, 'local_mode') else {'mode': 'auto', 'preferred_model': ''}
            is_pinned = mode_info.get('mode') == 'pinned'
            preferred = mode_info.get('preferred_model', '')
            mode_pinned_radio.setChecked(is_pinned)
            mode_auto_radio.setChecked(not is_pinned)
            pinned_model_combo.setEnabled(is_pinned)
            if preferred:
                idx = pinned_model_combo.findText(preferred)
                if idx >= 0:
                    pinned_model_combo.setCurrentIndex(idx)
                elif pinned_model_combo.count() == 0:
                    pinned_model_combo.addItem(preferred)
        finally:
            syncing_mode = False

    def apply_local_mode():
        if syncing_mode:
            return
        is_pinned = mode_pinned_radio.isChecked()
        pinned_model_combo.setEnabled(is_pinned)
        preferred = pinned_model_combo.currentText().strip() if is_pinned else ''
        if is_pinned and not preferred:
            local_status.setText('Selecione um modelo instalado para fixar como preferido.')
            return
        try:
            win.s.set_local_mode('pinned' if is_pinned else 'auto', preferred)
        except Exception as exc:
            local_status.setText(str(exc))
            return
        refresh_status()
        summary = win.s.configured_ai_summary()
        win.ai_ready(summary.get('local', win.ai_models))
        if is_pinned:
            local_status.setText(f'Modo fixo ativado: {preferred} será priorizado nas tarefas.')
        else:
            local_status.setText('Modo automático ativado: o Portal escolhe o melhor modelo por tarefa.')

    mode_auto_radio.toggled.connect(lambda checked: apply_local_mode() if checked else None)
    mode_pinned_radio.toggled.connect(lambda checked: (pinned_model_combo.setEnabled(checked), apply_local_mode() if (checked and pinned_model_combo.currentText().strip()) else None))
    apply_mode_btn.clicked.connect(apply_local_mode)
    sync_mode_controls()

    # Live Ollama catalog search inside wizard
    cat_box = QGroupBox('Buscar novos modelos ao vivo no catálogo Ollama (ollama.com)')
    cl = QVBoxLayout(cat_box)
    cat_search_row = QHBoxLayout()
    catalog_query = QLineEdit()
    catalog_query.setPlaceholderText('Pesquisar no catálogo Ollama (ex.: qwen, llama, vision, tools)...')
    catalog_sort = QComboBox()
    catalog_sort.addItem('Mais populares', 'popular')
    catalog_sort.addItem('Mais recentes', 'newest')
    catalog_search_btn = QPushButton('Buscar catálogo')
    cat_search_row.addWidget(catalog_query, 1)
    cat_search_row.addWidget(catalog_sort)
    cat_search_row.addWidget(catalog_search_btn)
    cl.addLayout(cat_search_row)

    catalog_status = QLabel('Digite um termo ou clique em "Buscar catálogo" para consultar modelos em tempo real.')
    catalog_status.setObjectName('sub')
    catalog_status.setWordWrap(True)
    cl.addWidget(catalog_status)

    catalog_results = QTableWidget(0, 4)
    catalog_results.setHorizontalHeaderLabels(['Modelo', 'Tamanhos / Tags', 'Capacidades', 'Descrição'])
    catalog_results.setEditTriggers(QAbstractItemView.NoEditTriggers)
    catalog_results.setSelectionBehavior(QAbstractItemView.SelectRows)
    catalog_results.setSelectionMode(QAbstractItemView.SingleSelection)
    catalog_results.verticalHeader().setVisible(False)
    catalog_results.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
    catalog_results.setMinimumHeight(120)
    catalog_results.setMaximumHeight(175)
    cl.addWidget(catalog_results)

    tag_pick_row = QHBoxLayout()
    tag_pick_row.addWidget(QLabel('Tag selecionada do catálogo:'))
    catalog_tag_combo = QComboBox()
    catalog_tag_combo.setMinimumWidth(180)
    tag_pick_row.addWidget(catalog_tag_combo)
    tag_pick_row.addStretch()
    cl.addLayout(tag_pick_row)
    lt.addWidget(cat_box)

    # Pull / Download section
    local_form = QFormLayout()
    local_model = QComboBox()
    local_model.setEditable(True)
    local_model.setInsertPolicy(QComboBox.NoInsert)
    local_model.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    local_model.lineEdit().setPlaceholderText('Digite, cole ou clique em um modelo acima para baixar')
    local_form.addRow('Modelo Ollama (tag)', local_model)
    lt.addLayout(local_form)

    pull_bar = QProgressBar()
    pull_bar.setRange(0, 100)
    pull_bar.hide()
    lt.addWidget(pull_bar)
    pull_status = QLabel('Selecione um modelo do catálogo ao vivo ou informe a tag para baixar.')
    pull_status.setWordWrap(True)
    pull_status.setObjectName('sub')
    lt.addWidget(pull_status)
    pull_actions = QHBoxLayout()
    pull_btn = QPushButton('Baixar modelo')
    pull_btn.setObjectName('primary')
    cancel_pull_btn = QPushButton('Cancelar download')
    cancel_pull_btn.hide()
    pull_actions.addWidget(pull_btn)
    pull_actions.addWidget(cancel_pull_btn)
    pull_actions.addStretch()
    lt.addLayout(pull_actions)

    def _populate_local_table(records):
        local_table.setRowCount(0)
        for row_idx, rec in enumerate(records):
            local_table.insertRow(row_idx)
            caps_txt = _format_capabilities(rec.get('capabilities'))
            ctx_txt = _format_context_length(rec.get('context_length'))
            size_txt = _format_size(rec.get('size'), rec.get('parameter_size', ''))
            fits_txt = 'Sim' if rec.get('fits') else ('Remoto' if rec.get('role') == 'remoto' else 'Acima da memória')
            vals = [
                rec.get('name', ''),
                rec.get('role', ''),
                caps_txt,
                ctx_txt,
                size_txt,
                fits_txt,
            ]
            for col_idx, val in enumerate(vals):
                local_table.setItem(row_idx, col_idx, QTableWidgetItem(str(val)))

    def on_local_table_clicked(row_idx, _col_idx):
        item = local_table.item(row_idx, 0)
        if item and item.text():
            local_model.setEditText(item.text())
            idx = pinned_model_combo.findText(item.text())
            if idx >= 0 and mode_pinned_radio.isChecked():
                pinned_model_combo.setCurrentIndex(idx)

    local_table.cellClicked.connect(on_local_table_clicked)

    def inventory_ready(records):
        if closed:
            return
        _populate_local_table(records)
        tag = local_model.currentText().strip()
        local_model.clear()
        eligible = [row['name'] for row in records if row.get('role') == 'texto' and row.get('fits')]
        local_model.addItems(eligible)
        local_model.setCurrentIndex(-1)
        local_model.setEditText(tag)

        nonlocal syncing_mode
        syncing_mode = True
        try:
            prev_pinned = pinned_model_combo.currentText().strip()
            pinned_model_combo.clear()
            pinned_model_combo.addItems(eligible)
            mode_info = win.s.local_mode() if hasattr(win.s, 'local_mode') else {}
            target_pinned = mode_info.get('preferred_model') or prev_pinned
            if target_pinned:
                idx = pinned_model_combo.findText(target_pinned)
                if idx >= 0:
                    pinned_model_combo.setCurrentIndex(idx)
        finally:
            syncing_mode = False

        if eligible:
            local_status.setText(f'{len(eligible)} modelo(s) de texto compatível(is) encontrado(s) no Ollama.')
        else:
            local_status.setText('Nenhum modelo de texto compatível instalado. Use a busca ao vivo abaixo para baixar.')
        refresh_btn.setEnabled(True)

    def inventory_failed(_):
        if not closed:
            local_status.setText('O Ollama não respondeu. Abra o Ollama ou instale-o e tente novamente.')
            refresh_btn.setEnabled(True)

    def scan(apply=False, downloaded=None):
        refresh_btn.setEnabled(False)
        local_status.setText('Verificando os modelos instalados no Ollama…')

        def ready(records):
            inventory_ready(records)
            if closed:
                return
            if apply:
                def activated(models):
                    win.ai_ready(models)
                    if not closed:
                        refresh_status()
                        sync_mode_controls()
                        if downloaded:
                            matching = [row for row in records if row['name'] in downloaded]
                            if any(name in models for name in downloaded):
                                pull_status.setText('Download concluído. Modelo disponível para os trabalhos.')
                            elif matching and matching[0]['role'] == 'busca semântica':
                                pull_status.setText('Download concluído. Modelo disponível para busca semântica.')
                            else:
                                pull_status.setText('Download concluído. Confira a função e a memória exigida pelo modelo.')
                win.async_run(lambda: win.s.discover_ai(records), activated, 'Atualizando modelos locais...', inventory_failed)
        win.async_run(model_inventory, ready, 'Verificando modelos locais...', inventory_failed)

    def run_catalog_search():
        query = catalog_query.text().strip()
        sort_by = catalog_sort.currentData() or 'popular'
        catalog_search_btn.setEnabled(False)
        catalog_status.setText('Consultando catálogo ao vivo em ollama.com…')

        def ready(entries):
            if closed:
                return
            catalog_search_btn.setEnabled(True)
            catalog_results.setRowCount(0)
            catalog_tag_combo.clear()
            rows = list(entries or [])
            for row_idx, entry in enumerate(rows):
                catalog_results.insertRow(row_idx)
                name = str(entry.get('name') or '')
                sizes = [str(s) for s in (entry.get('sizes') or entry.get('tags') or []) if s]
                caps_txt = _format_capabilities(entry.get('capabilities'))
                desc = str(entry.get('description') or '')
                item0 = QTableWidgetItem(name)
                item0.setData(Qt.UserRole, entry)
                catalog_results.setItem(row_idx, 0, item0)
                catalog_results.setItem(row_idx, 1, QTableWidgetItem(', '.join(sizes) or 'latest'))
                catalog_results.setItem(row_idx, 2, QTableWidgetItem(caps_txt))
                catalog_results.setItem(row_idx, 3, QTableWidgetItem(desc))
            if rows:
                catalog_status.setText(f'{len(rows)} modelo(s) encontrados ao vivo. Clique em uma linha para selecionar a tag.')
            else:
                catalog_status.setText('Nenhum modelo encontrado para esse filtro.')

        def failed(message):
            if not closed:
                catalog_search_btn.setEnabled(True)
                catalog_status.setText(f'Não foi possível consultar o catálogo ao vivo: {message}')

        win.async_run(lambda: win.s.search_ollama_catalog(query=query, sort=sort_by), ready, 'Buscando no catálogo Ollama...', failed)

    def on_catalog_row_clicked(row_idx, _col_idx):
        item = catalog_results.item(row_idx, 0)
        if not item:
            return
        entry = item.data(Qt.UserRole) or {}
        name = str(entry.get('name') or item.text() or '').strip()
        if not name:
            return
        sizes = [str(s) for s in (entry.get('sizes') or entry.get('tags') or []) if s]
        tags = [t if ':' in t else f'{name}:{t}' for t in sizes] or [name]
        catalog_tag_combo.clear()
        catalog_tag_combo.addItems(tags)
        local_model.setEditText(tags[0])

    catalog_results.cellClicked.connect(on_catalog_row_clicked)
    catalog_tag_combo.activated.connect(lambda _idx: local_model.setEditText(catalog_tag_combo.currentText()) if catalog_tag_combo.currentText() else None)
    catalog_search_btn.clicked.connect(run_catalog_search)
    catalog_query.returnPressed.connect(run_catalog_search)

    def start_pull():
        nonlocal worker
        try:
            name = validate_local_model_id(local_model.currentText().strip())
        except ValueError as exc:
            pull_status.setText(str(exc))
            return
        worker = OllamaPullWorker([name], parent=d)
        pull_btn.setEnabled(False)
        local_model.setEnabled(False)
        pull_bar.setValue(0)
        pull_bar.show()
        cancel_pull_btn.show()
        pull_status.setText('Conectando ao Ollama…')

        def unlock():
            if closed:
                return
            pull_btn.setEnabled(True)
            local_model.setEnabled(True)
            cancel_pull_btn.hide()

        def done(downloaded):
            unlock()
            if not closed:
                pull_bar.setValue(100)
                pull_status.setText('Download concluído. Verificando a função do modelo…')
                scan(apply=True, downloaded=downloaded)

        def fail(message):
            unlock()
            if not closed:
                pull_bar.hide()
                pull_status.setText(message)

        def progress(percent, message):
            pull_bar.setValue(percent)
            pull_status.setText(message)

        worker.progress.connect(progress)
        worker.finished_ok.connect(done)
        worker.failed.connect(fail)
        worker.start()

    def cancel_pull():
        if worker and worker.isRunning():
            worker.cancel()
            pull_status.setText('Cancelando download…')

    refresh_btn.clicked.connect(lambda: scan(apply=True))
    pull_btn.clicked.connect(start_pull)
    cancel_pull_btn.clicked.connect(cancel_pull)
    tabs.addTab(local_scroll, 'IA Local (Ollama)')

    # ── Aba 1: IA em Nuvem / API Compatível ──────────────────────────────────
    cloud_scroll = QScrollArea()
    cloud_scroll.setWidgetResizable(True)
    cloud_tab = QWidget()
    ct = QVBoxLayout(cloud_tab)
    ct.setSpacing(10)
    cloud_scroll.setWidget(cloud_tab)

    note = QLabel(
        'A chave fica protegida no Cofre do Windows. Custo máximo padrão travado em R$ 0,00 (sem cobrança automática). '
        'Autorize o pedido e os documentos públicos a cada trabalho. O Portal escolhe a rota disponível.'
    )
    note.setWordWrap(True)
    ct.addWidget(note)

    # Guided Free Cloud Ecosystem Catalog Panel
    hub_box = QGroupBox('Ecossistema gratuito em nuvem (franquia recorrente vs créditos temporários)')
    hbl = QVBoxLayout(hub_box)
    hbl.setSpacing(6)
    free_hub_status = QLabel('Carregando catálogo gratuito...')
    free_hub_status.setObjectName('sub')
    free_hub_status.setWordWrap(True)
    hbl.addWidget(free_hub_status)

    free_hub_table = QTableWidget(0, 5)
    free_hub_table.setHorizontalHeaderLabels(['Provedor', 'Regime', 'Modalidades', 'Cota / Observação', 'Uso'])
    free_hub_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    free_hub_table.setSelectionBehavior(QAbstractItemView.SelectRows)
    free_hub_table.setSelectionMode(QAbstractItemView.SingleSelection)
    free_hub_table.verticalHeader().setVisible(False)
    free_hub_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
    free_hub_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
    free_hub_table.setMinimumHeight(115)
    free_hub_table.setMaximumHeight(165)
    hbl.addWidget(free_hub_table)

    modality_states = QLabel('Modalidades: carregando...')
    modality_states.setObjectName('sub')
    modality_states.setWordWrap(True)
    hbl.addWidget(modality_states)

    hub_btns = QHBoxLayout()
    refresh_hub_btn = QPushButton('Atualizar catálogo gratuito')
    signup_hub_btn = QPushButton('Abrir site oficial')
    ocr_hub_btn = QPushButton('Configurar OCR gratuito')
    diag_hub_btn = QPushButton('Diagnóstico de disponibilidade')
    hub_btns.addWidget(refresh_hub_btn)
    hub_btns.addWidget(signup_hub_btn)
    hub_btns.addWidget(diag_hub_btn)
    hub_btns.addWidget(ocr_hub_btn)
    hub_btns.addStretch()
    hbl.addLayout(hub_btns)
    ct.addWidget(hub_box)

    form = QFormLayout()
    base = QComboBox()
    for provider in win.s.cloud_providers():
        base.addItem(provider['name'], provider['base_url'])
    base.addItem('Outro compatível (URL personalizada / LM Studio / vLLM)', '__custom__')
    from sgi.cloud_gate import OPENROUTER
    if initial_tab == 1 and base.findData(OPENROUTER) >= 0:
        base.setCurrentIndex(base.findData(OPENROUTER))

    custom_url_label = QLabel('URL da API (OpenAI-compatible)')
    cloud_custom_url = QLineEdit()
    cloud_custom_url.setPlaceholderText('https://api.exemplo.com/v1 ou http://127.0.0.1:1234/v1')
    custom_name_label = QLabel('Nome do provedor (opcional)')
    cloud_custom_name = QLineEdit()
    cloud_custom_name.setPlaceholderText('ex.: lmstudio, vllm, servidor-interno')

    model = QComboBox()
    model.setEditable(True)
    model.setInsertPolicy(QComboBox.NoInsert)
    model.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    model.lineEdit().setPlaceholderText('Selecione no catálogo ao vivo ou digite qualquer ID de modelo')
    secret = QLineEdit()
    secret.setEchoMode(QLineEdit.Password)

    catalog = QPushButton('Atualizar catálogo')
    test_btn = QPushButton('Testar conexão')
    save_btn = QPushButton('Validar e salvar')
    save_btn.setObjectName('primary')

    form.addRow('Provedor', base)
    form.addRow(custom_url_label, cloud_custom_url)
    form.addRow(custom_name_label, cloud_custom_name)
    form.addRow('Chave de API', secret)
    form.addRow('Modelo', model)
    ct.addLayout(form)

    cloud_actions = QHBoxLayout()
    for action in (catalog, test_btn, save_btn):
        cloud_actions.addWidget(action)
    cloud_actions.addStretch()
    ct.addLayout(cloud_actions)

    status = QLabel()
    status.setObjectName('sub')
    status.setWordWrap(True)
    ct.addWidget(status)

    synthetic_json_button = QPushButton('Testar JSON sintetico')
    synthetic_ocr_button = QPushButton('Testar OCR sintetico')
    synthetic_status = QLabel('Teste opcional com dados ficticios, sem documentos da empresa.')
    synthetic_status.setWordWrap(True)
    synthetic_actions = QHBoxLayout()
    synthetic_actions.addWidget(synthetic_json_button)
    synthetic_actions.addWidget(synthetic_ocr_button)
    ct.addLayout(synthetic_actions)
    ct.addWidget(synthetic_status)

    saved_box = QGroupBox('Provedores em nuvem / API salvos')
    saved_layout = QVBoxLayout(saved_box)
    saved_layout.setSpacing(6)
    ct.addWidget(saved_box)
    ct.addStretch()

    last_auto_catalog = None
    cloud_busy_flag = False
    saved_provider_rows = {}

    def is_custom_selected() -> bool:
        return base.currentData() == '__custom__'

    def selected():
        url = cloud_custom_url.text().strip().rstrip('/') if is_custom_selected() else (base.currentData() or '').rstrip('/')
        return url, model.currentText().strip(), secret.text().strip()

    def saved_model():
        url, _, _ = selected()
        if not url:
            return None
        return next((p for p in win.s.configured_ai_summary()['providers']
                     if not p.get('discovered') and p.get('api_style') != 'ollama' and p['base_url'].rstrip('/') == url), None)

    def update_custom_visibility():
        custom = is_custom_selected()
        for w in (custom_url_label, cloud_custom_url, custom_name_label, cloud_custom_name):
            w.setVisible(custom)
            w.setEnabled(custom)

    def refresh_saved_providers():
        saved_provider_rows.clear()
        while saved_layout.count():
            child = saved_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        providers = [p for p in win.s.configured_ai_summary()['providers']
                     if not p.get('local') or (not p.get('discovered') and p.get('api_style') != 'ollama')]
        if not providers:
            empty = QLabel('Nenhum provedor externo ou URL personalizada salvo no momento.')
            empty.setObjectName('sub')
            saved_layout.addWidget(empty)
            return
        for prov in providers:
            row_w = QWidget()
            rl = QHBoxLayout(row_w)
            rl.setContentsMargins(0, 2, 0, 2)
            pname = prov.get('name', '')
            info = QLabel(f"{pname} · {prov.get('model', '')} · {prov.get('base_url', '')}")
            info.setWordWrap(True)
            rem_btn = QPushButton('Remover')

            def _remove(_checked=False, target=pname):
                try:
                    win.s.remove_provider(target)
                except Exception as exc:
                    status.setText(str(exc))
                    return
                refresh_saved_providers()
                refresh_status()
                summary = win.s.configured_ai_summary()
                win.ai_ready(summary.get('local', win.ai_models))
                sync_model()
                status.setText(f'Provedor "{target}" removido.')

            rem_btn.clicked.connect(_remove)
            rl.addWidget(info, 1)
            rl.addWidget(rem_btn)
            saved_layout.addWidget(row_w)
            saved_provider_rows[pname] = {'widget': row_w, 'remove_btn': rem_btn}

    def sync_model():
        update_custom_visibility()
        saved = saved_model()
        model.clear()
        model.setEditText(saved['model'] if saved else ('openrouter/free' if base.currentData() == OPENROUTER else ''))
        secret.clear()
        if is_custom_selected():
            secret.setPlaceholderText('Chave de API (opcional para LM Studio / vLLM local)')
            status.setText('Informe a URL da API compatível, consulte o catálogo ou digite o modelo.')
        else:
            secret.setPlaceholderText('Use a chave salva ou informe uma nova' if saved else 'Informe a chave fornecida pelo provedor')
            status.setText('Informe a chave para carregar o catálogo ao vivo ou digite o modelo exato.')

    def cloud_busy(busy):
        nonlocal cloud_busy_flag
        cloud_busy_flag = busy
        if not closed:
            for control in (base, cloud_custom_url, cloud_custom_name, model, secret, catalog, test_btn, save_btn):
                control.setEnabled(not busy)
            if not busy:
                update_custom_visibility()

    def fetch_catalog():
        nonlocal last_auto_catalog
        url, previous, key = selected()
        if not url:
            status.setText('Informe a URL do provedor antes de consultar o catálogo.')
            cloud_custom_url.setFocus()
            return
        last_auto_catalog = (url, key)
        cloud_busy(True)
        status.setText('Consultando o catálogo ao vivo do provedor…')

        def ready(records):
            if closed:
                return
            cloud_busy(False)
            model.clear()
            model.addItems([row['id'] for row in records])
            model.setCurrentIndex(-1)
            model.setEditText(previous)
            status.setText(f'{len(records)} modelo(s) disponíveis. Escolha um e teste a conexão.'
                           if records else 'O provedor retornou um catálogo vazio. Você pode informar o modelo manualmente.')

        def failed(message):
            cloud_busy(False)
            if not closed:
                status.setText(message + ' Confira a chave/URL ou informe o modelo manualmente.')
        win.async_run(lambda: win.s.cloud_models(url, key), ready, 'Consultando catálogo...', failed)

    def maybe_auto_fetch_catalog():
        if closed or cloud_busy_flag:
            return
        url, _, key = selected()
        if url and key and last_auto_catalog != (url, key):
            fetch_catalog()

    def check_cloud(commit=False):
        url, name, key = selected()
        if not url:
            status.setText('Informe a URL do provedor antes de testar a conexão.')
            cloud_custom_url.setFocus()
            return
        if not name:
            status.setText('Escolha ou digite um modelo antes de testar a conexão.')
            model.setFocus()
            return
        cloud_busy(True)
        status.setText('Enviando uma solicitação de teste ao modelo…')

        def ready(result):
            if closed:
                return
            cloud_busy(False)
            if commit:
                custom_label = cloud_custom_name.text().strip() if is_custom_selected() else None
                try:
                    win.s.save_cloud_provider(url, name, key, name=custom_label or None)
                except ValueError as exc:
                    status.setText(str(exc))
                    return
                secret.clear()
                refresh_saved_providers()
                refresh_status()
                summary = win.s.configured_ai_summary()
                win.ai_ready(summary.get('local', win.ai_models))
                if result.get('mode') == 'metadata' and not result.get('eligible_zero_cost'):
                    status.setText('Credencial salva para o catálogo. Execução bloqueada pelo teto de custo.')
                else:
                    status.setText(f'{name} validado e salvo.')
            else:
                status.setText(result.get('reply') or f"{name} respondeu em {result['latency_ms']} ms.")

        def failed(message):
            cloud_busy(False)
            if not closed:
                status.setText(message)
        win.async_run(lambda: win.s.test_cloud_connection(url, name, key), ready, 'Testando modelo...', failed)

    def _populate_free_hub(cards):
        free_hub_table.setRowCount(0)
        _MODALITY_PT = {'text': 'texto', 'json': 'JSON', 'vision': 'vis\u00e3o', 'embeddings': 'vetores',
                        'rerank': 'reordena\u00e7\u00e3o', 'ocr': 'OCR', 'audio_stt': 'transcri\u00e7\u00e3o',
                        'audio_tts': 'voz', 'image': 'imagem'}
        _STATE_PT = {'announced': 'anunciado', 'configured': 'configurado', 'eligible': 'eleg\u00edvel',
                     'tested': 'testado', 'unavailable': 'indispon\u00edvel', 'unannounced': 'n\u00e3o anunciado'}
        try:
            availability = win.s.modality_matrix()['availability']
        except Exception:
            availability = {}
        if availability:
            modality_states.setText('Modalidades - ' + ' | '.join(
                f"{_MODALITY_PT.get(name, name)}: {_STATE_PT.get(item.get('state'), item.get('state'))}"
                for name, item in availability.items()))
            modality_states.setToolTip('\n'.join(
                f"{_MODALITY_PT.get(name, name)}: {item.get('reason')}"
                for name, item in availability.items() if item.get('reason')))
        else:
            modality_states.setText('Modalidades: matriz indispon\u00edvel.')
        recurring_ready = 0
        for row_idx, c in enumerate(cards or []):
            free_hub_table.insertRow(row_idx)
            it0 = QTableWidgetItem(str(c.get('name') or ''))
            it0.setData(Qt.UserRole, c)
            free_hub_table.setItem(row_idx, 0, it0)
            tier = {'franquia_recorrente':'Recorrente', 'creditos_temporarios':'Crédito de teste',
                    'pago':'Pago'}.get(c.get('billing_tier'), '')
            data = [tier, ', '.join(c.get('modalities') or []), str(c.get('rate_summary') or '')]
            for column, value in enumerate(data, start=1):
                cell = QTableWidgetItem(value)
                cell.setToolTip(str(c.get('billing_label') or value) if column == 1 else value)
                free_hub_table.setItem(row_idx, column, cell)
            key_lbl = 'Catálogo'
            if c.get('runtime_supported'):
                key_lbl = 'Configurado' if c.get('has_credential') else 'Configurar'
            free_hub_table.setItem(row_idx, 4, QTableWidgetItem(key_lbl))
            if c.get('runtime_supported') and c.get('has_credential') and c.get('billing_tier') == 'franquia_recorrente':
                recurring_ready += 1
        free_hub_status.setText(
            f"{len(cards or [])} provedores catalogados · {recurring_ready} chave(s) de execução registrada(s). "
            "Clique em uma linha para selecionar o provedor ou abrir o portal oficial de chaves gratuitas."
        )

    def _reload_free_hub(live=False):
        if not hasattr(win.s, 'guided_cloud_catalog'):
            return
        if not live:
            try:
                _populate_free_hub(win.s.guided_cloud_catalog())
            except Exception as exc:
                free_hub_status.setText(str(exc))
            return
        refresh_hub_btn.setEnabled(False)
        free_hub_status.setText('Atualizando catálogo ao vivo dos provedores gratuitos...')

        def _done(_snap):
            if not closed:
                refresh_hub_btn.setEnabled(True)
                _populate_free_hub(win.s.guided_cloud_catalog())

        def _fail(msg):
            if not closed:
                refresh_hub_btn.setEnabled(True)
                free_hub_status.setText(f'Catálogo em cache mantido: {msg}')

        win.async_run(lambda: win.s.cloud_catalog(refresh=True), _done, 'Atualizando catálogo gratuito...', _fail)

    def _on_hub_row_clicked(row_idx, _col):
        it = free_hub_table.item(row_idx, 0)
        if not it:
            return
        card = it.data(Qt.UserRole) or {}
        if card.get('id') == 'ocr_space':
            status.setText('Abra o site oficial para criar sua chave e use Configurar OCR gratuito.')
            return
        url = str(card.get('base_url') or '').rstrip('/')
        idx = base.findData(url)
        if idx >= 0:
            base.setCurrentIndex(idx)
            if card.get('default_model') and not model.currentText().strip():
                model.setEditText(str(card['default_model']))
        elif url:
            cust_idx = base.findData('__custom__')
            if cust_idx >= 0:
                base.setCurrentIndex(cust_idx)
                cloud_custom_url.setText(url)
                cloud_custom_name.setText(str(card.get('id') or ''))
                if card.get('default_model'):
                    model.setEditText(str(card['default_model']))

    def _save_ocr_key():
        key, accepted = QInputDialog.getText(d, 'OCR.space Free', 'Chave própria do plano gratuito',
                                              echo=QLineEdit.Password)
        if not accepted:
            return
        key = key.strip()
        if not key:
            status.setText('Informe uma chave própria do OCR.space Free.')
            return
        result = win.s.save_free_cloud_bundle({'ocr_space': key})
        if result.get('errors'):
            status.setText(result['errors']['ocr_space'])
            return
        secret.clear()
        _reload_free_hub()
        status.setText('Chave salva. O OCR será verificado em um trabalho com documento público.')

    def _open_selected_signup():
        row = free_hub_table.currentRow()
        card = (free_hub_table.item(row, 0).data(Qt.UserRole) or {}) if row >= 0 else {}
        url = str(card.get('signup_url') or 'https://openrouter.ai/keys')
        QDesktopServices.openUrl(QUrl(url))

    def _run_cloud_diag():
        if not hasattr(win.s, 'cloud_diagnostics'):
            return
        diag_hub_btn.setEnabled(False)
        free_hub_status.setText('Verificando disponibilidade e cotas gratuitas...')

        def _done(rep):
            if closed:
                return
            diag_hub_btn.setEnabled(True)
            _populate_free_hub(win.s.guided_cloud_catalog())
            status.setText(
                f"Diagnóstico nuvem: {rep.get('ready_cloud_providers', 0)} provedor(es) pronto(s) "
                f"({rep.get('recurring_free_ready', 0)} recorrente(s)) · Teto R$ {rep.get('default_max_cost_usd', 0.0):.2f} · "
                + ('Pronto para rodar sem Ollama local.' if rep.get('works_without_local_ollama') else 'Configure 1 chave gratuita ou trabalhe offline.')
            )

        def _fail(msg):
            if not closed:
                diag_hub_btn.setEnabled(True)
                status.setText(msg)

        win.async_run(lambda: win.s.cloud_diagnostics(live=True), _done, 'Diagnosticando nuvem gratuita...', _fail)

    def _synthetic_probe(modality):
        if QMessageBox.question(d, 'Autorizar teste sintetico',
            'Enviar somente uma amostra ficticia pela rota gratuita configurada?') != QMessageBox.Yes:
            return
        for button in (synthetic_json_button, synthetic_ocr_button):
            button.setEnabled(False)
        synthetic_status.setText('Executando teste...')
        def done(result):
            if not closed:
                for button in (synthetic_json_button, synthetic_ocr_button):
                    button.setEnabled(True)
                synthetic_status.setText(str(result.get('message', 'Teste concluido.')))
        def fail(message):
            if not closed:
                for button in (synthetic_json_button, synthetic_ocr_button):
                    button.setEnabled(True)
                synthetic_status.setText(str(message))
        win.async_run(lambda: win.s.cloud_test_synthetic(modality, confirmed=True), done,
                      'Testando rota gratuita...', fail)
    synthetic_json_button.clicked.connect(lambda: _synthetic_probe('json'))
    synthetic_ocr_button.clicked.connect(lambda: _synthetic_probe('ocr'))
    d.synthetic_json_button = synthetic_json_button
    d.synthetic_ocr_button = synthetic_ocr_button
    d.synthetic_status = synthetic_status

    free_hub_table.cellClicked.connect(_on_hub_row_clicked)
    refresh_hub_btn.clicked.connect(lambda: _reload_free_hub(live=True))
    signup_hub_btn.clicked.connect(_open_selected_signup)
    ocr_hub_btn.clicked.connect(_save_ocr_key)
    diag_hub_btn.clicked.connect(_run_cloud_diag)
    _reload_free_hub(live=False)

    base.currentIndexChanged.connect(lambda _: sync_model())
    secret.editingFinished.connect(maybe_auto_fetch_catalog)
    sync_model()
    refresh_saved_providers()
    catalog.clicked.connect(fetch_catalog)
    test_btn.clicked.connect(lambda: check_cloud())
    save_btn.clicked.connect(lambda: check_cloud(commit=True))
    tabs.addTab(cloud_scroll, 'IA em Nuvem')
    tabs.setCurrentIndex(initial_tab if initial_tab in (0, 1) else 0)

    d.free_hub_table = free_hub_table
    d.free_hub_status = free_hub_status
    d.modality_states = modality_states

    d.tabs = tabs
    d.hardware_label = hardware_label
    d.active_label = active
    d.local_status = local_status
    d.local_table = local_table
    d.inventory_ready = inventory_ready
    d.mode_auto_radio = mode_auto_radio
    d.mode_pinned_radio = mode_pinned_radio
    d.pinned_model_combo = pinned_model_combo
    d.apply_mode_btn = apply_mode_btn
    d.catalog_query = catalog_query
    d.catalog_sort = catalog_sort
    d.catalog_search_btn = catalog_search_btn
    d.catalog_status = catalog_status
    d.catalog_results = catalog_results
    d.catalog_tag_combo = catalog_tag_combo
    d.local_model = local_model
    d.pull_bar = pull_bar
    d.pull_status = pull_status
    d.pull_btn = pull_btn
    d.cloud_base = base
    d.cloud_custom_url = cloud_custom_url
    d.cloud_custom_name = cloud_custom_name
    d.cloud_model = model
    d.cloud_secret = secret
    d.cloud_catalog = catalog
    d.cloud_test_btn = test_btn
    d.cloud_save_btn = save_btn
    d.cloud_status = status
    d.saved_provider_rows = saved_provider_rows
    d.refresh_saved_providers = refresh_saved_providers

    close_box = QDialogButtonBox(QDialogButtonBox.Close)
    close_box.button(QDialogButtonBox.Close).setText('Concluir')
    close_box.rejected.connect(d.accept)
    outer.addWidget(close_box)

    def cleanup():
        nonlocal closed
        closed = True
        if worker and worker.isRunning():
            worker.cancel()
            worker.wait(2000)

    d.finished.connect(cleanup)
    QTimer.singleShot(0, lambda: scan() if not closed else None)
    return d


def model_install_dialog(win):
    d = ai_setup_wizard(win, initial_tab=0)
    d.exec()
    win.settings()


def guided_gaps_dialog(win, cid, jid):
    """Simple consultant-friendly dialog to answer only the gaps that could not be inferred."""
    jobs = win.s.jobs(cid, scope_id=win.scope_id)
    job = next((x for x in jobs if x['id'] == jid), None)
    if not job:
        return
    questions = list(job.get('missing_questions') or [])
    if not questions:
        QMessageBox.information(
            win,
            'Informações complementares',
            'Nenhuma lacuna guiada está pendente neste trabalho.',
        )
        return
    existing = dict(job.get('guided_answers') or {})
    d, f, b = dialog(win, 'Responder lacunas do trabalho')
    intro = QLabel(
        'O Portal extraiu tudo que estava sustentado nos documentos. '
        'Preencha apenas os itens abaixo que deseja complementar — sem editar JSON ou esquemas técnicos.'
    )
    intro.setWordWrap(True)
    f.addRow(intro)
    widgets = {}
    for q in questions:
        key = q['key']
        ftype = q.get('field_type') or 'text'
        current_val = str(existing.get(key) or q.get('default') or '')
        if ftype == 'choice' and q.get('options'):
            w = QComboBox()
            w.addItem('', '')
            for opt in q['options']:
                w.addItem(str(opt), str(opt))
            if current_val:
                w.setCurrentText(current_val)
        elif ftype == 'textarea':
            w = QPlainTextEdit(current_val)
            w.setMaximumHeight(90)
        else:
            w = QLineEdit(current_val)
            if ftype == 'date':
                w.setPlaceholderText('AAAA-MM-DD')
        reason_lbl = QLabel(q.get('reason') or '')
        reason_lbl.setWordWrap(True)
        reason_lbl.setObjectName('sub')
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(4)
        bl.addWidget(w)
        if q.get('reason'):
            bl.addWidget(reason_lbl)
        f.addRow(q.get('label') or key, box)
        widgets[key] = w

    def commit():
        answers = {}
        for k, w in widgets.items():
            val = w.currentData() if isinstance(w, QComboBox) else w.toPlainText() if isinstance(w, QPlainTextEdit) else w.text()
            val = str(val or '').strip()
            if val:
                answers[k] = val
        win.s.apply_guided_answers(cid, jid, answers, scope_id=win.scope_id)

    b.accepted.connect(lambda: perform(win, d, commit, lambda: win.job(cid, jid)))
    d.exec()
