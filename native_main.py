"""Portal SGI — real Qt Widgets desktop, without browser, network listener or login."""
from __future__ import annotations
import argparse, os, sys, json, traceback
from pathlib import Path
from sgi.lock_utils import instance_lock
from sgi.native_service import Service
from sgi.company_lookup import search,lookup,normalize_cnpj,valid_cnpj
from sgi.consultation import TOOLS
from sgi.documents import ALLOWED_EXTENSIONS
from sgi.goals import ExecutionProfile
from sgi.desktop_ui import NAVIGATION_ITEMS, APP_NAME as DESIGN_APP_NAME, APP_VERSION as DESIGN_APP_VERSION
from PySide6.QtCore import Qt, QObject, Signal, QRunnable, QThreadPool, QTimer, QProcess
from PySide6.QtGui import QFont, QDesktopServices, QColor, QPainter, QPen, QBrush, QKeySequence, QShortcut
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QSizePolicy,QVBoxLayout,QHBoxLayout,QGridLayout,QFrame,QLabel,QPushButton,QLineEdit,QPlainTextEdit,QComboBox,QListWidget,QListWidgetItem,QCheckBox,QFileDialog,QDialog,QDialogButtonBox,QFormLayout,QMessageBox,QScrollArea,QStackedWidget,QProgressBar,QTableWidget,QTableWidgetItem,QHeaderView,QSplitter,QSpinBox,QInputDialog)
from native_ux_polish import build_stylesheet
from native_modern_ui import (
    EmptyState, LoadingIndicator, ErrorState, ModernCard,
    PrimaryButton, DocumentViewer, SuccessState, show_error_dialog,
)

STYLE = build_stylesheet(font_scale=1.0, high_contrast=False)
OBJECTIVES={
'qualidade':('01','Qualidade e ISO','Diagnóstico, processos, auditorias e procedimentos.','Analise os documentos e prepare um diagnóstico, mapa de processos e plano de auditoria.'),
'seguranca':('02','Segurança e NRs','Investigue atividades, riscos e referências normativas.','Investigue as NRs pertinentes, documentos candidatos e lacunas de informação.'),
'dados':('03','Documentos e indicadores','Organize evidências, formulários e dados de planilhas.','Organize os documentos, indicadores e registros relevantes para a empresa.'),
'treinamento':('04','Cursos e treinamentos','Apostila, slides, avaliação, gabarito e divulgação.','Prepare um treinamento de 1 hora, com exemplos, exercícios, apostila e apresentação.')}
NORMATIVE_HINTS=('nr ','nr-','nr1','nr4','nr12','nr33','nr35','iso ','iso9001','iso 9001','iso 14001','iso 45001','norma','normativ','mte','auditoria','inmetro','abnt','pgr','pcmso','cipa','regulament')
JOB_STAGE_LABELS={'concluido':'Concluído'}


def should_default_research(objective: str, website: str = '', prompt: str = '') -> bool:
    if objective == 'seguranca':
        return True
    if (website or '').strip():
        return True
    low = (prompt or '').lower()
    return any(tok in low for tok in NORMATIVE_HINTS)


class FileDropListWidget(QListWidget):
    """Attachment list with real drag-and-drop support for supported document types."""
    filesDropped = Signal(list)
    unsupportedDropped = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('dropzone')
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setDragDropMode(QListWidget.DropOnly)
        self.setProperty('dragActive', False)

    def _set_drag_active(self, active: bool):
        if self.property('dragActive') != active:
            self.setProperty('dragActive', active)
            self.style().unpolish(self)
            self.style().polish(self)

    def _extract_paths(self, mime_data) -> tuple[list[str], list[str]]:
        accepted: list[str] = []
        rejected: list[str] = []
        if not mime_data or not mime_data.hasUrls():
            return accepted, rejected
        for url in mime_data.urls():
            if not url.isLocalFile():
                continue
            p = Path(url.toLocalFile())
            if p.is_file():
                if p.suffix.lower() in ALLOWED_EXTENSIONS:
                    accepted.append(str(p))
                else:
                    rejected.append(p.name)
        return accepted, rejected

    def dragEnterEvent(self, event):
        if event.mimeData() and event.mimeData().hasUrls():
            accepted, rejected = self._extract_paths(event.mimeData())
            if accepted or rejected:
                self._set_drag_active(True)
                event.acceptProposedAction()
                return
        event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData() and event.mimeData().hasUrls():
            event.acceptProposedAction()
            return
        event.ignore()

    def dragLeaveEvent(self, event):
        self._set_drag_active(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self._set_drag_active(False)
        accepted, rejected = self._extract_paths(event.mimeData())
        if accepted:
            self.filesDropped.emit(accepted)
        if rejected:
            self.unsupportedDropped.emit(rejected)
        if accepted or rejected:
            event.acceptProposedAction()
        else:
            event.ignore()
def label(text,kind=None,wrap=False):
    w=QLabel(text);w.setTextFormat(Qt.PlainText)
    if kind:w.setObjectName(kind)
    w.setWordWrap(wrap)
    if wrap:w.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
    return w
def button(text,callback=None,primary=False):
    b=QPushButton(text)
    if primary:b.setObjectName('primary')
    if callback:b.clicked.connect(callback)
    return b
def card():
    w=QFrame();w.setObjectName('card');w.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Minimum);l=QVBoxLayout(w);l.setContentsMargins(18,16,18,16);l.setSpacing(10);return w,l
def clear(layout):
    while layout.count():
        item=layout.takeAt(0)
        if item.widget():
            w=item.widget();w.hide();w.setParent(None);w.deleteLater()
        elif item.layout():clear(item.layout())
def readable(data,depth=0):
    names={'rows':'Registros','source_ids':'Evidências candidatas','state':'Situação','scope':'Escopo','code':'Código','title':'Título','question':'Pergunta','answer':'Resposta','checks':'Verificações','profile':'Perfil','name':'Nome','sector':'Atividade','headcount':'Trabalhadores','action':'Próximo passo','measurements':'Medições','period':'Período','value':'Valor','modules':'Módulos','content':'Conteúdo','questions':'Avaliação','rationale':'Justificativa','uncertainties':'Pendências de revisão','source':'Fonte','documents_to_investigate':'Documentos a investigar'}
    if isinstance(data,dict):
        return '\n'.join(('  '*depth)+names.get(k,k.replace('_',' ').capitalize())+(':\n'+readable(v,depth+1) if isinstance(v,(dict,list)) else ': '+str(v if v is not None else 'Não informado')) for k,v in data.items())
    if isinstance(data,list):
        return '\n'.join(readable(v,depth) if isinstance(v,dict) else '  '*depth+'• '+str(v) for v in data)
    return str(data)

class Signals(QObject):
    done=Signal(object);failed=Signal(str)
class Task(QRunnable):
    def __init__(self,fn):
        super().__init__();self.fn=fn;self.signals=Signals()
    def run(self):
        try:self.signals.done.emit(self.fn())
        except Exception as e:self.signals.failed.emit(str(e) or type(e).__name__)
