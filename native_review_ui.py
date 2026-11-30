"""Native dialogs for consultant review, criteria, forms and model setup."""
from PySide6.QtWidgets import (QDialog,QDialogButtonBox,QVBoxLayout,QHBoxLayout,QFormLayout,QLineEdit,QPlainTextEdit,QComboBox,QCheckBox,QLabel,QMessageBox,QInputDialog,QScrollArea,QWidget)
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from sgi import native_review as review
from sgi.adaptive_ai import recommendation,ram_gib,configure_cloud,install_model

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
    candidates=[(i,r) for i,r in enumerate(j['results']) if r['tool'] in ('curso','formulario') and r['review_state']=='aguardando revisão']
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
    d,f,b=dialog(win,'Provedor externo autorizado');base=QComboBox()
    for title,url in [('Gemini','https://generativelanguage.googleapis.com/v1beta/openai'),('Groq','https://api.groq.com/openai/v1'),('OpenAI','https://api.openai.com/v1'),('OpenRouter','https://openrouter.ai/api/v1')]:base.addItem(title,url)
    model=QLineEdit();secret=QLineEdit();secret.setEchoMode(QLineEdit.Password)
    f.addRow('Provedor',base);f.addRow('Identificador do modelo',model);f.addRow('Chave própria',secret)
    info=QLabel('Chave guardada no cofre do Windows. A nuvem só é usada quando autorizada por trabalho e não recebe arquivos privados. Tarifas e retenção dependem do provedor.');info.setWordWrap(True);f.addRow(info)
    b.accepted.connect(lambda:perform(win,d,lambda:configure_cloud(win.s.folder,base.currentData(),model.text(),secret.text()),win.settings));d.exec()

def model_install_dialog(win):
    model=recommendation();memory=ram_gib()
    choices=['qwen3:1.7b','qwen3:4b','qwen3:8b']
    selected,ok=QInputDialog.getItem(win,'Modelo local',f'RAM detectada: {memory:.1f} GiB. Sugestão conservadora: {model}. Download de vários GB.',choices,choices.index(model),False)
    if not ok:return
    if QMessageBox.question(win,'Confirmar download','Baixar '+selected+' pelo Ollama instalado?')!=QMessageBox.Yes:return
    def fail(msg):
        if QMessageBox.question(win,'Instalação','Não foi possível baixar. Abrir o site oficial do Ollama?\n'+msg)==QMessageBox.Yes:QDesktopServices.openUrl(QUrl('https://ollama.com/download/windows'))
    win.async_run(lambda:install_model(selected),lambda _:win.async_run(win.s.discover_ai,lambda x:(win.ai_ready(x),win.settings()),'Detectando IA...'),'Baixando modelo autorizado...',fail)
