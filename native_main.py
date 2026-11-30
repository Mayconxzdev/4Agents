"""Portal SGI — real Qt Widgets desktop, without browser, network listener or login."""
from __future__ import annotations
import argparse, os, sys, json, traceback
from pathlib import Path
from desktop_main import instance_lock
from sgi.native_service import Service
from sgi.company_lookup import search,lookup
from sgi.consultation import TOOLS
from PySide6.QtCore import Qt, QObject, Signal, QRunnable, QThreadPool, QTimer
from PySide6.QtGui import QFont, QDesktopServices, QColor, QPainter, QPen, QBrush
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QSizePolicy,QVBoxLayout,QHBoxLayout,QGridLayout,QFrame,QLabel,QPushButton,QLineEdit,QPlainTextEdit,QComboBox,QListWidget,QListWidgetItem,QCheckBox,QFileDialog,QDialog,QDialogButtonBox,QFormLayout,QMessageBox,QScrollArea,QStackedWidget,QProgressBar,QTableWidget,QTableWidgetItem,QHeaderView,QSplitter,QSpinBox,QInputDialog)

STYLE="""
* {font-family:'Segoe UI'; font-size:13px; color:#25394a;}
QMainWindow,QWidget#canvas {background:#f3f6f8;}
QFrame#side {background:#132c3b; border:0;}
QFrame#side QLabel {color:#e7f2f4;}
QPushButton {background:white;border:1px solid #d7e1e5;border-radius:7px;padding:9px 14px;min-height:20px;text-align:center;}
QPushButton:hover {background:#e7f1f1;border-color:#91b9b8;}
QPushButton:disabled {color:#97a4aa;background:#eef1f2;}
QPushButton#primary {background:#006f72;color:white;border:1px solid #006f72;font-weight:600;}
QPushButton#primary:hover {background:#005b5d;}
QPushButton#nav {background:transparent;color:#d4e5e9;border:0;text-align:left;padding:12px 15px;}
QPushButton#nav:hover,QPushButton#nav:checked {background:#254657;color:white;}
QLabel#brand {font-size:23px;font-weight:700;color:white;}
QLabel#eyebrow {font-size:11px;font-weight:700;color:#087779;}
QLabel#heading {font-size:28px;font-weight:650;color:#142e40;}
QLabel#sub {color:#607685;font-size:13px;}
QLabel#cardtitle {font-size:17px;font-weight:650;color:#183a49;}
QLabel#number {font-size:22px;font-weight:700;color:#006f72;}
QLabel#tilebadge {background:#e0f0ef;color:#006f72;border-radius:8px;font-size:16px;font-weight:700;padding:8px;}
QFrame#hero {background:#e1efef;border:1px solid #c6dedf;border-radius:12px;}
QPushButton#nav[active="true"] {background:#285063;border-left:3px solid #79cebf;color:white;font-weight:600;}
QScrollBar:vertical {background:#edf2f4;width:9px;margin:0;}
QScrollBar::handle:vertical {background:#bacbd1;border-radius:4px;min-height:28px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QFrame#card {background:white;border:1px solid #dce5e9;border-radius:12px;}
QLineEdit,QPlainTextEdit,QComboBox,QSpinBox {background:white;border:1px solid #cad8de;border-radius:6px;padding:8px;selection-background-color:#0a7a7c;}
QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus {border:2px solid #007c7e;}
QListWidget,QTableWidget {background:white;border:1px solid #dce5e9;border-radius:7px;alternate-background-color:#f6f8f9;}
QListWidget::item {padding:7px;}
QListWidget::item:selected,QTableWidget::item:selected {background:#d6eeee;color:#133c48;}
QHeaderView::section {background:#e8eff2;padding:7px;border:0;font-weight:600;}
QProgressBar {border:0;background:#e3ecee;border-radius:5px;text-align:center;min-height:14px;}
QProgressBar::chunk {background:#007b7d;border-radius:5px;}
QScrollArea {border:0;background:transparent;}
QCheckBox {spacing:7px;}
"""
OBJECTIVES={
'qualidade':('01','Qualidade e ISO','Diagnóstico, processos, auditorias e procedimentos.','Analise os documentos e prepare um diagnóstico, mapa de processos e plano de auditoria.'),
'seguranca':('02','Segurança e NRs','Investigue atividades, riscos e referências normativas.','Investigue as NRs pertinentes, documentos candidatos e lacunas de informação.'),
'dados':('03','Documentos e indicadores','Organize evidências, formulários e dados de planilhas.','Organize os documentos, indicadores e registros relevantes para a empresa.'),
'treinamento':('04','Cursos e treinamentos','Apostila, slides, avaliação, gabarito e divulgação.','Prepare um treinamento de 1 hora, com exemplos, exercícios, apostila e apresentação.')}
def label(text,kind=None,wrap=False):
    w=QLabel(text);w.setTextFormat(Qt.PlainText)
    if kind:w.setObjectName(kind)
    w.setWordWrap(wrap);return w
