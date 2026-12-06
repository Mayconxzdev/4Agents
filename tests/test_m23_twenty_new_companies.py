"""Regressão N2 multissetorial: empresas, procedimentos e registros fictícios."""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from io import BytesIO
import json
from pathlib import Path
import re
import socket
import sqlite3
import time
from zipfile import ZipFile

import pytest
from openpyxl import load_workbook
from sgi.goals import ExecutionProfile
from sgi.nr_rule_packs import evaluate_establishment_nrs


@dataclass(frozen=True)
class Case:
    key: str
    name: str
    sector: str
    cnae: str
    staff: int
    scope: str
    process: str
    instruction: str
    input_record: str
    output_record: str
    risk: str
    nr: str
    signal: str

    def pop_text(self) -> str:
        # Sem código de NR no texto: o sinal tem de vir da atividade ou equipamento.
        return (
            f"# Processo: {self.process}\n\n{self.instruction}\n\n"
            f"Entrada: {self.input_record}\n"
            f"Saída: {self.output_record}\n"
            f"Risco: {self.risk}\n"
        )

    def write_pop(self, folder: Path) -> Path:
        path = folder / f"pop-{self.key}.md"
        path.write_text(self.pop_text(), encoding="utf-8")
        return path


CASES = (
    Case("farinha", "Moinho Selo de Aveia", "Moagem de trigo", "1062-7/00", 46,
         "Mistura de farinhas", "Segregação de bateladas",
         "Antes de ligar o misturador, bater o código da peneira com a ficha da batelada; reter o lote se houver rasgo na tela.",
         "Ficha da peneira", "Lote moído rastreado", "Fragmentos na farinha", "NR-12", "misturador"),
    Case("granito", "Lajedo de Âmbar", "Extração de granito", "0810-0/02", 82,
         "Bancada Norte", "Classificação de blocos",
         "Na pedreira, numerar as faces úteis e separar os blocos fissurados antes da remessa à serraria.",
         "Croqui da bancada", "Mapa de blocos classificados", "Fissura oculta", "NR-22", "pedreira"),
    Case("cais", "Cais do Nimbo", "Operação de terminais", "5231-1/02", 95,
         "Berço Leste", "Conferência de lacres marítimos",
         "No terminal portuário, confrontar o lacre com o manifesto antes da entrega e fotografar a divergência.",
         "Manifesto de contêineres", "Lacre validado", "Troca de contêiner", "NR-29", "terminal portuario"),
    Case("barcas", "Barcas do Meridiano Azul", "Travessia aquaviária", "5091-2/01", 31,
         "Convés de embarque", "Contagem de passageiros",
         "Antes de liberar a balsa, reconciliar a contagem visual com os bilhetes recolhidos na catraca.",
         "Boletim de embarque", "Total de passageiros validado", "Divergência na lotação", "NR-30", "balsa"),
    Case("naval", "Dique Lanterna Boreal", "Reparação naval", "3317-1/01", 64,
         "Dique interno", "Aceitação de chapas do casco",
         "Na reparação naval, transferir o número da chapa ao mapa de juntas antes do ponteamento; se faltar certificado, segregar a peça.",
         "Certificado da chapa", "Mapa de juntas liberado", "Perda de vínculo do material", "NR-34", "reparacao naval"),
    Case("tilapia", "Viveiros Bruma de Jade", "Piscicultura de água doce", "0322-1/01", 23,
         "Tanques de alevinos", "Aceitação de alevinos",
         "Na aquicultura, rotular o viveiro com o lote de origem e suspender a transferência quando houver mortalidade anormal.",
         "Nota de remessa de alevinos", "Viveiro identificado", "Mistura de origens", "NR-31", "aquicultura"),
    Case("frango", "Entrepenas do Vale", "Abate de aves", "1012-1/01", 148,
         "Sala de cortes", "Retenção de bandejas",
         "No abatedouro, separar bandejas com etiqueta ilegível e reconciliar o peso retido com o apontamento de turno.",
         "Apontamento de turno", "Registro de bandejas retidas", "Rastreabilidade interrompida", "NR-36", "abatedouro"),
    Case("residuos", "Ronda Círculo Verde", "Coleta de resíduos urbanos", "3811-4/00", 57,
         "Circuito das praças", "Registro de coleta recusada",
         "Na coleta de lixo, anotar endereço e motivo da recusa quando houver vidro exposto; avisar a central antes de seguir.",
         "Roteiro das praças", "Ocorrência georreferenciada", "Ocorrência omitida", "NR-38", "coleta de lixo"),
    Case("energia", "Rede Clarão de Cobre", "Distribuição elétrica", "3514-0/00", 103,
         "Pátio de manobra", "Conferência de etiquetas de manobra",
         "Validar a ordem de serviço com o diagrama da subestação e devolver o roteiro quando os códigos de circuito não coincidirem.",
         "Diagrama de circuitos", "Ordem de manobra reconciliada", "Troca de circuito", "NR-10", "subestacao"),
    Case("agua", "Águas da Pedra Clara", "Tratamento de água", "3600-6/01", 38,
         "Reservação Oeste", "Aceitação pós-limpeza",
         "A inspeção no interior da cisterna exige permissão de entrada em espaço confinado; vincular o registro à amostra de retorno.",
         "Permissão de entrada", "Amostra de retorno identificada", "Liberação sem amostra", "NR-33", "espaco confinado"),
    Case("lavanderia", "Lavanderia Fio de Névoa", "Lavanderia industrial", "9601-7/01", 29,
         "Central de enxoval", "Devolução por cliente",
         "Associar cada carga ao ciclo de vapor da caldeira; manter sacos separados quando o código do cliente não estiver legível.",
         "Etiqueta de enxoval", "Saco de devolução identificado", "Troca de enxoval entre clientes", "NR-13", "caldeira"),
    Case("combustivel", "Pórtico Gota de Bronze", "Revenda de combustíveis", "4731-8/00", 17,
         "Ilha de descarga", "Conferência de compartimentos",
         "Antes do abastecimento do tanque de diesel, confrontar o selo de cada compartimento recebido com a nota e registrar divergências.",
         "Nota da carreta", "Conciliação de selos", "Entrega em tanque incorreto", "NR-20", "tanque de diesel"),
    Case("tintas", "Pigmentos Vista de Opala", "Fabricação de tintas", "2071-1/00", 71,
         "Acerto de cor", "Liberação de amostra cromática",
         "O setor confere a rotulagem do produto químico antes da dosagem e conserva a cartela de referência junto ao lote aprovado.",
         "Cartela cromática", "Amostra cromática aprovada", "Pigmento trocado", "NR-26", "rotulagem"),
    Case("radio", "Rádio Maré de Vidro", "Radiodifusão", "6010-1/00", 14,
         "Parque de antenas", "Inspeção de cabos irradiantes",
         "O trabalho em altura na torre exige liberação; guardar com a ordem a fotografia do cabo identificado.",
         "Ordem de inspeção", "Fotografia de cabo identificada", "Reparo no alimentador errado", "NR-35", "trabalho em altura"),
    Case("cinema", "Cinema Prisma do Sul", "Exibição cinematográfica", "5914-6/00", 22,
         "Sala de projeção dupla", "Vistoria antes da sessão",
         "Na vistoria, validar a sessão programada e a rota de fuga desobstruída; comunicar à bilheteria se a sala ficar indisponível.",
         "Programação das sessões", "Sala liberada ao público", "Sessão liberada sem vistoria", "NR-23", "rota de fuga"),
    Case("restauro", "Arquivo Papel de Lua", "Restauração de acervos", "9002-7/02", 8,
         "Ateliê de livros", "Acondicionamento de encadernações",
         "Na estação de trabalho, etiquetar separadamente capa e miolo de cada livro e registrar a sequência antes de desmontar.",
         "Ficha de encadernação", "Conjunto numerado de fragmentos", "Perda de ordem dos fólios", "NR-17", "estacao de trabalho"),
    Case("entregas", "Mensageria Vento de Cedro", "Entrega rápida", "5320-2/02", 26,
         "Base de envelopes", "Custódia de malotes",
         "O motoboy confere o selo do malote na retirada e devolve à base a prova de entrega vinculada ao código original.",
         "Selo do malote", "Prova de entrega vinculada", "Quebra de cadeia de custódia", "NR-16", "motoboy"),
    Case("papel", "Folhas de Basalto", "Fabricação de papel", "1721-4/00", 120,
         "Recuperação de fibras", "Conferência de lodo de processo",
         "No tratamento de efluentes, registrar a massa e o destino de cada caçamba de lodo e arquivar o recibo de coleta.",
         "Pesagem da caçamba", "Recibo de destinação arquivado", "Destinação sem comprovação", "NR-25", "tratamento de efluentes"),
    Case("frutas", "Entreposto Rubi de Fruta", "Atacado de frutas", "4633-8/01", 42,
         "Câmara de mangas", "Aceitação de caixas de manga",
         "Na câmara fria, amostrar a firmeza por remessa e transferir para triagem as caixas sem identificação do produtor.",
         "Romaneio de mangas", "Remessa de manga classificada", "Expedição de fruta sem origem", "NR-15", "camara fria"),
    Case("offshore", "Poço Horizonte Índigo", "Extração de petróleo", "0600-0/01", 160,
         "Instalação marítima Alfa", "Rastreio de amostras de poço",
         "Na plataforma de petróleo, numerar os frascos por intervalo de coleta; se o selo romper, registrar a perda e colher nova amostra.",
         "Boletim de coleta do poço", "Frasco selado com intervalo", "Amostra sem vínculo com o poço", "NR-37", "plataforma de petroleo"),
)
CASES_BY_KEY = {case.key: case for case in CASES}


