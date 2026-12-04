"""Reproducible 13B evidence: public metadata only and native Windows synthetic workflow."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, perf_counter, sleep
from zipfile import ZipFile
import argparse
import json
import sys
import hashlib

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from sgi.native_service import Service
from sgi.ecosystem_catalog import AgentSkillsAdapter, MCPRegistryAdapter
from sgi.ecosystem_metadata import shortlist, summary
from sgi.discovery_lab import DiscoveryLab

def encoded(x):
    return len(json.dumps(x,ensure_ascii=False,separators=(',',':')).encode())

def public(output):
    with TemporaryDirectory(prefix='sgi13b-public-') as d:
        svc=Service(Path(d))
        try:
            t=perf_counter()
            live=MCPRegistryAdapter().discover('json',allow_network=True,limit=10)
            live_ms=round((perf_counter()-t)*1000,2)
            assert any(c.provenance=='public_metadata' for c in live), 'No live registry results'
            t=perf_counter()
            first=svc.run_discovery_lab('json',ecosystems=['mcp_registry'],allow_network=True,compact=True)
            first_ms=round((perf_counter()-t)*1000,2)
            t=perf_counter()
            cached=svc.run_discovery_lab('json',ecosystems=['mcp_registry'],allow_network=True,compact=True)
            cached_ms=round((perf_counter()-t)*1000,2)
            assert cached['cached'] and cached['candidates']==first['candidates']
            catalog=svc.discovery_lab().discover('',allow_network=False,limit_per_ecosystem=20)
            q='integridade documental sha256'
            samples=[]
            for _ in range(100):
                t=perf_counter()
                chosen=shortlist(catalog,q,limit=5)
                samples.append((perf_counter()-t)*1000)
            assert chosen[0].id=='integrity.sha256_manifest'
            full_size=encoded([c.to_dict() for c in catalog])
            small_size=encoded([summary(c) for c in chosen])
            skill=AgentSkillsAdapter((Path.home()/'.agents'/'skills',)).discover('supply-chain',limit=20)
            report={'query':'json','remote_transport':'public metadata only','live_latency_ms':live_ms,
                    'public_candidates':[{'id':c.id,'version':c.version,'source_url':c.source_url,'metadata_sha256':c.source_sha256,
                    'provenance':c.provenance,'license':c.license_spdx,'cost':c.cost_tier} for c in live],
                    'service_first_ms':first_ms,'service_cached_ms':cached_ms,'cached':cached['cached'],
                    'selection':{'full_count':len(catalog),'shortlist_count':len(chosen),'full_json_bytes':full_size,'shortlist_json_bytes':small_size,
                    'reduction_percent':round(100*(1-small_size/full_size),2),'median_selection_ms':round(sorted(samples)[50],3),
                    'p95_selection_ms':round(sorted(samples)[94],3),'selected':chosen[0].id,'not_token_measurement':True},
                    'local_dev_skills':[{'id':c.id,'source_sha256':c.source_sha256,'artifact_class':c.artifact_class} for c in skill]}
            (output/'descoberta-publica.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
            print(json.dumps(report,ensure_ascii=True),flush=True)
        finally: svc.close()

def desktop(output):
    from native_main import Window, STYLE
    from native_ecosystem_ui import ecosystem_lab_dialog
    from PySide6.QtWidgets import QApplication,QTabWidget,QMessageBox
    from PySide6.QtTest import QTest
    from PySide6.QtCore import Qt,QTimer
    app=QApplication.instance() or QApplication([])
    assert sys.platform=='win32' and app.platformName()=='windows'
    app.setStyle('Fusion')
    app.setStyleSheet(STYLE)
    def wait(cond,seconds=60):
        deadline=monotonic()+seconds
        while monotonic()<deadline:
            app.processEvents()
            if cond(): return
            sleep(.05)
        raise RuntimeError('Desktop wait timeout')
    def find_row(table,col,value):
        for i in range(table.rowCount()):
            item=table.item(i,col)
            if item and item.text()==value: return i
        raise RuntimeError('Missing row '+value)
    def confirm():
        box=app.activeModalWidget()
        if isinstance(box,QMessageBox):
            yes=box.button(QMessageBox.Yes)
            if yes: QTest.mouseClick(yes,Qt.LeftButton); return
        QTimer.singleShot(100,confirm)
    def click_confirm(button):
        QTimer.singleShot(100,confirm)
        QTest.mouseClick(button,Qt.LeftButton)
    with TemporaryDirectory(prefix='sgi13b-ui-') as d:
        base=Path(d)
        svc=Service(base/'base')
        win=Window(svc)
        win.show()
        try:
            wait(lambda:not win.pending)
            cid=svc.add_company('Oficina sintetica 13B')
            win.reload_companies(cid)
            dlg=ecosystem_lab_dialog(win)
            dlg.show()
            tabs=dlg.findChild(QTabWidget)
            tabs.setCurrentIndex(1)
            assert 'integridade_documental' not in svc.registry.outputs()
            dlg.query_edit.setText('integridade documental')
            QTest.mouseClick(dlg.discover_button,Qt.LeftButton)
            r=find_row(dlg.discovery_table,0,'integrity.sha256_manifest')
            dlg.discovery_table.selectRow(r)
            app.processEvents()
            dlg.grab().save(str(output/'01-descoberta.png'))
            click_confirm(dlg.qualify_button)
            wait(lambda:dlg.qualify_button.isEnabled() and not win.pending)
            tabs.setCurrentIndex(0)
            r=find_row(dlg.registered_table,1,'integrity.sha256_manifest')
            assert dlg.registered_table.item(r,7).text()=='approved'
            assert 'integridade_documental' not in svc.registry.outputs()
            dlg.registered_table.selectRow(r)
            app.processEvents()
            dlg.grab().save(str(output/'02-aprovado.png'))
            click_confirm(dlg.enable_button)
            wait(lambda:'integridade_documental' in svc.registry.outputs())
            app.processEvents()
            dlg.grab().save(str(output/'03-habilitado.png'))
            dlg.accept()
            data=base/'revisao.txt'
            data.write_text('Procedimento didatico revisao 1',encoding='utf8')
            win.work('dados')
            win.execution_profile.setCurrentIndex(win.execution_profile.findData('simbolico'))
            win.prompt.setPlainText('Verifique a integridade documental e o hash da revisao.')
            win.import_file_paths([data])
            wait(lambda:len(win.selected_docs())==1)
            win.scroll.ensureWidgetVisible(win.submit_button)
            app.processEvents()
            win.grab().save(str(output/'04-pedido.png'))
            QTest.mouseClick(win.submit_button,Qt.LeftButton)
            wait(lambda:svc.jobs(cid) and svc.jobs(cid)[0]['status'] not in ('na fila','executando'))
            job=svc.jobs(cid)[0]
            result=next(r for r in job['results'] if r['tool']=='integridade_documental')
            assert result['data']['all_match'] is True
            assert result['data']['rows'][0]['actual_sha256']==hashlib.sha256(data.read_bytes()).hexdigest()
            target=output/'integridade-sintetica.zip'
            svc.export(cid,job['id'],target)
            with ZipFile(target) as z:
                assert z.testzip() is None
                members=z.namelist()
            win.refresh_job()
            app.processEvents()
            win.grab().save(str(output/'05-resultado.png'))
            report={'platform':app.platformName(),'window_visible':win.isVisible(),'status':job['status'],'tools':[r['tool'] for r in job['results']],
                    'new_capability':'integridade_documental','data':result['data'],'bundle_members':members,'notes':'QtTest native widgets, actual confirmation dialog buttons; no external UIA.'}
            (output/'desktop.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
            print(json.dumps(report,ensure_ascii=True),flush=True)
        finally:
            win.hide()
            win.pool.waitForDone(10000)
            svc.close()

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--public',action='store_true')
    parser.add_argument('--desktop',action='store_true')
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    if args.public: public(args.output)
    if args.desktop: desktop(args.output)
