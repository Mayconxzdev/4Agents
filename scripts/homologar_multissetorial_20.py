"""Homologação multissetorial offline: 20 perfis N3 sintéticos independentes.

Cria clientes, importa documentos, executa o serviço de verdade, valida
entregáveis editáveis e rastreabilidade. Nunca usa dados reais ou APIs.
Resultados N2/N3 sintéticos, NÃO equivalem ao aceite profissional N4.
"""
from __future__ import annotations
from datetime import date
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
import argparse
import json
import time

import httpx
from docx import Document
from openpyxl import Workbook, load_workbook
from pptx import Presentation
from pypdf import PdfReader

from sgi.goals import ExecutionProfile
from sgi.native_service import Service

CASES = [
    ("Oficina Metal Novo", "usinagem mecânica", "Torneamento, inspeção e manutenção de tornos"),
    ("Mercado Vale Claro", "comércio varejista", "Recebimento, armazenamento e validade de alimentos"),
    ("Clínica Morro Azul", "serviços de saúde", "Atendimento, agendamento, higienização de salas"),
    ("Escritório Horizonte", "serviços administrativos", "Cadastro, conciliação e conferência de documentos"),
    ("Construtora Canto Sul", "construção civil", "Obras de alvenaria, entrega e inspeção"),
    ("Sítio Flor do Dia", "agropecuária", "Cultivo, colheita e armazenamento de produtos"),
    ("Centro Logístico Serra", "logística", "Recebimento, inventário e movimentação de caixas"),
    ("Cozinha Estrela", "restaurante", "Preparação, conservação e controle de pedidos"),
    ("Hotel Ponto das Águas", "hotelaria", "Hospedagem, governança e manutenção predial"),
    ("Software Prisma", "desenvolvimento de software", "Desenvolvimento, testes e homologação"),
    ("Instituto Aprender", "educação", "Matrícula, aulas e avaliação pedagógica"),
    ("Eco Triagem Oeste", "gestão de resíduos", "Coleta, separação e expedição de resíduos"),
    ("Farmácia Nova Praça", "comércio farmacêutico", "Recebimento, estoque e dispensação"),
    ("Energia Céu Limpo", "instalação solar", "Inspeção, montagem e manutenção de equipamentos"),
    ("Transportes Trilha", "transporte de cargas", "Roteirização, carga e verificação de veículos"),
    ("Laboratório Arco Verde", "análises laboratoriais", "Amostragem, calibração e liberação de resultados"),
    ("Serviço Limpo", "limpeza técnica", "Preparação, higienização e registro das atividades"),
    ("Terminal Porto Novo", "operações portuárias", "Conferência, armazenagem e carga"),
    ("Aquicultura Mar Manso", "aquicultura", "Monitoramento de tanques, manejo e rastreabilidade"),
    ("Associação Cultura Viva", "organização social", "Inscrições, eventos e prestação de contas"),
]
TASKS = (
    ("qualidade",
     "Examine o POP autorizado, mapeie processos, organize auditoria e plano 5W2H revisáveis sem alegar conformidade automaticamente."),
    ("seguranca",
     "Investigue NRs candidatas e riscos ocupacionais da atividade descrita, apresente lacunas técnicas e uma matriz para revisão profissional."),
    ("dados",
     "Organize documentos e a planilha, crie formulário útil para coleta e análise de indicadores mensais, mantendo evidência e incertezas."),
    ("treinamento",
     "Produza um treinamento de meia hora com apostila, slides, exercícios, avaliação e gabarito baseados no POP autorizado."),
)


def validate_zip(zbytes: bytes) -> dict:
    with ZipFile(BytesIO(zbytes)) as archive:
        assert archive.testzip() is None, "ZIP corrompido"
        files = [x for x in archive.namelist() if not x.endswith("/")]
        assert files, "Entrega sem arquivos"
        validated = {"zip_entries":len(files), "docx":0, "xlsx":0, "pptx":0, "pdf":0, "json":0}
        for name in files:
            raw = archive.read(name)
            assert len(raw)>0, f"Artefato vazio: {name}"
            low = name.lower()
            if low.endswith(".docx"):
                doc=Document(BytesIO(raw))
                assert doc.paragraphs or doc.tables, f"DOCX vazio: {name}"
                validated["docx"] += 1
            elif low.endswith(".xlsx"):
                wb=load_workbook(BytesIO(raw),read_only=True,data_only=False)
                assert wb.sheetnames, f"XLSX sem abas: {name}"
                wb.close()
                validated["xlsx"] += 1
            elif low.endswith(".pptx"):
                prs=Presentation(BytesIO(raw))
                assert len(prs.slides)>0, f"PPTX sem slides: {name}"
                validated["pptx"] += 1
            elif low.endswith(".pdf"):
                assert len(PdfReader(BytesIO(raw)).pages)>0, f"PDF sem páginas: {name}"
                validated["pdf"] += 1
            elif low.endswith(".json"):
                json.loads(raw.decode("utf-8-sig"))
                validated["json"] += 1
        return validated