@pytest.fixture
def service(tmp_path, monkeypatch):
    from sgi.native_service import Service

    connections = []

    def deny_network(*args, **kwargs):
        connections.append(True)
        raise AssertionError("A bateria local não pode abrir conexões de rede")

    monkeypatch.setattr(socket.socket, "connect", deny_network)
    monkeypatch.setattr(socket.socket, "connect_ex", deny_network)
    monkeypatch.setattr(socket, "getaddrinfo", deny_network)
    # A sondagem repetida de GPU via CIM não faz parte da regressão de backend.
    monkeypatch.setattr(Service, "hardware_profile", lambda self: {"ram_gib": 8.0, "vram_gib": 0.0})
    svc = Service(tmp_path / "dados", approved_extensions=[])
    try:
        yield svc
    finally:
        svc.close()
        assert not connections, "Houve tentativa de conexão, mesmo que a aplicação tenha tratado o erro"


def register(svc, case):
    cid = svc.add_company(
        f"{case.name} (sintética)", sector=case.sector, cnae_principal=case.cnae,
        description=f"Simulação de {case.sector.lower()} com escopo em {case.scope.lower()}.",
        headcount=case.staff,
    )
    scope_id = svc.add_scope(cid, "estabelecimento", case.scope)
    return cid, scope_id


