"""N3 sintético: executar uma solicitação real a partir da janela Windows.

Nenhuma credencial, documento pessoal ou API de nuvem utilizada. Verifica
o caminho GUI -> Service -> Job -> Export ZIP, não valida conteúdo ISO.
"""
from __future__ import annotations
import argparse
import json
import time
from pathlib import Path
from zipfile import ZipFile
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QApplication, QListWidget
from native_main import Window, STYLE
from native_ux_polish import apply_ux_theme
from sgi.native_service import Service
from sgi.goals import ExecutionProfile

parser=argparse.ArgumentParser()
parser.add_argument('--base',type=Path,required=True)
parser.add_argument('--out',type=Path,required=True)
parser.add_argument('--area',choices=['qualidade','seguranca','dados','treinamento'],default='qualidade')
args=parser.parse_args()
args.base.mkdir(parents=True,exist_ok=True)
args.out.mkdir(parents=True,exist_ok=True)
app=QApplication([])
app.setStyle('Fusion');app.setStyleSheet(STYLE)
svc=Service(args.base)
svc.discover_ai=lambda: []
cid=svc.add_company(
    'Organização Sintética QA Interface',
    sector='Montagem industrial',
    description='Montagem de conjuntos mecânicos, banco de testes, riscos de máquina e checklist de qualidade',
    cnae_principal='2829-1/99',
)
pop=args.base/'POP-QA.md'
pop.write_text(
    '# Procedimento de montagem de peças\n'
    'Verifique a proteção da prensa hidráulica e o checklist antes da montagem.\n'
    'Registre lote, inspeção dimensional, não conformidade e eventual retrabalho.\n'
    'Riscos: máquina em movimento, ruído, peças pesadas e falha na calibração.\n'
    'Cada lote deve ser segregado se falhar no teste dimensional.\n',
    encoding='utf-8',
)
did=svc.import_file(cid,pop,execution_profile=ExecutionProfile.SYMBOLIC)
win=Window(svc);apply_ux_theme(win);win.reload_companies(cid);win.show()
win.work(args.area)
idx=win.execution_profile.findData(ExecutionProfile.SYMBOLIC.value)
if idx<0: raise RuntimeError('Modo simbólico ausente da interface')
win.execution_profile.setCurrentIndex(idx)
win.research.setChecked(False)
prompts={
    'qualidade': 'Analise o procedimento de montagem, identifique processos e riscos, estruture uma matriz de melhoria 5W2H e um relatório revisável com evidências.',
    'seguranca': 'Analise a atividade de montagem de máquinas e apresente um diagnóstico das NRs candidatas, riscos ocupacionais identificados, controles e plano de prevenção, com lacunas explícitas.',
    'dados': 'Analise o procedimento, organize o acervo, produza um formulário de verificação e um relatório de indicadores e dados com plano de acompanhamento.',
    'treinamento': 'Crie um treinamento de duas horas sobre segurança na montagem e inspeção de qualidade de equipamentos, com plano de aula, apostila, exercícios, avaliação, gabarito e slides editáveis.',
}
win.prompt.setPlainText(prompts[args.area])
if win.doclist.count()<1:raise RuntimeError('Documento importado não visível na UI')
win.doclist.item(0).setCheckState(Qt.Checked)
result={'area':args.area,'company':cid,'document':did,'job':None,'job_status':None,'export_zip':None,'entries':[],'errors':[]}
started=time.monotonic()

def finish():
    report=args.out/'gui-job-report.json'
    report.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False),flush=True)
    win.timer.stop()
    svc.close()
    app.quit()

def poll():
    if time.monotonic()-started>75:
        result['errors'].append('Tempo limite para conclusão do trabalho via GUI')
        finish();return
    jobs=svc.jobs(cid)
    if jobs:
        j=jobs[-1]
        result['job']=j['id'];result['job_status']=j['status']
        if j['status'] in ('aguardando revisão','pausado','cancelado'):
            app.processEvents()
            shot=args.out/'gui-trabalho-real.png'
            win.grab().save(str(shot))
            result['screenshot']=shot.name
            if j['status']=='aguardando revisão':
                zip_path=args.out/'trabalho-projeto-qa.zip'
                try:
                    svc.export(cid,j['id'],zip_path)
                    with ZipFile(zip_path,'r') as z:
                        corrupt=z.testzip()
                        if corrupt:raise RuntimeError('ZIP corrompido: '+corrupt)
                        result['entries']=[e for e in z.namelist() if not e.endswith('/')]
                        if not result['entries']:raise RuntimeError('ZIP sem entregáveis')
                    result['export_zip']=zip_path.name
                    result['zip_bytes']=zip_path.stat().st_size
                except Exception as e:result['errors'].append(str(e))
            else:result['errors'].append('Estado não finalizado: '+j['status'])
            finish();return
    QTimer.singleShot(300,poll)

QTimer.singleShot(500,lambda:win.submit_button.click())
QTimer.singleShot(800,poll)
app.exec()
raise SystemExit(bool(result['errors']))
