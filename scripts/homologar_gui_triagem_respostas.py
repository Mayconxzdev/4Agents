"""Homologação REAL PySide6 da entrevista empresarial em uma única janela.

Usa empresa e dados sintéticos, sem internet, sem cliente real, sem IA.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QApplication, QDialog, QPushButton, QDialogButtonBox,
    QPlainTextEdit, QLineEdit,
)
from native_main import Window, STYLE
from native_ux_polish import apply_ux_theme
from sgi.native_service import Service
from sgi.goals import ExecutionProfile


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():
        raise RuntimeError("Use pasta QA nova; não substituir dados desconhecidos.")
    args.out.mkdir(parents=True,exist_ok=False)
    svc=Service(args.out/"db")
    company_id=svc.add_company(
        "Oficina Sintética QA",
        sector="manutenção industrial",
        description="Manutenção de tornos CNC, proteção de máquinas e inspeção de peças",
        headcount=20,
    )
    proof_file=args.out/"registro-de-manutencao.md"
    proof_file.write_text(
        "# Registro de inspeção de tornos CNC\n"
        "A equipe registra inspeção de proteções, inspeção de peças e manutenção "
        "conforme o responsável da unidade. Evidência sintética para teste.\n",
        encoding="utf-8"
    )
    proof_id=svc.import_file(company_id,proof_file,execution_profile=ExecutionProfile.SYMBOLIC)
    app=QApplication([])
    app.setStyle("Fusion");app.setStyleSheet(STYLE)
    win=Window(svc);apply_ux_theme(win)
    win.reload_companies(company_id)
    win.show()
    win.show_enterprise_readiness()
    app.processEvents()
    btns=[
        w for w in win.findChildren(QPushButton)
        if w.isVisible() and w.text()=="Registrar ou atualizar resposta"
    ]
    if len(btns)!=4:
        raise AssertionError(f"Esperado botão de resposta em quatro áreas; achados={len(btns)}")
    errors=[]
    reply="Máquinas e tornos inspecionados mensalmente; declaração sintética para revisão."
    def fill():
        try:
            dialogs=[
                w for w in QApplication.topLevelWidgets()
                if isinstance(w,QDialog) and w.isVisible()
                and w.windowTitle().startswith("Respostas")
            ]
            if len(dialogs)!=1:raise AssertionError("Diálogo de resposta não abriu")
            dialog=dialogs[0]
            edits=dialog.findChildren(QPlainTextEdit)
            names=dialog.findChildren(QLineEdit)
            controls=dialog.findChildren(QDialogButtonBox)
            assert len(edits)==1 and len(names)==1 and len(controls)==1
            edits[0].setPlainText(reply)
            names[0].setText("Consultora QA")
            controls[0].button(QDialogButtonBox.Save).click()
        except Exception as exc:
            errors.append(str(exc))
            for dlg in QApplication.topLevelWidgets():
                if isinstance(dlg,QDialog) and dlg.isVisible():
                    dlg.reject()
    QTimer.singleShot(430,fill)
    # Área SST é segunda; a primeira pergunta agora trata máquinas detectadas.
    btns[1].click()
    app.processEvents()
    answers=svc.intake_answers(company_id)
    triage=svc.enterprise_readiness(company_id)
    answer=answers.get("operation_machines") or {}
    if answer.get("answer")!=reply:
        errors.append("Resposta da operação de máquinas não persistiu")
    if answer.get("state")!="declaração":
        errors.append("Resposta foi promovida indevidamente a fato verificado")
    if triage["intake_answer_summary"]["recorded"]!=1:
        errors.append("Resumo de respostas não atualizou")
    if reply in json.dumps(triage,ensure_ascii=False):
        errors.append("Conteúdo de resposta privada vazou para triagem exportável")
    verify_btns=[
        w for w in win.findChildren(QPushButton)
        if w.isVisible() and w.text()=="Conferir resposta com documento"
    ]
    if len(verify_btns)!=1:
        errors.append(f"Botão de verificação SST ausente: {len(verify_btns)}")
    else:
        def verify_dialog():
            try:
                dlg=[
                    x for x in QApplication.topLevelWidgets()
                    if isinstance(x,QDialog) and x.isVisible()
                    and x.windowTitle().startswith("Conferir resposta")
                ]
                assert len(dlg)==1
                dlg=dlg[0]
                dlg.findChildren(QLineEdit)[0].setText("Consultora QA revisora")
                dlg.findChildren(QPlainTextEdit)[0].setPlainText(
                    "Conferi a inspeção de máquinas no documento de manutenção vigente."
                )
                dlg.findChildren(QDialogButtonBox)[0].button(
                    QDialogButtonBox.Save).click()
            except Exception as exc:
                errors.append("Validação GUI: "+str(exc))
                for dlg in QApplication.topLevelWidgets():
                    if isinstance(dlg,QDialog) and dlg.isVisible():
                        dlg.reject()
        QTimer.singleShot(430,verify_dialog)
        verify_btns[0].click()
        app.processEvents()
        answers=svc.intake_answers(company_id)
        triage=svc.enterprise_readiness(company_id)
        if answers.get("operation_machines",{}).get("state")!="verificado":
            errors.append("Validação documental da resposta não persistiu")
        if triage["intake_answer_summary"]["verified"]!=1:
            errors.append("Triagem não apresentou confirmação profissional")
    capture=args.out/"triagem-com-resposta-local.png"
    if not win.grab().save(str(capture)):
        errors.append("Não capturou janela")
    report={
        "scenario":"gui_answer_saved_unverified_private",
        "synthetic":True,"company_id":company_id,
        "answer_saved":bool(answer),
        "answer_revision":answers.get("operation_machines",{}).get("revision"),
        "answer_state":answers.get("operation_machines",{}).get("state"),
        "evidence_document_id":proof_id,
        "intake_recorded":triage["intake_answer_summary"]["recorded"],
        "verified":triage["intake_answer_summary"]["verified"],
        "screenshot":capture.name,"errors":errors,
    }
    (args.out/"relatorio-gui-respostas.json").write_text(
        json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False),flush=True)
    win.timer.stop()
    win.close();svc.close();app.quit()
    return int(bool(errors))


if __name__=="__main__":
    raise SystemExit(main())