def wait_job(svc, cid, scope_id, jid):
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        job = next(row for row in svc.jobs(cid, scope_id=scope_id) if row["id"] == jid)
        if job["status"] not in {"na fila", "executando"}:
            return job
        time.sleep(0.04)
    pytest.fail(f"Trabalho {jid} não terminou: {job['status']}, etapa {job['cursor']}")


def run_job(svc, cid, scope_id, objective, prompt, docs, deliverables):
    jid = svc.create_job(
        cid, objective, prompt, docs, scope_id=scope_id,
        deliverables=deliverables, execution_profile=ExecutionProfile.SYMBOLIC,
    )
    job = wait_job(svc, cid, scope_id, jid)
    assert job["status"] == "aguardando revisão", job["error"]
    assert (job["company_id"], job["scope_id"]) == (cid, scope_id)
    assert job["goal_met"] is True, job["execution_plan"]
    assert job["cursor"] == len(job["steps"])
    results = {row["tool"]: row for row in job["results"]}
    for tool in deliverables:
        assert results[tool]["artifact_id"], tool
        assert results[tool]["review_state"] != "pendente de insumo", results[tool]
    assert all(not row["models_used"] for row in results.values())
    return jid, {tool: row["data"] for tool, row in results.items()}


def member(bundle, suffix):
    names = [name for name in bundle.namelist() if name == suffix or name.endswith("/" + suffix)]
    assert len(names) == 1, (suffix, bundle.namelist())
    return BytesIO(bundle.read(names[0]))


