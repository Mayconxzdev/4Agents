"""Pacote de revisão profissional: seleciona resultados úteis sem perder o ZIP técnico.

O ZIP é sempre rascunho, jamais aprovação comercial automática.
Nenhum documento externo é enviado para provedores nesta operação.
"""
from __future__ import annotations

from hashlib import sha256
from io import BytesIO
from pathlib import PurePosixPath
from zipfile import ZipFile, ZIP_DEFLATED
import json
import re

from docx import Document

from . import export_theme as theme

# O conjunto padrão prioriza documentos de trabalho, planilhas consolidadas e
# materiais do participante. Os resultados completos continuam no ZIP técnico.
_PROFILE: dict[str, tuple[str, ...]] = {
    "diagnostico": ("relatorio.docx",),
    "auditoria": ("checklist-auditoria.xlsx",),
    "procedimento": ("relatorio.docx",),
    "nrs": ("matriz-nrs.xlsx",),
    "gro_pgr": ("inventario-gro-pgr.xlsx", "relatorio-gro-pgr.docx"),
    "inspecao_sst": ("roteiro-inspecao-sst.xlsx",),
    "incidente_sst": ("investigacao-incidente-sst.docx",),
    "indicadores": ("painel-bi.xlsx", "relatorio-bi.docx", "dashboard-bi.png"),
    "bi_auto": ("painel-bi.xlsx", "relatorio-bi.docx", "dashboard-bi.png"),
    "cruzamento_dados": ("cruzamento-dados.xlsx", "relatorio-cruzamento.docx"),
    "consulta_documental": ("consulta-documental.xlsx", "consulta-documental.docx"),
    "preencher_modelo": (),
    "nc_5w2h": ("plano-5w2h.xlsx",),
    "formulario": ("formulario-preenchivel.docx",),
    "implantacao_sgi": ("plano-implantacao.docx", "cronograma-implantacao.xlsx"),
    "sipoc_bpmn": ("mapa-sipoc-bpmn.docx", "sipoc-processos.xlsx", "fluxograma-processos.png"),
    "capa_8d": ("capa-8d-ishikawa.docx", "capa-eficacia.xlsx"),
    "riscos_fmea": ("relatorio-fmea.docx", "matriz-riscos-fmea.xlsx"),
    "curso": (
        "plano-de-aula.docx", "apostila.pdf", "apostila.docx", "slides.pptx",
        "caderno-exercicios.docx", "avaliacao.docx", "gabarito.docx",
        "roteiro-do-instrutor.docx",
    ),
    "sintese_executiva": (),
}
_SKIP_TOOLS = {"perfil_dados", "pesquisa", "pesquisa_empresa", "normas_fontes"}


def _select_entries(archive: ZipFile, job) -> list[str]:
    available = set(archive.namelist())
    selected: list[str] = []
    for i, result in enumerate(job.results, 1):
        tool = str(result.get("tool") or "")
        if tool in _SKIP_TOOLS:
            continue
        prefix = f"{i:02d}-{tool}/"
        candidates = _PROFILE.get(tool)
        if candidates is None:
            candidates = ("relatorio.docx",)
        if tool == "preencher_modelo":
            candidates = tuple(
                name[len(prefix):] for name in sorted(available)
                if name.startswith(prefix) and name.lower().endswith(".docx")
            )
        found = [prefix + file for file in candidates if prefix + file in available]
        if not found and tool not in ("sintese_executiva", "preencher_modelo"):
            fallback = prefix + "relatorio.docx"
            if fallback in available:
                found = [fallback]
        selected.extend(found)
    # Pesquisa ou perfil isolados também devem produzir material útil.
    # Num pedido multidisciplinar, esses relatórios ficam fora do pacote resumido.
    if not selected:
        for i, result in enumerate(job.results, 1):
            fallback = f"{i:02d}-{result.get('tool')}/relatorio.docx"
            if fallback in available:
                selected.append(fallback)
    return list(dict.fromkeys(selected))


