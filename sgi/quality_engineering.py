"""Professional Quality Engineering & QMS capabilities for Agent 01.

Implements deterministic, auditable methodologies aligned with ISO 9001/19011,
AIAG-VDA FMEA (Action Priority), AIAG SPC (I-MR, X-bar/R, Cp/Cpk/Pp/Ppk),
AIAG MSA 4th ed. (Gauge R&R), SIPOC/BPMN 2.0, 5 Whys, Ishikawa 6M, 8D/CAPA
with effectiveness verification, and PDCA implementation roadmaps.
"""
from __future__ import annotations

import math
import re
import statistics
from collections import defaultdict
from datetime import date, timedelta
from html import escape
from pathlib import Path
from typing import Any

from .document_extractor import extract_corpus
from .evidence import normalize

# AIAG / ISO 7870-2 SPC constants by subgroup size n (2..10)
SPC_CONSTANTS: dict[int, dict[str, float]] = {
    2: {'d2': 1.128, 'A2': 1.880, 'D3': 0.0, 'D4': 3.267},
    3: {'d2': 1.693, 'A2': 1.023, 'D3': 0.0, 'D4': 2.574},
    4: {'d2': 2.059, 'A2': 0.729, 'D3': 0.0, 'D4': 2.282},
    5: {'d2': 2.326, 'A2': 0.577, 'D3': 0.0, 'D4': 2.114},
    6: {'d2': 2.534, 'A2': 0.483, 'D3': 0.0, 'D4': 2.004},
    7: {'d2': 2.704, 'A2': 0.419, 'D3': 0.076, 'D4': 1.924},
    8: {'d2': 2.847, 'A2': 0.373, 'D3': 0.136, 'D4': 1.864},
    9: {'d2': 2.970, 'A2': 0.337, 'D3': 0.184, 'D4': 1.816},
    10: {'d2': 3.078, 'A2': 0.308, 'D3': 0.223, 'D4': 1.777},
}

# AIAG MSA 4th ed. K1 (trials), K2 (appraisers), K3 (parts) — 1/d2* factors (standard deviation scale)
MSA_K1: dict[int, float] = {2: 0.8862, 3: 0.5908, 4: 0.4857, 5: 0.4299}
MSA_K2: dict[int, float] = {2: 0.7071, 3: 0.5231, 4: 0.4467, 5: 0.4030}
MSA_K3: dict[int, float] = {
    2: 0.7071, 3: 0.5231, 4: 0.4467, 5: 0.4030,
    6: 0.3742, 7: 0.3534, 8: 0.3375, 9: 0.3249, 10: 0.3146,
}

ISHIKAWA_6M = (
    ('Método', r'\b(procedimento|metodo|instrucao|padrao|processo|fluxo|norma|checklist|etapa|rotina|criterio)\b'),
    ('Mão de obra', r'\b(treinamento|capacitacao|operador|equipe|responsavel|tecnico|erro humano|competencia|turno|colaborador)\b'),
    ('Máquina', r'\b(maquina|equipamento|manutencao|vedacao|motor|ferramenta|sistema|software|geladeira|caixa termica|veiculo)\b'),
    ('Material', r'\b(material|insumo|peca|fornecedor|etiqueta|frasco|embalagem|materia prima|lote|componente)\b'),
    ('Medição', r'\b(medicao|calibracao|termometro|instrumento|inspecao|amostra|ensaio|teste|indicador|registro|tolerancia)\b'),
    ('Meio ambiente', r'\b(temperatura|umidade|ambiente|iluminacao|ruido|poeira|local|instalacao|armazenamento|clima|limpeza)\b'),
)


def _to_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(value) else None
    text = str(value).strip().replace('%', '').replace(' ', '')
    if not text:
        return None
    if ',' in text and '.' in text:
        if text.rfind(',') > text.rfind('.'):
            text = text.replace('.', '').replace(',', '.')
        else:
            text = text.replace(',', '')
    elif ',' in text:
        text = text.replace(',', '.')
    try:
        val = float(text)
        return val if math.isfinite(val) else None
    except ValueError:
        return None


def compute_fmea_ap(severity: int, occurrence: int, detection: int) -> str:
    """AIAG-VDA FMEA Action Priority (AP): 'Alta' (H), 'Média' (M), 'Baixa' (L)."""
    s = max(1, min(10, int(severity)))
    o = max(1, min(10, int(occurrence)))
    d = max(1, min(10, int(detection)))

    if s >= 9:
        if o >= 6:
            return 'Alta'
        if o >= 4:
            return 'Alta' if d >= 2 else 'Média'
        if o >= 2:
            return 'Alta' if d >= 5 else 'Média'
        return 'Baixa'
    if s >= 7:
        if o >= 8:
            return 'Alta'
        if o >= 6:
            return 'Alta' if d >= 2 else 'Média'
        if o >= 4:
            return 'Alta' if d >= 5 else 'Média'
        if o >= 2:
            return 'Média' if d >= 5 else 'Baixa'
        return 'Baixa'
    if s >= 5:
        if o >= 8:
            return 'Alta' if d >= 5 else 'Média'
        if o >= 6:
            return 'Alta' if d >= 7 else 'Média'
        if o >= 4:
            return 'Média' if d >= 5 else 'Baixa'
        return 'Baixa'
    if s >= 2:
        if o >= 8 and d >= 7:
            return 'Média'
        if o >= 6 and d >= 8:
            return 'Média'
        return 'Baixa'
    return 'Baixa'