def main() -> int:
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,required=True,
                        help="Diretório de ensaio isolado; não utilize a base de dados da cliente")
    parser.add_argument("--limit",type=int,default=len(CASES))
    args=parser.parse_args()
    if not 1<=args.limit<=len(CASES):
        parser.error("limite inválido")
    args.out.mkdir(parents=True,exist_ok=True)
    data=args.out/"db"
    data.mkdir(exist_ok=True)
    report={"kind":"synthetic_multisector_offline",
            "not_certified":True,"case_total":args.limit,
            "case_results":[],"errors":[]}
    # Falha fechada: um serviço externo não pode ser acionado durante o ensaio.
    original_send=httpx.Client.send
    def deny_http(*_args,**_kwargs):
        raise AssertionError("Trabalho local tentou realizar uma chamada HTTP")
    httpx.Client.send=deny_http
    svc=None
    try:
        svc=Service(data)
        prior_names=[]
        for index,(name,sector,operations) in enumerate(CASES[:args.limit]):
            objective,prompt=TASKS[index%4]
            item={"company":name,"sector":sector,"objective":objective,"ok":False}
            report["case_results"].append(item)
            try:
                cid=svc.add_company(name=name,sector=sector,description=operations,
                                    headcount=6+index*9)
                # Sintético: cenários e observações não se referem a empresas reais.
                pop=args.out/f"POP-sintetico-{index+1:02d}.md"
                pop.write_text(
                    f"# {operations}\n"
                    f"A organização de teste {name} executa as operações: {operations}.\n"
                    "Etapa 1. Receber demanda e verificar os critérios de entrada.\n"
                    "Etapa 2. Preparar recursos e registrar o responsável pela operação.\n"
                    "Etapa 3. Executar atividade com inspeção e registros necessários.\n"
                    "Etapa 4. Documentar desvios, não conformidades e plano de correção.\n"
                    "Etapa 5. Verificar eficácia do plano e preservar o histórico.\n"
                    "Riscos potenciais e procedimentos são hipóteses de teste, não fatos de campo.\n"
                    "O participante deve estudar o fluxo, praticar registro e responder avaliação.\n",
                    encoding="utf-8",
                )
                did=svc.import_file(cid,pop,execution_profile=ExecutionProfile.SYMBOLIC)
                wb=Workbook()
                sheet=wb.active
                sheet.append(["dia","itens","desvios"])
                for day in range(1,9):
                    sheet.append([f"2026-11-{day:02d}",day*7,(day%3)])
                datafile=args.out/f"indicadores-{index+1:02d}.xlsx"
                wb.save(datafile)
                sheet_id=svc.import_file(cid,datafile,execution_profile=ExecutionProfile.SYMBOLIC)
                docs=[did,sheet_id]
                if len(svc.docs(cid))!=2:
                    raise RuntimeError("Isolamento de documentos falhou")
                triage=svc.enterprise_readiness(cid,as_of=date(2026,12,7))
                if triage["company"]["name"] != name:
                    raise RuntimeError("Triagem retornou empresa incorreta")
                jid=svc.create_job(
                    cid,objective,prompt,docs,execution_profile=ExecutionProfile.SYMBOLIC,
                    research=False,
                )
                deadline=time.monotonic()+35
                while time.monotonic()<deadline:
                    job=next((j for j in svc.jobs(cid) if j["id"]==jid),None)
                    if job and job["status"] in ("aguardando revisão","pausado","cancelado"):
                        break
                    time.sleep(.07)
                if not job or job["status"]!="aguardando revisão":
                    raise RuntimeError(f"Trabalho não concluiu: {job and job['status']}")
                # Não contar jobs com ZIP de pendência como sucesso técnico.
                if job.get("goal_met") is not True:
                    raise RuntimeError(
                        "Objetivo não cumprido; pendências ou fontes insuficientes: " +
                        str(job.get("missing_questions") or job.get("results"))
                    )
                dest=args.out/f"entrega-{index+1:02d}.zip"
                svc.export(cid,jid,dest)
                stats=validate_zip(dest.read_bytes())
                pre=svc.delivery_acceptance(cid,jid,as_of=date(2026,12,7))
                if pre["commercially_approved"]:
                    raise AssertionError("O software presumiu aceite profissional sem revisão")
                if pre["state"] not in ("blocked_incomplete","professional_review_required"):
                    raise AssertionError("Gate de pré-entrega devolveu estado inesperado")
                # Certificação/NRs não são inferidas por nome, CNAE nem simples ZIP.
                if triage["determinations"]["iso_certified"] or triage["determinations"]["nr_compliance"]:
                    raise AssertionError("Declaração indevida de conformidade")
                results_text=json.dumps(job.get("results",[]),ensure_ascii=False)
                if any(old_name in results_text for old_name in prior_names):
                    raise AssertionError("Possível vazamento de contexto de outra empresa")
                item.update(ok=True,status=job["status"],goal_met=job.get("goal_met"),
                            job_id=jid,export=dest.name,export_bytes=dest.stat().st_size,
                            pre_delivery_state=pre["state"],
                            blocked_checks=[x["code"] for x in pre["checks"]
                                            if x["status"]=="blocked"],
                            human_review_checks=pre["summary"]["professional_reviews"],
                            **stats)
                prior_names.append(name)
            except Exception as exc:
                item["error"]=f"{type(exc).__name__}: {exc}"
                report["errors"].append({"company":name,"error":item["error"]})
            print(f"[{index+1:02d}/{args.limit}] {name} · {objective} · {'OK' if item['ok'] else 'FALHOU'}",flush=True)
    finally:
        if svc:
            svc.close()
        httpx.Client.send=original_send
        report["passed"]=sum(item["ok"] for item in report["case_results"])
        report["failed"]=len(report["errors"])
        report["pre_delivery_blocked"]=sum(
            x.get("pre_delivery_state")=="blocked_incomplete" for x in report["case_results"])
        report["pre_delivery_human_review_only"]=sum(
            x.get("pre_delivery_state")=="professional_review_required" for x in report["case_results"])
        report["commercially_approved"]=0
        (args.out/"resumo-multissetorial.json").write_text(
            json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8"
        )
    print(json.dumps({k:report[k] for k in ("case_total","passed","failed")},
                     ensure_ascii=False),flush=True)
    return int(bool(report["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
