"""E2E pela interface Windows: um pedido natural aciona os quatro especialistas.

Pasta de dados sintéticos isolada; nenhuma API ou cliente real é consultado.
"""
from __future__ import annotations
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
import argparse
import json
import os
import time

from PySide6.QtGui import QFontDatabase
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication,QPushButton
from openpyxl import Workbook
from sgi.native_service import Service
from sgi.goals import ExecutionProfile
from native_main import Window,STYLE
from native_ux_polish import apply_ux_theme

parser=argparse.ArgumentParser()
parser.add_argument("--out",type=Path,required=True)
parser.add_argument("--window-size", nargs=2, type=int, metavar=("LARGURA", "ALTURA"))
args=parser.parse_args()
args.out.mkdir(parents=True,exist_ok=True)
svc=Service(args.out/"dados")
cid=svc.add_company("Fábrica Ventiladores Sintética QA",sector="equipamentos de ventilação",
        description="Montagem, manutenção, inspeção e teste de ventiladores industriais",
        headcount=36)
doc=args.out/"POP-ventiladores-sintetico.md"
doc.write_text(
    "# Procedimento de montagem e inspeção\n"
    "Objetivo: registrar a montagem, o controle da qualidade e as inspeções periódicas.\n"
    "Receber componentes, conferir especificação de entrada, identificar lote e responsável.\n"
    "Montar componentes, proteger os equipamentos e registrar os testes funcionais.\n"
    "A manutenção deve considerar bloqueio, etiqueta de identificação, inspeção das proteções "
    "e avaliação profissional dos perigos reais, que não são comprovados neste texto sintético.\n"
    "Registrar evidências de inspeção, desvios, ações corretivas e indicadores de qualidade.\n"
    "Para capacitação, discutir sequência de atividades, identificar problemas, aplicar checklist "
    "de inspeção, praticar preenchimento e responder avaliação de aprendizagem.\n"
    "Uma não conformidade encontrada requer investigação, ação e confirmação de eficácia.\n",
    encoding="utf-8",
)
did=svc.import_file(cid,doc,execution_profile=ExecutionProfile.SYMBOLIC)
wb=Workbook();sheet=wb.active;sheet.title="Inspecoes"
sheet.append(["data","unidades_testadas","desvios"])
for day in range(1,17):
    sheet.append([f"2026-11-{day:02d}",24+(day%4),day%3])
excel=args.out/"indicadores-sinteticos.xlsx";wb.save(excel)
sheet_id=svc.import_file(cid,excel,execution_profile=ExecutionProfile.SYMBOLIC)
prompt=(
    "Audite o procedimento de montagem e gere plano 5W2H, investigue NR-12 e demais NRs "
    "candidatas, analise os indicadores da planilha de inspeção, crie formulário de registro "
    "e prepare treinamento de meia hora com apostila, slides e avaliação."
)
app=QApplication([])
# Servidores Windows sem sessão gráfica não expõem fontes ao plugin Qt offscreen.
# Não aceitar capturas ilegíveis como evidência de homologação visual.
if QApplication.platformName() == 'offscreen' and not QFontDatabase.families():
    fonts_root = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
    for name in ('segoeui.ttf', 'segoeuib.ttf', 'seguisym.ttf', 'arial.ttf'):
        font_file = fonts_root / name
        if font_file.is_file():
            QFontDatabase.addApplicationFont(str(font_file))
    if not QFontDatabase.families():
        raise RuntimeError('QA visual indisponível: fontes ausentes no renderizador offscreen.')
app.setStyle("Fusion");app.setStyleSheet(STYLE)
win=Window(svc);apply_ux_theme(win);win.reload_companies(cid);win.home()
if args.window_size:
    win.resize(*args.window_size)
win.show()
win.coop_input.setText(prompt)
buttons=[x for x in win.findChildren(QPushButton) if x.text()=="Coordenar e executar"]
assert len(buttons)==1,"Botão de coordenação único não encontrado"
report={"kind":"gui_cooperative_four_domains","synthetic":True,"clicked":False,
        "job_id":None,"status":None,"tools":[],"missing":[],"errors":[]}
report["window"] = {"logical_width": win.width(), "logical_height": win.height(),
                    "device_pixel_ratio": win.devicePixelRatioF(), "platform": app.platformName()}