def compute_spc(
    values: list[float],
    *,
    subgroup_size: int = 1,
    lsl: float | None = None,
    usl: float | None = None,
    target: float | None = None,
    label: str = 'Característica medida',
) -> dict[str, Any]:
    """Deterministic SPC (I-MR for n=1 or X-bar/R for n=2..10) + Cp/Cpk/Pp/Ppk."""
    clean = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    n = int(subgroup_size or 1)
    if n < 1 or n > 10:
        raise ValueError('Tamanho de subgrupo SPC deve estar entre 1 e 10.')
    if n == 1 and len(clean) < 5:
        raise ValueError('SPC I-MR requer pelo menos 5 medições numéricas.')
    if n > 1 and len(clean) < n * 3:
        raise ValueError(f'SPC X-bar/R (n={n}) requer pelo menos {n * 3} medições ({3} subgrupos completos).')

    overall_mean = statistics.fmean(clean)
    sigma_overall = statistics.stdev(clean) if len(clean) >= 2 else 0.0

    if n == 1:
        chart_type = 'I-MR'
        mrs = [abs(clean[i] - clean[i - 1]) for i in range(1, len(clean))]
        mr_bar = statistics.fmean(mrs)
        d2 = SPC_CONSTANTS[2]['d2']
        sigma_within = mr_bar / d2
        cl_x = overall_mean
        ucl_x = cl_x + (3.0 / d2) * mr_bar
        lcl_x = cl_x - (3.0 / d2) * mr_bar
        cl_r = mr_bar
        ucl_r = SPC_CONSTANTS[2]['D4'] * mr_bar
        lcl_r = SPC_CONSTANTS[2]['D3'] * mr_bar
        series_x = clean
        series_r = mrs
    else:
        chart_type = f'X-bar/R (n={n})'
        subgroups = [clean[i:i + n] for i in range(0, len(clean) - (len(clean) % n), n)]
        x_bars = [statistics.fmean(g) for g in subgroups]
        ranges = [max(g) - min(g) for g in subgroups]
        const = SPC_CONSTANTS[n]
        cl_x = statistics.fmean(x_bars)
        cl_r = statistics.fmean(ranges)
        ucl_x = cl_x + const['A2'] * cl_r
        lcl_x = cl_x - const['A2'] * cl_r
        ucl_r = const['D4'] * cl_r
        lcl_r = const['D3'] * cl_r
        sigma_within = cl_r / const['d2']
        series_x = x_bars
        series_r = ranges

    ooc_x = [i + 1 for i, v in enumerate(series_x) if v > ucl_x or v < lcl_x]
    ooc_r = [i + 1 for i, v in enumerate(series_r) if v > ucl_r or v < lcl_r]

    # Nelson Rule 2: 7+ consecutive points on the same side of CL
    runs = []
    streak = 0
    last_side = 0
    for idx, v in enumerate(series_x, 1):
        side = 1 if v > cl_x else (-1 if v < cl_x else 0)
        if side != 0 and side == last_side:
            streak += 1
        else:
            streak = 1 if side != 0 else 0
            last_side = side
        if streak == 7:
            runs.append(idx)

    capability: dict[str, float | None] = {'cp': None, 'cpk': None, 'pp': None, 'ppk': None}
    if lsl is not None and usl is not None and usl > lsl:
        if sigma_within > 0:
            capability['cp'] = round((usl - lsl) / (6.0 * sigma_within), 4)
            capability['cpk'] = round(min((usl - overall_mean) / (3.0 * sigma_within), (overall_mean - lsl) / (3.0 * sigma_within)), 4)
        if sigma_overall > 0:
            capability['pp'] = round((usl - lsl) / (6.0 * sigma_overall), 4)
            capability['ppk'] = round(min((usl - overall_mean) / (3.0 * sigma_overall), (overall_mean - lsl) / (3.0 * sigma_overall)), 4)
    elif usl is not None and sigma_within > 0:
        capability['cpk'] = round((usl - overall_mean) / (3.0 * sigma_within), 4)
        if sigma_overall > 0:
            capability['ppk'] = round((usl - overall_mean) / (3.0 * sigma_overall), 4)
    elif lsl is not None and sigma_within > 0:
        capability['cpk'] = round((overall_mean - lsl) / (3.0 * sigma_within), 4)
        if sigma_overall > 0:
            capability['ppk'] = round((overall_mean - lsl) / (3.0 * sigma_overall), 4)

    stable = not ooc_x and not ooc_r and not runs
    interpretation = (
        'Processo estatisticamente estável na amostra analisada (sem pontos fora dos limites nem tendências de 7+ pontos).'
        if stable else
        f'Sinais de causa especial detectados: pontos fora de controle na carta principal={ooc_x or "nenhum"}, '
        f'carta de amplitude={ooc_r or "nenhum"}, sequências 7+ pontos={runs or "nenhuma"}.'
    )
    if capability['cpk'] is not None:
        cpk = capability['cpk']
        cap_label = 'capaz (Cpk >= 1,33)' if cpk >= 1.33 else ('marginal (1,00 <= Cpk < 1,33)' if cpk >= 1.0 else 'incapaz (Cpk < 1,00)')
        interpretation += f' Capabilidade de curto prazo: Cpk={cpk:.2f} ({cap_label}).'

    return {
        'label': label,
        'chart_type': chart_type,
        'sample_count': len(clean),
        'subgroup_size': n,
        'mean': round(overall_mean, 4),
        'sigma_within': round(sigma_within, 4),
        'sigma_overall': round(sigma_overall, 4),
        'cl_x': round(cl_x, 4),
        'ucl_x': round(ucl_x, 4),
        'lcl_x': round(lcl_x, 4),
        'cl_r': round(cl_r, 4),
        'ucl_r': round(ucl_r, 4),
        'lcl_r': round(lcl_r, 4),
        'lsl': lsl,
        'usl': usl,
        'target': target,
        'series_x': [round(v, 4) for v in series_x],
        'series_r': [round(v, 4) for v in series_r],
        'out_of_control_x': ooc_x,
        'out_of_control_r': ooc_r,
        'nelson_runs': runs,
        'stable': stable,
        'capability': capability,
        'interpretation': interpretation,
    }


