"""Qt acceptance using actual widgets, synthetic companies, real local model optional."""
import argparse,os,sys,tempfile,time,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from native_main import Window,STYLE
from sgi.native_service import Service
from PySide6.QtWidgets import QApplication,QPushButton
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt

def main():
    p=argparse.ArgumentParser();p.add_argument('--live-ai',action='store_true');p.add_argument('--output',type=Path,default=ROOT/'docs'/'native_qa');args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='sgi-native-qa-') as tmp:
        root=Path(tmp);s=Service(root/'data');app=QApplication([]);app.setStyle('Fusion');app.setStyleSheet(STYLE)
        win=Window(s);win.show()
        def wait(fn,seconds=30):
            deadline=time.monotonic()+seconds
            while time.monotonic()<deadline:
                app.processEvents();QTest.qWait(100)
                if fn():return
            raise RuntimeError('Timeout')
        try:
            wait(lambda:not win.pending)
            print('AI',win.ai_models,flush=True)
            c=s.add_company('Empresa fictícia de manutenção','', 'Manutenção de máquinas','Registros de inspeções de máquinas, manutenção preventiva e revisão de procedimentos.',12)
            other=s.add_company('Empresa fictícia 2')
            win.reload_companies(c);win.home();win.grab().save(str(args.output/'01_home.png'))
            f=root/'registros.txt';f.write_text('Registro fictício autorizado. Inspeções de máquinas devem ser registradas com data, equipamento, responsável e resultado. Revisões de procedimentos identificam alterações, escopo e aprovação. Lacunas devem ser confirmadas pelo consultor.',encoding='utf-8')
            csv=root/'volume.csv';csv.write_text('Data;Volume\n01/11/2026;8\n02/11/2026;12\n',encoding='utf-8')
            # Import through the native backend with deduplication.
            did=s.import_file(c,f);assert s.import_file(c,f)==did
            sheet=s.import_file(c,csv);assert s.docs(other)==[]
            def execute(obj,request,ids,ai=False,metric=None):
                win.work(obj);win.prompt.setPlainText(request);win.load_docs(ids);win.use_ai.setChecked(ai)
                if metric:win.metric_config=metric
                b=win.submit_button
                app.processEvents();win.scroll.ensureWidgetVisible(b);app.processEvents()
                QTest.mouseClick(b,Qt.LeftButton)
                wait(lambda:win.current_job is not None,30)
                cid,jid=win.current_job
                wait(lambda:next(j for j in s.jobs(cid) if j['id']==jid)['status'] not in ('na fila','executando'),350 if ai else 30)
                j=next(j for j in s.jobs(cid) if j['id']==jid)
                assert j['status']=='aguardando revisão',j
                assert j['cursor']==len(j['steps'])
                path=args.output/(obj+'.zip');s.export(cid,jid,path)
                with zipfile.ZipFile(path) as z:
                    assert z.testzip() is None and 'relatorio-geral.docx' in z.namelist()
                    if obj=='treinamento':assert any(n.endswith('slides.pptx') for n in z.namelist())
                win.refresh_job();win.grab().save(str(args.output/(obj+'.png')))
                print('NATIVE OK',obj,j['steps'],flush=True)
            execute('qualidade','Preparar diagnóstico e plano de auditoria dos registros.',[did])
            execute('seguranca','Investigar segurança e riscos das máquinas.',[did])
            execute('dados','Calcular o volume mensal de produção.',[sheet],metric={'document_id':sheet,'name':'Volume','sheet':'','period_col':'Data','value_col':'Volume','denominator_col':'','operation':'soma','unit':'unidade'})
            if args.live_ai:
                assert win.ai_models,'Modelo local ausente'
                execute('treinamento','Preparar treinamento de uma hora sobre rastreabilidade de registros, dois módulos e três questões fundamentadas.',[did],True)
            else: print('CURSO LIVE PENDENTE',flush=True)
            win.settings();win.grab().save(str(args.output/'settings.png'))
            assert not any(j['company_id']==other for j in s.jobs(c))
            print('NATIVE ACCEPTANCE OK',flush=True)
        finally:
            win.hide();win.pool.waitForDone(10000);s.close()
if __name__=='__main__':main()
