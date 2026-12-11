"""Declarative, versioned, extensible Rule Pack engine for Brazilian SST / NRs (Agent 02).

Eliminates hardcoded preferential NR lists and evaluates any Brazilian company
and establishment/unit based on real conditions: activities, equipment, exposures,
installations, CNAE, Grau de Risco, headcount, porte, and documentary evidence.

Explicitly distinguishes:
- condição confirmada
- contradição detectada
- exceção / dispensa condicional
- requisito pertinente
- norma candidata
- informação insuficiente
- não aplicável (declarado)
- revogada

All outputs preserve the legal responsibility of licensed SST professionals
(Engenheiro de Segurança do Trabalho / Médico do Trabalho / Técnico).
"""
from __future__ import annotations

from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Any
import unicodedata

from .norms import OFFICIAL, cnae_risk_grade, evaluate_cipa_rule, evaluate_sesmt_rule, format_official_version

BUILTIN_PACK_PATH = Path(__file__).resolve().parent / 'rule_packs' / 'br_nrs_v1.json'

EPISTEMIC_STATES = (
    'condição confirmada',
    'contradição detectada',
    'exceção / dispensa condicional',
    'requisito pertinente',
    'norma candidata',
    'informação insuficiente',
    'não aplicável (declarado)',
    'revogada',
)


def _norm(text: str | None) -> str:
    s = unicodedata.normalize('NFKD', str(text or '')).encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'\s+', ' ', s.lower()).strip()


def _match_term(term: str, haystack_norm: str) -> bool:
    t = _norm(term)
    if not t or not haystack_norm:
        return False
    return bool(re.search(r'(?<!\w)' + re.escape(t) + r'(?!\w)', haystack_norm))


