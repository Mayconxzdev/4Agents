"""Triagem universal, offline e rastreável — não certifica conformidade.

Não usa CNAE como prova de exposição, operação ou obrigação normativa.
Metadados públicos de normas são snapshots datados, SEM textos ISO licenciados.
"""
from __future__ import annotations

from datetime import date
from pathlib import PurePath
from typing import Any, Mapping, Iterable
import re

from .operation_intake import identify_declared_operations

VERIFIED_ON = date(2026, 12, 10)

# Data e edição a partir de páginas oficiais consultadas em VERIFIED_ON.
# Datas apenas anuais NÃO significam publicação em 01 de janeiro.
_STANDARDS: dict[str, tuple[tuple[str, str, str], ...]] = {
    "ISO 9001": (
        ("ISO 9001:2015", "2015", "https://www.iso.org/standard/62085.html"),
        ("ISO 9001:2026", "2026-09-16", "https://www.iso.org/standard/9001"),
    ),
    "ISO 14001": (
        ("ISO 14001:2015", "2015", "https://www.iso.org/standard/60857.html"),
        ("ISO 14001:2026", "2026-04-15", "https://www.iso.org/standard/14001"),
    ),
    "ISO 45001": (
        ("ISO 45001:2018", "2018", "https://www.iso.org/standard/45001"),
    ),
    "ISO 19011": (
        ("ISO 19011:2018", "2018", "https://www.iso.org/standard/70017.html"),
        ("ISO 19011:2026", "2026-05-27", "https://www.iso.org/standard/19011"),
    ),
    "ISO/IEC 80079-34": (
        ("ISO/IEC 80079-34:2018", "2018", "https://www.iso.org/standard/70293.html"),
    ),
}
_ACCREDITED_TRANSITIONS = {
    "ISO 9001": ("2026-09-16", "2029-09-30", "https://global-aci.org/en/news/global-aci-publishes-transition-requirements-for-iso-90012026/"),
    "ISO 14001": ("2026-09-14", "2029-04-30", "https://global-aci.org/en/news/global-aci-publishes-transition-requirements-for-iso-140012026/"),
}
_NR1 = "https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/comissao-tripartite-partitaria-permanente/normas-regulamentadora/normas-regulamentadoras-vigentes/nr-1"

def _normalize_standard(raw: str) -> str:
    name = re.sub(r"\s+", " ", str(raw or "").strip().upper()).split(":")[0]
    name = name.replace("ISO / IEC", "ISO/IEC").replace("ISO/ IEC", "ISO/IEC")
    name = name.replace("ISO/IEC ", "ISO/IEC ")
    if name in ("NR1", "NR-1", "NR 01", "NR1", "NR-01", "NR 1"):
        return "NR-01"
    if name not in _STANDARDS and name != "NR-01":
        raise ValueError("Norma sem metadados verificados; importe fonte oficial autorizada.")
    return name