def spreadsheet_cells(bundle, filename):
    book = load_workbook(member(bundle, filename), read_only=True, data_only=True)
    try:
        return [cell for sheet in book for row in sheet.values for cell in row if isinstance(cell, str)]
    finally:
        book.close()


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.key)
def test_nr_signal_requires_document_text(case):
    filename = f"pop-{case.key}.md"
    profile = {"name": case.name, "cnae_principal": case.cnae, "headcount": case.staff}
    before = evaluate_establishment_nrs(profile, [])
    after = evaluate_establishment_nrs(
        profile, [{"id": 704, "title": filename, "text": case.pop_text()}],
    )
    empty_row = next(row for row in before["rows"] if row["code"] == case.nr)
    matched_row = next(row for row in after["rows"] if row["code"] == case.nr)
    assert case.signal not in empty_row["text_clues"]
    assert not empty_row["candidate_source_ids"]
    assert matched_row["candidate"]
    assert case.signal in matched_row["text_clues"]
    assert matched_row["candidate_source_ids"] == [704]
    assert matched_row["matched_documents"] == [filename]
    contrast = "NR-32" if case.nr == "NR-37" else "NR-37"
    assert not next(row for row in after["rows"] if row["code"] == contrast)["candidate"]


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.key)
def test_cross_sector_company(service, tmp_path, case):
    from sgi import native_review

    cid, scope_id = register(service, case)
    pop = case.write_pop(tmp_path)
    did = service.import_file(cid, pop, scope_id=scope_id, execution_profile=ExecutionProfile.SYMBOLIC)
    assert service.import_file(cid, pop, scope_id=scope_id, execution_profile=ExecutionProfile.SYMBOLIC) == did
    assert [(row["id"], row["status"]) for row in service.docs(cid, scope_id=scope_id)] == [(did, "extraído")]
    assert service.docs(cid) == []
    hits = service.search_evidence(cid, case.output_record, scope_id=scope_id)
    assert {hit["document_id"] for hit in hits} == {did}

    # Critério interno fictício, sem transcrição de norma nem declaração de conformidade ISO.
    native_review.add_criterion(
        service, cid, "Controle operacional interno", "1", "OP-01",
        case.output_record, "Procedimento fictício deste cenário", "Auditoria sintética",
    )
    native_review.add_criterion(
        service, cid, "Controle operacional interno", "1", "OP-02",
        "Inventário criptográfico de certificados biométricos",
        "Critério de contraste fictício", "Auditoria sintética",
    )
    quality_id, quality = run_job(
        service, cid, scope_id, "qualidade",
        f"Mapear o processo {case.process} e preparar matriz de critérios e auditoria interna.",
        [did], ["processos", "matriz", "auditoria"],
    )
    process = next(row for row in quality["processos"]["processes"] if case.process in row["name"])
    assert case.input_record in process["inputs"]
    assert case.output_record in process["outputs"]
    assert case.risk in process["risk_hypotheses"]
    assert process["source_ids"]
    criteria = {row["code"]: row for row in quality["matriz"]["rows"]}
    assert set(criteria) == {"OP-01", "OP-02"}
    assert set(criteria["OP-01"]["source_ids"]) & set(process["source_ids"])
    assert criteria["OP-02"]["source_ids"] == []
    assert all(row["human_assessment"] == "não avaliado" for row in criteria.values())
    assert quality["auditoria"]["state"] == "rascunho não avaliado"

    nr_id, safety = run_job(
        service, cid, scope_id, "seguranca",
        "Investigar NRs candidatas e evidências ocupacionais deste estabelecimento.",
        [did], ["nrs"],
    )
    nrs = safety["nrs"]
    assert (nrs["establishment"], nrs["scope_id"]) == (case.scope, scope_id)
    assert nrs["enquadramento"]["headcount"] == case.staff
    assert nrs["enquadramento"]["cnaes"] == [re.sub(r"\D", "", case.cnae)]
    rows = {row["code"]: row for row in nrs["rows"]}
    candidate = rows[case.nr]
    assert candidate["candidate"], candidate
    assert case.signal in candidate["text_clues"]
    assert pop.name in candidate["matched_documents"]
    assert set(candidate["candidate_source_ids"]) & {hit["passage_id"] for hit in hits}
    assert not rows["NR-32" if case.nr == "NR-37" else "NR-37"]["candidate"]

    quality_zip, nr_zip = tmp_path / "qualidade.zip", tmp_path / "sst.zip"
    service.export(cid, quality_id, quality_zip, scope_id=scope_id)
    service.export(cid, nr_id, nr_zip, scope_id=scope_id)
    with ZipFile(quality_zip) as bundle:
        assert bundle.testzip() is None
        cells = spreadsheet_cells(bundle, "checklist-auditoria.xlsx")
        assert any(pop.name in value for value in cells)
    with ZipFile(nr_zip) as bundle:
        assert bundle.testzip() is None
        book = load_workbook(member(bundle, "matriz-nrs.xlsx"), read_only=True, data_only=True)
        try:
            nr_row = next(row for row in book["Matriz NRs"].values if row[0] == case.nr)
            assert nr_row[2] == candidate["epistemic_state"]
            assert case.signal in nr_row[6]
            assert case.scope in book["Matriz NRs"]["A2"].value
        finally:
            book.close()

    # Consulta independente ao arquivo real, não ao objeto em memória do Service.
    database = tmp_path / "dados" / "portal_sgi.sqlite3"
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
        assert db.execute("PRAGMA quick_check").fetchone() == ("ok",)


