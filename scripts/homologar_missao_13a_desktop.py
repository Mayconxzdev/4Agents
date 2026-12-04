"""Windows-native synthetic acceptance, with a visible window (no remote inference)."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from zipfile import ZipFile
import argparse
import json
import os
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from native_main import Window, STYLE
from native_review_ui import ai_setup_wizard
from sgi.native_service import Service
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    output=args.output.resolve()
    output.mkdir(parents=True,exist_ok=True)
    app=QApplication.instance() or QApplication([])
    if sys.platform != 'win32' or app.platformName() != 'windows':
        raise SystemExit('Requires the real Windows Qt platform, not offscreen.')
    app.setStyle('Fusion')
    app.setStyleSheet(STYLE)
    def wait(condition, seconds=40):
        deadline=monotonic()+seconds
        while monotonic()<deadline:
            app.processEvents()
            if condition():
                return
            sleep(.04)
        raise RuntimeError('Timeout in desktop acceptance')
    with TemporaryDirectory(prefix='sgi-13a-ui-') as directory:
        base=Path(directory)
        svc=Service(base/'base')
        win=Window(svc)
        win.show()
        try:
            wait(lambda:not win.pending)
            cid=svc.add_company('Oficina didática fictícia 13A')
            dataset=base/'ordens.csv'
            dataset.write_text('Período;Quantidade\n2026-11;8\n2026-11;12\n',encoding='utf-8')
            plan=ROOT/'docs'/'MODELO_PLANO_DIDATICO_SGI.txt'
            win.reload_companies(cid)
            win.work('qualidade')
            win.execution_profile.setCurrentIndex(win.execution_profile.findData('simbolico'))
            win.prompt.setPlainText('Organize uma auditoria, investigue NRs, calcule indicadores e componha um curso de 2 horas.')
            win.structured_inputs={'formulario':{'title':'Ficha didática','schema_lines':'Identificação da ordem | text | obrigatório'}}
            win.import_file_paths([dataset,plan])
            wait(lambda:len(win.selected_docs())==2)
            win.scroll.ensureWidgetVisible(win.submit_button)
            app.processEvents()
            win.grab().save(str(output/'01-pedido.png'))
            QTest.mouseClick(win.submit_button,Qt.LeftButton)
            wait(lambda:svc.jobs(cid) and svc.jobs(cid)[0]['status'] not in ('na fila','executando'))
            job=svc.jobs(cid)[0]
            assert job['status']=='aguardando revisão',job['status']
            results={r['tool']:r for r in job['results']}
            for target in ('auditoria','nrs','bi_auto','formulario','curso'):
                assert results[target]['review_state']!='pendente de insumo'
                assert not results[target]['models_used']
            assert results['bi_auto']['data']['series'][0]['measurements'][0]['value']==20
            svc.export(cid,job['id'],output/'pacote-sintetico.zip')
            with ZipFile(output/'pacote-sintetico.zip') as archive:
                assert archive.testzip() is None
                names=archive.namelist()
                for name in ('checklist-auditoria.xlsx','matriz-nrs.xlsx','formulario-preenchivel.docx','apostila.pdf'):
                    assert any(f.endswith('/'+name) for f in names),name
            win.refresh_job()
            app.processEvents()
            win.grab().save(str(output/'02-resultado.png'))
            wizard=ai_setup_wizard(win,initial_tab=1)
            wizard.show()
            app.processEvents()
            wizard.grab().save(str(output/'03-assistente.png'))
            assert wizard.synthetic_json_button.isEnabled()
            assert wizard.synthetic_ocr_button.isEnabled()
            wait(lambda:'carregando' not in wizard.modality_states.text())
            modality_states=wizard.modality_states.text()
            assert 'texto:' in modality_states.lower(),modality_states
            wizard.reject()
            report={'platform':app.platformName(),'window_visible':win.isVisible(),
                    'transport':'offline_synthetic','status':job['status'],
                    'results':list(results),'model_selection_required':False,
                    'indicator_total':20,'bundle_members':names,
                    'modality_states':modality_states,
                    'notes':'QtTest real widgets; no authenticated cloud or external UIA.'}
            (output/'relatorio.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
            print(json.dumps(report,ensure_ascii=False),flush=True)
        finally:
            win.hide()
            win.pool.waitForDone(10000)
            svc.close()

if __name__=='__main__':
    main()