def _validate_pack(pack: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(pack, dict):
        raise ValueError('Rule Pack inválido: esperado objeto JSON.')
    for key in ('pack_id', 'version', 'rules'):
        if not pack.get(key):
            raise ValueError(f'Rule Pack inválido: campo obrigatório "{key}" ausente.')
    if not isinstance(pack['rules'], list):
        raise ValueError('Rule Pack inválido: "rules" deve ser uma lista.')
    for r in pack['rules']:
        if not isinstance(r, dict) or not r.get('code') or not r.get('title'):
            raise ValueError('Rule Pack inválido: toda regra precisa de "code" e "title".')
    return pack


def load_rule_packs(data_dir: str | Path | None = None, extra_paths: list[str | Path] | None = None) -> dict[str, Any]:
    """Load built-in BR NR Rule Pack plus any approved custom JSON rule packs in data_dir/rule_packs."""
    raw_base = BUILTIN_PACK_PATH.read_bytes()
    merged = _validate_pack(json.loads(raw_base.decode('utf-8')))
    rules_by_code = {r['code'].upper(): dict(r) for r in merged['rules']}
    revoked_by_code = {r['code'].upper(): dict(r) for r in (merged.get('revoked_nrs') or [])}
    obsolete = list(merged.get('obsolete_terms') or [])
    sources_loaded = [{'pack_id': merged['pack_id'], 'version': merged['version'], 'sha256': sha256(raw_base).hexdigest()}]

    candidate_files: list[Path] = []
    if data_dir is not None:
        custom_dir = Path(data_dir) / 'rule_packs'
        if custom_dir.is_dir():
            candidate_files.extend(sorted(custom_dir.glob('*.json')))
    for p in (extra_paths or []):
        path = Path(p)
        if path.is_file():
            candidate_files.append(path)

    for ext_path in candidate_files:
        raw_ext = ext_path.read_bytes()
        ext_pack = _validate_pack(json.loads(raw_ext.decode('utf-8')))
        sources_loaded.append({
            'pack_id': ext_pack['pack_id'],
            'version': ext_pack['version'],
            'sha256': sha256(raw_ext).hexdigest(),
            'path': str(ext_path),
        })
        for r in ext_pack['rules']:
            code = r['code'].upper()
            if code in rules_by_code:
                # Merge signals & required_documents cleanly while letting custom pack override metadata/vigência
                base_r = rules_by_code[code]
                merged_r = {**base_r, **r}
                if isinstance(base_r.get('signals'), dict) and isinstance(r.get('signals'), dict):
                    merged_sigs = {}
                    for sk in ('activities', 'equipment', 'exposures', 'installations'):
                        merged_sigs[sk] = list(dict.fromkeys(list(base_r['signals'].get(sk) or []) + list(r['signals'].get(sk) or [])))
                    merged_r['signals'] = merged_sigs
                rules_by_code[code] = merged_r
            else:
                rules_by_code[code] = dict(r)
        for rev in (ext_pack.get('revoked_nrs') or []):
            revoked_by_code[rev['code'].upper()] = dict(rev)
        for obs in (ext_pack.get('obsolete_terms') or []):
            if obs.get('term') and all(o.get('term') != obs['term'] for o in obsolete):
                obsolete.append(dict(obs))

    # Stable numeric sort by NR number
    def _nr_sort(item: dict[str, Any]) -> tuple[int, str]:
        m = re.search(r'(\d+)', item['code'])
        return (int(m.group(1)) if m else 999, item['code'])

    merged['rules'] = sorted(rules_by_code.values(), key=_nr_sort)
    merged['revoked_nrs'] = sorted(revoked_by_code.values(), key=_nr_sort)
    merged['obsolete_terms'] = obsolete
    merged['loaded_packs'] = sources_loaded
    digest_payload = json.dumps(sources_loaded, sort_keys=True, ensure_ascii=False).encode('utf-8')
    merged['pack_digest'] = sha256(digest_payload).hexdigest()[:16]
    return merged


def detect_revoked_references(
    doc_items: list[tuple[str, str]],
    pack: dict[str, Any],
) -> list[dict[str, Any]]:
    """Detect references to revoked NRs (e.g. NR-02, NR-27) or superseded programs (PPRA, PCMAT) in company documents."""
    alerts: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for title, raw_text in doc_items:
        haystack = _norm(f'{title} {raw_text}')
        if not haystack:
            continue
        for rev in (pack.get('revoked_nrs') or []):
            hits = [pat for pat in (rev.get('patterns') or []) if _match_term(pat, haystack)]
            if hits:
                key = (rev['code'], title)
                if key not in seen:
                    seen.add(key)
                    alerts.append({
                        'kind': 'norma_revogada',
                        'code': rev['code'],
                        'document_title': title,
                        'matched_terms': hits,
                        'revocation_act': rev.get('revocation_act', ''),
                        'guidance': rev.get('guidance', ''),
                    })
        for obs in (pack.get('obsolete_terms') or []):
            hits = [pat for pat in (obs.get('patterns') or []) if _match_term(pat, haystack)]
            if hits:
                key = (obs['term'], title)
                if key not in seen:
                    seen.add(key)
                    alerts.append({
                        'kind': 'programa_substituido',
                        'code': obs['term'],
                        'document_title': title,
                        'matched_terms': hits,
                        'superseded_by': obs.get('superseded_by', ''),
                        'guidance': obs.get('note', ''),
                    })
    return alerts


def detect_normative_impact(
    previous_meta: dict[str, dict[str, Any]] | None,
    current_meta: dict[str, dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Compare previous vs current official NR metadata snapshots to detect normative changes & impact."""
    if not previous_meta or not current_meta:
        return []
    impacts: list[dict[str, Any]] = []
    all_codes = sorted(set(previous_meta) | set(current_meta))
    for code in all_codes:
        prev = previous_meta.get(code) or {}
        curr = current_meta.get(code) or {}
        if not prev or not curr:
            continue
        changes: list[str] = []
        if prev.get('latest_portaria') and curr.get('latest_portaria') and prev['latest_portaria'] != curr['latest_portaria']:
            changes.append(f"Portaria alterada: {prev['latest_portaria']} -> {curr['latest_portaria']}")
        if prev.get('updated_at') and curr.get('updated_at') and prev['updated_at'] != curr['updated_at']:
            changes.append(f"Data oficial alterada: {prev['updated_at']} -> {curr['updated_at']}")
        prev_vig = str(prev.get('vigencia_status') or 'vigente').lower()
        curr_vig = str(curr.get('vigencia_status') or 'vigente').lower()
        if prev_vig != curr_vig:
            changes.append(f"Vigência alterada: {prev_vig} -> {curr_vig}")
        if prev.get('sha256_html') and curr.get('sha256_html') and prev['sha256_html'] != curr['sha256_html'] and not changes:
            changes.append('Conteúdo oficial alterado (hash SHA-256 distinto)')
        if changes:
            impacts.append({
                'code': code,
                'severity': 'alta' if curr_vig == 'revogada' or any('Portaria' in c or 'Vigência' in c for c in changes) else 'média',
                'changes': changes,
                'previous_version': prev.get('official_version') or prev.get('latest_portaria') or prev.get('updated_at') or '',
                'current_version': curr.get('official_version') or curr.get('latest_portaria') or curr.get('updated_at') or '',
                'recommended_action': f'Reavaliar requisitos, PGR, procedimentos e treinamentos vinculados à {code}.',
            })
    return impacts


def _extract_establishment_context(company_profile: Any, scope_info: dict[str, Any] | None = None) -> dict[str, Any]:
    """Merge company-level defaults with establishment/unit-level overrides (scope_info)."""
    scope = scope_info or {}

    def get_c(key: str, default: Any = None) -> Any:
        if isinstance(company_profile, dict):
            return company_profile.get(key, default)
        return getattr(company_profile, key, default)

    cnaes: list[tuple[str, str]] = []

    def add_cnae(item: Any) -> None:
        if isinstance(item, dict):
            code = re.sub(r'\D', '', str(item.get('codigo') or item.get('code') or item.get('id') or ''))
            desc = str(item.get('descricao') or item.get('text') or '')
            if code or desc:
                cnaes.append((code, desc))
        elif isinstance(item, (str, int)):
            raw = str(item).strip()
            digits = re.sub(r'\D', '', raw)
            if digits and len(digits) >= 2 and re.fullmatch(r'[\d.\-/ ]+', raw):
                cnaes.append((digits, ''))
            elif raw:
                cnaes.append((digits if len(digits) >= 4 else '', raw))

    # Scope-level CNAE takes precedence if provided
    if scope.get('cnae_principal') or scope.get('cnae'):
        add_cnae(scope.get('cnae_principal') or scope.get('cnae'))
        for s in (scope.get('cnaes_secundarios') or []):
            add_cnae(s)
    else:
        add_cnae(get_c('cnae_principal'))
        add_cnae(get_c('cnae'))
        for s in (get_c('cnaes_secundarios') or []):
            add_cnae(s)

    headcount = None
    for src in (scope, company_profile):
        if headcount is not None:
            break
        for k in ('headcount', 'employees', 'trabalhadores', 'funcionarios'):
            val = src.get(k) if isinstance(src, dict) else getattr(src, k, None)
            if val is not None and str(val).strip() != '':
                try:
                    headcount = int(val)
                    break
                except (ValueError, TypeError):
                    pass

    porte = str(scope.get('porte') or get_c('porte') or '').strip().upper()
    if not porte:
        desc_all = _norm(f"{get_c('name', '')} {get_c('sector', '')} {get_c('description', '')} {scope.get('description', '')}")
        if re.search(r'\bmei\b|microempreendedor individual', desc_all):
            porte = 'MEI'
        elif re.search(r'\bepp\b|empresa de pequeno porte', desc_all):
            porte = 'EPP'
        elif re.search(r'\bme\b|microempresa', desc_all):
            porte = 'ME'

    is_scoped = bool(scope.get('id') or scope.get('cnae_principal') or scope.get('cnae') or scope.get('sector') or scope.get('description'))
    return {
        'establishment_name': str(scope.get('name') or get_c('name') or 'Estabelecimento principal'),
        'establishment_id': scope.get('id'),
        'identifier': str(scope.get('identifier') or get_c('cnpj') or ''),
        'cnaes': cnaes,
        'sector': str(scope.get('sector') or ('' if is_scoped else get_c('sector')) or ''),
        'description': str(scope.get('description') or '') if is_scoped else str(get_c('description') or ''),
        'headcount': headcount,
        'porte': porte,
        'company_name': '' if is_scoped else str(get_c('name') or ''),
    }


def evaluate_establishment_nrs(
    company_profile: Any,
    docs_and_passages: list[dict[str, Any]] | list[tuple[str, str]] | None = None,
    facts: dict[str, str] | None = None,
    *,
    scope_info: dict[str, Any] | None = None,
    official_metadata: dict[str, dict[str, Any]] | None = None,
    previous_official_metadata: dict[str, dict[str, Any]] | None = None,
    pack: dict[str, Any] | None = None,
    data_dir: str | Path | None = None,
    as_of: date | None = None,
) -> dict[str, Any]:
    """Evaluate all NRs declaratively for a specific company/establishment."""
    rule_pack = pack or load_rule_packs(data_dir=data_dir)
    ctx = _extract_establishment_context(company_profile, scope_info=scope_info)
    facts_norm = {str(k).upper(): str(v).strip().lower() for k, v in (facts or {}).items()}
    meta_by_code = {str(k).upper(): v for k, v in (official_metadata or {}).items() if isinstance(v, dict)}
    reference_date = (as_of or date.today()).isoformat()

    # Normalize documents/passages with optional source_id traceability
    doc_records: list[dict[str, Any]] = []
    for item in (docs_and_passages or []):
        if isinstance(item, dict):
            title = str(item.get('title') or item.get('filename') or 'Documento')
            text = str(item.get('text') or item.get('body') or item.get('content') or '')
            doc_records.append({
                'source_id': item.get('id') or item.get('source_id'),
                'title': title,
                'text': text,
                'norm': _norm(f'{title} {text}'),
            })
        elif isinstance(item, (tuple, list)) and len(item) >= 2:
            title, text = str(item[0] or 'Documento'), str(item[1] or '')
            doc_records.append({'source_id': None, 'title': title, 'text': text, 'norm': _norm(f'{title} {text}')})
        else:
            raw = str(item or '')
            doc_records.append({'source_id': None, 'title': raw[:80], 'text': raw, 'norm': _norm(raw)})

    cnae_desc_text = ' '.join(desc for _, desc in ctx['cnaes'] if desc)
    profile_norm = _norm(f"{ctx['company_name']} {ctx['establishment_name']} {ctx['sector']} {ctx['description']} {cnae_desc_text}")
    corpus_norm = '\n'.join(d['norm'] for d in doc_records if d['norm'])

    # Establishment Grau de Risco
    risk_grades = [g for code, _ in ctx['cnaes'] if (g := cnae_risk_grade(code)) is not None]
    risk_grade = max(risk_grades) if risk_grades else None
    headcount = ctx['headcount']
    porte = ctx['porte']
    is_mei = 'MEI' in porte
    is_me_epp = porte in ('ME', 'EPP')

    sesmt_eval = evaluate_sesmt_rule(risk_grade, headcount)
    cipa_eval = evaluate_cipa_rule(risk_grade, headcount, porte=porte)

    # Check if physical/chemical/biological agents appear anywhere in profile or docs (for NR-01 1.8.4 / NR-07 7.1.3)
    pcb_terms = ('ruido', 'calor', 'vibracao', 'poeira', 'fumos', 'solvente', 'produto quimico', 'agente quimico',
                 'agente fisico', 'agente biologico', 'material biologico', 'sangue', 'agrotoxico', 'silica', 'radiacao', 'inflamavel')
    has_pcb_exposure = any(_match_term(t, profile_norm) or _match_term(t, corpus_norm) for t in pcb_terms)
    has_rural_cnae = any(code.startswith(('01', '02', '03')) for code, _ in ctx['cnaes'] if code)

    pgr_exemption = None
    if is_mei:
        pgr_exemption = 'MEI dispensado de elaborar PGR (NR-01 item 1.8.6), mantendo obrigações gerais de informação e prevenção.'
    elif is_me_epp and risk_grade in (1, 2) and not has_pcb_exposure:
        pgr_exemption = 'Possível dispensa de PGR (NR-01 item 1.8.4) para ME/EPP GR 1–2 sem exposições físicas, químicas ou biológicas — requer Declaração de Inexistência de Riscos e confirmação técnica.'

    pcmso_exemption = None
    if is_me_epp and risk_grade in (1, 2) and not has_pcb_exposure:
        pcmso_exemption = 'Possível dispensa de PCMSO (NR-07 item 7.1.3) para ME/EPP GR 1–2 sem riscos físicos/químicos/biológicos/ergonômicos — requer confirmação por médico do trabalho.'

    enquadramento = {
        'establishment': ctx['establishment_name'],
        'scope_id': ctx['establishment_id'],
        'identifier': ctx['identifier'],
        'cnaes': [f'{c} ({d})' if d else c for c, d in ctx['cnaes']],
        'risk_grade': risk_grade,
        'headcount': headcount,
        'porte': porte or 'não informado',
        'sesmt': sesmt_eval,
        'cipa': cipa_eval,
        'pgr_exemption': pgr_exemption,
        'pcmso_exemption': pcmso_exemption,
    }

    rows: list[dict[str, Any]] = []
    evidence_matrix: list[dict[str, Any]] = []
    training_needs: list[dict[str, Any]] = []
    actionable_gaps: list[dict[str, Any]] = []
    contradictions: list[dict[str, Any]] = []

    rules = {r['code'].upper(): r for r in rule_pack['rules']}
    for revoked in rule_pack.get('revoked_nrs') or []:
        rules[revoked['code'].upper()] = {**revoked, 'vigencia_status': 'revogada'}
    for rule in rules.values():
        code = rule['code'].upper()
        title = rule['title']
        category = rule.get('category', 'atividade')
        signals = rule.get('signals') or {}
        declared = facts_norm.get(code, 'não informado')
        nr_meta = meta_by_code.get(code) or {}
        vigencia_status = str(nr_meta.get('vigencia_status') or rule.get('vigencia_status') or 'vigente').lower()
        if rule.get('revocation_act'):
            vigencia_status = 'revogada'
            nr_meta = {**nr_meta, 'latest_portaria': rule['revocation_act'],
                       'official_version': rule['revocation_act'], 'url': rule.get('official_url', OFFICIAL)}
        transition = rule.get('edition_transition') or {}
        future_revision = None
        edition_note = ''
        if transition and reference_date >= transition['published_on']:
            revision_is_future = reference_date < transition['effective_from']
            if revision_is_future:
                future_revision = {
                    'latest_portaria': transition['latest_portaria'],
                    'effective_from': transition['effective_from'],
                    'source': transition['official_url'],
                    'vigencia_status': 'vigencia_futura',
                }
                edition_note = (
                    'Na data de referência, a nova redação tem vigência futura '
                    f"({transition['effective_from']}); não usar seus requisitos como obrigações vigentes."
                )
            else:
                edition_note = (
                    'Nova redação em vigência geral. Reconfira os itens de triagem contra a redação vigente. '
                    + transition['note']
                )
            if not nr_meta.get('official_version') or vigencia_status == 'vigencia_futura_ou_transicao':
                portaria_key = 'previous_portaria' if revision_is_future else 'latest_portaria'
                nr_meta = {
                    **nr_meta, 'latest_portaria': transition[portaria_key],
                    'official_version': transition[portaria_key], 'url': transition['official_url'],
                }
                if vigencia_status != 'revogada':
                    vigencia_status = 'vigente'

        # Match CNAE prefixes
        cnae_triggers: list[str] = []
        for c_code, c_desc in ctx['cnaes']:
            if c_code and any(c_code.startswith(pref) for pref in (rule.get('cnae_prefixes') or [])):
                cnae_triggers.append(f'CNAE {c_code}' + (f' ({c_desc})' if c_desc else ''))

        # Match structured condition signals (activities, equipment, exposures, installations)
        matched_signals: dict[str, list[str]] = {'activities': [], 'equipment': [], 'exposures': [], 'installations': []}
        profile_clues: list[str] = []
        text_clues: list[str] = []
        source_ids: list[int] = []
        matched_doc_titles: list[str] = []

        for dim in ('activities', 'equipment', 'exposures', 'installations'):
            for term in (signals.get(dim) or []):
                in_prof = _match_term(term, profile_norm)
                in_docs = _match_term(term, corpus_norm)
                if in_prof or in_docs:
                    if term not in matched_signals[dim]:
                        matched_signals[dim].append(term)
                if in_prof and term not in profile_clues:
                    profile_clues.append(term)
                if in_docs and term not in text_clues:
                    text_clues.append(term)

        # Trace exact source IDs & documents matching any signal
        all_terms = [t for dim_terms in signals.values() for t in (dim_terms or [])]
        for rec in doc_records:
            if any(_match_term(t, rec['norm']) for t in all_terms):
                if rec['source_id'] is not None and rec['source_id'] not in source_ids:
                    source_ids.append(rec['source_id'])
                if rec['title'] not in matched_doc_titles:
                    matched_doc_titles.append(rec['title'])

        # Check required documents present vs missing
        found_docs: list[dict[str, Any]] = []
        missing_docs: list[dict[str, Any]] = []
        for req_doc in (rule.get('required_documents') or []):
            doc_hits = []
            for rec in doc_records:
                if any(_match_term(p, rec['norm']) for p in (req_doc.get('patterns') or [])):
                    doc_hits.append(rec['title'])
            if doc_hits:
                found_docs.append({'document': req_doc['name'], 'matched_sources': list(dict.fromkeys(doc_hits))})
            else:
                missing_docs.append({
                    'nr_code': code,
                    'nr_title': title,
                    'document': req_doc['name'],
                    'periodicity_days': req_doc.get('periodicity_days', 365),
                    'action': f'[{code}] Solicitar, elaborar ou anexar evidência documental: {req_doc["name"]}.',
                })

        # Determine epistemic state + reasons + exceptions (explicit, verifiable rules — never a black box)
        reasons: list[str] = []
        exceptions_applied: list[str] = []
        score = 0

        if cnae_triggers:
            score += 4
            reasons.append('Enquadramento CNAE: ' + ', '.join(cnae_triggers))
        if profile_clues:
            score += 2
            reasons.append('Pistas no perfil/atividade: ' + ', '.join(profile_clues[:6]))
        if text_clues:
            score += 3
            reasons.append('Evidências documentais (atividades/equipamentos/exposições): ' + ', '.join(text_clues[:6]))

        # Specific statutory enquadramento rules
        if code == 'NR-01':
            if pgr_exemption:
                exceptions_applied.append(pgr_exemption)
                reasons.append(pgr_exemption)
            else:
                score += 5
                reasons.append('Verificar vínculos regidos pela CLT e condições do estabelecimento antes de concluir sobre GRO/PGR.')
        elif code == 'NR-04':
            reasons.append(sesmt_eval['summary'])
            if sesmt_eval['required'] is True:
                score += 5
            elif sesmt_eval['required'] is False:
                exceptions_applied.append(sesmt_eval['summary'])
            elif sesmt_eval['required'] is None:
                reasons.append('Informação insuficiente: informar CNAE e efetivo do estabelecimento para dimensionamento SESMT.')
        elif code == 'NR-05':
            reasons.append(cipa_eval['summary'])
            if cipa_eval['required'] is True:
                score += 5
            elif cipa_eval['representative_required'] is True:
                score += 3
                exceptions_applied.append(cipa_eval['summary'])
            elif is_mei:
                exceptions_applied.append(cipa_eval['summary'])
        elif code == 'NR-07' and pcmso_exemption:
            exceptions_applied.append(pcmso_exemption)
            reasons.append(pcmso_exemption)
        elif code == 'NR-31' and has_rural_cnae:
            score += 4
            reasons.append('CNAE rural é indício. Confirmar operações e vínculos na unidade antes de concluir sobre NR-31/PGRTR.')
        elif category == 'transversal' and not is_mei:
            score += 2
            reasons.append(f'Norma transversal de SST ({title}) para verificação operacional do estabelecimento.')

        # Epistemic state resolution
        has_strong_evidence = bool(text_clues or cnae_triggers or found_docs)
        if vigencia_status == 'revogada':
            epistemic_state = 'revogada'
            candidate = False
            priority = 'revogada'
            reasons.append(rule.get('guidance') or 'Norma revogada; não usar como obrigação vigente.')
        elif declared == 'não':
            if has_strong_evidence:
                epistemic_state = 'contradição detectada'
                candidate = True
                priority = 'alta'
                msg = (
                    f'Contradição: {code} foi declarada como "não", mas há evidências/enquadramento em contrário '
                    f'({", ".join((cnae_triggers + text_clues)[:5])}). Requer validação em campo por profissional habilitado.'
                )
                reasons.append(msg)
                contradictions.append({
                    'code': code,
                    'title': title,
                    'declared': 'não',
                    'evidence_clues': (cnae_triggers + text_clues)[:6],
                    'source_ids': source_ids,
                    'message': msg,
                })
            else:
                epistemic_state = 'não aplicável (declarado)'
                candidate = False
                priority = 'negada'
                reasons.append('Atividade declarada como inexistente ("não") sem indícios contrários; confirmar escopo e exceções na revisão.')
        elif declared == 'sim':
            epistemic_state = 'condição confirmada'
            candidate = True
            priority = 'alta'
            score += 6
            reasons.insert(0, 'Condição/atividade explicitamente confirmada ("sim").')
        elif exceptions_applied and code in ('NR-01', 'NR-04', 'NR-05', 'NR-07') and not (code == 'NR-05' and cipa_eval['representative_required']):
            epistemic_state = 'exceção / dispensa condicional'
            candidate = True
            priority = 'media'
        elif code == 'NR-01':
            epistemic_state = 'informação insuficiente'
            candidate = True
            priority = 'alta'
        elif code == 'NR-31' and has_rural_cnae:
            epistemic_state = 'norma candidata'
            candidate = True
            priority = 'alta'
        elif code in ('NR-04', 'NR-05') and (risk_grade is None or headcount is None) and not is_mei:
            epistemic_state = 'informação insuficiente'
            candidate = True
            priority = 'media'
        elif score >= 5 or (cnae_triggers and (text_clues or profile_clues)):
            epistemic_state = 'requisito pertinente'
            candidate = True
            priority = 'alta'
        elif score >= 2:
            epistemic_state = 'norma candidata'
            candidate = True
            priority = 'media'
        else:
            epistemic_state = 'informação insuficiente'
            candidate = False
            priority = 'baixa'

        if not reasons:
            reasons.append('Sem indícios automáticos no perfil, CNAE ou documentos; confirmar condições reais do estabelecimento.')
        if edition_note:
            reasons.append(edition_note)

        version_label = nr_meta.get('official_version') or format_official_version(
            str(nr_meta.get('latest_portaria') or ''),
            str(nr_meta.get('updated_at') or ''),
        )
        rule_rev = f"{rule_pack['pack_id']}@{rule_pack['version']} ({rule_pack['pack_digest']})" + (
            f' | MTE: {version_label}' if version_label else ''
        )

        row_obj = {
            'code': code,
            'title': title,
            'category': category,
            'vigencia_status': vigencia_status,
            **({'future_revision': future_revision} if future_revision else {}),
            'state': epistemic_state,
            'epistemic_state': epistemic_state,
            'priority': priority,
            'candidate': candidate,
            'score': score,
            'declared': declared,
            'question': rule.get('screening_question', ''),
            'reasons': list(dict.fromkeys(reasons)),
            'exceptions': exceptions_applied,
            'signals_matched': matched_signals,
            'cnae_triggers': cnae_triggers,
            'profile_clues': profile_clues,
            'text_clues': text_clues,
            'candidate_source_ids': source_ids,
            'matched_documents': matched_doc_titles,
            'found_documents': found_docs,
            'missing_documents': missing_docs,
            'documents_to_investigate': [d['name'] for d in (rule.get('required_documents') or [])],
            'inspection_items': list(rule.get('inspection_items') or []),
            'trainings': list(rule.get('trainings') or []),
            'source': str(nr_meta.get('url') or rule_pack.get('source_url') or OFFICIAL),
            'official_version': version_label,
            'latest_portaria': str(nr_meta.get('latest_portaria') or ''),
            'updated_at': str(nr_meta.get('updated_at') or ''),
            'rule_revision': rule_rev,
            'professional_decision': 'pendente de validação por profissional habilitado',
            'review_required': True,
        }
        rows.append(row_obj)

        if candidate:
            for gap in missing_docs:
                actionable_gaps.append(gap)
            for tr in (rule.get('trainings') or []):
                training_needs.append({
                    'nr_code': code,
                    'training': tr['name'],
                    'periodicity_months': tr.get('periodicity_months', 24),
                    'audience': tr.get('audience', ''),
                    'trigger_state': epistemic_state,
                })
            evidence_matrix.append({
                'nr_code': code,
                'nr_title': title,
                'epistemic_state': epistemic_state,
                'conditions_observed': list(dict.fromkeys(cnae_triggers + profile_clues[:4] + text_clues[:4])),
                'source_ids': source_ids,
                'evidenced_documents': [f['document'] for f in found_docs],
                'missing_documents': [m['document'] for m in missing_docs],
                'exceptions': exceptions_applied,
                'professional_decision': 'pendente',
            })

    # Detect revoked NRs & obsolete terms (PPRA, PCMAT, etc.) in company documents
    revoked_alerts = detect_revoked_references([(d['title'], d['text']) for d in doc_records], rule_pack)
    normative_impact = detect_normative_impact(previous_official_metadata, meta_by_code)

    # Preliminary adequacy plan (prioritized: contradictions -> revoked docs -> high-priority gaps)
    adequacy_plan: list[dict[str, Any]] = []
    for c in contradictions:
        adequacy_plan.append({
            'priority': 'alta',
            'nr_code': c['code'],
            'kind': 'resolver_contradicao',
            'action': f'Inspecionar em campo e esclarecer contradição sobre {c["code"]} (declarada "não", mas com evidências documentais/CNAE).',
            'owner': 'Engenheiro/Técnico de Segurança do Trabalho',
            'deadline_days': 15,
        })
    for ra in revoked_alerts:
        adequacy_plan.append({
            'priority': 'alta',
            'nr_code': ra['code'],
            'kind': 'atualizar_documento_obsoleto',
            'action': f'Substituir referência obsoleta ({ra["code"]}) encontrada em "{ra["document_title"]}": {ra["guidance"]}',
            'owner': 'Coordenação de SST / Qualidade',
            'deadline_days': 30,
        })
    for gap in actionable_gaps[:25]:
        adequacy_plan.append({
            'priority': 'média',
            'nr_code': gap['nr_code'],
            'kind': 'lacuna_documental',
            'action': gap['action'],
            'owner': 'Responsável SST / Estabelecimento',
            'deadline_days': 45,
        })

    priority_order = {'alta': 0, 'media': 1, 'baixa': 2, 'negada': 3, 'revogada': 4}
    rows.sort(key=lambda r: (priority_order.get(r['priority'], 9), -r['score'], int(re.search(r'(\d+)', r['code']).group(1))))

    return {
        'establishment': ctx['establishment_name'],
        'scope_id': ctx['establishment_id'],
        'enquadramento': enquadramento,
        'rule_pack': {
            'pack_id': rule_pack['pack_id'],
            'version': rule_pack['version'],
            'pack_digest': rule_pack['pack_digest'],
            'loaded_packs': rule_pack['loaded_packs'],
        },
        'rows': rows,
        'evidence_matrix': evidence_matrix,
        'contradictions': contradictions,
        'revoked_alerts': revoked_alerts,
        'normative_impact': normative_impact,
        'training_needs': training_needs,
        'preliminary_adequacy_plan': adequacy_plan,
        'document_gaps': {
            'actionable_gaps': actionable_gaps,
            'summary': {
                'total_nrs_audited': sum(1 for r in rows if r['candidate']),
                'total_missing_documents': len(actionable_gaps),
                'contradictions_count': len(contradictions),
                'revoked_alerts_count': len(revoked_alerts),
            },
        },
        'source': rule_pack.get('source_url') or OFFICIAL,
        'scope': (
            'Investigação normativa declarativa por estabelecimento; diferencia norma candidata, condição confirmada, '
            'requisito pertinente, exceção, informação insuficiente e contradição. '
            'Não substitui laudo ou decisão de profissional legalmente habilitado.'
        ),
    }