def official_standard_snapshot(
    standard: str, *, as_of: date | None = None
) -> dict[str, Any]:
    """Snapshot público contextualizado na data; não faz chamadas online."""
    ref_date = as_of or date.today()
    if not isinstance(ref_date, date):
        raise TypeError("as_of deve ser uma data")
    key = _normalize_standard(standard)
    stale = ref_date > VERIFIED_ON
    metadata: dict[str, Any] = {
        "standard": key,
        "snapshot_verified_on": VERIFIED_ON.isoformat(),
        "as_of": ref_date.isoformat(),
        "licensed_text_included": False,
        "normative_compliance_determined": False,
        "status": "requires_live_verification" if stale else "published",
        "scope": "metadados públicos, sem cláusulas nem certificação automática",
    }
    if key == "NR-01":
        metadata.update(
            edition="NR-01",
            published_on="1978",
            official_url=_NR1,
            effective_change_on="2026-05-26",
            note=(
                "Atualização do capítulo 1.5/GRO passou a vigorar em 26/05/2026. "
                "Exposição, risco psicossocial e exceções exigem investigação por estabelecimento."
            ),
        )
        if ref_date < date(2026, 5, 26):
            metadata["note"] = "Para período anterior à alteração de 26/05/2026, consultar redação histórica oficial."
        return metadata
    versions = _STANDARDS[key]
    valid = [
        entry for entry in versions
        if (ref_date.year >= int(entry[1][:4]) and (
            len(entry[1]) == 4 or entry[1] <= ref_date.isoformat()
        ))
    ]
    # Não afirmar edição para datas anteriores ao acervo disponível.
    if not valid:
        metadata.update(edition="",published_on="",official_url=versions[0][2],
                        status="requires_archival_verification")
        return metadata
    edition, published_on, url = valid[-1]
    metadata.update(edition=edition,published_on=published_on,official_url=url)
    if key == "ISO 45001" and ref_date >= date(2024, 2, 23):
        metadata["amendment"] = "Amd 1:2024 (ação climática)"
        if ref_date >= VERIFIED_ON:
            metadata["note"] = "Projeto ISO/DIS 45001 não é edição publicada; revisão prevista em 2027."
    if key == "ISO 19011":
        metadata["role"] = "audit_guidance"
        metadata["note"] = "Diretrizes de auditoria de sistemas de gestão, não requisito de certificação."
    if key == "ISO/IEC 80079-34":
        metadata["note"] = "Aplicação de SGQ à fabricação de produtos Ex; não presumir aplicabilidade."
        if ref_date >= VERIFIED_ON:
            metadata["note"] += " ISO/IEC DIS 80079-34 em desenvolvimento; não é edição publicada."
    transition = _ACCREDITED_TRANSITIONS.get(key)
    if transition and metadata["as_of"] >= transition[0] and edition.endswith(":2026"):
        _, ends_on, source = transition
        metadata["transition"] = {
            "ends_on": ends_on, "source": source,
            "scope": "Certificações da edição 2015 no escopo do acordo Global ACI; confirmar com a certificadora.",
        }
    return metadata

def explain_standard_selection(
    selected_edition: str, *, as_of: date | None = None
) -> dict[str, Any]:
    """Não invalida certificados com base apenas na troca de edição."""
    if not isinstance(selected_edition,str) or not re.search(r":(?:19|20)\d{2}$",selected_edition.strip()):
        raise ValueError("Informe uma edição com ano (ex.: ISO 9001:2026).")
    key = _normalize_standard(selected_edition)
    if key == "NR-01":
        raise ValueError("NR-01 é controlada por portarias, não ISO:AAAA.")
    latest = official_standard_snapshot(key,as_of=as_of)
    selected = selected_edition.strip().upper()
    if latest["status"] == "requires_live_verification":
        state = "requires_live_verification"
        guidance = "Reconfira a edição no organismo oficial antes de orientar a cliente."
    elif latest["status"] == "requires_archival_verification":
        state = "requires_archival_verification"
        guidance = "O catálogo não cobre essa data. Consulte o arquivo histórico oficial antes de afirmar vigência ou substituição."
    elif any(v[0].upper() == selected and len(v[1]) > 4 and v[1] > latest["as_of"] for v in _STANDARDS[key]):
        state = "not_yet_published"
        guidance = "Esta edição ainda não havia sido publicada na data de referência."
    elif key == "ISO 19011" and selected == latest["edition"].upper():
        state = "edition_matches_snapshot"
        guidance = "A edição confere; use como diretriz de auditoria, não como requisito de certificação."
    elif key == "ISO 19011" and selected == "ISO 19011:2018":
        state = "superseded_guidance"
        guidance = "Diretriz anterior, substituída no catálogo ISO; não há transição de certificação pela ISO 19011."
    elif selected == latest["edition"].upper():
        state = "edition_matches_snapshot"
        guidance = "A edição confere com o snapshot; conformidade exige critérios licenciados e auditoria."
    elif any(v[0].upper() == selected for v in _STANDARDS[key]):
        state = "transition_requires_verification"
        guidance = (
            "Edição anterior identificada. Isso não invalida automaticamente a certificação existente; "
            "consulte a certificadora, prazos de transição e o texto autorizado antes de concluir."
        )
    else:
        state = "unknown_edition"
        guidance = "Edição não verificada no catálogo; obtenha referência oficial e não conclua conformidade."
    return {
        "standard": key,
        "selected_edition": selected,
        "latest_edition": latest.get("edition",""),
        "state": state,
        "guidance": guidance,
        "official_url": latest["official_url"],
        **({"transition": latest["transition"]} if state == "transition_requires_verification" and "transition" in latest else {}),
        "snapshot_verified_on": VERIFIED_ON.isoformat(),
    }

