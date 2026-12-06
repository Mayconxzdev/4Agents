"""Homologação visual nativa das jornadas básicas das 4 especialidades.

Dados SINTÉTICOS em diretório informado; não conecta APIs e não acessa
credenciais. Prova interface real, não validade técnica das decisões.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QLineEdit, QComboBox
from native_main import Window, STYLE
from native_ux_polish import apply_ux_theme
from sgi.native_service import Service

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--data-dir', type=Path, required=True)
    parser.add_argument('--screenshots', type=Path, required=True)
    options=parser.parse_args()
    options.data_dir.mkdir(parents=True,exist_ok=True)
    options.screenshots.mkdir(parents=True,exist_ok=True)
    app=QApplication([])
    app.setStyle('Fusion')
    app.setStyleSheet(STYLE)
    service=Service(options.data_dir)
    service.discover_ai=lambda: []  # somente desliga descoberta de serviço externo
    company_id=service.add_company(
        'Empresa Sintética Homologação GUI',
        sector='Indústria de Montagem',
        description='Montagem de equipamentos com bancada e movimentação de peças. Somente QA.',
        cnae_principal='2829-1/99',
    )
    win=Window(service)
    apply_ux_theme(win)
    win.reload_companies(company_id)
    win.show()
    result={'company_id':company_id,'screens':[],'failed':[],'note':'GUI sintética sem serviços de IA externos'}
    pages=[
        ('home',win.home),
        ('companies',win.companies),
        ('readiness',win.show_enterprise_readiness),
        ('new_work',lambda:win.work('qualidade')),
        ('safety',lambda:win.work('seguranca')),
        ('documents',win.review_page),
        ('jobs',win.history),
        ('agenda',win.routine_page),
        ('settings',win.settings),
    ]
    def step(n):
        if n>=len(pages):
            report=options.screenshots/'gui-workflows-summary.json'
            report.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
            print(json.dumps(result,ensure_ascii=False),flush=True)
            win.close()
            service.close()
            app.quit()
            return
        name, func=pages[n]
        try:
            func()
            app.processEvents()
            labels=[x.text() for x in win.page.findChildren(QLabel) if x.isVisible()]
            buttons=[x.text() for x in win.page.findChildren(QPushButton) if x.isVisible()]
            if not labels and not buttons:
                raise RuntimeError('Página vazia no display')
            image=options.screenshots/f'{n+1:02d}_{name}.png'
            if not win.grab().save(str(image)):
                raise RuntimeError('Não foi possível capturar a janela')
            result['screens'].append({'page':name,'image':image.name,'labels':len(labels),'buttons':len(buttons),'bytes':image.stat().st_size})
        except Exception as exc:
            result['failed'].append({'page':name,'error':str(exc)})
        QTimer.singleShot(280,lambda:step(n+1))
    QTimer.singleShot(800,lambda:step(0))
    app.exec()
    return 1 if result['failed'] else 0

if __name__=='__main__':
    raise SystemExit(main())