def button(text,callback=None,primary=False):
    b=QPushButton(text)
    if primary:b.setObjectName('primary')
    if callback:b.clicked.connect(callback)
    return b
def card():
    w=QFrame();w.setObjectName('card');l=QVBoxLayout(w);l.setContentsMargins(18,16,18,16);l.setSpacing(10);return w,l
def clear(layout):
    while layout.count():
        item=layout.takeAt(0)
        if item.widget():item.widget().deleteLater()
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
        super().__init__();self.s=service;self.pool=QThreadPool(self);self.pool.setMaxThreadCount(2);self.pending=[];self.cid=None;self.objective='qualidade';self.ai_models=[];self.metric_config={};self.current_job=None
        self.setWindowTitle('Portal SGI | Estúdio de consultoria');self.resize(1160,760);self.setMinimumSize(890,620)
        root=QWidget();root.setObjectName('canvas');self.setCentralWidget(root);outer=QHBoxLayout(root);outer.setContentsMargins(0,0,0,0);outer.setSpacing(0)
        side=QFrame();side.setObjectName('side');side.setFixedWidth(210);sl=QVBoxLayout(side);sl.setContentsMargins(14,25,14,20);sl.setSpacing(10)
        sl.addWidget(label('PORTAL SGI','brand'));sl.addWidget(label('Estúdio de consultoria',wrap=True));sl.addSpacing(22)
        self.nav=[]
        for title,func in [('Visão geral',self.home),('Empresas',self.companies),('Novo trabalho',self.work),('Histórico de trabalhos',self.history),('Revisão e acervo',self.review_page),('Configurações',self.settings)]:
            b=button(title,func);b.setObjectName('nav');sl.addWidget(b);self.nav.append(b)
        sl.addStretch();sl.addWidget(label('●  Ambiente local'));sl.addWidget(label('Dados neste computador',wrap=True));outer.addWidget(side)
        body=QWidget();bl=QVBoxLayout(body);bl.setContentsMargins(30,23,30,18);bl.setSpacing(15)
        top=QHBoxLayout();top.addWidget(label('ESPAÇO DE TRABALHO','eyebrow'));top.addStretch();self.company_combo=QComboBox();self.company_combo.setMinimumWidth(250);self.company_combo.currentIndexChanged.connect(self.company_changed);top.addWidget(self.company_combo);top.addWidget(button('+ Empresa',self.add_company,True));bl.addLayout(top)
        self.scroll=QScrollArea();self.scroll.setWidgetResizable(True);self.page=QWidget();self.page.setObjectName('canvas');self.content=QVBoxLayout(self.page);self.content.setContentsMargins(1,2,8,8);self.content.setSpacing(14);self.scroll.setWidget(self.page);bl.addWidget(self.scroll,1)
        self.status=label('Pronto. Seus dados ficam neste computador.','sub');bl.addWidget(self.status);outer.addWidget(body,1)
        self.reload_companies();self.home();self.async_run(self.s.discover_ai,self.ai_ready,'Verificando IA local...')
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
        self.ai_models=models;self.status.setText('IA local disponível: '+', '.join(models) if models else 'IA não detectada. Leitura, NRs e cálculos disponíveis.')
    def page_start(self,title,subtitle):
        self.current_job=None;self.scroll.verticalScrollBar().setValue(0);clear(self.content)
        active={'O que vamos fazer hoje?':'Visão geral','Empresas':'Empresas','Novo trabalho':'Novo trabalho','Trabalhos realizados':'Histórico de trabalhos','Seu trabalho':'Histórico de trabalhos','Configurações':'Configurações','Revisão e acervo':'Revisão e acervo'}.get(title,'')
        for b in self.nav:
            b.setProperty('active',b.text()==active);b.style().unpolish(b);b.style().polish(b)
        self.content.addWidget(label(title,'heading'));self.content.addWidget(label(subtitle,'sub',True))
    def reload_companies(self,selected=None):
        self.company_combo.blockSignals(True);self.company_combo.clear();self.company_combo.addItem('Selecione uma empresa',None)
        for c in self.s.companies():self.company_combo.addItem(c['name'],c['id'])
        idx=self.company_combo.findData(selected if selected is not None else self.cid)
        self.company_combo.setCurrentIndex(idx if idx>0 else (1 if self.company_combo.count()>1 else 0));self.cid=self.company_combo.currentData();self.company_combo.blockSignals(False)
    def company_changed(self):self.cid=self.company_combo.currentData();self.home()
    def home(self):
        self.page_start('O que vamos fazer hoje?','Escolha uma empresa e o trabalho desejado. A complexidade fica por conta do Portal.')
        hero,hl=card();hero.setObjectName('hero');hero_row=QHBoxLayout();textcol=QVBoxLayout()
        current=next((c for c in self.s.companies() if c['id']==self.cid),None)
        textcol.addWidget(label(current['name'] if current else 'Seu primeiro atendimento','cardtitle',True))
        textcol.addWidget(label((current['sector'] or 'Atividade a confirmar') if current else 'Pesquise pelo nome ou CNPJ e comece.', 'sub',True))
        hero_row.addLayout(textcol,1);hero_row.addWidget(button('Trocar empresa' if current else 'Cadastrar empresa',self.companies if current else self.add_company,True));hl.addLayout(hero_row)
        self.content.addWidget(hero)
        grid=QGridLayout();grid.setSpacing(12)
        accents=['#007777','#1b6796','#7a5b9c','#976a26']
        for i,(key,(num,title,desc,prompt)) in enumerate(OBJECTIVES.items()):
            w,l=card();head=QHBoxLayout();badge=label(num,'tilebadge');badge.setAlignment(Qt.AlignCenter);badge.setFixedSize(46,42);badge.setStyleSheet('background:#e6eff1;color:'+accents[i]+';border-radius:8px;font-weight:700;font-size:16px;');head.addWidget(badge);head.addWidget(label(title,'cardtitle',True),1);l.addLayout(head)
            l.addWidget(label(desc,'sub',True));actions=QHBoxLayout();actions.addStretch();actions.addWidget(button('Começar  →',lambda checked=False,k=key:self.work(k)));l.addLayout(actions)
            grid.addWidget(w,i//2,i%2)
        self.content.addLayout(grid)
        w,l=card();l.addWidget(label('Atividade recente','cardtitle'))
        for j in self.s.jobs(self.cid)[:4]:
            l.addWidget(button(f"#{j['id']} · {j['request'][:65]} · {j['status']}",lambda checked=False,j=j:self.job(j['company_id'],j['id'])))
        if not self.s.jobs(self.cid):l.addWidget(label('Seus trabalhos aparecerão aqui.','sub'))
        self.content.addWidget(w);self.content.addStretch()
    def companies(self):
        self.page_start('Empresas','Gerencie os atendimentos cadastrados ou procure uma nova empresa.')
        self.content.addWidget(button('Pesquisar e cadastrar empresa',self.add_company,True))
        for c in self.s.companies():
            w,l=card();l.addWidget(label(c['name'],'cardtitle'));l.addWidget(label(' · '.join(x for x in (c['cnpj'],c['sector']) if x),'sub',True))
            l.addWidget(button('Selecionar empresa',lambda checked=False,c=c:(self.reload_companies(c['id']),self.home())));self.content.addWidget(w)
        self.content.addStretch()
    def add_company(self):
        d=QDialog(self);d.setWindowTitle('Nova empresa');d.resize(720,600);lay=QVBoxLayout(d);lay.setSpacing(10)
        lay.addWidget(label('Encontre uma empresa','heading'));lay.addWidget(label('A pesquisa envia somente o nome ou CNPJ a provedores de dados cadastrais públicos. Confirme a filial antes de salvar.','sub',True))
        row=QHBoxLayout();query=QLineEdit();query.setPlaceholderText('Nome empresarial ou CNPJ');row.addWidget(query,1);go=button('Pesquisar',primary=True);row.addWidget(go);lay.addLayout(row)
        results=QListWidget();results.setMaximumHeight(140);lay.addWidget(results);notice=label('Ou preencha manualmente abaixo.','sub',True);lay.addWidget(notice)
        form=QFormLayout();name=QLineEdit();cnpj=QLineEdit();sector=QLineEdit();people=QSpinBox();people.setRange(-1,10000000);people.setSpecialValueText('Não informado');people.setValue(-1);desc=QPlainTextEdit();desc.setMaximumHeight(95)
        for k,v in [('Razão social',name),('CNPJ',cnpj),('Atividade',sector),('Trabalhadores',people),('Contexto e fonte',desc)]:form.addRow(k,v)
        lay.addLayout(form)
        def apply(x):
            name.setText(x['name']);cnpj.setText(x['cnpj']);sector.setText(x.get('sector',''))
            desc.setPlainText('CNAE: '+x.get('cnae','')+' | '+x.get('city','')+' / '+x.get('uf','')+' | Situação: '+x.get('status','')+'\nAtividades secundárias: '+ '; '.join(x.get('secondary',[]))+'\nFonte: '+x.get('source','')+' | Consulta: '+x.get('retrieved_at','')+'\nConfirmar atividades reais e número de trabalhadores.')
            notice.setText('Dados encontrados. Confira e salve.')
        def found(xs):
            go.setEnabled(True);results.clear();notice.setText('Selecione o estabelecimento correto.' if xs else 'Nenhum resultado; tente outro nome ou CNPJ.')
            for x in xs:
                item=QListWidgetItem(f"{x['name']} | {x['cnpj']} | {x.get('city','')}/{x.get('uf','')}");item.setData(Qt.UserRole,x);results.addItem(item)
            if len(xs)==1 and xs[0].get('source'):apply(xs[0])
        def fetch():
            go.setEnabled(False);notice.setText('Pesquisando...');term=query.text().strip();self.async_run(lambda:search(term),found,'Pesquisando empresas...',lambda e:(go.setEnabled(True),notice.setText(e)))
        def select_result(item):
            x=item.data(Qt.UserRole);notice.setText('Obtendo dados cadastrais...');self.async_run(lambda:lookup(x['cnpj']),apply,'Consultando cadastro...',notice.setText)
        go.clicked.connect(fetch);query.returnPressed.connect(fetch);results.itemClicked.connect(select_result)
        bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.button(QDialogButtonBox.Save).setText('Salvar empresa');bb.button(QDialogButtonBox.Cancel).setText('Cancelar');lay.addWidget(bb)
        def save():
            try:
                cid=self.s.add_company(name.text(),cnpj.text(),sector.text(),desc.toPlainText(),None if people.value()<0 else people.value());d.accept();self.reload_companies(cid);self.home()
            except Exception as e:notice.setText(str(e))
        bb.accepted.connect(save);bb.rejected.connect(d.reject);d.exec()
    def work(self,objective=None):
        if isinstance(objective,bool) or objective not in OBJECTIVES:objective=self.objective
        if not self.cid:self.add_company();return
        self.objective=objective;cid=self.cid;self.metric_config={}
        self.page_start('Novo trabalho','Selecione o objetivo, descreva o resultado e adicione os materiais. O Portal organiza e executa as etapas.')
        w,l=card();self.obj=QComboBox()
        for k,(_,title,_,_) in OBJECTIVES.items():self.obj.addItem(title,k)
        self.obj.setCurrentIndex(self.obj.findData(objective));self.obj.currentIndexChanged.connect(lambda:self.work(self.obj.currentData()));l.addWidget(self.obj)
        l.addWidget(label('O que você precisa receber?','cardtitle'));self.prompt=QPlainTextEdit();self.prompt.setPlaceholderText(OBJECTIVES[objective][3]);self.prompt.setPlainText(OBJECTIVES[objective][3]);self.prompt.setMinimumHeight(95);self.prompt.setMaximumHeight(150);l.addWidget(self.prompt);self.content.addWidget(w)
        w,l=card();r=QHBoxLayout();r.addWidget(label('Materiais e evidências','cardtitle'));r.addStretch();r.addWidget(button('+ Adicionar arquivos',self.import_files));l.addLayout(r);self.doclist=QListWidget();self.doclist.setMinimumHeight(95);self.doclist.setMaximumHeight(175);l.addWidget(self.doclist);self.load_docs();l.addWidget(label('Os documentos selecionados são usados apenas neste trabalho. OCR é aplicado localmente quando necessário.','sub',True));self.content.addWidget(w)
        w,l=card();l.addWidget(label('Configuração do trabalho','cardtitle'));self.use_ai=QCheckBox('Autorizar IA local a ler os materiais e redigir rascunhos');self.use_ai.setChecked(False);l.addWidget(self.use_ai)
        self.research=QCheckBox('Consultar catálogo público oficial do Ministério do Trabalho');self.research.setChecked(False);l.addWidget(self.research)
        self.website=QLineEdit();self.website.setPlaceholderText('https://site-da-empresa.com.br/ (opcional)')
        l.addWidget(label('Site institucional para pesquisa pública','sub'));l.addWidget(self.website)
        self.auto_plan=QCheckBox('Planejar automaticamente todas as etapas pertinentes');self.auto_plan.setChecked(True);l.addWidget(self.auto_plan)
        self.cloud=QCheckBox('Autorizar nuvem para este pedido e contexto público (pode ter custo)');self.cloud.setChecked(False);l.addWidget(self.cloud)
        self.facts={}
        if objective=='seguranca':l.addWidget(button('Informar atividades e condições conhecidas',self.facts_dialog))
        self.procedure=QCheckBox('Incluir procedimento personalizado (IA e documentos)');self.form=QCheckBox('Criar formulário preenchível (IA)')
        if objective in ('qualidade','dados'):l.addWidget(self.procedure)
        if objective=='dados':
            l.addWidget(self.form);self.metric_label=label('Nenhum indicador configurado.','sub',True);l.addWidget(self.metric_label);l.addWidget(button('Calcular indicador de uma planilha',self.metric_dialog))
        if objective=='treinamento':l.addWidget(label('O curso requer IA local e ao menos um material autorizado.','sub',True))
        l.addWidget(label('Resultados normativos e materiais técnicos são rascunhos para revisão do consultor.','sub',True));self.content.addWidget(w)
        self.submit_button=button('Executar trabalho',self.submit,True);self.content.addWidget(self.submit_button);self.content.addStretch()
    def load_docs(self,selected=None):
        old=set(selected or [])
        self.doclist.clear()
        for d in self.s.docs(self.cid):
            item=QListWidgetItem(f"{d['title']}  ·  {d['status']}");item.setData(Qt.UserRole,d['id']);item.setFlags(item.flags()|Qt.ItemIsUserCheckable);item.setCheckState(Qt.Checked if d['id'] in old else Qt.Unchecked);self.doclist.addItem(item)
    def selected_docs(self):return [self.doclist.item(i).data(Qt.UserRole) for i in range(self.doclist.count()) if self.doclist.item(i).checkState()==Qt.Checked]
    def import_files(self):
        files,_=QFileDialog.getOpenFileNames(self,'Adicionar documentos','','Documentos (*.pdf *.docx *.txt *.md *.csv *.xlsx *.png *.jpg *.jpeg)')
        if not files:return
        cid=self.cid;target=self.doclist;prev=self.selected_docs()
        def run():
            ids=[];errors=[]
            for p in files:
                try:ids.append(self.s.import_file(cid,p))
                except Exception as e:errors.append(Path(p).name+': '+str(e))
            return ids,errors
        def done(result):
            if self.cid==cid and getattr(self,'doclist',None) is target:
                try:self.load_docs(prev+result[0])
                except RuntimeError:pass
            self.status.setText(f'{len(result[0])} arquivo(s) importado(s).')
            if result[1]:QMessageBox.warning(self,'Arquivos não importados','\n'.join(result[1]))
        self.async_run(run,done,'Indexando arquivos e aplicando OCR...')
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
        docs=[x for x in self.s.docs(self.cid) if Path(x['filename']).suffix.lower() in ('.csv','.xlsx')]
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
            cid=self.cid;did=doc.currentData();tab=sheet.currentText();self.async_run(lambda:self.s.sheet_profile(cid,did,tab),profile_done,'Identificando colunas...',note.setText)
        doc.currentIndexChanged.connect(lambda:(sheet.clear(),load()));sheet.currentIndexChanged.connect(load);load()
        bb=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);l.addRow(bb)
        def accept():
            if not date.currentText() or not name.text():return
            self.metric_config={'document_id':doc.currentData(),'name':name.text(),'sheet':sheet.currentText(),'period_col':date.currentText(),'value_col':value.currentText(),'denominator_col':den.currentText(),'operation':op.currentText(),'unit':'unidade'}
            self.metric_label.setText(name.text()+' · '+op.currentText()+' · '+value.currentText());d.accept()
        bb.accepted.connect(accept);bb.rejected.connect(d.reject);d.exec()
    def submit(self):
        cid=self.cid;obj=self.objective;prompt=self.prompt.toPlainText();ids=self.selected_docs();ai=self.use_ai.isChecked();metric=dict(self.metric_config);form=obj=='dados' and self.form.isChecked();proc=obj in ('qualidade','dados') and self.procedure.isChecked();research=self.research.isChecked();facts=dict(self.facts);website=self.website.text().strip();auto=self.auto_plan.isChecked();cloud=self.cloud.isChecked()
        if (form or proc or obj=='treinamento') and not ai:QMessageBox.warning(self,'Portal SGI','Autorize a IA local para gerar este material.');return
        self.submit_button.setEnabled(False)
        submit_button=self.submit_button
        def fail(msg):
            try:submit_button.setEnabled(True)
            except RuntimeError:pass
            QMessageBox.warning(self,'Portal SGI',msg)
        self.async_run(lambda:self.s.create_job(cid,obj,prompt,ids,ai,metric,form,proc,research,facts=facts,website=website,auto=auto,cloud=cloud),lambda jid:self.job(cid,jid),'Preparando trabalho...',fail)
    def history(self):
        self.page_start('Trabalhos realizados','Acompanhe a execução, retome trabalhos pausados e baixe resultados.')
        for j in self.s.jobs(self.cid):
            w,l=card();l.addWidget(label(f"#{j['id']} · {j['status']}",'cardtitle'));l.addWidget(label(j['request'][:200],'sub',True));l.addWidget(button('Abrir trabalho',lambda checked=False,j=j:self.job(j['company_id'],j['id'])));self.content.addWidget(w)
        self.content.addStretch()
    def job(self,cid,jid):
        self.page_start('Seu trabalho','O Portal salva cada etapa. Você pode acompanhar e baixar os materiais produzidos.')
        self.current_job=(cid,jid);w,l=card();self.jobtitle=label('','cardtitle',True);self.jobstate=label('','sub',True);self.progress=QProgressBar();self.steps=QListWidget();self.steps.setMaximumHeight(150);self.error=label('','sub',True)
        for v in (self.jobtitle,self.jobstate,self.progress,self.steps,self.error):l.addWidget(v)
        row=QHBoxLayout();self.resume_btn=button('Retomar',lambda:self.async_run(lambda:self.s.resume(cid,jid),lambda _:self.refresh_job(),'Retomando...'));self.export_btn=button('Baixar materiais (ZIP)',lambda:self.export_job(cid,jid),True);row.addWidget(self.resume_btn);row.addWidget(button('Incorporar curso/formulário',lambda:self.incorporate_dialog(cid,jid)));row.addWidget(self.export_btn);l.addLayout(row);self.content.addWidget(w)
        w,l=card();l.addWidget(label('Resultados para revisão','cardtitle'));self.results=QPlainTextEdit();self.results.setReadOnly(True);self.results.setMinimumHeight(260);l.addWidget(self.results);self.content.addWidget(w);self.content.addStretch();self.last_render=None;self.refresh_job()
    def refresh_job(self):
        if not self.current_job:return
        cid,jid=self.current_job;j=next((j for j in self.s.jobs(cid) if j['id']==jid),None)
        if not j:return
        marker=(j['status'],j['cursor'],j['error'])
        if marker==self.last_render:return
        self.last_render=marker;self.jobtitle.setText(j['request']);self.jobstate.setText(j['status'].capitalize()+f" · {j['cursor']} de {len(j['steps'])} etapas");self.progress.setRange(0,len(j['steps']));self.progress.setValue(j['cursor']);self.steps.clear()
        for i,t in enumerate(j['steps']):self.steps.addItem(('✓  ' if i<j['cursor'] else '○  ')+TOOLS.get(t,t))
        self.error.setText('\n'.join([j['error']]+j.get('planning_notes',[])).strip());self.resume_btn.setEnabled(j['status'] in ('pausado','aguardando aprovação','em andamento'));self.export_btn.setEnabled(bool(j['results']))
        self.results.setPlainText('\n\n'.join(r['label']+'\n'+readable(r['data'])[:20000]+('\nALERTAS: '+ '; '.join(r['quality_warnings']) if r.get('quality_warnings') else '') for r in j['results']) or 'Aguardando resultados...')
    def export_job(self,cid,jid):
        path,_=QFileDialog.getSaveFileName(self,'Salvar materiais',str(Path.home()/'Documents'/f'Trabalho-SGI-{jid}.zip'),'Arquivo ZIP (*.zip)')
        if path:self.async_run(lambda:self.s.export(cid,jid,path),lambda _:self.status.setText('Materiais salvos em '+path),'Gerando arquivos...')
    def review_page(self):
        from native_review_ui import review_page
        review_page(self)
    def incorporate_dialog(self,cid,jid):
        from native_review_ui import incorporate_dialog
        incorporate_dialog(self,cid,jid)
    def cloud_dialog(self):
        from native_review_ui import cloud_dialog
        cloud_dialog(self)
    def model_install_dialog(self):
        from native_review_ui import model_install_dialog
        model_install_dialog(self)
    def settings(self):
        self.page_start('Configurações','O Portal funciona no perfil Windows atual, sem senha e sem servidor web.')
        w,l=card();l.addWidget(label('Inteligência local','cardtitle'));l.addWidget(label(', '.join(self.ai_models) or 'Nenhum modelo detectado','sub',True));l.addWidget(button('Detectar IA instalada',lambda:self.async_run(self.s.discover_ai,lambda x:(self.ai_ready(x),self.settings()),'Detectando IA...')));l.addWidget(label('Instale o Ollama e um modelo compatível caso necessário. Nenhum documento é enviado automaticamente para serviços externos.','sub',True));l.addWidget(button('Configurar ou baixar modelo local',self.model_install_dialog));l.addWidget(button('Configurar provedor em nuvem (opcional)',self.cloud_dialog));self.content.addWidget(w)
        w,l=card();l.addWidget(label('Seus dados','cardtitle'));l.addWidget(label(str(self.s.folder),'sub',True));l.addWidget(button('Abrir pasta de dados',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.s.folder)))));l.addWidget(button('Criar backup',self.backup));self.content.addWidget(w);self.content.addStretch()
    def backup(self):
        p,_=QFileDialog.getSaveFileName(self,'Salvar backup',str(Path.home()/'Documents'/'Portal-SGI-backup.zip'),'Arquivo ZIP (*.zip)')
        if p:self.async_run(lambda:self.s.backup(p),lambda _:self.status.setText('Backup salvo.'),'Criando backup...')
    def closeEvent(self,event):
        if self.pending or any(j['status'] in ('na fila','executando') for j in self.s.jobs()):
            QMessageBox.information(self,'Trabalho em andamento','Aguarde o término do processamento antes de fechar.');event.ignore();return
        event.accept()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--data-dir',type=Path,default=Path(os.environ.get('PORTAL_SGI_DATA',str(Path.home()/'.portal_sgi'))));parser.add_argument('--smoke',type=Path);args=parser.parse_args()
    app=QApplication(sys.argv[:1]);app.setStyle('Fusion');app.setStyleSheet(STYLE);app.setFont(QFont('Segoe UI',10))
    with instance_lock(args.data_dir) as locked:
        if not locked:QMessageBox.information(None,'Portal SGI','O Portal já está aberto.');return 1
        service=Service(args.data_dir);win=Window(service);win.show()
        if args.smoke:
            def finish():
                if win.pending:QTimer.singleShot(200,finish);return
                win.grab().save(str(args.smoke));app.quit()
            QTimer.singleShot(1000,finish)
        try:return app.exec()
        finally:service.close()
if __name__=='__main__':raise SystemExit(main())