def compute_msa_grr(
    measurements: list[dict[str, Any]],
    *,
    tolerance: float | None = None,
    label: str = 'Estudo MSA Gauge R&R',
) -> dict[str, Any]:
    """AIAG 4th ed. Average & Range Gauge R&R (Repeatability & Reproducibility)."""
    grouped: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    parts_set: set[str] = set()
    appraisers_set: set[str] = set()
    for row in measurements:
        part = str(row.get('part') or '').strip()
        app = str(row.get('appraiser') or '').strip()
        val = _to_float(row.get('value'))
        if not part or not app or val is None:
            continue
        grouped[app][part].append(val)
        parts_set.add(part)
        appraisers_set.add(app)

    k = len(appraisers_set)
    p = len(parts_set)
    if k < 2 or p < 2:
        raise ValueError('MSA Gauge R&R requer pelo menos 2 operadores e 2 peças.')

    trials_counts = {len(vals) for app_map in grouped.values() for vals in app_map.values()}
    if not trials_counts or min(trials_counts) < 2:
        raise ValueError('MSA Gauge R&R requer pelo menos 2 repetições (medições) por peça/operador.')
    r = min(trials_counts)
    if r not in MSA_K1 or k not in MSA_K2:
        raise ValueError(f'Estudo fora da tabela padrão AIAG (operadores={k}, repetições={r}).')

    app_means: dict[str, float] = {}
    app_r_bars: dict[str, float] = {}
    part_values: dict[str, list[float]] = defaultdict(list)

    for app in sorted(appraisers_set):
        all_vals = []
        ranges = []
        for part in sorted(parts_set):
            vals = grouped[app].get(part, [])[:r]
            if len(vals) < r:
                raise ValueError('Estudo MSA desbalanceado: todos os operadores devem medir todas as peças o mesmo número de vezes.')
            all_vals.extend(vals)
            part_values[part].extend(vals)
            ranges.append(max(vals) - min(vals))
        app_means[app] = statistics.fmean(all_vals)
        app_r_bars[app] = statistics.fmean(ranges)

    r_double_bar = statistics.fmean(app_r_bars.values())
    ucl_r = SPC_CONSTANTS[min(10, r)]['D4'] * r_double_bar
    x_diff = max(app_means.values()) - min(app_means.values())
    part_means = {part: statistics.fmean(vals) for part, vals in part_values.items()}
    rp = max(part_means.values()) - min(part_means.values())

    k1 = MSA_K1[r]
    k2 = MSA_K2[k]
    k3 = MSA_K3.get(p, MSA_K3[10])

    ev = r_double_bar * k1
    av_sq = (x_diff * k2) ** 2 - ((ev ** 2) / (p * r))
    av = math.sqrt(av_sq) if av_sq > 0 else 0.0
    grr = math.sqrt(ev ** 2 + av ** 2)
    pv = rp * k3
    tv = math.sqrt(grr ** 2 + pv ** 2)

    pct_ev = (ev / tv * 100.0) if tv > 0 else 0.0
    pct_av = (av / tv * 100.0) if tv > 0 else 0.0
    pct_grr = (grr / tv * 100.0) if tv > 0 else 0.0
    pct_pv = (pv / tv * 100.0) if tv > 0 else 0.0
    pct_tol = ((6.0 * grr) / tolerance * 100.0) if (tolerance and tolerance > 0) else None
    ndc = int(1.41 * (pv / grr)) if grr > 0 else 99

    ref_metric = pct_tol if pct_tol is not None else pct_grr
    if ref_metric < 10.0 and ndc >= 5:
        status = 'Aceitável (< 10% e ndc >= 5)'
    elif ref_metric <= 30.0:
        status = 'Condicional / Marginal (10% a 30% — avaliar criticidade e custo)'
    else:
        status = 'Inaceitável (> 30% ou resolução insuficiente — requer ação no sistema de medição)'

    return {
        'label': label,
        'method': 'AIAG 4ª ed. Média e Amplitude (Average & Range)',
        'appraisers': k,
        'parts': p,
        'trials': r,
        'r_double_bar': round(r_double_bar, 5),
        'ucl_r': round(ucl_r, 5),
        'x_diff': round(x_diff, 5),
        'rp': round(rp, 5),
        'ev': round(ev, 5),
        'av': round(av, 5),
        'grr': round(grr, 5),
        'pv': round(pv, 5),
        'tv': round(tv, 5),
        'pct_ev': round(pct_ev, 2),
        'pct_av': round(pct_av, 2),
        'pct_grr': round(pct_grr, 2),
        'pct_pv': round(pct_pv, 2),
        'pct_tolerance': round(pct_tol, 2) if pct_tol is not None else None,
        'tolerance': tolerance,
        'ndc': ndc,
        'status': status,
        'appraiser_means': {app: round(val, 4) for app, val in app_means.items()},
    }