def _q(key: str, question: str, reason: str) -> dict[str, str]:
    return {"key":key, "question":question, "reason":reason}

def build_enterprise_readiness(
    company: Mapping[str, Any], docs: Iterable[Mapping[str, Any]],
    *, as_of: date | None = None, scope: Mapping[str, Any] | None = None,
    criteria: Iterable[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Triagem sem rede: evidência disponível, lacunas e próximos passos.

    Não usa dados de outras empresas; recebe documentos já filtrados por Service.
    Nunca reclassifica documentos privados como públicos.
    """
    ref_date = as_of or date.today()
    name = str(company.get("name") or "").strip()
    if not name:
        raise ValueError("Nome da empresa não informado")
    public_fields = ("name","sector","description","cnae_principal","uf","headcount")
    profile = {k:company.get(k) for k in public_fields}
    profile["scope"] = (str(scope.get("name") or "") if scope else "empresa")
    source_docs = [d for d in docs if isinstance(d,Mapping)]
    file_types = sorted({
        PurePath(str(d.get("filename") or "")).suffix.lower()
        for d in source_docs if str(d.get("filename") or "")
    } - {""})
    classifications = sorted({str(d.get("confidentiality") or "local") for d in source_docs})
    usable_docs = [
        d for d in source_docs
        if str(d.get("status") or "").strip().lower() in
        ("ok", "extraído", "extraido", "indexado")
    ]
    inventory = {
        "count":len(source_docs),
        "usable_count":len(usable_docs),
        "file_types":file_types,
        "confidentiality":classifications,
        "documents_with_revision":sum(bool(d.get("revision_index")) for d in source_docs),
        "notes":"Inventário somente de metadados, sem expor conteúdo dos documentos.",
    }
    common_questions = []
    if not str(company.get("description") or "").strip():
        common_questions.append(_q("activities","Quais são as operações e processos executados nesta unidade?","CNAE não comprova processos efetivamente executados."))
    if not str(company.get("cnae_principal") or "").strip():
        common_questions.append(_q("cnae","Qual é o CNAE principal verificado no CONCLA/IBGE?","Usar apenas como dado de contexto, não como prova de enquadramento."))
    if company.get("headcount") is None:
        common_questions.append(_q("headcount","Quantos empregados atuam no estabelecimento e em quais funções?","SESMT/CIPA dependem de condições específicas; não inferir porte."))
    if not source_docs:
        common_questions.append(_q("sources","Quais documentos autorizados podem fundamentar o diagnóstico?","Sem documentação não há evidência suficiente para afirmações internas."))

    selected_criteria = [item for item in criteria if isinstance(item,Mapping)]
    quality_questions = [
        _q("standards" if not selected_criteria else "certification_context",
           "Quais normas/edições são alvo do projeto e há certificado ou texto licenciado?"
           if not selected_criteria else
           "Qual é o escopo da certificação e da licença dos critérios cadastrados?",
           "A edição vigente da norma não prova certificação nem sua aplicabilidade."),
    ]
    if not source_docs:
        quality_questions.append(_q("process_map","Quais POPs, indicadores, registros e auditorias existem?","Sem registros não se comprova implementação do SGQ."))
    quality_questions.extend(common_questions)
    safety_questions = [
        _q("exposures","Quais perigos, exposições e fatores de risco psicossociais foram observados por função e unidade?","A NR-01/GRO requer investigação das condições reais, não conclusão por CNAE."),
        _q("conditions","Há máquinas, eletricidade, altura, espaços confinados, inflamáveis ou outros riscos específicos?","Evitar marcar NRs como aplicáveis sem atividade e contexto."),
        _q("professional","Quem validará os levantamentos, medições e documentos técnicos pertinentes?","Software não emite laudo ou responsabilidade técnica."),
        *common_questions,
    ]
    data_questions = []
    if not source_docs:
        data_questions.append(_q("acervo","Quais documentos, formulários e planilhas autorizados devem ser importados?","GED/indicadores precisam de fontes e histórico."))
    elif not usable_docs:
        data_questions.append(_q("extract","Quais arquivos exigem correção da extração ou OCR?","Arquivo importado sem texto extraído não é evidência legível."))
    else:
        data_questions.append(_q("metrics","Quais indicadores, fórmulas, responsáveis e períodos precisam ser conferidos?","Evita gráficos e cálculos sem semântica/denominador."))
    data_questions.extend(common_questions)
    teaching_questions = [
        _q("audience","Qual público-alvo e competências precisam ser desenvolvidas?","Treinamento deve partir da necessidade e do público real."),
        _q("hours","Qual carga horária e quais critérios de avaliação são exigidos?","Duração deve ser sustentada pelo conteúdo, sem preenchimento artificial."),
        _q("instructor","Quem fará a revisão pedagógica/técnica e o piloto?","O pacote gerado é rascunho até validação."),
    ]
    if not source_docs:
        teaching_questions.append(_q("references","Quais referências didáticas autorizadas serão utilizadas?","Não criar conteúdo normativo sem fonte."))
    teaching_questions.extend(common_questions)
    # Diversas operações podem coexistir na mesma empresa. São apenas
    # hipóteses a partir da descrição declarada, nunca inferidas do CNAE.
    operation_signals = identify_declared_operations(str(company.get("description") or ""))
    by_area = {
        "qualidade": quality_questions,
        "seguranca": safety_questions,
        "dados": data_questions,
    }
    for signal in operation_signals:
        # Perguntas operacionais na frente das genéricas para aparecerem
        # na tela sem depender de exportação do JSON.
        by_area[signal["area"]].insert(0, _q(
            "operation_" + signal["id"], signal["question"], signal["reason"]
        ))
    areas={
        "qualidade":{"label":"Gestão/ISO","status":"needs_input","questions":quality_questions},
        "seguranca":{"label":"SST/NRs","status":"needs_input","questions":safety_questions},
        "dados":{"label":"GED/Formulários/Indicadores",
                 "status":"can_start_reviewable_draft" if usable_docs else "needs_input",
                 "questions":data_questions},
        "treinamento":{"label":"Cursos/Capacitação","status":"needs_input","questions":teaching_questions},
    }
    standards={key:official_standard_snapshot(code,as_of=ref_date) for key,code in {
        "iso9001":"ISO 9001","iso14001":"ISO 14001",
        "iso45001":"ISO 45001","iso19011":"ISO 19011","isoiec80079_34":"ISO/IEC 80079-34",
        "nr01":"NR-01",
    }.items()}
    # Critérios da própria empresa: usar apenas referência/edição/código.
    # Nunca exportar o resumo da cláusula licenciada ao JSON de triagem.
    selections = []
    seen = set()
    for item in selected_criteria:
        reference = str(item.get("reference") or "").strip()
        edition = str(item.get("edition") or "").strip().lstrip(":")
        code = str(item.get("code") or "").strip()
        full = (reference + ":" + edition) if edition else reference
        if (full.upper(),code) in seen:
            continue
        seen.add((full.upper(),code))
        try:
            selection = explain_standard_selection(full,as_of=ref_date)
        except ValueError:
            selection = {
                "selected_edition":full,"state":"unverified_edition",
                "guidance":"Fonte/edição cadastrada pelo consultor: conferir catálogo oficial e licença.",
                "official_url":"",
            }
        selections.append({**selection,"criterion_code":code})
    return {
        "schema_version":"1.0",
        "generated_for":ref_date.isoformat(),
        "classification":"triage_not_compliance",
        "readiness":"needs_input" if any(x["status"]=="needs_input" for x in areas.values()) else "reviewable_draft",
        "company":profile,
        "document_inventory":inventory,
        "areas":areas,
        "standard_references":standards,
        "standard_selections":selections,
        "operation_signals":operation_signals,
        "determinations":{"nr_compliance":False,"iso_certified":False,
                          "regulatory_applicability":False,"technical_signoff":False},
        "limitations":[
            "Não inferir aplicabilidade de NR por CNAE isolado.",
            "Consultar redações MTE vigentes e histórico de portarias por estabelecimento.",
            "Normas ISO/IEC licenciadas devem ser fornecidas pela titular legal.",
            "Triagem não é laudo, certificado, auditoria nem parecer profissional.",
            "Dados locais não podem sair para IA externa sem autorização específica.",
            "Vídeo narrado não integra o escopo do freela.",
        ],
    }