def _summary_docx(job, company, names: list[str]) -> bytes:
    doc = Document()
    theme.configure_docx(
        doc, doc_code=f"SGI-REV-{int(job.id):04d}", revision="00",
        company_name=company.name,
    )
    doc.add_heading("Resumo do trabalho para revisão", 0)
    doc.add_paragraph(f"Empresa: {company.name}")
    doc.add_paragraph(f"Trabalho #{job.id}  |  Situação: {job.status}")
    doc.add_heading("Solicitação original", 1)
    doc.add_paragraph(str(job.request_text or "")[:3500])
    doc.add_heading("Materiais preparados", 1)
    for name in names:
        doc.add_paragraph(name.replace("/", " / "), style="List Bullet")
    doc.add_heading("Pontos para a revisão profissional", 1)
    warnings = []
    for result in job.results:
        for note in result.get("quality_warnings") or []:
            if note and note not in warnings:
                warnings.append(str(note))
        if result.get("review_state") in ("requer_correcao", "pendente de insumo"):
            warnings.append(f"{result.get('label') or result.get('tool')}: requer correção ou insumo.")
        audit = (result.get("data") or {}).get("pedagogical_audit") or {}
        if "insuficiente" in str(audit.get("depth_status") or "").lower():
            warnings.append("A capacitação possui profundidade pedagógica insuficiente.")
    if job.cursor < len(job.steps):
        warnings.append("Há etapas ainda não executadas.")
    if not warnings:
        warnings.append("Revisar fontes, cálculos, aplicabilidade normativa e adequação de cada material.")
    for item in dict.fromkeys(warnings):
        doc.add_paragraph(item[:1600], style="List Bullet")
    doc.add_paragraph(
        "IMPORTANTE: este pacote é uma minuta para avaliação pela profissional responsável. "
        "Não constitui laudo, parecer, certificado, evidência de conformidade ou entrega aprovada."
    )
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def professional_package(full_zip: bytes, job, company) -> bytes:
    """Organiza ZIP pronto para revisão mantendo o ZIP técnico original disponível.

    Valida integridade e nomes, não permite paths ambíguos nem aprova etapas
    pendentes. Usa um allowlist de documentos por capacidade executada.
    """
    output = BytesIO()
    with ZipFile(BytesIO(full_zip)) as archive:
        if archive.testzip() is not None:
            raise ValueError("O pacote técnico tem arquivo corrompido.")
        selected = _select_entries(archive, job)
        if not selected:
            raise ValueError("Nenhum material profissional foi gerado neste trabalho.")
        with ZipFile(output, "w", ZIP_DEFLATED) as result:
            rows = []
            for index, filename in enumerate(selected, 1):
                original = PurePosixPath(filename)
                if original.is_absolute() or ".." in original.parts or "\\" in filename:
                    raise ValueError("Nome de arquivo de entrega inválido.")
                raw = archive.read(filename)
                if not raw:
                    raise ValueError("Documento de entrega vazio.")
                target = f"Materiais/{filename}"
                result.writestr(target, raw)
                rows.append({
                    "arquivo": target, "bytes": len(raw), "sha256": sha256(raw).hexdigest(),
                })
            summary = _summary_docx(job, company, [row["arquivo"] for row in rows])
            result.writestr("RESUMO-PARA-REVISAO.docx", summary)
            readme = (
                f"PORTAL SGI - PACOTE PARA REVISAO PROFISSIONAL\n"
                f"Empresa: {company.name}\nTrabalho: #{job.id}\n"
                f"Status: {job.status}\nArquivos: {len(rows)}\n\n"
                "Este conjunto NAO foi aprovado automaticamente.\n"
                "Confira pendencias, fontes, numeros, normas e adequacao de cada documento.\n"
                "O pacote tecnico completo permanece disponivel separadamente.\n"
            )
            result.writestr("LEIA-ME.txt", readme.encode("utf-8"))
            result.writestr(
                "MANIFESTO-ARQUIVOS.json",
                json.dumps({
                    "tipo": "revisao_profissional",
                    "empresa": company.name, "trabalho_id": job.id,
                    "aprovacao_automatica": False,
                    "arquivos": rows,
                }, ensure_ascii=False, indent=2).encode("utf-8")
            )
    return output.getvalue()