class Window(QMainWindow):
    def __init__(self,service):
        super().__init__();self.s=service;self.pool=QThreadPool(self);self.pool.setMaxThreadCount(2);self.pending=[];self.cid=None;self.scope_id=None;self.objective='qualidade';self.ai_models=[];self.ai_checking=True;self.metric_config={};self.current_job=None
        self.setWindowTitle('Portal SGI | Estúdio de consultoria');self.resize(1160,760);self.setMinimumSize(890,620)
        root=QWidget();root.setObjectName('canvas');self.setCentralWidget(root);outer=QHBoxLayout(root);outer.setContentsMargins(0,0,0,0);outer.setSpacing(0)
        side=QFrame();side.setObjectName('side');side.setFixedWidth(210);sl=QVBoxLayout(side);sl.setContentsMargins(14,25,14,20);sl.setSpacing(10)
        sl.addWidget(label('PORTAL SGI','brand'));sl.addWidget(label('Estúdio de consultoria',wrap=True));sl.addSpacing(22)
        self.nav=[]
        _NAV_MAP = {
            'visao_geral': self.home,
            'novo_trabalho': self.work,
            'empresas': self.companies,
            'acervo': self.review_page,
            'trabalhos': self.history,
            'agenda': self.routine_page,
            'configuracoes': self.settings,
        }
        for item in NAVIGATION_ITEMS:
            func = _NAV_MAP.get(item['id'], self.home)
            b=button(item['label'],func);b.setObjectName('nav');sl.addWidget(b);self.nav.append(b)
        sl.addStretch();sl.addWidget(label('●  Ambiente local'));sl.addWidget(label('Dados neste computador',wrap=True));outer.addWidget(side)
        body=QWidget();bl=QVBoxLayout(body);bl.setContentsMargins(30,23,30,18);bl.setSpacing(15)
        top=QHBoxLayout()
        self.search_btn=button('Buscar  (Ctrl+K)',self.open_global_search)
        self.search_btn.setAccessibleName('Busca rápida no Portal SGI')
        top.addWidget(self.search_btn)
        top.addStretch()
        self.company_combo=QComboBox();self.company_combo.setMinimumWidth(250);self.company_combo.setAccessibleName('Empresa ativa');self.company_combo.currentIndexChanged.connect(self.company_changed);top.addWidget(self.company_combo)
        top.addWidget(button('+ Empresa',self.add_company,True))
        diag_btn=button('Diagnóstico',self.open_diagnostics)
        diag_btn.setAccessibleName('Diagnóstico simplificado do computador')
        top.addWidget(diag_btn)
        bl.addLayout(top)
        scopes=QHBoxLayout()
        self.scope_combo=QComboBox()
        self.scope_combo.setAccessibleName('Estabelecimento ou unidade ativa')
        self.scope_combo.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        self.scope_combo.currentIndexChanged.connect(self.scope_changed)
        scopes.addWidget(self.scope_combo,1)
        scopes.addWidget(button('Unidades',self.manage_scopes))
        scopes.addWidget(button('Memória',self.open_memory))
        bl.addLayout(scopes)
        self.scroll=QScrollArea();self.scroll.setWidgetResizable(True);self.page=QWidget();self.page.setObjectName('canvas');self.content=QVBoxLayout(self.page);self.content.setContentsMargins(1,2,8,12);self.content.setSpacing(14);self.content.setAlignment(Qt.AlignTop);self.content.setSizeConstraint(QVBoxLayout.SetNoConstraint);self.scroll.setWidget(self.page);bl.addWidget(self.scroll,1)
        self.status=label('Pronto para trabalhar offline. Seus dados ficam neste computador.','sub');bl.addWidget(self.status);outer.addWidget(body,1)
        QShortcut(QKeySequence('Ctrl+K'),self,activated=self.open_global_search)
        QShortcut(QKeySequence('Ctrl+N'),self,activated=lambda:self.work())
        QShortcut(QKeySequence('F1'),self,activated=self.open_diagnostics)
        self.reload_companies();self.home()
        if hasattr(self.s,'discover_ai'):
            self.async_run(self.s.discover_ai,self.ai_ready,'Verificando IA local...',failed=lambda _msg:self.ai_ready(self.s.configured_ai_summary().get('local',[])))
        else:
            self.ai_ready(self.s.configured_ai_summary().get('local',[]))
        self.timer=QTimer(self);self.timer.timeout.connect(self.refresh_job);self.timer.start(1000)
    def async_run(self,fn,done,message='',failed=None):
        task=Task(fn);self.pending.append(task);self.status.setText(message or 'Processando...')
        def finish(value):
            if task in self.pending:self.pending.remove(task)
            self.status.setText('Pronto.');done(value)
        def error(msg):
            if task in self.pending:self.pending.remove(task)
            self.status.setText('Não concluído: '+msg)
            if failed:failed(msg)
            else:QMessageBox.warning(self,'Portal SGI',msg)
        task.signals.done.connect(finish,Qt.QueuedConnection);task.signals.failed.connect(error,Qt.QueuedConnection);self.pool.start(task)
    def ai_ready(self,models):
        self.ai_models=list(models or [])
        self.ai_checking=False
        summary=self.s.configured_ai_summary()
        if not self.ai_models and summary.get('local'):
            self.ai_models=list(summary['local'])
        if self.active_page == 'Visão geral':
            self.home()
        elif self.active_page == 'Configurações':
            self.settings()
        parts=[]
        if self.ai_models:
            mode_tag=f" [fixo: {summary['preferred_model']}]" if summary.get('local_mode')=='pinned' and summary.get('preferred_model') else ''
            parts.append('Local: '+', '.join(self.ai_models)+mode_tag)
        if summary['cloud']:parts.append('Nuvem: '+', '.join(summary['cloud']))
        self.status.setText('IA pronta ('+' | '.join(parts)+')' if parts else 'IA não configurada. Leitura, NRs e cálculos disponíveis — use Configurações para ativar IA.')
    def _ai_setup_banner(self):
        b=QFrame();b.setObjectName('banner');bl=QHBoxLayout(b);bl.setContentsMargins(16,12,16,12);bl.setSpacing(12)
        col=QVBoxLayout()
        col.addWidget(label('Nenhuma IA configurada ainda','cardtitle'))
        col.addWidget(label('Configure IA local gratuita (Ollama) ou conecte um provedor em nuvem para redação técnica, cursos e análise inteligente.','sub',True))
        bl.addLayout(col,1)
        bl.addWidget(button('Configurar IA (Assistente)',self.open_ai_wizard,True))
        return b
    def page_start(self,title,subtitle):
        self.current_job=None;self.scroll.verticalScrollBar().setValue(0);clear(self.content)
        _ACTIVE_MAP = {
            'O que vamos fazer hoje?': 'Visão geral',
            'Novo trabalho': 'Novo trabalho',
            'Empresas e unidades': 'Empresas e unidades',
            'Acervo': 'Acervo',
            'Trabalhos': 'Trabalhos',
            'Agenda': 'Agenda',
            'Configurações': 'Configurações',
            'Revisão e acervo': 'Acervo',
            'Histórico de trabalhos': 'Trabalhos',
            'Rotina e Automação': 'Agenda',
        }
        self.active_page = _ACTIVE_MAP.get(title, title)
        for b in self.nav:
            b.setProperty('active',b.text()==self.active_page);b.style().unpolish(b);b.style().polish(b)
        # Evita que o layout vertical distribua 150px para cada rótulo.
        heading_label=label(title,'heading')
        heading_label.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        heading_label.setFixedHeight(42)
        subtitle_label=label(subtitle,'sub',True)
        subtitle_label.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        subtitle_label.setFixedHeight(46)
        self.content.addWidget(heading_label)
        self.content.addWidget(subtitle_label)
    def reload_companies(self,selected=None):
        previous=self.cid
        self.company_combo.blockSignals(True);self.company_combo.clear();self.company_combo.addItem('Selecione uma empresa',None)
        for c in self.s.companies():self.company_combo.addItem(c['name'],c['id'])
        idx=self.company_combo.findData(selected if selected is not None else self.cid)
        self.company_combo.setCurrentIndex(idx if idx>0 else (1 if self.company_combo.count()>1 else 0));self.cid=self.company_combo.currentData();self.company_combo.blockSignals(False)
        self.reload_scopes(self.scope_id if previous==self.cid else None)
    def company_changed(self):
        self.cid=self.company_combo.currentData()
        self.reload_scopes()
        self.home()
    def reload_scopes(self, selected=None):
        self.scope_combo.blockSignals(True)
        self.scope_combo.clear()
        self.scope_combo.addItem('Empresa · contexto geral',None)
        scopes=self.s.scopes(self.cid) if self.cid else []
        names={scope['id']:scope['name'] for scope in scopes}
        for scope in scopes:
            parent=names.get(scope['parent_id'])
            caption=f"{parent} / {scope['name']}" if parent else scope['name']
            self.scope_combo.addItem(caption,scope['id'])
        self.scope_combo.setCurrentIndex(max(0,self.scope_combo.findData(selected)))
        self.scope_id=self.scope_combo.currentData()
        self.scope_combo.blockSignals(False)
    def scope_changed(self):
        self.scope_id=self.scope_combo.currentData()
        if self.active_page=='Novo trabalho':
            self.work(self.objective)
        else:
            self.home()
    def manage_scopes(self):
        if self.cid:
            from native_memory_ui import scopes_dialog
            scopes_dialog(self)
    def open_memory(self):
        if self.cid:
            from native_memory_ui import memory_dialog
            memory_dialog(self)
    def open_enterprise_profile(self):
        if self.cid:
            from native_research_ui import profile_dialog
            profile_dialog(self)

    def show_enterprise_readiness(self):
        """Triagem da empresa ativa: questões reais, não certificados ou laudos."""
        if not self.cid:
            self.add_company()
            return
        try:
            report = self.s.enterprise_readiness(self.cid, scope_id=self.scope_id)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Prontidão empresarial', str(exc))
            return
        self.page_start(
            'Diagnóstico de entrada',
            'O que já sabemos e o que falta perguntar para atender esta empresa.'
        )
        w = ModernCard(title=report['company']['name'])
        company = report['company']
        ctx = ' · '.join(str(v) for v in (
            company.get('sector'), company.get('cnae_principal'),
            company.get('scope')
        ) if v)
        w.add_widget(label(ctx or 'Empresa sem perfil operacional completo.', 'sub', True))
        inv = report['document_inventory']
        w.add_widget(label(
            f"{inv['count']} documento(s) na unidade ativa. "
            "Sem certificação ou enquadramento presumido.",
            'sub', True
        ))
        answers = report.get('intake_answer_summary') or {}
        if answers:
            w.add_widget(label(
                f"{answers['recorded']} de {answers['total_questions']} perguntas com resposta registrada · "
                f"{answers['pending_review']} declaração(ões) a conferir.",
                'sub', True))
        w.add_widget(button('Voltar à visão geral', self.home))
        self.content.addWidget(w)
        grid = QGridLayout()
        grid.setSpacing(12)
        for i, (key, area) in enumerate(report['areas'].items()):
            w = ModernCard(title=area['label'])
            status = ('Há acervo para iniciar um rascunho revisável'
                      if area['status'] == 'can_start_reviewable_draft'
                      else 'Informações a confirmar antes de concluir')
            w.add_widget(label(status, 'sub', True))
            for q in area['questions'][:4]:
                state = q.get('answer_state')
                flag = '✓ Conferida · ' if state == 'verificado' else (
                    '◯ Registrada · ' if q.get('answered') else '• ')
                w.add_widget(label(flag + q['question'], 'sub', True))
            extras = len(area['questions']) - 4
            if extras > 0:
                w.add_widget(button(
                    f'Ver todas as perguntas ({len(area["questions"])})',
                    lambda checked=False, selected=area: self.show_intake_questions(selected)))
            w.add_widget(button(
                'Registrar ou atualizar resposta',
                lambda checked=False, selected=area: self.answer_intake_question(selected)))
            if any(q.get('answered') and q.get('answer_state') != 'verificado'
                   for q in area['questions']):
                w.add_widget(button(
                    'Conferir resposta com documento',
                    lambda checked=False, selected=area: self.verify_intake_answer_ui(selected)))
            w.add_widget(button('Iniciar trabalho',
                lambda checked=False, objective=key: self.work(objective)))
            grid.addWidget(w, i // 2, i % 2)
        self.content.addLayout(grid)
        w, lay = card()
        lay.addWidget(label('Edições normativas — consulta, não aplicabilidade', 'cardtitle'))
        for metadata in report['standard_references'].values():
            edition = metadata.get('edition') or metadata['standard']
            flag = ' (rever versão online)' if metadata['status'] != 'published' else ''
            lay.addWidget(label(
                f"{edition}{flag} · fonte oficial verificada em "
                f"{metadata['snapshot_verified_on']}", 'sub', True
            ))
        selections = report.get('standard_selections') or []
        if selections:
            lay.addWidget(label(
                'Critérios autorizados cadastrados nesta empresa:', 'cardtitle'
            ))
            for selection in selections[:8]:
                lay.addWidget(label(
                    selection['selected_edition'] + ' · ' +
                    selection['guidance'], 'sub', True
                ))
        lay.addWidget(label(
            'Normas ISO têm texto licenciado. NRs exigem vigência, atividades e '
            'exposições verificadas na unidade; nenhuma conclusão é automática.',
            'sub', True
        ))
        def export_triage():
            filename, _ = QFileDialog.getSaveFileName(
                self, 'Exportar diagnóstico de entrada',
                'diagnostico-entrada-sgi.json', 'JSON (*.json)'
            )
            if not filename:
                return
            target = Path(filename)
            tmp = target.with_name(target.name + '.tmp')
            try:
                tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                               encoding='utf-8')
                os.replace(tmp, target)
                self.status.setText('Diagnóstico exportado para revisão.')
            except OSError as exc:
                tmp.unlink(missing_ok=True)
                QMessageBox.warning(self, 'Exportação', str(exc))
        lay.addWidget(button('Exportar perguntas e fontes (JSON)', export_triage))
        self.content.addWidget(w)
        self.content.addStretch()

    def answer_intake_question(self, area):
        """Uma pergunta de cada vez, guardada por empresa/unidade e revisionada."""
        if not self.cid or not area.get('questions'):
            return
        try:
            recorded = self.s.intake_answers(self.cid, scope_id=self.scope_id)
        except ValueError as exc:
            QMessageBox.warning(self, 'Respostas da empresa', str(exc))
            return
        dialog = QDialog(self)
        dialog.setWindowTitle('Respostas · ' + area.get('label', 'Empresa'))
        dialog.resize(690, 455)
        layout = QVBoxLayout(dialog)
        layout.addWidget(label('Registrar informação da empresa', 'cardtitle'))
        layout.addWidget(label(
            'Registros são declarações a verificar, não laudos nem comprovações de conformidade. '
            'Evite nomes de pessoas e informações sensíveis.',
            'sub', True))
        selector = QComboBox(dialog)
        questions = list(area['questions'])
        selector.addItems([f'{i+1}. {item["question"]}' for i,item in enumerate(questions)])
        layout.addWidget(selector)
        answer = QPlainTextEdit(dialog)
        answer.setPlaceholderText('Descreva a resposta e o que falta confirmar na unidade.')
        layout.addWidget(answer)
        actor = QLineEdit(dialog)
        actor.setPlaceholderText('Seu nome ou identificação profissional (obrigatório)')
        layout.addWidget(actor)
        hint = label('Resposta mantida apenas na base local e com histórico de revisão.', 'sub')
        layout.addWidget(hint)
        def choose(index):
            if not 0 <= index < len(questions):
                return
            prior = recorded.get(questions[index]['key']) or {}
            answer.setPlainText(str(prior.get('answer') or ''))
            if prior.get('actor'):
                actor.setText(str(prior['actor']))
        selector.currentIndexChanged.connect(choose)
        choose(0)
        controls = QDialogButtonBox(
            QDialogButtonBox.Save | QDialogButtonBox.Cancel, dialog)
        def save():
            try:
                self.s.record_intake_answer(
                    self.cid, questions[selector.currentIndex()]['key'],
                    answer.toPlainText(), actor.text(), scope_id=self.scope_id)
            except ValueError as exc:
                QMessageBox.warning(dialog, 'Resposta não salva', str(exc))
                return
            dialog.accept()
        controls.button(QDialogButtonBox.Save).clicked.connect(save)
        controls.rejected.connect(dialog.reject)
        layout.addWidget(controls)
        if dialog.exec() == QDialog.Accepted:
            self.show_enterprise_readiness()

    def verify_intake_answer_ui(self, area):
        """Verificação profissional explícita, vinculada a documento da unidade."""
        if not self.cid:
            return
        candidates = [
            q for q in area.get('questions', [])
            if q.get('answered') and q.get('answer_state') != 'verificado'
        ]
        docs = [
            d for d in self.s.docs(self.cid, scope_id=self.scope_id)
            if str(d.get('status') or '').strip().lower() in
            ('extraído', 'extraido', 'indexado', 'ok')
        ]
        if not candidates:
            QMessageBox.information(self, 'Verificar informações',
                                    'Registre primeiro uma resposta pendente.')
            return
        if not docs:
            QMessageBox.information(
                self, 'Verificar informações',
                'Importe antes um documento legível e autorizado nesta empresa/unidade. '
                'A declaração não pode ser validada sem evidência.')
            return
        dialog = QDialog(self)
        dialog.setWindowTitle('Conferir resposta com evidência')
        dialog.resize(680, 460)
        layout = QVBoxLayout(dialog)
        layout.addWidget(label('Revisão profissional de informação declarada', 'cardtitle', True))
        layout.addWidget(label(
            'Compare a declaração com a fonte escolhida. A validação registrada '
            'é uma decisão da profissional, não conclusão automática do Portal.',
            'sub', True))
        questions = QComboBox(dialog)
        questions.addItems([q['question'] for q in candidates])
        layout.addWidget(questions)
        documents = QComboBox(dialog)
        documents.addItems([
            f"{d['title']} · revisão {d.get('revision_index') or 1}" for d in docs
        ])
        layout.addWidget(documents)
        reviewer = QLineEdit(dialog)
        reviewer.setPlaceholderText('Profissional que examinou o documento')
        layout.addWidget(reviewer)
        justification = QPlainTextEdit(dialog)
        justification.setPlaceholderText(
            'O que você examinou? Qual trecho confirma a declaração? '
            'Registre limitações e evidências observadas.')
        layout.addWidget(justification)
        controls = QDialogButtonBox(
            QDialogButtonBox.Save | QDialogButtonBox.Cancel, dialog)
        def commit_review():
            try:
                self.s.verify_intake_answer(
                    self.cid,candidates[questions.currentIndex()]['key'],
                    docs[documents.currentIndex()]['id'],
                    reviewer.text(),justification.toPlainText(),
                    scope_id=self.scope_id)
            except ValueError as exc:
                QMessageBox.warning(dialog,'Não foi possível validar',str(exc))
                return
            dialog.accept()
        controls.button(QDialogButtonBox.Save).clicked.connect(commit_review)
        controls.rejected.connect(dialog.reject)
        layout.addWidget(controls)
        if dialog.exec() == QDialog.Accepted:
            self.show_enterprise_readiness()

    def show_intake_questions(self, area):
        """Lê todas as perguntas e razões, sem exigir exportar ou abrir JSON."""
        dialog = QDialog(self)
        dialog.setWindowTitle(area.get('label', 'Perguntas da empresa'))
        dialog.resize(700, 510)
        layout = QVBoxLayout(dialog)
        layout.addWidget(label('Questões para verificar com a empresa', 'cardtitle', True))
        reader = QPlainTextEdit(dialog)
        reader.setReadOnly(True)
        lines = []
        for idx, item in enumerate(area.get('questions') or (), 1):
            lines.append(
                f"{idx}. {item['question']}\n   Por quê: {item['reason']}"
            )
        reader.setPlainText('\n\n'.join(lines))
        layout.addWidget(reader)
        close = QDialogButtonBox(QDialogButtonBox.Close, dialog)
        close.rejected.connect(dialog.reject)
        layout.addWidget(close)
        dialog.exec()

    def start_enterprise_research(self,cid,scope,*,website='',city='',public_urls=(),refresh=False):
        self.async_run(lambda:self.s.create_job(
            cid,'qualidade','Construa o perfil empresarial e aponte lacunas para entender os processos e a unidade atendida.',[],
            company_research=True,website=website,city_hint=city,authorized_urls=public_urls,refresh_research=refresh,
            deliverables=['pesquisa_empresa'],scope_id=scope,
        ),lambda jid:self.job(cid,jid) if (self.cid,self.scope_id)==(cid,scope) else None,'Preparando pesquisa empresarial...')
    def home(self):
        self.page_start('O que vamos fazer hoje?','Escolha uma empresa e descreva o que precisa resolver. O Portal coordena tudo localmente.')
        current=next((c for c in self.s.companies() if c['id']==self.cid),None)
        if not current:
            # Estado vazio elegante quando não há empresa cadastrada
            empty = EmptyState(
                title='Bem-vindo ao Portal SGI Professional',
                subtitle='Cadastre sua primeira empresa pelo nome ou CNPJ — sem senha e sem configuração técnica. Todos os documentos e análises ficam salvos com privacidade neste computador.',
                action_label='Cadastrar primeira empresa',
                action_callback=self.add_company,
                icon_emoji='🏢',
            )
            self.content.addWidget(empty)
            return
        hero,hl=card();hero.setObjectName('hero');hero_row=QVBoxLayout();textcol=QVBoxLayout()
        textcol.addWidget(label(current['name'],'cardtitle',True))
        subtitle_bits=[x for x in (current.get('sector',''),current.get('cnae_principal','')) if x]
        textcol.addWidget(label(' · '.join(subtitle_bits) if subtitle_bits else 'Pronto para importar documentos e iniciar trabalhos.', 'sub',True))
        hero_row.addLayout(textcol)
        radar=self.s.routine_radar(self.cid,scope_id=self.scope_id)
        alerts_n=int(radar.get('total_alerts') or 0)
        hero_actions=QHBoxLayout()
        if alerts_n>0:
            hero_actions.addWidget(button(f'Pendências ({alerts_n})',self.routine_page))
        hero_actions.addWidget(button('Diagnóstico de entrada',self.show_enterprise_readiness))
        hero_actions.addWidget(button('Perfil empresarial',self.open_enterprise_profile))
        hero_row.addLayout(hero_actions);hl.addLayout(hero_row)
        self.content.addWidget(hero)
        coop_card,cl=card()
        cl.addWidget(label('Trabalho cooperativo','cardtitle'))
        cl.addWidget(label('Descreva o que precisa resolver (auditoria, documento revisado, queda de indicador, nova NR ou treinamento). O Portal seleciona os domínios, reaproveita evidências e consolida a revisão.','sub',True))
        coop_row=QVBoxLayout()
        self.coop_input=QLineEdit()
        self.coop_input.setAccessibleName('Pedido de trabalho cooperativo')
        self.coop_input.setPlaceholderText('Ex.: A partir da planilha de indicadores, tratar desvios em 5W2H e preparar reciclagem da equipe...')
        def _quick_import():
            if not self.cid:self.add_company();return
            paths,_=QFileDialog.getOpenFileNames(self,'Importar documentos para a empresa ativa',str(Path.home()/'Documents'),'Documentos suportados (*.pdf *.docx *.xlsx *.csv *.pptx *.txt *.md *.png *.jpg *.jpeg)')
            if not paths:return
            cid_cur,scope_cur=self.cid,self.scope_id
            def _imp():
                count=0
                for p in paths:
                    self.s.import_file(cid_cur,Path(p),scope_id=scope_cur);count+=1
                return count
            self.async_run(_imp,lambda n:(self.status.setText(f'{n} arquivo(s) importado(s) com sucesso.'),self.home()),'Importando documentos...')
        def _run_coop():
            if not self.cid:self.add_company();return
            txt=self.coop_input.text().strip()
            if len(txt)<10:QMessageBox.information(self,'Portal SGI','Descreva o trabalho em pelo menos 10 caracteres.');return
            cid_cur,scope_cur=self.cid,self.scope_id
            def _done(started):
                if started.get('job_id'):
                    self.job(cid_cur,started['job_id'])
                else:
                    qs=started.get('plan',{}).get('indispensable_questions') or []
                    msg='\n'.join(f"• {q['label']}: {q['reason']}" for q in qs) or 'Anexe os insumos indispensáveis antes de continuar.'
                    QMessageBox.information(self,'Informação indispensável',msg)
            self.async_run(lambda:self.s.start_cooperative_work(cid_cur,txt,scope_id=scope_cur,ai=False),_done,'Coordenando domínios automaticamente...')
        coop_row.addWidget(self.coop_input)
        coop_actions=QHBoxLayout()
        coop_actions.addWidget(button('Importar arquivos',_quick_import))
        coop_actions.addWidget(button('Coordenar e executar',_run_coop,True))
        coop_row.addLayout(coop_actions)
        cl.addLayout(coop_row)
        self.content.addWidget(coop_card)
        grid=QGridLayout();grid.setSpacing(12)
        for i,(key,(_num,title,desc,prompt)) in enumerate(OBJECTIVES.items()):
            w=ModernCard(title=title, subtitle=desc)
            btn=button('Abrir área  →',lambda checked=False,k=key:self.work(k));btn.setObjectName('primary')
            w.add_widget(btn)
            grid.addWidget(w,i//2,i%2)
        self.content.addLayout(grid)
        w,l=card();l.addWidget(label('Atividade recente','cardtitle'))
        for j in self.s.jobs(self.cid,scope_id=self.scope_id)[:4]:
            row=QHBoxLayout();row.setSpacing(8)
            request_text=str(j.get('request') or '').strip()
            request_summary=request_text[:140].rstrip()
            if len(request_text)>len(request_summary):request_summary+='…'
            summary=f"#{j['id']} · {j.get('status','')}\n{request_summary}"
            row.addWidget(label(summary,'sub',True),1)
            open_button=button('Abrir',lambda checked=False,j=j:self.job(j['company_id'],j['id']))
            open_button.setFixedWidth(90)
            row.addWidget(open_button,0,Qt.AlignRight|Qt.AlignVCenter)
            l.addLayout(row)
        if not self.s.jobs(self.cid,scope_id=self.scope_id):l.addWidget(label('Seus trabalhos aparecerão aqui assim que você iniciar o primeiro atendimento.','sub'))
        self.content.addWidget(w);self.content.addStretch()
    def companies(self):
        self.page_start('Empresas','Gerencie os atendimentos cadastrados ou procure uma nova empresa.')
        self.content.addWidget(button('Pesquisar e cadastrar empresa',self.add_company,True))
        companies_list=self.s.companies()
        if not companies_list:
            empty = EmptyState(
                title='Nenhuma empresa cadastrada',
                subtitle='Cadastre sua primeira empresa pelo nome ou CNPJ. A pesquisa consulta apenas fontes públicas cadastrais — sem senha e sem configuração técnica.',
                action_label='Cadastrar primeira empresa',
                action_callback=self.add_company,
                icon_emoji='🏢',
            )
            self.content.addWidget(empty)
            self.content.addStretch()
            return
        for c in companies_list:
            w=ModernCard(title=c['name'])
            meta=[x for x in (c.get('cnpj'),c.get('sector'),c.get('cnae_principal'),c.get('uf'),c.get('website')) if x]
            if meta:
                w.add_widget(label(' · '.join(meta),'sub',True))
            btn=button('Selecionar empresa',lambda checked=False,c=c:(self.reload_companies(c['id']),self.home()));btn.setObjectName('primary')
            w.add_widget(btn)
            self.content.addWidget(w)
        self.content.addStretch()
    def add_company(self):
        d=QDialog(self);d.setWindowTitle('Nova empresa');d.resize(760,720);lay=QVBoxLayout(d);lay.setSpacing(10)
        lay.addWidget(label('Encontre uma empresa','heading'));lay.addWidget(label('A pesquisa envia somente o nome ou CNPJ a provedores de dados cadastrais públicos. Confirme a filial antes de salvar.','sub',True))
        row=QHBoxLayout();query=QLineEdit();query.setPlaceholderText('Nome empresarial ou CNPJ');row.addWidget(query,1)
        city=QLineEdit();city.setPlaceholderText('Município para distinguir nomes');city.setMaxLength(100);row.addWidget(city)
        go=button('Pesquisar',primary=True);row.addWidget(go);lay.addLayout(row)
        results=QListWidget();results.setMaximumHeight(130);lay.addWidget(results);notice=label('Ou preencha manualmente abaixo.','sub',True);lay.addWidget(notice)
        form=QFormLayout()
        name=QLineEdit();cnpj=QLineEdit();sector=QLineEdit();cnae_field=QLineEdit();cnae_field.setPlaceholderText('Ex.: 2511000 - Fabricação de estruturas metálicas')
        website_field=QLineEdit();website_field.setPlaceholderText('https://empresa.com.br/ (opcional)')
        uf_field=QLineEdit();uf_field.setMaxLength(2);uf_field.setPlaceholderText('SP')
        people=QSpinBox();people.setRange(-1,10000000);people.setSpecialValueText('Não informado');people.setValue(-1)
        desc=QPlainTextEdit();desc.setMaximumHeight(90)
        secondary_holder={'items':[]}
        for k,v in [('Razão social',name),('CNPJ',cnpj),('Atividade cadastrada',sector),('CNAE principal',cnae_field),('Site institucional',website_field),('UF',uf_field),('Trabalhadores',people),('Contexto e fonte',desc)]:form.addRow(k,v)
        lay.addLayout(form)
        research_after=QCheckBox('Pesquisar fontes públicas após salvar');lay.addWidget(research_after)
        original_company=next((c for c in self.s.companies() if c['id']==self.cid),{})
        branch=QCheckBox('Cadastrar como estabelecimento da empresa ativa');branch.hide();lay.addWidget(branch)
        lookup_state={'generation':0,'selected':{},'open':True}
        d.finished.connect(lambda _:lookup_state.update(open=False))

        def tracked(fn,done,message):
            lookup_state['generation']+=1
            generation=lookup_state['generation']
            def current(callback):
                return lambda value: callback(value) if lookup_state['open'] and generation==lookup_state['generation'] else None
            self.async_run(fn,current(done),message,current(lambda e:(go.setEnabled(True),notice.setText(e))))

        def apply(x):
            lookup_state['selected']=x
            go.setEnabled(True)
            name.setText(x.get('name',''));cnpj.setText(x.get('cnpj',''));sector.setText(x.get('sector',''))
            cp=x.get('cnae_principal')
            if isinstance(cp,dict):
                cod=str(cp.get('codigo') or '').strip();dsc=str(cp.get('descricao') or '').strip()
                cnae_field.setText(f'{cod} - {dsc}' if (cod and dsc) else (cod or dsc))
            else:
                cnae_field.setText(str(x.get('cnae') or cp or ''))
            website_field.setText(x.get('website','') or '')
            uf_field.setText((x.get('uf','') or '').upper()[:2])
            if x.get('city'):city.setText(x['city'])
            secondary_holder['items']=list(x.get('cnaes_secundarios') or [])
            desc.setPlainText('CNAE: '+x.get('cnae','')+' | '+x.get('city','')+' / '+x.get('uf','')+' | Situação: '+x.get('status','')+'\nAtividades secundárias: '+ '; '.join(x.get('secondary',[]))+'\nFonte: '+x.get('source','')+' | Consulta: '+x.get('retrieved_at','')+'\nConfirmar atividades reais e número de trabalhadores.')
            notice.setText('Dados encontrados (incluindo CNAE e site quando disponíveis). Confira e salve.')
            root=normalize_cnpj(original_company.get('cnpj',''))
            branch.setChecked(False)
            branch.setVisible(bool(valid_cnpj(root) and x['cnpj'].startswith(root[:8]) and x['cnpj']!=root))
        def found(xs,exact):
            go.setEnabled(True);results.clear();notice.setText('Selecione o estabelecimento correto.' if xs else 'Nenhum resultado; tente outro nome ou CNPJ.')
            for x in xs:
                detail=' · '.join(part for part in (x.get('type'),x.get('city'),x.get('uf'),x.get('status')) if part)
                item=QListWidgetItem(f"{x['name']} | {x['cnpj']} | {detail}");item.setData(Qt.UserRole,x);results.addItem(item)
            if exact and len(xs)==1 and xs[0].get('source'):apply(xs[0])
        def fetch():
            go.setEnabled(False);notice.setText('Pesquisando...');term=query.text().strip();city_name=city.text();uf=uf_field.text()
            tracked(lambda:search(term,city=city_name,uf=uf),lambda xs:found(xs,valid_cnpj(term)),'Pesquisando empresas...')
        def select_result(item):
            x=item.data(Qt.UserRole);notice.setText('Obtendo dados cadastrais...')
            if x.get('source'):
                lookup_state['generation']+=1
                apply(x)
            else:tracked(lambda:lookup(x['cnpj']),apply,'Consultando cadastro...')
        go.clicked.connect(fetch);query.returnPressed.connect(fetch);results.itemClicked.connect(select_result)
        bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.button(QDialogButtonBox.Save).setText('Salvar empresa');bb.button(QDialogButtonBox.Cancel).setText('Cancelar');lay.addWidget(bb)
        def save():
            try:
                unit=None
                if branch.isVisible() and branch.isChecked():
                    selected=lookup_state['selected']
                    code=normalize_cnpj(cnpj.text())
                    if code!=selected.get('cnpj'):
                        raise ValueError('Selecione novamente o estabelecimento correspondente ao CNPJ alterado.')
                    cid=original_company['id']
                    unit=self.s.add_scope(cid,'estabelecimento',f"{selected.get('type') or 'Estabelecimento'} · {city.text()} · {code}",identifier=code)
                else:
                    cid=self.s.add_company(
                        name.text(), cnpj.text(), sector.text(), desc.toPlainText(),
                        None if people.value()<0 else people.value(),
                        website=website_field.text().strip(), cnae_principal=cnae_field.text().strip(),
                        cnaes_secundarios=secondary_holder['items'], uf=uf_field.text().strip(),
                    )
                d.accept();self.reload_companies(cid);self.home()
                if unit:self.reload_scopes(unit);self.home()
                if research_after.isChecked():
                    self.start_enterprise_research(cid,self.scope_id,website=website_field.text().strip(),city=city.text().strip())
            except Exception as e:notice.setText(str(e))
        bb.accepted.connect(save);bb.rejected.connect(d.reject);d.exec()
    def work(self,objective=None):
        if isinstance(objective,bool) or objective not in OBJECTIVES:objective=self.objective
        if not self.cid:self.add_company();return
        self.objective=objective;cid=self.cid;self.metric_config={};self.facts={};self.structured_inputs={}
        self.page_start('Novo trabalho','Escolha um agente ou faça um pedido livre combinando entregas. Anexe os materiais e execute.')
        current_company=next((c for c in self.s.companies() if c['id']==cid),None) or {}
        ai_summary=self.s.configured_ai_summary()
        has_local_ai=ai_summary['has_local'] or bool(self.ai_models)
        has_cloud_ai=ai_summary['has_cloud'] or ai_summary.get('has_cloud_ocr', False)

        # Company context strip
        ctx_bits=[x for x in (current_company.get('name'),current_company.get('cnae_principal'),current_company.get('website')) if x]
        if ctx_bits:
            ctx_card,cl=card();ctx_card.setObjectName('hero')
            crow=QHBoxLayout()
            crow.addWidget(label('Empresa ativa: '+' · '.join(ctx_bits),'sub',True),1)
            crow.addWidget(button('Trocar / Cadastrar',self.add_company))
            cl.addLayout(crow)
            self.content.addWidget(ctx_card)

        # 4 clean agent cards + free-form prompt
        w=ModernCard(title='Área principal do trabalho')
        agent_grid=QGridLayout();agent_grid.setSpacing(10)
        self.agent_cards={}
        for i,(key,(num,title,desc,_default_prompt)) in enumerate(OBJECTIVES.items()):
            btn=QPushButton(f'{num} · {title}')
            btn.setObjectName('agentcard')
            btn.setProperty('selected',key==objective)
            btn.setToolTip(desc)
            btn.setAccessibleDescription(desc)
            btn.setMinimumHeight(64)
            btn.clicked.connect(lambda checked=False,k=key:self.work(k))
            agent_grid.addWidget(btn,i//2,i%2)
            self.agent_cards[key]=btn
        w.add_layout(agent_grid)
        w.add_widget(label('O que você precisa receber?','cardtitle'))
        self.prompt=QPlainTextEdit()
        self.prompt.setPlaceholderText('Descreva o trabalho desejado (você pode combinar diagnóstico, NRs, indicadores, curso ou formulários no mesmo pedido).')
        self.prompt.setPlainText(OBJECTIVES[objective][3])
        self.prompt.setMinimumHeight(92);self.prompt.setMaximumHeight(150)
        w.add_widget(self.prompt)
        self.execution_profile=QComboBox()
        self.execution_profile.setAccessibleName('Modo de execução')
        for profile, title in (
            (ExecutionProfile.SPECIALIZED, 'Local, sem IA generativa'),
            (ExecutionProfile.SYMBOLIC, 'Offline, sem IA nem OCR'),
            (ExecutionProfile.LOCAL_AI, 'Com IA local'),
            (ExecutionProfile.EXTERNAL_AI, 'Com IA em nuvem gratuita autorizada (R$ 0)'),
        ):
            if profile == ExecutionProfile.LOCAL_AI and not has_local_ai:
                continue
            if profile == ExecutionProfile.EXTERNAL_AI and not has_cloud_ai:
                continue
            self.execution_profile.addItem(title, profile.value)
        w.add_widget(label('Modo de execução','sub'))
        w.add_widget(self.execution_profile)
        self.content.addWidget(w)

        # Attachments with real drag-and-drop
        w=ModernCard(title='Anexos e evidências')
        r=QHBoxLayout()
        r.addWidget(button('+ Adicionar arquivos',self.import_files))
        r.addWidget(button('Local / Público',self.toggle_doc_confidentiality))
        r.addWidget(button('Nova revisão',self.replace_selected_doc))
        r.addWidget(button('Remover',self.delete_selected_doc))
        r.addStretch()
        w.add_layout(r)
        self.doclist=FileDropListWidget()
        self.doclist.setMinimumHeight(105);self.doclist.setMaximumHeight(185)
        self.doclist.filesDropped.connect(self.import_file_paths)
        self.doclist.unsupportedDropped.connect(lambda names:QMessageBox.warning(self,'Formato não aceito','Arquivos ignorados (aceitos: PDF, DOCX, XLSX, CSV, PPTX, TXT, MD, imagens):\n'+'\n'.join(names)))
        w.add_widget(self.doclist)
        self.load_docs()
        if objective == 'treinamento':
            w.add_widget(button('Preparar plano didático guiado (sem IA)', self.course_material_dialog))
            w.add_widget(label('Descreva o conteúdo técnico e as questões reais do instrutor. O Portal organiza apostila, slides e avaliação sem inventar fatos.','sub',True))
        w.add_widget(label('Arraste arquivos para a lista ou use “Adicionar arquivos”. O modo escolhido controla a leitura de imagens e digitalizações.','sub',True))
        self.content.addWidget(w)

        # Smart defaults + collapsible "Opções avançadas" (closed by default)
        w,l=card()
        company_site=(current_company.get('website') or '').strip()
        default_research=should_default_research(objective,company_site,self.prompt.toPlainText())
        self.research=QCheckBox('Consultar fontes oficiais (MTE / NRs) e o site indicado');self.research.setChecked(default_research)
        self.company_research=QCheckBox('Descobrir a empresa em fontes públicas usando nome e CNPJ')
        self.website=QLineEdit(company_site);self.website.setPlaceholderText('https://site-da-empresa.com.br/ (opcional)')
        self.auto_plan=QCheckBox('Planejar automaticamente todas as etapas pertinentes (multiagente)');self.auto_plan.setChecked(True)
        self.cloud=QCheckBox('Autorizar envio à IA externa')
        self.cloud_scope=label('O pedido digitado e materiais marcados como [público] podem ser enviados ao provedor. Use apenas informações públicas no pedido. Teto de R$ 0,00.','sub',True)
        self.procedure=QCheckBox('Incluir procedimento personalizado')
        self.form=QCheckBox('Criar formulário preenchível')

        self.config_summary=label('','sub',True)
        def update_summary(*_):
            selected=ExecutionProfile(self.execution_profile.currentData())
            self.cloud.setVisible(selected.allows_external_ai)
            self.cloud_scope.setVisible(selected.allows_external_ai)
            self.research.setEnabled(selected != ExecutionProfile.SYMBOLIC)
            self.company_research.setEnabled(self.research.isEnabled())
            self.website.setEnabled(self.research.isEnabled() and (self.research.isChecked() or self.company_research.isChecked()))
            tags=[]
            if self.research.isEnabled() and self.research.isChecked():tags.append('Fontes oficiais e site indicado')
            if self.company_research.isEnabled() and self.company_research.isChecked():tags.append('Descoberta empresarial autorizada')
            if self.auto_plan.isChecked():tags.append('Planejamento automático')
            if self.website.isEnabled() and self.website.text().strip():tags.append(self.website.text().strip())
            self.config_summary.setText(' · '.join(tags))
        for cb in (self.research,self.company_research,self.auto_plan,self.cloud):
            cb.toggled.connect(update_summary)
        self.execution_profile.currentIndexChanged.connect(update_summary)
        self.website.textChanged.connect(update_summary)
        update_summary()

        adv_header=QHBoxLayout()
        self.advanced_toggle=QPushButton('▸ Opções avançadas')
        self.advanced_toggle.setObjectName('linktoggle')
        self.advanced_toggle.setCheckable(True)
        self.advanced_toggle.setChecked(False)
        adv_header.addWidget(self.advanced_toggle)
        adv_header.addStretch()
        l.addLayout(adv_header)
        l.addWidget(self.config_summary)
        l.addWidget(self.cloud)
        l.addWidget(self.cloud_scope)

        self.advanced_panel=QWidget()
        ap=QVBoxLayout(self.advanced_panel);ap.setContentsMargins(6,8,6,4);ap.setSpacing(8)
        ap.addWidget(self.research)
        ap.addWidget(self.company_research)
        ap.addWidget(label('Site institucional para pesquisa pública','sub'))
        ap.addWidget(self.website)
        ap.addWidget(self.auto_plan)
        if objective=='seguranca':
            ap.addWidget(button('Informar atividades e condições conhecidas',self.facts_dialog))
        if objective in ('qualidade','dados'):
            ap.addWidget(self.procedure)
        if objective=='dados':
            ap.addWidget(self.form)
            self.metric_label=label('Nenhum indicador configurado.','sub',True);ap.addWidget(self.metric_label)
            ap.addWidget(button('Calcular indicador de uma planilha',self.metric_dialog))
        self.structured_input_button=button('Carregar insumos estruturados (JSON)',self.load_structured_inputs)
        ap.addWidget(self.structured_input_button)
        if objective=='treinamento':
            ap.addWidget(label('Para compor sem IA, anexe um plano didático estruturado com conteúdo autorizado.','sub',True))
        ap.addWidget(label('Resultados normativos e materiais técnicos são rascunhos para revisão do consultor.','sub',True))
        self.advanced_panel.setVisible(False)

        def toggle_advanced(checked):
            self.advanced_panel.setVisible(bool(checked))
            self.advanced_toggle.setText('▾ Opções avançadas' if checked else '▸ Opções avançadas')
        self.advanced_toggle.toggled.connect(toggle_advanced)
        l.addWidget(self.advanced_panel)
        self.content.addWidget(w)

        self.submit_button=button('Executar trabalho',self.submit,True);self.content.addWidget(self.submit_button);self.content.addStretch()
    def load_docs(self,selected=None):
        old=set(selected or [])
        self.doclist.clear()
        for d in self.s.docs(self.cid,scope_id=self.scope_id):
            conf=d.get('confidentiality','local')
            rev=d.get('revision_index',1)
            item=QListWidgetItem(f"{d['title']}  ·  [{conf}]  ·  rev {rev}  ·  {d['status']}")
            item.setData(Qt.UserRole,d['id'])
            item.setData(Qt.UserRole+1,conf)
            item.setFlags(item.flags()|Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if d['id'] in old else Qt.Unchecked)
            self.doclist.addItem(item)
    def selected_docs(self):return [self.doclist.item(i).data(Qt.UserRole) for i in range(self.doclist.count()) if self.doclist.item(i).checkState()==Qt.Checked]
    def _active_doc_item(self):
        item=self.doclist.currentItem()
        if item is not None:return item
        for i in range(self.doclist.count()):
            if self.doclist.item(i).checkState()==Qt.Checked:
                return self.doclist.item(i)
        return None
    def toggle_doc_confidentiality(self):
        item=self._active_doc_item()
        if item is None:QMessageBox.information(self,'Documentos','Selecione um documento na lista primeiro.');return
        did=item.data(Qt.UserRole);current=item.data(Qt.UserRole+1) or 'local'
        next_level='público' if current!='público' else 'local'
        checked=self.selected_docs()
        try:
            self.s.set_document_confidentiality(self.cid,did,next_level,scope_id=self.scope_id)
            self.load_docs(checked)
            self.status.setText(f'Documento marcado como {next_level}.')
        except Exception as e:
            QMessageBox.warning(self,'Portal SGI',str(e))
    def replace_selected_doc(self):
        item=self._active_doc_item()
        if item is None:QMessageBox.information(self,'Documentos','Selecione um documento na lista para substituir.');return
        did=item.data(Qt.UserRole)
        path,_=QFileDialog.getOpenFileName(self,'Selecionar nova revisão','','Documentos (*.pdf *.docx *.pptx *.txt *.md *.csv *.xlsx *.png *.jpg *.jpeg)')
        if not path:return
        cid=self.cid;target=self.doclist;prev=[x for x in self.selected_docs() if x!=did]
        def done(new_id):
            if self.cid==cid and getattr(self,'doclist',None) is target:
                try:self.load_docs(prev+[new_id])
                except RuntimeError:pass
            self.status.setText('Nova revisão importada com sucesso.')
        profile=self.execution_profile.currentData()
        scope=self.scope_id
        self.async_run(lambda:self.s.replace_document(cid,did,path,execution_profile=profile,scope_id=scope),done,'Importando nova revisão...')
    def delete_selected_doc(self):
        item=self._active_doc_item()
        if item is None:QMessageBox.information(self,'Documentos','Selecione um documento na lista para remover.');return
        did=item.data(Qt.UserRole)
        if QMessageBox.question(self,'Remover documento',f"Remover permanentemente o documento selecionado?\n{item.text()}")!=QMessageBox.Yes:return
        checked=[x for x in self.selected_docs() if x!=did]
        try:
            self.s.delete_document(self.cid,did,scope_id=self.scope_id)
            self.load_docs(checked)
            self.status.setText('Documento removido.')
        except Exception as e:
            QMessageBox.warning(self,'Portal SGI',str(e))
    def import_file_paths(self,files):
        if not files:return
        cid=self.cid;target=self.doclist;prev=self.selected_docs();profile=self.execution_profile.currentData();scope=self.scope_id
        def run():
            ids=[];errors=[]
            for p in files:
                try:ids.append(self.s.import_file(cid,p,execution_profile=profile,scope_id=scope))
                except Exception as e:errors.append(Path(p).name+': '+str(e))
            return ids,errors
        def done(result):
            if self.cid==cid and getattr(self,'doclist',None) is target:
                try:self.load_docs(prev+result[0])
                except RuntimeError:pass
            self.status.setText(f'{len(result[0])} arquivo(s) importado(s).')
            if result[1]:QMessageBox.warning(self,'Arquivos não importados','\n'.join(result[1]))
        self.async_run(run,done,'Indexando arquivos...')
    def import_files(self):
        files,_=QFileDialog.getOpenFileNames(self,'Adicionar documentos','','Documentos (*.pdf *.docx *.pptx *.txt *.md *.csv *.xlsx *.png *.jpg *.jpeg)')
        self.import_file_paths(files)

    def course_material_dialog(self):
        """Entrada de curso sem JSON manual, utilizando somente conteúdo fornecido."""
        from tempfile import TemporaryDirectory
        from sgi.course_builder import (
            CourseMaterialError, guided_course_material, hours_requested, unit_count_for_hours,
        )
        hours = hours_requested(self.prompt.toPlainText()) or 2.0
        count = unit_count_for_hours(hours)
        duration = round(hours * 60)
        quotient, remainder = divmod(duration, count)
        dialog = QDialog(self)
        dialog.setWindowTitle('Preparar conteúdo do curso — sem IA')
        dialog.resize(850, 700)
        layout = QVBoxLayout(dialog)
        layout.addWidget(label(
            f'{hours:g} hora(s), {count} módulos. Informe material autorizado; '
            'o Portal não inventa conteúdo ou respostas.', 'sub', True))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        panel = QWidget()
        form = QFormLayout(panel)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)

        def field(title, *, multiline=False, hint=''):
            widget = QPlainTextEdit() if multiline else QLineEdit()
            widget.setPlaceholderText(hint)
            if multiline:
                widget.setMinimumHeight(75)
                widget.setMaximumHeight(125)
            form.addRow(label(title, wrap=True), widget)
            return widget

        main_title = field('Título da capacitação', hint='Ex.: Conferência segura de versões de procedimentos')
        audience = field('Público-alvo', hint='Ex.: operadores e supervisores')
        objectives = field('Objetivos gerais', multiline=True,
                           hint='O que o participante conseguirá realizar ao final?')
        controls = []
        for index in range(count):
            form.addRow(label(f'MÓDULO {index+1} — {quotient + (index < remainder)} min', 'cardtitle'))
            title = field('Tema da unidade', hint='Nome específico deste módulo')
            learning = field('Objetivos desta unidade', multiline=True,
                             hint='Um objetivo verificável por linha')
            content = field('Conteúdo técnico autorizado', multiline=True,
                            hint='Explique o processo, conceitos, etapas e exemplos fornecidos pelas fontes.')
            case = field('Estudo de caso (opcional)', multiline=True)
            practice = field('Atividade prática', multiline=True,
                             hint='O que o participante deve fazer com o material real?')
            rubric = field('Critérios de correção', multiline=True,
                            hint='Como o instrutor identifica uma resposta correta?')
            questions = field('Questões com resposta e justificativa', multiline=True,
                              hint='Uma por linha: Pergunta | Resposta esperada | Justificativa. Use alternativas apenas quando fornecidas no material.')
            controls.append((title, learning, content, case, practice, rubric, questions))
        prerequisites = field('Pré-requisitos do público (opcional)', multiline=True,
                              hint='Conhecimentos ou materiais necessários antes da aula.')
        scroll.setWidget(panel)
        layout.addWidget(scroll, 1)
        actions = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        layout.addWidget(actions)
        actions.rejected.connect(dialog.reject)

        def text_value(widget):
            return (widget.toPlainText() if isinstance(widget, QPlainTextEdit)
                    else widget.text()).strip()

        def save():
            units = []
            for idx, fields in enumerate(controls):
                title, learning, content, case, practice, rubric, question_input = fields
                parsed_questions = []
                for line in text_value(question_input).splitlines():
                    if not line.strip():
                        continue
                    parts = [piece.strip() for piece in line.split('|', 2)]
                    if len(parts) != 3 or not all(parts):
                        QMessageBox.warning(dialog, 'Questão incompleta',
                            f'Módulo {idx+1}: cada questão precisa de pergunta, resposta e justificativa, separadas por |.')
                        return
                    parsed_questions.append(dict(question=parts[0], answer=parts[1], rationale=parts[2]))
                units.append({
                    'title': text_value(title),
                    'minutes': quotient + (1 if idx < remainder else 0),
                    'learning_objectives': [item.strip() for item in text_value(learning).splitlines() if item.strip()],
                    'content': text_value(content),
                    'case_study': text_value(case),
                    'practical_exercise': text_value(practice),
                    'exercise_rubric': text_value(rubric),
                    'questions': parsed_questions,
                })
            try:
                payload = guided_course_material(
                    title=text_value(main_title), audience=text_value(audience),
                    objectives=text_value(objectives), minutes=duration, modules=units,
                    prerequisites=text_value(prerequisites))
            except (CourseMaterialError, ValueError) as exc:
                QMessageBox.warning(dialog, 'Revise o plano didático', str(exc))
                return
            cid, scope = self.cid, self.scope_id
            previous = self.selected_docs()
            dialog.accept()

            def import_plan():
                with TemporaryDirectory(prefix='sgi-curso-', dir=str(self.s.folder)) as folder:
                    path = Path(folder) / 'plano-didatico-autorizado.txt'
                    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
                    return self.s.import_file(cid, str(path), scope_id=scope,
                                              execution_profile=ExecutionProfile.SYMBOLIC.value)

            def completed(doc_id):
                if (self.cid, self.scope_id) == (cid, scope):
                    self.load_docs(previous + [doc_id])
                    self.status.setText('Plano didático importado e selecionado. Confira o pedido e execute o curso.')
            self.async_run(import_plan, completed, 'Importando plano do curso...')

        actions.accepted.connect(save)
        dialog.exec()

    def facts_dialog(self):
        from sgi.norms import SCREENING
        d=QDialog(self);d.setWindowTitle('Condições da empresa');d.resize(720,560)
        outer=QVBoxLayout(d);outer.addWidget(label('Informe somente o que você conhece.','cardtitle'))
        scroll=QScrollArea();scroll.setWidgetResizable(True);panel=QWidget();form=QFormLayout(panel);boxes={}
        for code,title,question in SCREENING:
            cb=QComboBox();cb.addItems(['Não informado','sim','não']);cb.setCurrentText(self.facts.get(code,'Não informado'));boxes[code]=cb;form.addRow(label(code+' · '+title,wrap=True),cb)
        scroll.setWidget(panel);outer.addWidget(scroll,1);bb=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);outer.addWidget(bb)
        def save():self.facts={k:b.currentText() for k,b in boxes.items() if b.currentText() in ('sim','não')};d.accept()
        bb.accepted.connect(save);bb.rejected.connect(d.reject);d.exec()
    def metric_dialog(self):
        docs=[x for x in self.s.docs(self.cid,scope_id=self.scope_id) if Path(x['filename']).suffix.lower() in ('.csv','.xlsx')]
        if not docs:QMessageBox.information(self,'Indicador','Adicione uma planilha CSV ou XLSX primeiro.');return
        d=QDialog(self);d.setWindowTitle('Calcular indicador');d.resize(560,420);l=QFormLayout(d);doc=QComboBox();sheet=QComboBox();date=QComboBox();value=QComboBox();den=QComboBox();op=QComboBox();op.addItems(['soma','média','contagem','percentual']);name=QLineEdit('Indicador mensal');note=label('Confira as colunas sugeridas.','sub',True)
        for x in docs:doc.addItem(x['title'],x['id'])
        for k,v in [('Planilha',doc),('Aba',sheet),('Nome',name),('Data / período',date),('Valor',value),('Total (percentual)',den),('Cálculo',op)]:l.addRow(k,v)
        l.addRow(note)
        def profile_done(p):
            sheet.blockSignals(True);sheet.clear();sheet.addItems(p['sheets'] or ['']);sheet.setCurrentText(p['sheet']);sheet.blockSignals(False)
            for box in (date,value,den):box.clear();box.addItems([x['name'] for x in p['columns']])
            for box,key in ((date,'period'),(value,'numeric')):
                found=next((x['name'] for x in p['columns'] if x[key]),None)
                if found:box.setCurrentText(found)
            note.setText(str(p['rows'])+' linhas. Confirme o significado dos campos.')
        def load(*_):
            cid=self.cid;did=doc.currentData();tab=sheet.currentText();scope=self.scope_id
            self.async_run(lambda:self.s.sheet_profile(cid,did,tab,scope_id=scope),profile_done,'Identificando colunas...',note.setText)
        doc.currentIndexChanged.connect(lambda:(sheet.clear(),load()));sheet.currentIndexChanged.connect(load);load()
        bb=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);l.addRow(bb)
        def accept():
            if not date.currentText() or not name.text():return
            self.metric_config={'document_id':doc.currentData(),'name':name.text(),'sheet':sheet.currentText(),'period_col':date.currentText(),'value_col':value.currentText(),'denominator_col':den.currentText(),'operation':op.currentText(),'unit':'unidade'}
            self.metric_label.setText(name.text()+' · '+op.currentText()+' · '+value.currentText());d.accept()
        bb.accepted.connect(accept);bb.rejected.connect(d.reject);d.exec()
    def load_structured_inputs(self):
        path,_=QFileDialog.getOpenFileName(self,'Insumos estruturados','','JSON (*.json)')
        if not path:
            return
        try:
            with Path(path).open('rb') as stream:
                raw=stream.read(524289)
            if len(raw)>524288:
                raise ValueError
            data=json.loads(raw.decode('utf-8-sig'))
            if not isinstance(data,dict):
                raise ValueError
        except (ValueError,OSError,RecursionError):
            QMessageBox.warning(self,'Insumos estruturados','Escolha um objeto JSON UTF-8 de até 512 KB.')
            return
        self.structured_inputs=data
        self.structured_input_button.setText('Insumos carregados · trocar arquivo')

    def submit(self):
        cid=self.cid;obj=self.objective;prompt=self.prompt.toPlainText();ids=self.selected_docs();metric=dict(self.metric_config);form=obj=='dados' and self.form.isChecked();proc=obj in ('qualidade','dados') and self.procedure.isChecked();research=self.research.isChecked();facts=dict(self.facts);website=self.website.text().strip();auto=self.auto_plan.isChecked();cloud=self.cloud.isChecked()
        profile=self.execution_profile.currentData()
        discover_company=self.company_research.isEnabled() and self.company_research.isChecked()
        inputs=self.structured_inputs
        scope=self.scope_id
        self.submit_button.setEnabled(False)
        submit_button=self.submit_button
        def fail(msg):
            try:submit_button.setEnabled(True)
            except RuntimeError:pass
            QMessageBox.warning(self,'Portal SGI',msg)
        self.async_run(lambda:self.s.create_job(cid,obj,prompt,ids,metric=metric,form=form,procedure=proc,research=research,facts=facts,website=website,auto=auto,cloud=cloud,execution_profile=profile,structured_inputs=inputs,scope_id=scope,company_research=discover_company),
                       lambda jid:self.job(cid,jid) if (self.cid,self.scope_id)==(cid,scope) else None,'Preparando trabalho...',fail)
    def history(self):
        self.page_start('Trabalhos realizados','Acompanhe a execução, retome trabalhos pausados e baixe resultados.')
        jobs_list=self.s.jobs(self.cid,scope_id=self.scope_id)
        if not jobs_list:
            empty = EmptyState(
                title='Nenhum trabalho realizado ainda',
                subtitle='Comece seu primeiro trabalho na página inicial. O Portal coordena automaticamente diagnóstico, NRs, indicadores, cursos e formulários.',
                action_label='Novo trabalho',
                action_callback=lambda: self.work('qualidade'),
                icon_emoji='📋',
            )
            self.content.addWidget(empty)
            self.content.addStretch()
            return
        for j in jobs_list:
            w=ModernCard(title=f"#{j['id']} · {j['status']}")
            w.add_widget(label(j['request'][:200],'sub',True))
            btn=button('Abrir trabalho',lambda checked=False,j=j:self.job(j['company_id'],j['id']));btn.setObjectName('primary')
            w.add_widget(btn)
            self.content.addWidget(w)
        self.content.addStretch()
    def job(self,cid,jid):
        self.page_start('Seu trabalho','O Portal salva cada etapa. Você pode acompanhar e abrir os materiais prontos para edição.')
        self.current_job=(cid,jid);w,l=card();self.jobtitle=label('','cardtitle',True);self.jobstate=label('','sub',True);self.progress=QProgressBar();self.steps=QListWidget();self.steps.setMaximumHeight(150);self.error=label('','sub',True);self.warnings_label=label('','warningbox',True);self.warnings_label.setVisible(False)
        for v in (self.jobtitle,self.jobstate,self.progress,self.steps,self.error,self.warnings_label):l.addWidget(v)
        row=QGridLayout()
        row.setHorizontalSpacing(8)
        row.setVerticalSpacing(8)
        scope=self.scope_id
        self.resume_btn=button('Retomar',lambda:self.async_run(lambda:self.s.resume(cid,jid,scope_id=scope),lambda _:self.refresh_job(),'Retomando...'))
        self.pause_btn=button('Pausar',lambda:self.stop_job(cid,jid))
        self.cancel_job_btn=button('Cancelar trabalho',lambda:self.stop_job(cid,jid,cancel=True))
        self.open_folder_btn=button('Abrir pasta de entregáveis',lambda:self.open_deliverables_folder(cid,jid),True)
        self.export_btn=button('Exportar ZIP',lambda:self.export_job(cid,jid))
        # Distribuir comandos em duas linhas: sem corte horizontal em 1152px.
        row.addWidget(self.resume_btn,0,0)
        row.addWidget(self.pause_btn,0,1)
        row.addWidget(self.cancel_job_btn,0,2)
        row.addWidget(button('Revisão consolidada',lambda:self.open_consolidated_review(cid,jid)),0,3)
        row.addWidget(button('Incorporar curso/formulário',lambda:self.incorporate_dialog(cid,jid)),1,0,1,2)
        row.addWidget(self.open_folder_btn,1,2)
        row.addWidget(self.export_btn,1,3)
        for column in range(4):row.setColumnStretch(column,1)
        l.addLayout(row)
        trace=QHBoxLayout()
        self.replay_btn=button('Atualizar etapas afetadas',lambda:self.async_run(
            lambda:self.s.replay_affected(cid,jid,scope_id=scope),
            lambda new:self.job(cid,new) if (self.cid,self.scope_id)==(cid,scope) else None,'Atualizando dependências...'))
        self.gaps_btn=button('Responder lacunas',lambda:self.open_guided_gaps(cid,jid),True)
        self.gaps_btn.setVisible(False)
        self.trace_btn=button('Evidências da etapa',lambda:self.show_artifact_evidence(cid,jid,scope))
        self.acceptance_btn=button('Conferir entrega',lambda:self.show_delivery_acceptance(cid,jid))
        trace.addWidget(self.gaps_btn);trace.addWidget(self.replay_btn);trace.addWidget(self.trace_btn)
        trace.addWidget(self.acceptance_btn);trace.addStretch();l.addLayout(trace)
        self.content.addWidget(w)
        w,l=card();l.addWidget(label('Resultados para revisão','cardtitle'));self.results=QPlainTextEdit();self.results.setReadOnly(True);self.results.setMinimumHeight(260);l.addWidget(self.results);self.content.addWidget(w);self.content.addStretch();self.last_render=None;self.refresh_job()
    def stop_job(self, cid, jid, *, cancel=False):
        if cancel and QMessageBox.question(self,'Cancelar trabalho',
            'Cancelar as etapas pendentes? Os resultados já concluídos continuarão no histórico.') != QMessageBox.Yes:
            return
        scope=self.scope_id
        self.async_run(lambda:self.s.stop_job(cid,jid,cancel=cancel,scope_id=scope),lambda _:self.refresh_job(),
                       'Cancelando trabalho...' if cancel else 'Pausando trabalho...')
    def refresh_job(self):
        if not self.current_job:return
        cid,jid=self.current_job;j=next((j for j in self.s.jobs(cid,scope_id=self.scope_id) if j['id']==jid),None)
        if not j:return
        prog=j.get('progress') or {}
        marker=(
            j['status'],
            j['cursor'],
            j['error'],
            len(j['results']),
            j.get('can_replay'),
            tuple((r['stale'],tuple(r['stale_parts'])) for r in j['results']),
            tuple(j.get('planning_notes') or ()),
            json.dumps(prog,sort_keys=True,default=str),
        )
        if marker==self.last_render:return
        self.last_render=marker;self.jobtitle.setText(j['request'])
        total_steps=len(j['steps'])
        state_parts=[j['status'].capitalize(),f"{j['cursor']} de {total_steps} etapas"]
        prog_detail=[]
        stage_label=''
        pct_display=None
        if isinstance(prog,dict):
            step_name=prog.get('stage') or prog.get('step') or ''
            if step_name:
                stage_label=JOB_STAGE_LABELS.get(str(step_name).strip().casefold(), TOOLS.get(step_name,str(step_name)))
                prog_detail.append(stage_label)
            if prog.get('provider'):
                prog_detail.append('IA: '+str(prog['provider']))
            if prog.get('message'):prog_detail.append(str(prog['message']))
            elif prog.get('detail'):prog_detail.append(str(prog['detail']))
            cur_u=prog.get('current',prog.get('unit'))
            tot_u=prog.get('total',prog.get('total_units'))
            if cur_u is not None and tot_u:prog_detail.append(f"{cur_u}/{tot_u}")
            if prog.get('percent') is not None:
                try:
                    pct_display=max(0,min(100,int(prog['percent'])))
                    prog_detail.append(f"{pct_display}%")
                except (TypeError,ValueError):
                    pct_display=None
        if prog_detail:state_parts.append(' · '.join(prog_detail))
        self.jobstate.setText(' · '.join(state_parts))
        if total_steps>0:
            sub_pct=0
            if isinstance(prog,dict):
                if pct_display is not None:
                    sub_pct=min(99,pct_display)
                elif prog.get('current') is not None and prog.get('total'):
                    try:sub_pct=max(0,min(99,int(100*float(prog['current'])/float(prog['total']))))
                    except (TypeError,ValueError,ZeroDivisionError):sub_pct=0
            self.progress.setRange(0,total_steps*100)
            val=min(total_steps*100,j['cursor']*100+(sub_pct if j['cursor']<total_steps else 0))
            self.progress.setValue(val)
            overall_pct=int(round(100*val/(total_steps*100)))
            self.progress.setStyleSheet('QProgressBar {color:#FFFFFF;}' if overall_pct>=50 else 'QProgressBar {color:#112636;}')
            self.progress.setFormat(f"{overall_pct}% · {stage_label}" if stage_label and j['cursor']<total_steps else f"{overall_pct}%")
        else:
            self.progress.setRange(0,1);self.progress.setValue(0);self.progress.setStyleSheet('QProgressBar {color:#112636;}');self.progress.setFormat('0%')
        self.steps.clear()
        planned={n['target']:n for n in j.get('execution_plan',{}).get('nodes', [])}
        for i,t in enumerate(j['steps']):
            result=j['results'][i] if i<len(j['results']) else {}
            state=result.get('review_state')
            icon='!' if state in ('pendente de insumo','requer_correcao') else '✓' if i<j['cursor'] else '○'
            if result.get('stale'):icon='!'
            node=planned.get(t,{})
            title=result.get('label') or (node.get('contract') or {}).get('label') or TOOLS.get(t,t)
            self.steps.addItem(f'{icon}  {title}')
            reason=result.get('planning_reason') or node.get('reason')
            if reason:self.steps.item(i).setToolTip(reason)
        all_notes=[]
        all_warnings=[]
        for note in list(j.get('planning_notes') or []):
            if note and note not in all_notes:all_notes.append(str(note))
        for r in j['results']:
            for note in list(r.get('planning_notes') or []):
                if note and note not in all_notes:all_notes.append(str(note))
            for warn in list(r.get('quality_warnings') or []):
                if warn and warn not in all_warnings:all_warnings.append(str(warn))
            if r.get('tool')=='curso':
                audit=(r.get('data') or {}).get('pedagogical_audit') or {}
                if 'insuficiente' in str(audit.get('depth_status') or '').lower():
                    msg='Profundidade pedagógica insuficiente: revise conteúdo, exercícios e avaliação antes de enviar ao cliente.'
                    if msg not in all_warnings:all_warnings.append(msg)
        notice_lines=[]
        if j['error']:notice_lines.append('Erro: '+j['error'])
        if j.get('goal_met') is False:notice_lines.append('Há entregáveis ou condições de conclusão pendentes.')
        if all_notes:notice_lines.append('Notas de planejamento:\n'+'\n'.join('• '+n for n in all_notes))
        self.error.setText('\n\n'.join(notice_lines).strip())
        if all_warnings:
            self.warnings_label.setText('Alertas de qualidade para revisão:\n'+'\n'.join('• '+w for w in all_warnings))
            self.warnings_label.setVisible(True)
        else:
            self.warnings_label.clear()
            self.warnings_label.setVisible(False)
        self.resume_btn.setEnabled(j['status'] in ('pausado','aguardando aprovação','em andamento'))
        self.pause_btn.setVisible(j['status'] in ('na fila','executando'))
        self.cancel_job_btn.setVisible(j['status'] in ('na fila','executando','pausado','aguardando aprovação','em andamento'))
        has_results=bool(j['results'])
        self.export_btn.setEnabled(has_results)
        self.open_folder_btn.setEnabled(has_results)
        missing_q=list(j.get('missing_questions') or [])
        self.gaps_btn.setVisible(bool(missing_q))
        if missing_q:
            self.gaps_btn.setText(f'Responder lacunas ({len(missing_q)})')
        self.replay_btn.setVisible(bool(j.get('can_replay')))
        self.trace_btn.setEnabled(any(r.get('artifact_id') for r in j['results']))
        blocks=[]
        for r in j['results']:
            header=r.get('label') or TOOLS.get(r.get('tool',''),r.get('tool','Resultado'))
            if r.get('review_state'):header+=f"  [{r['review_state']}]"
            parts=[header,readable(r.get('data',{}))[:20000]]
            if r.get('stale'):
                parts.insert(1,'A revisão da origem mudou. Atualize esta etapa.')
            if r.get('stale_parts'):
                parts.insert(2,'Componentes afetados · '+', '.join(r['stale_parts']))
            if r.get('models_used'):parts.insert(1,'IA utilizada: '+', '.join(r['models_used']))
            if r.get('planning_notes'):parts.append('NOTAS: '+'; '.join(str(x) for x in r['planning_notes']))
            if r.get('quality_warnings'):parts.append('ALERTAS DE QUALIDADE: '+'; '.join(str(x) for x in r['quality_warnings']))
            blocks.append('\n'.join(parts))
        self.results.setPlainText('\n\n'.join(blocks) or 'Aguardando resultados...')
    def show_delivery_acceptance(self, cid, jid):
        """Pré-aceite independente, explicando o que bloqueia a entrega."""
        scope = self.scope_id
        try:
            report = self.s.delivery_acceptance(cid, jid, scope_id=scope)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Conferência da entrega', str(exc))
            return
        self.page_start('Antes de enviar ao cliente',
                        'A execução técnica e o aceite profissional são coisas diferentes.')
        w, lay = card()
        lay.addWidget(label(report['company']['name'], 'cardtitle', True))
        lay.addWidget(label('Trabalho #' + str(jid) + ' · ' + report['headline'],
                            'warningbox' if report['state'] == 'blocked_incomplete' else 'sub', True))
        summary = report['summary']
        lay.addWidget(label(
            f"{summary['produced_results']} de {summary['planned_steps']} resultados · "
            f"{summary['blocking_checks']} bloqueio(s) · "
            f"{summary['professional_reviews']} conferência(s) humana(s)",
            'sub', True))
        lay.addWidget(button('Voltar ao trabalho',lambda:self.job(cid,jid)))
        self.content.addWidget(w)
        for issue in report['checks']:
            w, lay = card()
            state = ('CORRIGIR ANTES DO ENVIO' if issue['status']=='blocked'
                     else 'REVISÃO PROFISSIONAL')
            lay.addWidget(label(state + ' · ' + issue['title'], 'cardtitle', True))
            lay.addWidget(label(issue['detail'], 'sub', True))
            lay.addWidget(label(issue['recommended_action'], 'sub', True))
            self.content.addWidget(w)
        w, lay = card()
        lay.addWidget(label('Encaminhamento', 'cardtitle'))
        lay.addWidget(label(
            'Nenhuma aprovação é automática. Confirme o conteúdo, fontes, riscos, '
            'cálculos e responsáveis antes de apresentar o trabalho à empresa.',
            'sub', True))
        def save_report():
            filename, _ = QFileDialog.getSaveFileName(
                self, 'Exportar checklist de pré-aceite',
                f'pre-aceite-trabalho-{jid}.json', 'JSON (*.json)')
            if not filename:
                return
            destination = Path(filename)
            temporary = destination.with_name(destination.name + '.tmp')
            try:
                temporary.write_text(
                    json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
                os.replace(temporary, destination)
                self.status.setText('Checklist de pré-aceite exportado.')
            except OSError as exc:
                temporary.unlink(missing_ok=True)
                QMessageBox.warning(self,'Exportação',str(exc))
        lay.addWidget(button('Exportar checklist sem conteúdo privado',save_report,True))
        self.content.addWidget(w)
        self.content.addStretch()

    def open_guided_gaps(self, cid, jid):
        from native_review_ui import guided_gaps_dialog
        guided_gaps_dialog(self, cid, jid)

    def open_deliverables_folder(self,cid,jid):
        scope=self.scope_id
        def done(info):
            folder=info['folder']
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
            self.status.setText(f"Pasta de entregáveis pronta ({len(info['editable_files'])} editáveis): {folder}")
        self.async_run(lambda:self.s.export_job_to_folder(cid,jid,scope_id=scope,technical=False),done,'Extraindo entregáveis editáveis...')
    def export_job(self,cid,jid):
        scope=self.scope_id
        path,_=QFileDialog.getSaveFileName(self,'Salvar materiais',str(Path.home()/'Documents'/f'Trabalho-SGI-{jid}.zip'),'Arquivo ZIP (*.zip)')
        if path:self.async_run(lambda:self.s.export(cid,jid,path,scope_id=scope,technical=False),lambda _:self.status.setText('Materiais salvos em '+path),'Gerando arquivos...')
    def show_artifact_evidence(self,cid,jid,scope):
        from native_memory_ui import evidence_dialog
        job=next((item for item in self.s.jobs(cid,scope_id=scope) if item['id']==jid),None)
        if job:
            index=self.steps.currentRow()
            result=job['results'][index] if 0<=index<len(job['results']) else next(
                (r for r in job['results'] if r.get('artifact_id')), {})
            if result.get('artifact_id'):
                evidence_dialog(self,cid,scope,result['artifact_id'])
    def review_page(self):
        from native_review_ui import review_page
        review_page(self)
    def routine_page(self):
        from native_routine_ui import routine_page
        routine_page(self)
    def open_consolidated_review(self,cid,jid):
        from native_routine_ui import consolidated_review_dialog
        d=consolidated_review_dialog(self,cid,jid)
        d.exec()
        self.refresh_job()
    def incorporate_dialog(self,cid,jid):
        from native_review_ui import incorporate_dialog
        incorporate_dialog(self,cid,jid)
    def cloud_dialog(self):
        from native_review_ui import cloud_dialog
        cloud_dialog(self)
    def model_install_dialog(self):
        from native_review_ui import model_install_dialog
        model_install_dialog(self)
    def open_ai_wizard(self,initial_tab=0):
        from native_review_ui import ai_setup_wizard
        d=ai_setup_wizard(self,initial_tab=initial_tab)
        d.exec()
        summary=self.s.configured_ai_summary()
        self.ai_ready(summary.get('local',self.ai_models))
        if self.current_job is None and self.active_page!='Configurações':
            self.settings()
    def open_global_search(self):
        from native_ux_polish import global_search_dialog
        d=global_search_dialog(self)
        d.exec()
    def open_diagnostics(self):
        from native_ux_polish import simplified_diagnostics_dialog
        d=simplified_diagnostics_dialog(self)
        d.exec()
    def open_first_run(self):
        from native_ux_polish import first_run_onboarding_dialog
        d=first_run_onboarding_dialog(self)
        d.exec()
    def open_backup_manager(self):
        from native_ux_polish import backup_rollback_dialog
        d=backup_rollback_dialog(self)
        d.exec()
    def open_ecosystem_lab(self):
        from native_ecosystem_ui import ecosystem_lab_dialog
        d=ecosystem_lab_dialog(self)
        d.exec()
    def open_voice_setup(self):
        """Provisiona voz offline opcional apenas após confirmação da usuária."""
        import subprocess
        if sys.platform != 'win32':
            QMessageBox.warning(self,'Voz em português','A configuração automática está disponível no Windows.')
            return
        choices=[
            Path(getattr(sys,'_MEIPASS',Path(sys.executable).parent))/'scripts'/'instalar_voz_ptbr.ps1',
            Path(sys.executable).resolve().parent/'scripts'/'instalar_voz_ptbr.ps1',
            Path(__file__).resolve().parent/'scripts'/'instalar_voz_ptbr.ps1',
        ]
        script=next((p for p in choices if p.is_file()),None)
        if script is None:
            QMessageBox.warning(self,'Voz em português','Instalador opcional de voz não foi incluído nesta distribuição.')
            return
        question=(
            'Instalar recursos gratuitos de narração em português brasileiro?\n\n'
            'Os modelos públicos serão baixados somente após sua autorização. '
            'O eSpeak NG usa GPL; o Tiny Voca usa Apache 2.0. '
            'O software de voz roda localmente, sem enviar os roteiros à nuvem.\n\n'
            'A instalação pode exigir conexão com a internet e espaço em disco.'
        )
        approved=QMessageBox.question(
            self,'Instalar narração pt-BR',question,
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if approved!=QMessageBox.StandardButton.Yes:
            return
        try:
            subprocess.Popen(
                ['powershell.exe','-NoProfile','-NoExit','-File',str(script),'-AceitarLicencas'],
                cwd=str(script.parent),
                creationflags=getattr(subprocess,'CREATE_NEW_CONSOLE',0),
                close_fds=True,
            )
        except OSError as exc:
            QMessageBox.warning(self,'Voz em português',f'Não foi possível abrir o assistente de voz: {exc}')
            return
        self.status.setText('Assistente de voz aberto em janela separada. Confirme as opções na janela.')
        QMessageBox.information(self,'Narração pt-BR','Assistente de instalação aberto. Ele verificará licenças, modelos e narração de teste. Reabra o Portal após a conclusão.')
    def settings(self):
        from native_ux_polish import apply_ux_theme
        self.page_start('Configurações','Ajustes simples de conforto visual, diagnóstico, backup e recursos opcionais.')
        prefs=self.s.ux_preferences()

        # 1) Acessibilidade e conforto visual
        w,l=card();l.addWidget(label('Acessibilidade e conforto visual','cardtitle'))
        l.addWidget(label('Ajuste o tamanho do texto e o contraste. Atalhos: Ctrl+K (Busca rápida), Ctrl+N (Novo trabalho), F1 (Diagnóstico).','sub',True))
        a_row=QHBoxLayout()
        scale_cb=QComboBox()
        scale_cb.setAccessibleName('Tamanho da fonte da interface')
        for lbl_s, val_s in (('Texto normal (100%)',1.0),('Texto grande (115%)',1.15),('Texto ampliado (130%)',1.30)):
            scale_cb.addItem(lbl_s,val_s)
        cur_sc=float(prefs.get('font_scale',1.0))
        scale_idx=min(range(scale_cb.count()),key=lambda i:abs(scale_cb.itemData(i)-cur_sc))
        scale_cb.setCurrentIndex(scale_idx)
        hc_chk=QCheckBox('Alto contraste (WCAG AAA)')
        hc_chk.setChecked(bool(prefs.get('high_contrast',False)))
        def _apply_a11y():
            updated=self.s.save_ux_preferences({'font_scale':scale_cb.currentData(),'high_contrast':hc_chk.isChecked()})
            apply_ux_theme(self,updated)
            self.status.setText('Preferências de acessibilidade aplicadas.')
        a_row.addWidget(scale_cb)
        a_row.addWidget(hc_chk,1)
        a_row.addWidget(button('Aplicar',_apply_a11y,True))
        l.addLayout(a_row)
        self.content.addWidget(w)

        # 2) Diagnóstico, Primeira Utilização e Backup/Rollback
        w,l=card();l.addWidget(label('Saúde do computador, backup e restauração','cardtitle'))
        l.addWidget(label(f"Pasta de dados local: {self.s.folder}",'sub',True))
        d_row=QHBoxLayout()
        d_row.addWidget(button('Diagnóstico',self.open_diagnostics,True))
        d_row.addWidget(button('Rollback',self.open_backup_manager))
        d_row.addWidget(button('Assistente inicial',self.open_first_run))
        l.addLayout(d_row)
        # Duas linhas evitam corte e rolagem horizontal em telas pequenas.
        b_row=QGridLayout()
        b_row.setColumnStretch(0,1)
        b_row.setColumnStretch(1,1)
        b_row.addWidget(button('Criar backup',self.backup),0,0)
        b_row.addWidget(button('Restaurar backup em nova pasta',self.restore_backup),0,1)
        b_row.addWidget(button('Abrir pasta de dados',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.s.folder)))),1,0,1,2)
        l.addLayout(b_row)
        self.content.addWidget(w)

        # 3) Inteligência Artificial (opcional)
        summary=self.s.configured_ai_summary()
        w,l=card();l.addWidget(label('Inteligência Artificial (opcional)','cardtitle'))
        local_models=self.ai_models or summary.get('local',[])
        local_txt=', '.join(local_models) or ('Verificando modelos' if self.ai_checking else 'Nenhum modelo local instalado (opcional)')
        if local_models:
            mode_label='Fixo: '+summary['preferred_model'] if summary.get('local_mode')=='pinned' and summary.get('preferred_model') else 'Automático por tarefa'
            local_txt=f'{local_txt} ({mode_label})'
        cloud_txt=', '.join(summary['cloud']) or 'Não configurado (opcional)'
        l.addWidget(label('IA local (privada): '+local_txt,'sub',True))
        l.addWidget(label('IA em nuvem gratuita (teto R$ 0,00 · apenas [público]): '+cloud_txt,'sub',True))
        if hasattr(self.s,'cloud_diagnostics'):
            try:
                cd=self.s.cloud_diagnostics(live=False)
                l.addWidget(label(
                    f"Nuvem Híbrida: {cd.get('ready_cloud_providers',0)} provedor(es) pronto(s) "
                    f"({cd.get('recurring_free_ready',0)} recorrente(s)) · Funciona mesmo sem Ollama local.",
                    'sub',True))
            except Exception:
                pass
        row=QHBoxLayout()
        row.addWidget(button('Assistente de IA',lambda:self.open_ai_wizard(0),True))
        row.addWidget(button('Detectar IA instalada',lambda:self.async_run(self.s.discover_ai,lambda x:(self.ai_ready(x),None if self.active_page=='Configurações' else self.settings()),'Detectando IA...')))
        row.addWidget(button('Provedor em nuvem',lambda:self.open_ai_wizard(1)))
        l.addLayout(row)
        self.content.addWidget(w)

        # 4) Narração local gratuita; não obriga instalação no primeiro uso.
        from sgi.tts_local import configured as local_voice_configured
        from sgi.asr_local import configured as local_asr_configured
        voice_status = 'Disponível' if local_voice_configured() else 'Não configurada'
        asr_status = 'Disponível' if local_asr_configured() else 'Não configurado'
        w,l=card();l.addWidget(label('Narração em português brasileiro (opcional)','cardtitle'))
        l.addWidget(label(
            'Voz neural local: '+voice_status+' · Conferência independente de idioma e roteiro: '+asr_status,
            'sub',True))
        l.addWidget(label(
            'Instale uma vez, gratuitamente, quando precisar de vídeos com voz. '
            'Os modelos rodam no PC e não recebem documentos pela internet.',
            'sub',True))
        l.addWidget(button('Preparar voz pt-BR gratuitamente',self.open_voice_setup))
        voice_optional_card = w
        voice_optional_card.setVisible(bool(prefs.get('show_advanced_controls',False)))
        self.content.addWidget(voice_optional_card)

        # 5) Opções avançadas (recolhidas por padrão para manter a interface limpa)
        adv_chk=QCheckBox('Mostrar opções técnicas avançadas (Discovery Lab, modelos e recursos extras)')
        adv_chk.setChecked(bool(prefs.get('show_advanced_controls',False)))
        adv_card,al=card()
        al.addWidget(label('Ecossistema Tecnológico Adaptativo (Discovery Lab)','cardtitle'))
        al.addWidget(label('Qualificação isolada de capacidades, seleção por hardware/política, fallback automático e rollback técnico.','sub',True))
        al.addWidget(button('Abrir Discovery Lab',self.open_ecosystem_lab))
        adv_card.setVisible(adv_chk.isChecked())
        def _toggle_adv(checked):
            adv_card.setVisible(bool(checked))
            voice_optional_card.setVisible(bool(checked))
            self.s.save_ux_preferences({'show_advanced_controls':bool(checked)})
        adv_chk.toggled.connect(_toggle_adv)
        self.content.addWidget(adv_chk)
        self.content.addWidget(adv_card)
        self.content.addStretch()
    def backup(self):
        p,_=QFileDialog.getSaveFileName(self,'Salvar backup',str(Path.home()/'Documents'/'Portal-SGI-backup.zip'),'Arquivo ZIP (*.zip)')
        if p:self.async_run(lambda:self.s.backup(p),lambda _:self.status.setText('Backup salvo.'),'Criando backup...')
    def restore_backup(self):
        from datetime import datetime
        archive,_=QFileDialog.getOpenFileName(self,'Escolher backup',str(Path.home()/'Documents'),'Arquivo ZIP (*.zip)')
        if not archive:return
        parent=QFileDialog.getExistingDirectory(self,'Escolher onde salvar a base restaurada',str(Path.home()/'Documents'))
        if not parent:return
        target=Path(parent)/('Portal-SGI-restaurado-'+datetime.now().strftime('%Y%m%d-%H%M%S'))
        def done(folder):
            answer=QMessageBox.question(self,'Backup restaurado',f'Base restaurada em {folder}. Abrir em outra janela?')
            if answer==QMessageBox.Yes:
                args=[] if getattr(sys,'frozen',False) else [str(Path(__file__).resolve())]
                started,_=QProcess.startDetached(sys.executable,[*args,'--data-dir',str(folder)])
                if not started:QMessageBox.warning(self,'Portal SGI','A base foi restaurada. A nova janela não pôde ser aberta.')
        self.async_run(lambda:self.s.restore_backup_copy(archive,target),done,'Restaurando backup...')
    def closeEvent(self,event):
        if self.pending or self.s.has_active_jobs():
            QMessageBox.information(self,'Trabalho em andamento','Aguarde o término do processamento antes de fechar.');event.ignore();return
        event.accept()