def generate_bpmn_and_mermaid(processes: list[dict[str, Any]], relationships: list[dict[str, Any]]) -> tuple[str, str]:
    """Generate both clean Mermaid flowchart syntax and valid BPMN 2.0 XML."""
    node_ids: dict[str, str] = {}
    mmd_lines = ['flowchart LR', '    START((Início))']
    for idx, proc in enumerate(processes, 1):
        nid = f'P{idx}'
        node_ids[proc['name']] = nid
        safe_lbl = proc['name'].replace('"', "'")
        owner = str(proc.get('responsible_hypothesis') or proc.get('owner') or '').replace('"', "'")
        mmd_lines.append(f'    {nid}["{safe_lbl}\\n({owner})"]')
    mmd_lines.append('    END(((Fim)))')

    incoming = set()
    outgoing = set()
    edges: list[tuple[str, str, str]] = []
    for rel in relationships:
        src = node_ids.get(rel.get('from_process', ''))
        dst = node_ids.get(rel.get('to_process', ''))
        if src and dst and src != dst:
            lbl = str(rel.get('item') or '')[:45].replace('"', "'")
            edges.append((src, dst, lbl))
            outgoing.add(src)
            incoming.add(dst)

    if not edges and len(processes) >= 2:
        for i in range(len(processes) - 1):
            src = f'P{i + 1}'
            dst = f'P{i + 2}'
            edges.append((src, dst, 'sequência documentada'))
            outgoing.add(src)
            incoming.add(dst)

    for nid in node_ids.values():
        if nid not in incoming:
            mmd_lines.append(f'    START --> {nid}')
    for src, dst, lbl in edges:
        if lbl:
            mmd_lines.append(f'    {src} -->|"{lbl}"| {dst}')
        else:
            mmd_lines.append(f'    {src} --> {dst}')
    for nid in node_ids.values():
        if nid not in outgoing:
            mmd_lines.append(f'    {nid} --> END')
    mermaid_text = '\n'.join(mmd_lines)

    # BPMN 2.0 XML
    xml_parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" id="Defs_PortalSGI" targetNamespace="http://portalsgi.local/bpmn">',
        '  <bpmn:process id="Process_SGI" isExecutable="false">',
        '    <bpmn:startEvent id="StartEvent_1" name="Início" />',
    ]
    for proc in processes:
        nid = node_ids[proc['name']]
        xml_parts.append(f'    <bpmn:task id="{nid}" name="{escape(proc["name"])}" />')
    xml_parts.append('    <bpmn:endEvent id="EndEvent_1" name="Fim" />')
    flow_i = 1
    for nid in node_ids.values():
        if nid not in incoming:
            xml_parts.append(f'    <bpmn:sequenceFlow id="Flow_{flow_i}" sourceRef="StartEvent_1" targetRef="{nid}" />')
            flow_i += 1
    for src, dst, lbl in edges:
        xml_parts.append(f'    <bpmn:sequenceFlow id="Flow_{flow_i}" name="{escape(lbl)}" sourceRef="{src}" targetRef="{dst}" />')
        flow_i += 1
    for nid in node_ids.values():
        if nid not in outgoing:
            xml_parts.append(f'    <bpmn:sequenceFlow id="Flow_{flow_i}" sourceRef="{nid}" targetRef="EndEvent_1" />')
            flow_i += 1
    xml_parts.extend(['  </bpmn:process>', '</bpmn:definitions>'])
    return mermaid_text, '\n'.join(xml_parts)