start=time.monotonic()

def finish():
    # O job pode terminar no Service antes da thread de callback da GUI;
    # nunca acionar closeEvent com pendências (abriria diálogo modal).
    if win.pending or svc.has_active_jobs():
        QTimer.singleShot(350,finish)
        return
    path=args.out/"relatorio-pedido-unico-gui.json"
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False),flush=True)
    win.timer.stop()
    win.close()
    win.pool.waitForDone(5000)
    svc.close()
    app.quit()

def poll():
    if time.monotonic()-start>110:
        report["errors"].append("Timeout de execução da GUI")
        finish();return
    jobs=svc.jobs(cid)
    if not jobs:
        QTimer.singleShot(300,poll);return
    job=jobs[-1]
    report["job_id"]=job["id"];report["status"]=job["status"]
    if job["status"] in ("aguardando revisão","pausado","cancelado"):
        report["tools"]=[r["tool"] for r in job.get("results",[])]
        report["goal_met"]=job.get("goal_met")
        report["missing"]=[q.get("key") for q in job.get("missing_questions",[])]
        screenshot=args.out/"pedido-unico-quatro-agentes.png"
        win.grab().save(str(screenshot))
        report["screenshot"]=screenshot.name
        needed={"auditoria","nrs","bi_auto","formulario","curso"}
        if not needed<=set(report["tools"]):
            report["errors"].append("O coordenador omitiu etapas explícitas: "+str(sorted(needed-set(report["tools"]))))
        if job["status"]!="aguardando revisão":
            report["errors"].append("Trabalho não está em revisão")
        try:
            dest=args.out/"pacote-pedido-unico.zip"
            svc.export(cid,job["id"],dest)
            with ZipFile(dest) as z:
                corrupt=z.testzip()
                if corrupt:raise ValueError("ZIP corrompido "+corrupt)
                report["export_files"]=len(z.namelist())
                report["export_bytes"]=dest.stat().st_size
                report["export_name"]=dest.name
            # Verificar também a experiência real do cliente, não só o pacote técnico.
            professional_dest=args.out/"pacote-profissional.zip"
            svc.export(cid,job["id"],professional_dest,technical=False)
            with ZipFile(professional_dest) as z:
                assert z.testzip() is None, "Pacote profissional com erro de integridade"
                names=z.namelist()
                for must_have in ("apostila.pdf", "slides.pptx", "painel-bi.xlsx", "matriz-nrs.xlsx"):
                    assert any(n.endswith("/"+must_have) for n in names), f"Entregável ausente: {must_have}"
                assert not any(n.endswith("resultados.json") or "serie-01.xlsx" in n for n in names)
                report["professional_files"]=len(names)
                report["professional_bytes"]=professional_dest.stat().st_size
                report["professional_package_valid"]=True
        except Exception as exc:
            report["errors"].append(str(exc))
        try:
            acceptance=svc.delivery_acceptance(cid,job["id"])
            report["pre_acceptance_state"]=acceptance["state"]
            report["pre_acceptance_blockers"]=acceptance["summary"]["blocking_checks"]
            report["commercially_approved"]=acceptance["commercially_approved"]
            assert not acceptance["commercially_approved"], "Aceite comercial foi presumido"
            assert acceptance["state"]=="blocked_incomplete", acceptance
            acceptance_path=args.out/"pre-aceite-pedido-unico.json"
            acceptance_path.write_text(
                json.dumps(acceptance,ensure_ascii=False,indent=2),encoding="utf-8")
            win.show_delivery_acceptance(cid,job["id"])
            app.processEvents()
            acceptance_screenshot=args.out/"tela-conferencia-entrega.png"
            assert win.grab().save(str(acceptance_screenshot))
            report["pre_acceptance_screenshot"]=acceptance_screenshot.name
        except Exception as exc:
            report["errors"].append("Pré-aceite GUI: "+str(exc))
        finish();return
    QTimer.singleShot(300,poll)

def submit():
    buttons[0].click()
    report["clicked"]=True

QTimer.singleShot(650,submit)
QTimer.singleShot(950,poll)
app.exec()
raise SystemExit(bool(report["errors"]))