def main():
    from native_ux_polish import apply_ux_theme, first_run_onboarding_dialog
    parser=argparse.ArgumentParser();parser.add_argument('--data-dir',type=Path,default=Path(os.environ.get('PORTAL_SGI_DATA',str(Path.home()/'.portal_sgi'))));parser.add_argument('--smoke',type=Path);args=parser.parse_args()
    app=QApplication(sys.argv[:1]);app.setStyle('Fusion');app.setStyleSheet(STYLE);app.setFont(QFont('Segoe UI',10))
    with instance_lock(args.data_dir) as locked:
        if not locked:QMessageBox.information(None,'Portal SGI','O Portal já está aberto.');return 1
        service=Service(args.data_dir)
        service.prepare_upgrade()
        win=Window(service)
        prefs=apply_ux_theme(win)
        win.show()
        if args.smoke:
            def finish():
                if win.pending:QTimer.singleShot(200,finish);return
                app.processEvents()
                win.grab().save(str(args.smoke));app.quit()
            # Windows/Qt pode demorar a concluir o primeiro paint.
            QTimer.singleShot(2200,finish)
        elif not prefs.get('first_run_completed') and not service.companies():
            QTimer.singleShot(250, lambda: first_run_onboarding_dialog(win).exec())
        try:return app.exec()
        finally:service.close()
if __name__=='__main__':raise SystemExit(main())