def build_sipoc_bpmn(
    docs: list[Any],
    folder: Path | None,
    sources: list[dict[str, Any]],
    company: Any,
    *,
    job_ctx: dict[str, Any] | None = None,
    enterprise_memory: list[dict[str, Any]] | None = None,
    guided_answers: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build complete SIPOC matrix + interdependencies + Mermaid + BPMN 2.0 XML."""
    from .deterministic_work import derive_work

    upstream = (job_ctx or {}).get('upstream_data') or {}
    proc_data = upstream.get('processos') if isinstance(upstream.get('processos'), dict) else None
    missing_questions: list[dict[str, Any]] = []
    if not proc_data or not proc_data.get('processes'):
        derived = derive_work(
            'processos', docs, folder, sources, company,
            job_ctx=job_ctx, enterprise_memory=enterprise_memory, guided_answers=guided_answers,
        )
        proc_data = derived['data']
        missing_questions.extend(derived.get('missing_questions') or [])

    processes = list(proc_data.get('processes') or [])
    relationships = list(proc_data.get('relationships') or [])

    # Build supplier/customer mapping from relationships
    suppliers_by_proc: dict[str, list[str]] = defaultdict(list)
    customers_by_proc: dict[str, list[str]] = defaultdict(list)
    for rel in relationships:
        src = rel.get('from_process', '')
        dst = rel.get('to_process', '')
        if src and dst:
            suppliers_by_proc[dst].append(src)
            customers_by_proc[src].append(dst)

    sipoc_rows = []
    for p in processes:
        name = p['name']
        sipoc_rows.append({
            'process': name,
            'suppliers': list(dict.fromkeys(suppliers_by_proc.get(name) or ['Fornecedor / Área solicitante (confirmar)'])),
            'inputs': list(p.get('inputs') or []),
            'activities': p.get('purpose') or name,
            'outputs': list(p.get('outputs') or []),
            'customers': list(dict.fromkeys(customers_by_proc.get(name) or ['Cliente interno/externo (confirmar)'])),
            'owner': p.get('responsible_hypothesis') or 'A confirmar na revisão',
            'source_ids': list(p.get('source_ids') or []),
        })

    mermaid_code, bpmn_xml = generate_bpmn_and_mermaid(processes, relationships)
    data = {
        'company': getattr(company, 'name', ''),
        'sipoc': sipoc_rows,
        'relationships': relationships,
        'mermaid': mermaid_code,
        'bpmn_xml': bpmn_xml,
        'uncertainties': list(proc_data.get('uncertainties') or [])[:15],
    }
    return {
        'data': data,
        'review_state': 'aguardando revisão',
        'quality_warnings': [],
        'missing_questions': missing_questions,
        'quality_gate': {'method': 'SIPOC + BPMN 2.0 determinístico', 'attempts': 1, 'retried': False},
    }


def build_implementation_plan(
    docs: list[Any],
    folder: Path | None,
    sources: list[dict[str, Any]],
    company: Any,
    *,
    prompt: str = '',
    job_ctx: dict[str, Any] | None = None,
    guided_answers: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build PDCA SGI implementation roadmap, schedule (weeks/dates) and improvement plan."""
    guided = guided_answers or {}
    upstream = (job_ctx or {}).get('upstream_data') or {}
    diag = upstream.get('diagnostico') if isinstance(upstream.get('diagnostico'), dict) else {}
    matriz = upstream.get('matriz') if isinstance(upstream.get('matriz'), dict) else {}
    procs = upstream.get('processos') if isinstance(upstream.get('processos'), dict) else {}

    start_raw = str(guided.get('implementation_start_date') or '').strip()
    start_dt = date.today()
    missing_questions: list[dict[str, Any]] = []
    if start_raw:
        try:
            start_dt = date.fromisoformat(start_raw)
        except ValueError:
            pass
    else:
        missing_questions.append({
            'key': 'implementation_start_date',
            'label': 'Data de início prevista para o cronograma de implantação (AAAA-MM-DD)',
            'reason': 'Usada a data atual como referência provisória de cronograma; informe a data oficial de kick-off.',
            'field_type': 'date',
            'default': date.today().isoformat(),
            'options': [],
        })

    sponsor = str(guided.get('implementation_sponsor') or 'Direção / Coordenação da Qualidade (confirmar)').strip()
    diag_gaps = [c['area'] for c in (diag.get('checks') or []) if not c.get('source_ids')]
    proc_count = len(procs.get('processes') or [])
    crit_count = len(matriz.get('rows') or [])

    phases = [
        {
            'phase': 'Fase 1 — Plan (Contexto, Escopo e Diagnóstico)',
            'weeks': (1, 3),
            'objective': 'Validar escopo, partes interessadas, contexto organizacional e lacunas documentais.',
            'deliverables': [
                'Escopo e contexto organizacional validados',
                f'Fechamento de lacunas iniciais ({", ".join(diag_gaps[:3]) or "evidências mapeadas"})',
                'Cronograma mestre aprovado com a direção',
            ],
            'owner': sponsor,
        },
        {
            'phase': 'Fase 2 — Plan/Do (Processos, Riscos e Documentação)',
            'weeks': (4, 8),
            'objective': 'Estruturar SIPOC/fluxogramas, matriz de riscos/oportunidades e procedimentos críticos.',
            'deliverables': [
                f'Mapa de processos e interdependências ({proc_count or "a mapear"} processos)',
                'Matriz de riscos/oportunidades e controles operacionais',
                'Políticas, POPs e formulários aprovados e versionados',
            ],
            'owner': sponsor,
        },
        {
            'phase': 'Fase 3 — Do (Implantação Operacional e Capacitação)',
            'weeks': (9, 13),
            'objective': 'Treinar equipes nos procedimentos vigentes e coletar registros e indicadores.',
            'deliverables': [
                'Registros de capacitação por função',
                'Coleta regular de formulários e indicadores da qualidade',
                'Aplicação controlada em campo com acompanhamento',
            ],
            'owner': 'Lideranças de Processo',
        },
        {
            'phase': 'Fase 4 — Check (Auditoria Interna e Análise Crítica)',
            'weeks': (14, 16),
            'objective': f'Executar auditoria interna ({crit_count or "critérios autorizados a cadastrar"}) e análise crítica pela direção.',
            'deliverables': [
                'Relatório de auditoria interna com evidências rastreáveis',
                'Registro de não conformidades e investigação de causas',
                'Ata de análise crítica pela direção',
            ],
            'owner': 'Auditor Interno / Qualidade',
        },
        {
            'phase': 'Fase 5 — Act (CAPA, Melhoria Contínua e Verificação de Eficácia)',
            'weeks': (17, 20),
            'objective': 'Tratar desvios (5W2H/8D), verificar eficácia das ações e consolidar melhoria contínua.',
            'deliverables': [
                'Planos de ação corretiva encerrados com evidência de eficácia',
                'Plano anual de melhoria contínua',
                'Prontidão revisada pelo consultor antes de qualquer auditoria externa',
            ],
            'owner': sponsor,
        },
    ]

    schedule = []
    for p in phases:
        w1, w2 = p['weeks']
        d1 = start_dt + timedelta(weeks=w1 - 1)
        d2 = start_dt + timedelta(weeks=w2) - timedelta(days=1)
        schedule.append({
            'phase': p['phase'],
            'start_week': w1,
            'end_week': w2,
            'start_date': d1.isoformat(),
            'end_date': d2.isoformat(),
            'objective': p['objective'],
            'deliverables': p['deliverables'],
            'owner': p['owner'],
            'status': 'planejada',
        })

    data = {
        'company': getattr(company, 'name', ''),
        'methodology': 'PDCA (ISO 9001 / ISO 19011 — sem declaração de certificação)',
        'start_date': start_dt.isoformat(),
        'total_weeks': 20,
        'schedule': schedule,
        'improvement_actions': [
            f'Priorizar evidências para: {area}' for area in (diag_gaps or ['Monitoramento de indicadores', 'Gestão de mudanças e eficácia'])
        ],
        'uncertainties': [
            'Cronograma de referência (20 semanas); ajustar prazos conforme porte, disponibilidade da equipe e escopo contratado.',
            'Este plano não substitui auditoria de certificação nem emite parecer de conformidade.',
        ],
    }
    return {
        'data': data,
        'review_state': 'aguardando revisão',
        'quality_warnings': [],
        'missing_questions': missing_questions,
        'quality_gate': {'method': 'plano PDCA determinístico', 'attempts': 1, 'retried': False},
    }


def _classify_ishikawa_6m(text: str) -> str:
    norm = normalize(text)
    for category, pat in ISHIKAWA_6M:
        if re.search(pat, norm):
            return category
    return 'Método'


def build_capa_8d(
    docs: list[Any],
    folder: Path | None,
    sources: list[dict[str, Any]],
    company: Any,
    *,
    job_ctx: dict[str, Any] | None = None,
    enterprise_memory: list[dict[str, Any]] | None = None,
    guided_answers: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build structured 5 Whys, Ishikawa 6M, 8D report, CAPA and effectiveness criteria."""
    from .deterministic_work import derive_work

    upstream = (job_ctx or {}).get('upstream_data') or {}
    nc_data = upstream.get('nc_5w2h') if isinstance(upstream.get('nc_5w2h'), dict) else None
    missing_questions: list[dict[str, Any]] = []
    if not nc_data or not nc_data.get('findings'):
        derived = derive_work(
            'nc_5w2h', docs, folder, sources, company,
            job_ctx=job_ctx, enterprise_memory=enterprise_memory, guided_answers=guided_answers,
        )
        nc_data = derived['data']
        missing_questions.extend(derived.get('missing_questions') or [])

    findings = list(nc_data.get('findings') or [])
    guided = guided_answers or {}
    team_members = str(guided.get('capa_team') or 'Coordenação da Qualidade; Responsável da Área; Técnico Operacional (confirmar)').strip()
    cases_8d = []
    ishikawa_global: dict[str, list[str]] = {cat: [] for cat, _ in ISHIKAWA_6M}

    for idx, f in enumerate(findings[:8], 1):
        act = f.get('action_5w2h') or {}
        cause_hint = str(f.get('root_cause_hypothesis') or '').strip()
        evidence = str(f.get('evidence_summary') or '').strip()
        cat = _classify_ishikawa_6m(f"{f['title']} {f['description']} {cause_hint}")
        cause_label = cause_hint if not cause_hint.lower().startswith('causa raiz pendente') else f'Investigar: {f["title"]}'
        if cause_label not in ishikawa_global[cat]:
            ishikawa_global[cat].append(cause_label[:140])

        five_whys = [
            {'level': 1, 'question': f'Por que ocorreu "{f["title"]}"?', 'answer': cause_hint, 'verified': False},
            {'level': 2, 'question': 'Por que o controle atual não preveniu ou detectou antes?', 'answer': f'Evidência observada: {evidence}. Verificar falha de barreira/inspeção.', 'verified': False},
            {'level': 3, 'question': 'Por que o procedimento ou rotina permitiu essa condição?', 'answer': 'Pendente de confirmação com os executores do processo (entrevista em campo).', 'verified': False},
            {'level': 4, 'question': 'Qual fator sistêmico (treinamento, manutenção, medição ou método) contribuiu?', 'answer': f'Categoria 6M candidata: {cat} (confirmar na investigação).', 'verified': False},
            {'level': 5, 'question': 'Qual causa raiz sistêmica deve ser eliminada para evitar recorrência?', 'answer': 'A confirmar pela equipe multidisciplinar antes do encerramento do 8D.', 'verified': False},
        ]

        cases_8d.append({
            'case_id': f'8D-{idx:02d}',
            'finding_title': f['title'],
            'severity': f.get('severity', 'média'),
            'source_ids': list(f.get('source_ids') or []),
            'd1_team': team_members,
            'd2_problem': f"{f['description']} | Evidência: {evidence}",
            'd3_containment': f"Contenção imediata sugerida: segregar/bloquear recorrência em {act.get('where', 'área afetada')} até correção definitiva.",
            'd4_root_cause': {
                'ishikawa_category': cat,
                'five_whys': five_whys,
                'confirmed': False,
            },
            'd5_permanent_actions': act.get('what', ''),
            'd6_implementation_5w2h': act,
            'd7_prevention': f"Atualizar procedimento, checklist e treinamento aplicáveis à categoria {cat} para prevenir recorrência em processos similares.",
            'd8_effectiveness_verification': {
                'status': 'pendente',
                'criteria': f"Zero recorrência de \"{f['title'][:80]}\" por 30 dias após implantação + evidência documental arquivada.",
                'verified_by': '',
                'verified_at': '',
            },
        })

    data = {
        'company': getattr(company, 'name', ''),
        'cases_8d': cases_8d,
        'ishikawa_6m': ishikawa_global,
        'uncertainties': [
            'Hipóteses de 5 Porquês e Ishikawa 6M exigem confirmação pela equipe multidisciplinar antes do fechamento.',
            'Nenhuma ação é marcada como eficaz sem verificação humana registrada.',
        ],
    }
    return {
        'data': data,
        'review_state': 'aguardando revisão',
        'quality_warnings': [],
        'missing_questions': missing_questions,
        'quality_gate': {'method': 'CAPA / 8D / 5 Porquês / Ishikawa 6M determinístico', 'attempts': 1, 'retried': False},
    }


def build_risks_fmea(
    docs: list[Any],
    folder: Path | None,
    sources: list[dict[str, Any]],
    company: Any,
    *,
    job_ctx: dict[str, Any] | None = None,
    enterprise_memory: list[dict[str, Any]] | None = None,
    guided_answers: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build ISO 9001 6.1 Risks/Opportunities + AIAG-VDA FMEA with deterministic RPN and AP."""
    corpus = extract_corpus(docs, folder, sources)
    upstream = (job_ctx or {}).get('upstream_data') or {}
    fmea_rows: list[dict[str, Any]] = []
    opportunities: list[dict[str, Any]] = []
    seen = set()

    def add_fmea(
        process_step: str,
        failure_mode: str,
        effect: str,
        cause: str,
        controls: str,
        s: int,
        o: int,
        d: int,
        action: str,
        source_ids: list[int],
        *,
        scored_from_source: bool = False,
    ):
        key = normalize(f'{process_step} {failure_mode}')
        if not failure_mode or key in seen or len(fmea_rows) >= 25:
            return
        seen.add(key)
        s = max(1, min(10, int(s)))
        o = max(1, min(10, int(o)))
        d = max(1, min(10, int(d)))
        ap = compute_fmea_ap(s, o, d)
        fmea_rows.append({
            'process_step': process_step[:140],
            'failure_mode': failure_mode[:200],
            'effect': effect[:240],
            'cause': cause[:240],
            'current_controls': controls[:240],
            'severity': s,
            'occurrence': o,
            'detection': d,
            'rpn': s * o * d,
            'action_priority': ap,
            'recommended_action': action[:280],
            'scored_from_source': scored_from_source,
            'source_ids': list(source_ids),
        })

    # 1. Explicit FMEA / Risk tables in attached documents
    for tbl in corpus['tables']:
        headers = tbl['headers']
        pick = lambda pat: next((h for h in headers if re.search(pat, normalize(h))), None)
        fm_col = pick(r'\b(modo de falha|risco|falha|perigo)\b')
        if not fm_col:
            continue
        proc_col = pick(r'\b(processo|etapa|item|funcao)\b')
        eff_col = pick(r'\b(efeito|impacto|consequencia)\b')
        cause_col = pick(r'\b(causa|origem)\b')
        ctrl_col = pick(r'\b(controle|barreira|deteccao atual)\b')
        s_col = pick(r'^(s|sev|severidade)$')
        o_col = pick(r'^(o|oco|ocorrencia|probabilidade)$')
        d_col = pick(r'^(d|det|deteccao)$')
        act_col = pick(r'\b(acao|tratamento|mitigacao|recomendacao)\b')
        for row in tbl['rows'][:20]:
            fm = row.get(fm_col, '').strip()
            if not fm:
                continue
            sv = int(_to_float(row.get(s_col)) or 6) if s_col else 6
            ov = int(_to_float(row.get(o_col)) or 4) if o_col else 4
            dv = int(_to_float(row.get(d_col)) or 5) if d_col else 5
            scored = bool(s_col and o_col and d_col and row.get(s_col) and row.get(o_col) and row.get(d_col))
            add_fmea(
                row.get(proc_col, tbl['title']) if proc_col else tbl['title'],
                fm,
                row.get(eff_col, 'Impacto operacional ou de conformidade (confirmar)') if eff_col else 'Impacto operacional ou de conformidade (confirmar)',
                row.get(cause_col, 'Causa a confirmar com a equipe') if cause_col else 'Causa a confirmar com a equipe',
                row.get(ctrl_col, 'Controle atual a confirmar') if ctrl_col else 'Controle atual a confirmar',
                sv, ov, dv,
                row.get(act_col, f'Definir ação preventiva/detetiva para {fm[:100]}') if act_col else f'Definir ação preventiva/detetiva para {fm[:100]}',
                [tbl['source_id']] if tbl.get('source_id') else [],
                scored_from_source=scored,
            )

    # 2. Risks extracted from upstream `processos` and `nc_5w2h`
    if isinstance(upstream.get('processos'), dict):
        for proc in (upstream['processos'].get('processes') or []):
            for rk in (proc.get('risk_hypotheses') or []):
                if 'não especificado nos anexos' in rk.lower():
                    continue
                add_fmea(
                    proc['name'], rk,
                    'Possível desvio de qualidade, retrabalho ou não atendimento a requisito',
                    'Falha de controle operacional documentada na análise de processos',
                    'Controles descritos no procedimento vigente (confirmar eficácia)',
                    7, 4, 5,
                    f'Estabelecer ponto de controle e monitoramento para "{rk[:90]}"',
                    list(proc.get('source_ids') or []),
                    scored_from_source=False,
                )
            opportunities.append({
                'process': proc['name'],
                'opportunity': f'Padronizar indicadores e automação de registros em "{proc["name"]}"',
                'expected_benefit': 'Redução de variabilidade, rastreabilidade imediata e menor retrabalho',
            })

    if isinstance(upstream.get('nc_5w2h'), dict):
        for f in (upstream['nc_5w2h'].get('findings') or []):
            sev_num = 8 if f.get('severity') == 'alta' else (6 if f.get('severity') == 'média' else 4)
            add_fmea(
                (f.get('action_5w2h') or {}).get('where', 'Processo avaliado'),
                f['title'],
                f['description'][:220],
                f.get('root_cause_hypothesis', 'Causa em investigação')[:220],
                'Desvio já ocorrido — controle atual insuficiente',
                sev_num, 6, 6,
                (f.get('action_5w2h') or {}).get('what', 'Executar ação corretiva 5W2H'),
                list(f.get('source_ids') or []),
                scored_from_source=False,
            )

    if not fmea_rows:
        raise ValueError(
            'riscos_fmea: nenhum risco, modo de falha ou processo com hipótese de risco foi encontrado nos documentos. '
            'Anexe uma matriz de riscos/FMEA, manual operacional ou execute o mapeamento de processos/NCs.'
        )

    fmea_rows.sort(key=lambda r: ({'Alta': 0, 'Média': 1, 'Baixa': 2}[r['action_priority']], -r['rpn']))
    summary = {
        'total_items': len(fmea_rows),
        'ap_alta': sum(1 for r in fmea_rows if r['action_priority'] == 'Alta'),
        'ap_media': sum(1 for r in fmea_rows if r['action_priority'] == 'Média'),
        'ap_baixa': sum(1 for r in fmea_rows if r['action_priority'] == 'Baixa'),
        'max_rpn': max(r['rpn'] for r in fmea_rows),
    }
    has_estimated_scores = any(not r['scored_from_source'] for r in fmea_rows)
    uncertainties = []
    if has_estimated_scores:
        uncertainties.append(
            'Pontuações S/O/D sem nota explícita nas fontes receberam valores iniciais conservadores para triagem; '
            'a equipe técnica deve calibrar S, O e D antes de aprovar o FMEA.'
        )
    uncertainties.append('Action Priority (AP) calculada pela regra AIAG-VDA (Severidade -> Ocorrência -> Detecção).')

    return {
        'data': {
            'company': getattr(company, 'name', ''),
            'summary': summary,
            'fmea': fmea_rows,
            'opportunities': opportunities[:12],
            'uncertainties': uncertainties,
        },
        'review_state': 'aguardando revisão',
        'quality_warnings': [],
        'quality_gate': {'method': 'FMEA AIAG-VDA determinístico', 'attempts': 1, 'retried': False},
    }


def build_spc_msa(
    docs: list[Any],
    folder: Path | None,
    sources: list[dict[str, Any]],
    company: Any,
    *,
    guided_answers: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Automatically detect measurement tables in XLSX/CSV and compute SPC and/or MSA Gauge R&R."""
    corpus = extract_corpus(docs, folder, sources)
    guided = guided_answers or {}
    spc_results: list[dict[str, Any]] = []
    msa_results: list[dict[str, Any]] = []
    issues: list[str] = []

    for tbl in corpus['tables']:
        headers = tbl['headers']
        rows = tbl['rows']
        pick = lambda pat: next((h for h in headers if re.search(pat, normalize(h))), None)

        # 1. Detect MSA Gauge R&R table (part + appraiser + value/measurement)
        part_col = pick(r'\b(peca|part|amostra|sample|item)\b')
        app_col = pick(r'\b(operador|avaliador|appraiser|inspetor|tecnico)\b')
        val_col = pick(r'\b(medicao|valor|leitura|measurement|resultado|diametro|espessura|peso|temperatura|tempo)\b')
        tol_col = pick(r'\b(tolerancia|tolerance)\b')
        if part_col and app_col and val_col:
            meas = [{'part': r.get(part_col), 'appraiser': r.get(app_col), 'value': r.get(val_col)} for r in rows]
            tol = _to_float(guided.get('msa_tolerance'))
            if tol is None and tol_col:
                tol = next((_to_float(r.get(tol_col)) for r in rows if _to_float(r.get(tol_col)) is not None), None)
            try:
                res = compute_msa_grr(meas, tolerance=tol, label=f'{tbl["title"]} ({val_col})')
                res['source_id'] = tbl.get('source_id')
                msa_results.append(res)
                continue
            except ValueError as exc:
                issues.append(f'MSA em {tbl["title"]}: {exc}')

        # 2. Detect SPC table (numeric measurement columns + optional LSL/USL/subgroup)
        lsl_col = pick(r'\b(lsl|lie|limite inferior|minimo espec)\b')
        usl_col = pick(r'\b(usl|lse|limite superior|maximo espec)\b')
        sub_col = pick(r'\b(subgrupo|subgroup|lote|grupo)\b')
        lsl_val = _to_float(guided.get('spc_lsl'))
        usl_val = _to_float(guided.get('spc_usl'))
        if lsl_val is None and lsl_col:
            lsl_val = next((_to_float(r.get(lsl_col)) for r in rows if _to_float(r.get(lsl_col)) is not None), None)
        if usl_val is None and usl_col:
            usl_val = next((_to_float(r.get(usl_col)) for r in rows if _to_float(r.get(usl_col)) is not None), None)

        # Find numeric measurement columns (excluding IDs, dates, limits)
        skip_cols = {lsl_col, usl_col, sub_col}
        for col in headers:
            if col in skip_cols or re.search(r'\b(id|codigo|data|competencia|periodo|ano|mes|lote|protocolo|os|subgrupo)\b', normalize(col)):
                continue
            vals = [_to_float(r.get(col)) for r in rows]
            nums = [v for v in vals if v is not None]
            if len(nums) < 5:
                continue
            subgroup_size = 1
            if sub_col:
                counts = defaultdict(int)
                for r in rows:
                    if _to_float(r.get(col)) is not None and r.get(sub_col):
                        counts[r[sub_col]] += 1
                sizes = set(counts.values())
                if len(sizes) == 1:
                    only_n = next(iter(sizes))
                    if 2 <= only_n <= 10 and len(counts) >= 3:
                        subgroup_size = only_n
            try:
                spc = compute_spc(nums, subgroup_size=subgroup_size, lsl=lsl_val, usl=usl_val, label=f'{tbl["title"]} — {col}')
                spc['source_id'] = tbl.get('source_id')
                spc_results.append(spc)
                if len(spc_results) >= 6:
                    break
            except ValueError as exc:
                issues.append(f'SPC em {tbl["title"]}/{col}: {exc}')

    if not spc_results and not msa_results:
        raise ValueError(
            'spc_msa: nenhuma série de medições numéricas (>= 5 registros para SPC ou Peça/Operador/Medição para MSA) '
            'foi encontrada nas planilhas anexadas. Nenhum dado estatístico é inventado.'
        )

    return {
        'data': {
            'company': getattr(company, 'name', ''),
            'spc': spc_results,
            'msa': msa_results,
            'issues': issues,
            'uncertainties': [
                'Cálculos estatísticos determinísticos (constantes AIAG / ISO 7870-2 / MSA 4ª ed.); '
                'confirmar normalidade, independência da amostra e especificações técnicas (LIE/LSE) com engenharia.',
            ],
        },
        'review_state': 'aguardando revisão',
        'quality_warnings': [],
        'quality_gate': {'method': 'SPC / MSA determinístico (AIAG)', 'attempts': 1, 'retried': False},
    }