def test_scoped_ged_and_rejected_job_contracts(service, tmp_path):
    case = CASES_BY_KEY["radio"]
    cid, field = register(service, case)
    office = service.add_scope(cid, "unidade", "Controle de programação", parent_id=field)
    other, other_scope = register(service, CASES_BY_KEY["cinema"])
    path = case.write_pop(tmp_path)
    did = service.import_file(cid, path, scope_id=field, execution_profile=ExecutionProfile.SYMBOLIC)
    duplicate_other = service.import_file(other, path, scope_id=other_scope, execution_profile=ExecutionProfile.SYMBOLIC)
    assert did != duplicate_other
    assert service.search_evidence(cid, "cabos irradiantes", scope_id=office) == []
    assert {hit["document_id"] for hit in service.search_evidence(
        other, "cabos irradiantes", scope_id=other_scope,
    )} == {duplicate_other}
    assert service.docs(cid, scope_id=office) == []
    with pytest.raises(ValueError, match="fora desta empresa"):
        service.docs(other, scope_id=field)

    request = "Investigar os riscos representados no procedimento local."
    for company, scope in ((cid, office), (other, other_scope)):
        with pytest.raises(ValueError, match="Documento fora"):
            service.create_job(
                company, "seguranca", request, [did], scope_id=scope,
                deliverables=["nrs"], execution_profile=ExecutionProfile.SYMBOLIC,
            )
        assert service.jobs(company, scope_id=scope) == []

    with pytest.raises(ValueError, match="Confirme o envio"):
        service.create_job(
            cid, "seguranca", request, [did], scope_id=field,
            deliverables=["nrs"], execution_profile=ExecutionProfile.EXTERNAL_AI,
        )
    invalid = tmp_path / "vazio.md"
    invalid.touch()
    with pytest.raises(ValueError, match="vazio"):
        service.import_file(cid, invalid, scope_id=field, execution_profile=ExecutionProfile.SYMBOLIC)
    assert [row["id"] for row in service.docs(cid, scope_id=field)] == [did]
    assert service.jobs(cid, scope_id=field) == []

    jid, _ = run_job(service, cid, field, "seguranca", request, [did], ["nrs"])
    denied_export = tmp_path / "negado.zip"
    with pytest.raises(ValueError, match="fora do escopo"):
        service.export(cid, jid, denied_export, scope_id=office)
    assert not denied_export.exists()


def write_scan(path, text):
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (1100, 190), "white")
    ImageDraw.Draw(image).text((45, 45), text, font=ImageFont.load_default(size=64), fill="black")
    image.save(path, dpi=(300, 300))


@pytest.mark.parametrize(
    ("case_key", "phrase"), [("restauro", "ACERVO ENCADERNACAO"), ("frutas", "MANGA CLASSIFICADA")],
)
def test_ged_indexes_real_local_ocr(service, tmp_path, case_key, phrase):
    from sgi import indexing

    if not indexing.ocr_available():
        pytest.skip("Tesseract local indisponível; não houve reconhecimento de caracteres")
    cid, scope_id = register(service, CASES_BY_KEY[case_key])
    scan = tmp_path / "digitalizacao.png"
    write_scan(scan, phrase)
    did = service.import_file(cid, scan, scope_id=scope_id, execution_profile=ExecutionProfile.SPECIALIZED)
    assert service.docs(cid, scope_id=scope_id)[0]["status"] == "extraído"
    hits = service.search_evidence(cid, phrase, scope_id=scope_id)
    assert any(hit["document_id"] == did and phrase in hit["snippet"].upper() for hit in hits)
    assert service.search_evidence(cid, phrase) == []


