"""Ensaios reais de fila/SQLite e ZIP com dados integralmente sintéticos.

Executar com python -m scripts.homologar_encerramento_multissetorial --out
CAMINHO_NOVO. O diretório de saída precisa ser inexistente; use uma pasta de QA.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import platform
import time
from unittest.mock import patch

from docx import Document
from openpyxl import Workbook

from scripts.homologar_multissetorial_20 import validate_zip
from sgi.native_service import Service


@dataclass(frozen=True)
class Scenario:
    name: str
    sector: str
    site: str
    process: str
    rule: str
    deviation: str
    headcount: int
    maturity: str
    expected_nr: str = ""
    reference: str = ""
    source: str = "https://cnae.ibge.gov.br/estrutura/atividades-economicas-estrutura/cnae"


SCENARIOS = [
    Scenario("LAB Bobina Cedro", "indústria eletromecânica", "Bancada de motores", "ensaio final de motor", "Registre a corrente antes de liberar o lote e confira a proteção da prensa.", "A folha do lote 48 omitiu a corrente.", 96, "formal", "NR-12", "WEG", "https://www.weg.net/institutional/GB/pt/solutions/oil-gas/automation"),
    Scenario("LAB Frio Girassol", "varejo alimentício", "Loja Norte", "recebimento de refrigerados", "Compare a temperatura registrada com a especificação do fornecedor e segregue o lote sem registro.", "O lote A22 veio sem o registro do recebimento.", 22, "parcial", "", "GPA", "https://www.gpabr.com/conheca-o-gpa/"),
    Scenario("LAB Bem-Te-Vi Assistência", "saúde", "Sala de coleta", "descarte de perfurocortantes", "Coletores de perfurocortantes devem ficar montados na bancada de coleta; registre a troca.", "O coletor B4 não teve a troca registrada.", 58, "formal", "NR-32", "Einstein", "https://www.einstein.br/n/unidades"),
    Scenario("LAB Semente Pinhal", "agricultura", "Talhão Leste", "controle de irrigação e colheita", "Anote o setor irrigado e verifique o medidor antes da próxima rodada de colheita.", "Há um lançamento sem identificação do setor.", 8, "inicial", "NR-31", "Embrapa", "https://www.embrapa.br/pesquisa"),
    Scenario("LAB Rota Oliva", "logística postal", "Doca Leste", "triagem de volumes", "Confronte a etiqueta com o romaneio e movimente os paletes com a empilhadeira do setor.", "Dois volumes estavam sem etiqueta legível no lote L9.", 225, "formal", "NR-11", "Correios", "https://www.correios.com.br/logistica/logistica"),
    Scenario("LAB Pilar Âmbar", "construção", "Canteiro 2", "inspeção de andaime e escavação", "Fotografe a inspeção do andaime e isole a área antes de escavar no canteiro.", "O registro do trecho oeste não identifica o responsável.", 47, "parcial", "NR-18", "MRV&CO", "https://www.mrveco.com.br/quem-somos"),
    Scenario("LAB Vetor Sépia", "tecnologia", "Equipe de resposta", "triagem de incidentes críticos", "Vincule cada chamado de incidente ao horário de abertura e ao teste de restauração.", "O chamado X419 foi fechado sem resultado de restauração.", 108, "formal", "", "Serpro", "https://www.transparencia.serpro.gov.br/acesso-a-informacao/institucional/competencias"),
    Scenario("LAB Trama Lilás", "têxtil", "Linha de corte", "inspeção de corte em máquina", "Confira a proteção da máquina de corte e separe rolos com rasgos acima da tolerância.", "O registro do rolo I17 não tem identificação da amostra.", 42, "parcial", "NR-12"),
    Scenario("LAB Maré de Sal", "aquicultura", "Tanques 1–4", "monitoramento de oxigênio em tanque", "Registre o tanque e compare a leitura de oxigênio com o plano operacional antes do arraçoamento.", "A leitura da manhã não tem identificação do tanque.", 12, "inicial"),
    Scenario("LAB Cais Nascente", "terminal portuário", "Armazém C", "conferência em terminal portuário", "Identifique os lacres descarregados e mantenha o registro de divergência antes de liberar o volume.", "O lacre declarado no conhecimento diverge da lista de recebimento.", 340, "formal", "NR-29"),
    Scenario("LAB Sucata Bromélia", "triagem de resíduos", "Pátio de transbordo", "pesagem de rejeitos", "Pese a carga, desconte a tara aferida e registre a classe antes de expedir.", "O controle do veículo V63 registra duas taras incompatíveis.", 36, "parcial"),
    Scenario("LAB Giz Cereja", "educação profissional", "Secretaria", "validação de matrículas", "Confirme os pré-requisitos somente nos documentos autorizados e registre a trilha escolhida.", "O cadastro T18 está sem o comprovante de pré-requisito.", 16, "parcial"),
    Scenario("LAB Luz Goiaba", "instalações fotovoltaicas", "Telhado 3", "inspeção do quadro elétrico", "Registre o seccionamento e a ausência de tensão antes de trabalhar no quadro elétrico.", "O quadro Q3 tem inspeção sem data no registro mais recente.", 29, "parcial", "NR-10"),
    Scenario("LAB Papel Miosótis", "gráfica", "Impressão rotativa", "inspeção de cor e registro", "Identifique a bobina e preserve a amostra de prova antes de autorizar a tiragem.", "A amostra B9 foi etiquetada com o código de outra bobina.", 51, "formal"),
    Scenario("LAB Quarto Manacá", "hotelaria", "Governança", "liberação do quarto higienizado", "Lance a verificação de limpeza e o código do quarto antes de disponibilizá-lo.", "A lista de liberação não identifica quem verificou o quarto R54.", 67, "parcial"),
    Scenario("LAB Prisma Dourado", "laboratório de materiais", "Bancada de ensaio", "recepção de corpos de prova", "Identifique o corpo de prova, verifique o selo e preserve a cadeia de custódia.", "A ficha Z8 identifica o selo como íntegro; a nota de recebimento indica ruptura.", 13, "formal"),
    Scenario("LAB Torneira Ipê", "tratamento de água", "Sala de amostragem", "controle de amostras de água", "Registre hora e ponto de coleta e mantenha o recipiente identificado durante o transporte.", "Na amostra A3 falta o horário de coleta.", 143, "formal"),
    Scenario("LAB Plano Uvaia", "serviços contábeis", "Mesa de revisão", "conciliação de registros contábeis", "Separe as divergências entre extrato e razão e registre a origem do lançamento.", "O lançamento C28 não tem documento de origem.", 5, "inicial"),
]


def get_inputs(folder: Path, index: int, case: Scenario, code: str):
    folder.mkdir()
    doc = Document()
    doc.add_heading(case.process.capitalize(), 0)
    doc.add_paragraph(
        f"CENÁRIO FICTÍCIO • Registro interno de laboratório • revisão 03 • {case.site}. "
        f"Código de rastreabilidade {code}. Processo: {case.process}."
    )
    doc.add_heading("Procedimento e controles", level=1)
    doc.add_paragraph(case.rule)
    if case.maturity == "formal":
        doc.add_heading(f"Processo: {case.process}", level=1)
        doc.add_paragraph(f"Entrada: ordem para {case.process} na unidade {case.site}.")
        doc.add_paragraph(f"Saída: registro assinado da execução de {case.process}.")
        doc.add_paragraph(f"Risco: {case.deviation}")
        doc.add_paragraph("Indicador: quantidade de registros por período.")
    doc.add_heading("Registro de desvio declarado", level=1)
    doc.add_paragraph(case.deviation)
    doc.add_paragraph("Validação da causa e da eficácia: pendente. Nenhuma informação pertence à referência pública.")
    path = folder / f"procedimento-{code}.docx"
    doc.save(path)
    rows = [(f"2026-0{1 + i % 3}", 1 + (i + index) % 7) for i in range((1002, 231, 9)[index % 3])]
    expected = {}
    for period, value in rows:
        expected[period] = expected.get(period, 0) + value
    if index % 3 == 0:
        data = folder / f"registros-{code}.xlsx"
        book = Workbook()
        book.active.title = "Operacao"
        for row in [("Período", "Quantidade"), *rows]:
            book.active.append(row)
        book.save(data)
    else:
        data = folder / f"registros-{code}.csv"
        with data.open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, delimiter=";" if index % 3 == 1 else ",")
            writer.writerows([("Período", "Quantidade"), *rows])
    return path, data, len(rows), expected


def wait_job(svc, cid, scope, jid):
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        job = next((j for j in svc.jobs(cid, scope_id=scope) if j["id"] == jid), None)
        if job and job["status"] in ("aguardando revisão", "pausado", "cancelado", "falhou"):
            return job
        time.sleep(.05)
    raise TimeoutError(f"Fila não encerrou trabalho {jid} em 40 s")


def assess(objective, tools, stats, expected, expected_nr):
    if objective == "dados":
        measures = tools.get("indicadores", {}).get("measurements", [])
        observed = {str(row["period"]): Decimal(str(row["value"])) for row in measures}
        if observed != expected:
            return 0, f"Somas independentes {expected}; observadas {observed}"
        return (4, "Somas de três períodos conferidas; XLSX editável") if stats["xlsx"] else (2, "Sem XLSX")
    if objective == "seguranca":
        rows = tools.get("nrs", {}).get("rows", [])
        if len(rows) != 38:
            return 1, f"Matriz observada com {len(rows)} linhas"
        if expected_nr:
            row = next((r for r in rows if r.get("code") == expected_nr), {})
            if not row.get("candidate"):
                return 1, f"{expected_nr} ausente das candidatas no relato sintético"
        inventory = tools.get("gro_pgr", {}).get("risk_inventory", [])
        unsupported = [row["nr_code"] for row in inventory
                       if row.get("nr_code") in ("NR-15", "NR-32") and row.get("nr_code") != expected_nr
                       and row.get("hazard_and_source") == "laboratorio" and row.get("risk_score")]
        if unsupported:
            return 1, f"Risco graduado a partir apenas da palavra de metadados 'laboratório': {', '.join(unsupported)}"
        return 3, "Matriz com 38 linhas; candidatura esperada verificada quando definida, sem validação normativa integral"
    if objective == "treinamento":
        course = tools.get("curso", {})
        modules, questions = course.get("modules", []), course.get("questions", [])
        if not modules or not questions or not stats["pptx"] or not stats["pdf"]:
            return 1, "Não há conjunto completo de módulos, questões, slides e PDF"
        return 3, f"{len(modules)} módulos, {len(questions)} questões; profundidade e gabarito exigem inspeção"
    missing = {"auditoria", "nc_5w2h"} - tools.keys()
    mapping = bool({"processos", "sipoc_bpmn"} & tools.keys())
    if not mapping or missing or not stats["docx"]:
        return 1, f"Mapa={'sim' if mapping else 'não'}; ausentes={','.join(sorted(missing)) or 'nenhum'}; DOCX={stats['docx']}"
    return 3, "Processo, auditoria, ações e DOCX presentes; adequação dos critérios exige inspeção"


def run(args):
    args.out.mkdir(parents=True, exist_ok=False)
    rows = []
    completed = []
    sites = []
    file = args.out / "MATRIZ_CENARIOS.csv"
    columns = (
        "id", "empresa_referencia", "setor", "fonte_publica", "consulta_fonte", "limite_fonte", "empresa_sintetica",
        "unidade", "porte_headcount", "maturidade", "linhas", "persona_simulada", "pedido", "agentes", "capacidades_executadas",
        "trabalho", "conclusao", "goal_met", "pre_aceite_inicial", "reprocessado", "pre_aceite", "pendencias", "nota_tecnica_parcial_0a5",
        "avaliacao", "defeito_ou_limitacao", "segundos", "evidencia", "sha256",
    )

    def deny_http(*_a, **_k):
        raise AssertionError("Trabalho local tentou realizar uma chamada HTTP")

    profile = "simbolico"
    with patch("httpx.Client.send", deny_http), file.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        service_start = time.perf_counter()
        svc = Service(args.out / "base-laboratorio")
        start_seconds = round(time.perf_counter() - service_start, 3)
        preceding_codes = []
        try:
            for index, case in enumerate(SCENARIOS[:args.limit]):
                code = f"OrbeQA{index + 1:02d}Z"
                cid = svc.add_company(case.name, sector=case.sector, description=case.process,
                                      headcount=case.headcount)
                scope = svc.add_scope(cid, "estabelecimento", case.site)
                folder = args.out / code
                pop, tab, count, expected = get_inputs(folder, index, case, code)
                doc_ids = [
                    svc.import_file(cid, p, scope_id=scope, execution_profile=profile) for p in (pop, tab)
                ]
                sites.append((cid, scope, code, set(doc_ids)))
                if index < 6:
                    sibling = svc.add_scope(cid, "estabelecimento", "Unidade administrativa")
                    svc.import_file(cid, pop, scope_id=sibling, execution_profile=profile)
                    assert {d["id"] for d in svc.docs(cid, scope_id=scope)} == set(doc_ids)
                assert svc.search_evidence(cid, code, scope_id=scope), "Acervo não recuperou o marcador próprio"
                assert not any(svc.search_evidence(cid, prior, scope_id=scope) for prior in preceding_codes)
                preceding_codes.append(code)
                practical = ("seguranca", "C — Especialista SST", f"Investigue as NRs candidatas em {case.site} para {case.process}, por condição e fonte. Não conclua o que exige inspeção.") if case.expected_nr else ("treinamento", "F — Instrutora", f"Prepare treinamento de 30 minutos para operadores sobre {case.process}, incluindo apostila, slides, prática, avaliação e gabarito usando apenas o procedimento.")
                jobs = [
                    ("qualidade", "D — Auditora interna", f"Mapeie {case.process}, monte um plano de auditoria e 5W2H específicos para este desvio: {case.deviation} Separe hipótese e evidência."),
                    ("dados", "E — Analista da Qualidade", f"Consolide Quantidade por Período (soma) nos registros da unidade {case.site} e gere planilha revisável e relatório de indicadores."),
                    practical,
                ]
                for objective, persona, prompt in jobs:
                    if args.objective and objective != args.objective:
                        continue
                    item = dict(id=code, empresa_referencia=case.reference, setor=case.sector,
                                fonte_publica=case.source, consulta_fonte="2026-12-10", limite_fonte="Contexto setorial; nenhum fato operacional da referência",
                                empresa_sintetica=case.name, unidade=case.site, porte_headcount=case.headcount,
                                maturidade=case.maturity, linhas=count, persona_simulada=persona, pedido=prompt, agentes=objective)
                    start = time.perf_counter()
                    try:
                        opts = {}
                        if objective == "dados":
                            opts["metric"] = dict(document_id=doc_ids[1], period_col="Período", value_col="Quantidade", operation="soma")
                        if objective == "dados":
                            jid = svc.create_job(cid, objective, prompt, doc_ids, scope_id=scope, execution_profile=profile, **opts)
                        else:
                            routing = svc.start_cooperative_work(cid, prompt, doc_ids, scope_id=scope, execution_profile=profile)
                            jid = routing["job_id"]
                            if jid is None:
                                item.update(conclusao="aguarda dados", pendencias=json.dumps(
                                    routing["plan"]["indispensable_questions"], ensure_ascii=False))
                                raise RuntimeError("Fila não iniciada: pergunta indispensável do planejador")
                        item["trabalho"] = jid
                        job = wait_job(svc, cid, scope, jid)
                        item.update(conclusao=job["status"], goal_met=job.get("goal_met"))
                        if job["status"] != "aguardando revisão":
                            raise RuntimeError("Trabalho não chegou à revisão")
                        accept = svc.delivery_acceptance(cid, jid, scope_id=scope, as_of=date(2026, 12, 10))
                        item["pre_aceite_inicial"] = accept["state"]
                        if index < 6 and objective == "qualidade":
                            allowed = {"action_owner": f"Coordenação sintética — {case.site}",
                                       "action_due_date": "2026-12-22"}
                            keys = {q.get("key") for q in job.get("missing_questions", [])}
                            answers = {key: allowed[key] for key in keys & allowed.keys()}
                            if answers:
                                old_ids = {r["tool"]: r.get("artifact_id") for r in job["results"]}
                                rerun = svc.apply_guided_answers(cid, jid, answers, scope_id=scope)
                                item["reprocessado"] = ";".join(rerun["requeued"])
                                job = wait_job(svc, cid, scope, jid)
                                new_ids = {r["tool"]: r.get("artifact_id") for r in job["results"]}
                                accept = svc.delivery_acceptance(cid, jid, scope_id=scope, as_of=date(2026, 12, 10))
                                assert job["guided_answers"].items() >= answers.items()
                                assert all(old_ids[tool] == new_ids[tool] for tool in ("diagnostico", "auditoria")
                                           if old_ids.get(tool)), "Etapa independente foi reprocessada"
                                if old_ids.get("sintese_executiva"):
                                    assert new_ids.get("sintese_executiva") and old_ids["sintese_executiva"] != new_ids["sintese_executiva"], "Síntese permaneceu vinculada ao plano 5W2H antigo"
                                item.update(conclusao=job["status"], goal_met=job.get("goal_met"))
                        assert not accept["commercially_approved"], "Aceite comercial indevido"
                        item.update(pre_aceite=accept["state"], pendencias=";".join(
                            str(c["code"]) for c in accept["checks"] if c["status"] == "blocked"))
                        target = folder / f"{objective}.zip"
                        svc.export(cid, jid, target, scope_id=scope, technical=False)
                        raw = target.read_bytes()
                        stats = validate_zip(raw)
                        results = {x["tool"]: x["data"] for x in job.get("results", [])}
                        assert not any(prior in json.dumps(results) for prior in preceding_codes[:-1]), "Vazamento observado"
                        valid = {name: data for name, data in results.items() if data and not data.get("error")}
                        note, reasoning = assess(objective, valid, stats, expected, case.expected_nr)
                        item.update(nota_tecnica_parcial_0a5=note, avaliacao=reasoning, capacidades_executadas=";".join(results),
                                    evidencia=target.relative_to(args.out).as_posix(), sha256=sha256(raw).hexdigest())
                        (folder / f"{objective}-resultado.json").write_text(json.dumps(job.get("results", []), ensure_ascii=False, default=str), encoding="utf-8")
                        completed.append((cid, scope, jid))
                        if accept["state"] == "blocked_incomplete" or note < 3 or not job.get("goal_met"):
                            item["defeito_ou_limitacao"] = "Requer investigação (ver pré-aceite e avaliação)"
                    except (AssertionError, RuntimeError, ValueError, TimeoutError, OSError, KeyError, TypeError) as exc:
                        item["defeito_ou_limitacao"] = f"{type(exc).__name__}: {str(exc)[:500]}"
                    item["segundos"] = round(time.perf_counter() - start, 3)
                    writer.writerow(item)
                    stream.flush()
                    rows.append(item)
                    print(code, objective, item.get("pre_aceite", "falha"), item.get("avaliacao", item.get("defeito_ou_limitacao")), flush=True)
        finally:
            svc.close()
        reopened = Service(args.out / "base-laboratorio")
        try:
            recovered = sum(any(job["id"] == jid for job in reopened.jobs(cid, scope_id=scope))
                            for cid, scope, jid in completed)
        finally:
            reopened.close()
    summary = dict(jornadas=len(rows), zip_validos=len(completed), reabertos=recovered, aprovados_comercialmente=0,
                   pre_aceites={state: sum(row.get("pre_aceite") == state for row in rows)
                                for state in ("blocked_incomplete", "professional_review_required")},
                   pulos_falhas_ou_pendencias=sum("defeito_ou_limitacao" in row for row in rows),
                   ambiente=platform.platform(), python=platform.python_version(), abertura_servico_s=start_seconds)
    restored = None
    source = Service(args.out / "base-laboratorio")
    try:
        started = time.perf_counter()
        backup = args.out / "backup-laboratorio.zip"
        source.backup(backup)
        restore_path = source.restore_backup_copy(backup, args.out / "base-restaurada")
        restored = Service(restore_path)
        site_checks = [({d["id"] for d in restored.docs(cid, scope_id=scope)} == ids
                        and bool(restored.search_evidence(cid, code, scope_id=scope)))
                       for cid, scope, code, ids in sites]
        restored_jobs = sum(any(job["id"] == jid for job in restored.jobs(cid, scope_id=scope))
                            for cid, scope, jid in completed)
        summary["backup_restore"] = dict(unidades_validadas=sum(site_checks), trabalhos=restored_jobs,
                                         tamanho_bytes=backup.stat().st_size,
                                         segundos=round(time.perf_counter() - started, 3))
    except (AssertionError, RuntimeError, ValueError, OSError) as exc:
        summary["backup_restore"] = dict(erro=f"{type(exc).__name__}: {exc}")
    finally:
        if restored is not None:
            restored.close()
        source.close()
    (args.out / "resumo.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary), flush=True)
    return int(bool(summary["pulos_falhas_ou_pendencias"]) or recovered != len(completed)
               or summary["backup_restore"].get("unidades_validadas") != len(sites)
               or summary["backup_restore"].get("trabalhos") != len(completed))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--limit", type=int, choices=range(1, len(SCENARIOS) + 1), default=len(SCENARIOS))
    parser.add_argument("--objective", choices=("qualidade", "dados", "seguranca", "treinamento"),
                        help="Reteste apenas as jornadas existentes da especialidade indicada.")
    raise SystemExit(run(parser.parse_args()))