def test_ged_preserves_scan_when_ocr_unavailable(service, tmp_path, monkeypatch):
    from sgi import indexing

    monkeypatch.setattr(indexing, "ocr_available", lambda: False)
    cid, scope_id = register(service, CASES_BY_KEY["papel"])
    scan = tmp_path / "digitalizacao.png"
    write_scan(scan, "RECIBO DESTINACAO")
    did = service.import_file(cid, scan, scope_id=scope_id, execution_profile=ExecutionProfile.SPECIALIZED)
    [doc] = service.docs(cid, scope_id=scope_id)
    assert doc["id"] == did
    assert doc["status"] == "parcial: indexação ampliada"
    assert service.search_evidence(cid, "RECIBO DESTINACAO", scope_id=scope_id) == []
    assert [p.read_bytes() for p in (service.folder / "uploads").iterdir()] == [scan.read_bytes()]


@pytest.mark.parametrize(
    ("case_key", "hours", "units"),
    [
        ("barcas", 2, (
            ("Validação de bilhetes", 40, "Comparar a contagem da catraca com o boletim de embarque."),
            ("Recontagem no convés", 40, "Pausar o embarque e recontar os passageiros no convés."),
            ("Passagem de turno", 40, "Registrar no boletim o total validado e a hora da travessia."),
        )),
        ("tintas", 1, (
            ("Triagem da cartela", 30, "Comparar a cartela cromática com a ficha de cadastro da amostra."),
            ("Retenção de pigmentos", 30, "Segregar recipientes ilegíveis antes da dosagem do pigmento."),
        )),
    ],
    ids=["barcas-2h", "tintas-1h"],
)
def test_course_from_scoped_syllabus_exports_readable_pdf_and_slides(
    service, tmp_path, case_key, hours, units,
):
    from pptx import Presentation
    from pypdf import PdfReader
    from sgi import native_review

    case = CASES_BY_KEY[case_key]
    cid, scope_id = register(service, case)
    syllabus = tmp_path / "conteudo-programatico.txt"
    modules = []
    for title, minutes, content in units:
        modules.append({
            "title": title,
            "minutes": minutes,
            "learning_objectives": [f"Demonstrar o controle de {title.lower()}"],
            "content": content,
            "practical_exercise": f"Simular {title.lower()} com um registro fictício.",
            "exercise_rubric": f"Demonstrar o controle e registrar a evidência: {content}",
            "questions": [
                {"question": f"Qual controle executar na etapa {title.lower()}?",
                 "answer": content, "rationale": f"É a instrução prevista no roteiro de {case.scope}."},
                {"question": f"Como demonstrar a execução de {title.lower()}?",
                 "answer": f"Preencher e guardar o registro de {title.lower()}.",
                 "rationale": "O registro permite recuperar a evidência na revisão de turno."},
            ],
        })
    syllabus.write_text(json.dumps({
        "kind": "portal-sgi-course-v1",
        "title": f"Controle operacional: {case.scope}",
        "audience": f"Operadores de {case.scope}",
        "objectives": f"Demonstrar e registrar os controles de {case.scope} previstos no plano.",
        "prerequisites": "Conhecer o roteiro e o registro operacional da unidade.",
        "promotional_text": "Oficina sobre controles de turno e registro das verificações operacionais.",
        "modules": modules,
    }, ensure_ascii=False), encoding="utf-8")
    did = service.import_file(cid, syllabus, scope_id=scope_id, execution_profile=ExecutionProfile.SYMBOLIC)
    jid, results = run_job(
        service, cid, scope_id, "treinamento",
        f"Compor curso de {hours} horas para operadores de {case.scope} com o plano didático anexado.",
        [did], ["curso"],
    )
    course = results["curso"]
    assert course["duration_hours"] == hours
    assert [module["title"] for module in course["modules"]] == [title for title, _, _ in units]
    assert all(module["source_ids"] for module in course["modules"])
    assert any(units[0][2] in module["content"] for module in course["modules"])
    assert len(course["questions"]) >= 3
    assert any("instrutor" in note for note in course["uncertainties"])

    # Incorporação local para exportar o kit, sem aceite de instrutor nem vídeo.
    course_id = native_review.incorporate(service, cid, jid, 0, "Revisão sintética", scope_id=scope_id)
    kit = native_review.export_course_kit(
        service, cid, course_id, tmp_path / "curso.zip", include_video=False, scope_id=scope_id,
    )
    with ZipFile(BytesIO(kit)) as bundle:
        assert bundle.testzip() is None
        pdf = PdfReader(member(bundle, "apostila.pdf"))
        assert any(units[0][0] in (page.extract_text() or "") for page in pdf.pages)
        deck = Presentation(member(bundle, "slides.pptx"))
        assert any(
            units[0][0] in shape.text
            for slide in deck.slides for shape in slide.shapes if shape.has_text_frame
        )
