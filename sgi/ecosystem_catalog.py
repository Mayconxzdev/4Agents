"""Multi-ecosystem discovery catalog, taxonomy classification, and built-in executable capabilities."""
from __future__ import annotations

from collections import Counter
import csv
from io import BytesIO, StringIO
import math
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any, Callable, Literal
import unicodedata

import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator
from .ecosystem_metadata import digest
from .ecosystem_integrity import verify_manifest

ArtifactClass = Literal['executable_capability', 'ai_model', 'agent_instruction', 'dev_skill']
PrivacyScope = Literal['local', 'external']
CostTier = Literal['free', 'low', 'medium', 'high', 'unknown']
SeverityLevel = Literal['low', 'medium', 'high', 'critical']

EXECUTABLE_ARTIFACT_CLASSES: frozenset[str] = frozenset({'executable_capability', 'ai_model'})
NON_EXECUTABLE_ARTIFACT_CLASSES: frozenset[str] = frozenset({'agent_instruction', 'dev_skill'})
KNOWN_ECOSYSTEMS: tuple[str, ...] = (
    'builtin',
    'pypi',
    'winget',
    'ollama',
    'openrouter',
    'huggingface',
    'free_cloud_hub',
    'github',
    'mcp_registry',
    'agent_skills',
)


class VulnerabilityRecord(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)

    cve_id: str = Field(min_length=3, max_length=64)
    severity: SeverityLevel
    summary: str = ''
    fixed_in: str = ''
    mitigated: bool = False


class CandidateArtifact(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)

    id: str = Field(min_length=2, max_length=160)
    name: str = Field(min_length=1, max_length=160)
    capability: str = Field(min_length=2, max_length=100)
    version: str = Field(default='1.0.0', min_length=1, max_length=64)
    origin_ecosystem: str = Field(default='builtin', min_length=2, max_length=64)
    source_url: str = ''
    license_spdx: str = 'MIT'
    artifact_class: ArtifactClass = 'executable_capability'
    dependencies: tuple[str, ...] = ()
    min_python: str = '>=3.11'
    supported_os: tuple[str, ...] = ('win32', 'linux', 'darwin')
    ram_gib: float = Field(default=0.25, ge=0.0, allow_inf_nan=False)
    vram_gib: float = Field(default=0.0, ge=0.0, allow_inf_nan=False)
    offline_capable: bool = True
    privacy_scope: PrivacyScope = 'local'
    cost_tier: CostTier = 'free'
    cost_estimate: float = Field(default=0.0, ge=0.0, allow_inf_nan=False)
    maintenance_score: float = Field(default=85.0, ge=0.0, le=100.0, allow_inf_nan=False)
    known_vulnerabilities: tuple[VulnerabilityRecord, ...] = ()
    pt_br_support: float = Field(default=0.9, ge=0.0, le=1.0, allow_inf_nan=False)
    param_billions: float = Field(default=0.0, ge=0.0, allow_inf_nan=False)
    runtime_format: str = 'python_callable'
    implementation_ref: str = ''
    tags: tuple[str, ...] = ()
    description: str = ''
    requires_gpu: bool = False
    schema_version: Literal[1] = 1
    source_sha256: str | None = Field(default=None, pattern=r'^[0-9a-f]{64}$')
    provenance: Literal['bundled', 'public_metadata', 'local_metadata', 'unverified'] = 'unverified'

    @field_validator('origin_ecosystem')
    @classmethod
    def _normalize_ecosystem(cls, value: str) -> str:
        norm = value.strip().lower()
        if not norm:
            raise ValueError('origin_ecosystem não pode ser vazio')
        return norm

    @property
    def can_execute_in_product(self) -> bool:
        return self.artifact_class in EXECUTABLE_ARTIFACT_CLASSES

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode='json')


def classify_artifact(item: CandidateArtifact | dict[str, Any]) -> ArtifactClass:
    """Explicitly classify any candidate into one of the four governance taxonomy classes."""
    if isinstance(item, CandidateArtifact):
        return item.artifact_class
    raw = item if isinstance(item, dict) else {}
    explicit = str(raw.get('artifact_class') or '').strip().lower()
    if explicit in ('executable_capability', 'ai_model', 'agent_instruction', 'dev_skill'):
        return explicit  # type: ignore[return-value]

    ecosystem = str(raw.get('origin_ecosystem') or '').strip().lower()
    fmt = str(raw.get('runtime_format') or '').strip().lower()
    tags = {str(t).strip().lower() for t in (raw.get('tags') or ())}
    source_url = str(raw.get('source_url') or '').lower()
    name = str(raw.get('name') or raw.get('id') or '').lower()

    if ecosystem == 'agent_skills' or 'skill.md' in source_url or 'dev_skill' in tags or fmt == 'skill_markdown':
        return 'dev_skill'
    if (
        fmt in ('markdown_instruction', 'system_prompt', 'prompt_template')
        or 'agent_instruction' in tags
        or 'prompt' in tags
        or name.endswith('.md')
    ):
        return 'agent_instruction'
    if (
        ecosystem in ('ollama', 'openrouter', 'huggingface', 'free_cloud_hub')
        or fmt in ('gguf', 'safetensors', 'api_http', 'onnx_llm')
        or float(raw.get('param_billions') or 0.0) > 0.0
    ):
        return 'ai_model'
    return 'executable_capability'


def is_runtime_executable(candidate: CandidateArtifact | dict[str, Any]) -> bool:
    """Return True only for executable capabilities and AI models, never dev skills or instructions."""
    return classify_artifact(candidate) in EXECUTABLE_ARTIFACT_CLASSES


# ---------------------------------------------------------------------------
# PT-BR normalization & real mod-11 CPF / CNPJ validation
# ---------------------------------------------------------------------------

def _fold(text: str) -> str:
    norm = unicodedata.normalize('NFKD', text or '')
    return ''.join(ch for ch in norm if not unicodedata.combining(ch)).casefold()


def validate_cpf(value: str) -> bool:
    """Validate a Brazilian CPF using the official mod-11 check digits."""
    digits = re.sub(r'\D', '', value or '')
    if len(digits) != 11 or len(set(digits)) == 1:
        return False
    s1 = sum(int(digits[i]) * (10 - i) for i in range(9))
    r1 = (s1 * 10) % 11
    dv1 = 0 if r1 == 10 else r1
    if dv1 != int(digits[9]):
        return False
    s2 = sum(int(digits[i]) * (11 - i) for i in range(10))
    r2 = (s2 * 10) % 11
    dv2 = 0 if r2 == 10 else r2
    return dv2 == int(digits[10])


def validate_cnpj(value: str) -> bool:
    """Validate a Brazilian CNPJ using the official mod-11 check digits."""
    digits = re.sub(r'\D', '', value or '')
    if len(digits) != 14 or len(set(digits)) == 1:
        return False
    w1 = (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
    s1 = sum(int(digits[i]) * w1[i] for i in range(12))
    r1 = s1 % 11
    dv1 = 0 if r1 < 2 else 11 - r1
    if dv1 != int(digits[12]):
        return False
    w2 = (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
    s2 = sum(int(digits[i]) * w2[i] for i in range(13))
    r2 = s2 % 11
    dv2 = 0 if r2 < 2 else 11 - r2
    return dv2 == int(digits[13])


def _mask_preview(raw: str) -> str:
    clean = (raw or '').strip()
    if len(clean) <= 4:
        return '*' * len(clean)
    return clean[:2] + ('*' * max(2, len(clean) - 4)) + clean[-2:]


# ---------------------------------------------------------------------------
# Brand-new Capability: anonimizacao_lgpd (2 real distinct implementations)
# ---------------------------------------------------------------------------

_CNPJ_RE = re.compile(r'(?<!\d)(?:\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}|\d{14})(?!\d)')
_CPF_RE = re.compile(r'(?<!\d)(?:\d{3}\.\d{3}\.\d{3}-\d{2}|\d{11})(?!\d)')
_EMAIL_RE = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}\b')
_PHONE_RE = re.compile(
    r'(?<!\d)(?:\+55\s?)?(?:\(\d{2}\)\s?|\b[1-9]\d\s)(?:9\d{4}|\d{4})[-\s]?\d{4}(?!\d)'
)
_CEP_RE = re.compile(r'(?i)(?:CEP\s*[:=]?\s*)?(\d{5}-\d{3})(?!\d)')
_RG_RE = re.compile(r'(?i)\bRG\s*[:=]?\s*(\d{1,2}\.?\d{3}\.?\d{3}-?[0-9Xx])\b')

_PERSON_LABEL_RE = re.compile(
    r'(?P<prefix>(?:Nome(?:\s+completo)?|Respons[aá]vel(?:\s+t[eé]cnico)?|Colaborador(?:a)?|'
    r'Funcion[aá]rio(?:a)?|Paciente|Titular|Auditor(?:a)?|Testemunha|Assinado\s+por|'
    r'Solicitante|Gestor(?:a)?|Empregado(?:a)?|Participante)\s*:\s*)'
    r'(?P<value>[A-ZÀ-Ý][a-zà-ÿ]+(?:\s+(?:da|de|do|dos|das|e|[A-ZÀ-Ý][a-zà-ÿ]+)){1,5})'
)
_HONORIFIC_RE = re.compile(
    r'(?P<prefix>\b(?:Sr\.|Sra\.|Dr\.|Dra\.)\s+)'
    r'(?P<value>[A-ZÀ-Ý][a-zà-ÿ]+(?:\s+(?:da|de|do|dos|das|e|[A-ZÀ-Ý][a-zà-ÿ]+)){1,4})'
)
_ADDRESS_RE = re.compile(
    r'(?P<prefix>Endere[çc]o\s*:\s*)?'
    r'(?P<value>(?:Rua|Avenida|Av\.|Alameda|Travessa|Rodovia|Estrada|Pra[çc]a)\s+'
    r'[A-ZÀ-Ýa-zà-ÿ0-9.\s]{3,55}(?:,\s*(?:n[º°]?\s*)?\d{1,5}(?:\s*[-,]\s*[A-ZÀ-Ýa-zà-ÿ\s/]{2,35})?)?)'
)
_CID_RE = re.compile(r'(?i)\b(CID(?:-10)?\s*[:=]?\s*[A-Z]\d{2}(?:\.\d)?)\b')
_SALARY_RE = re.compile(r'(?i)\b((?:Sal[aá]rio|Remunera[çc][aã]o|Vencimento)\s*[:=]\s*R\$\s*[\d.,]+)')

_NON_PERSON_TOKENS = {
    'iso', 'nr', 'abnt', 'nbr', 'sgi', 'pgr', 'pcmso', 'cipa', 'epi', 'epc', 'ltda', 'eireli',
    'industria', 'empresa', 'setor', 'departamento', 'manutencao', 'qualidade', 'seguranca',
    'procedimento', 'relatorio', 'auditoria', 'treinamento', 'norma', 'manual', 'fabrica',
}

_PRIORITY = {
    'CNPJ': 10,
    'CPF': 9,
    'EMAIL': 8,
    'PHONE': 7,
    'RG': 6,
    'CEP': 5,
    'ADDRESS': 4,
    'SENSITIVE_CONTEXT': 4,
    'PERSON': 3,
}

_TOKEN_BY_TYPE = {
    'CPF': '[CPF_REDACTED]',
    'CNPJ': '[CNPJ_REDACTED]',
    'EMAIL': '[EMAIL_REDACTED]',
    'PHONE': '[TELEFONE_REDACTED]',
    'RG': '[RG_REDACTED]',
    'CEP': '[CEP_REDACTED]',
    'PERSON': '[NOME_REDACTED]',
    'ADDRESS': '[ENDERECO_REDACTED]',
    'SENSITIVE_CONTEXT': '[DADO_SENSIVEL_REDACTED]',
}


def _resolve_spans(spans: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ordered = sorted(
        spans,
        key=lambda s: (-_PRIORITY.get(s['type'], 1), -(s['end'] - s['start']), s['start']),
    )
    accepted: list[dict[str, Any]] = []
    for candidate in ordered:
        c_start, c_end = candidate['start'], candidate['end']
        if any(not (c_end <= a['start'] or c_start >= a['end']) for a in accepted):
            continue
        accepted.append(candidate)
    accepted.sort(key=lambda s: s['start'])
    return accepted


def _apply_redactions(text: str, spans: list[dict[str, Any]]) -> str:
    result = text
    for span in sorted(spans, key=lambda s: s['start'], reverse=True):
        result = result[: span['start']] + span['token'] + result[span['end'] :]
    return result


def _collect_structured_pii(text: str) -> tuple[list[dict[str, Any]], int]:
    spans: list[dict[str, Any]] = []
    invalid_ignored = 0

    for match in _CNPJ_RE.finditer(text):
        raw = match.group(0)
        if validate_cnpj(raw):
            spans.append({
                'type': 'CNPJ',
                'start': match.start(),
                'end': match.end(),
                'token': _TOKEN_BY_TYPE['CNPJ'],
                'original_masked': _mask_preview(raw),
                'validated': True,
                'confidence': 0.99,
            })
        else:
            invalid_ignored += 1

    for match in _CPF_RE.finditer(text):
        raw = match.group(0)
        if validate_cpf(raw):
            spans.append({
                'type': 'CPF',
                'start': match.start(),
                'end': match.end(),
                'token': _TOKEN_BY_TYPE['CPF'],
                'original_masked': _mask_preview(raw),
                'validated': True,
                'confidence': 0.99,
            })
        else:
            invalid_ignored += 1

    for match in _EMAIL_RE.finditer(text):
        raw = match.group(0)
        spans.append({
            'type': 'EMAIL',
            'start': match.start(),
            'end': match.end(),
            'token': _TOKEN_BY_TYPE['EMAIL'],
            'original_masked': _mask_preview(raw),
            'validated': True,
            'confidence': 0.98,
        })

    for match in _PHONE_RE.finditer(text):
        raw = match.group(0)
        spans.append({
            'type': 'PHONE',
            'start': match.start(),
            'end': match.end(),
            'token': _TOKEN_BY_TYPE['PHONE'],
            'original_masked': _mask_preview(raw),
            'validated': True,
            'confidence': 0.92,
        })

    for match in _RG_RE.finditer(text):
        raw = match.group(1)
        spans.append({
            'type': 'RG',
            'start': match.start(1),
            'end': match.end(1),
            'token': _TOKEN_BY_TYPE['RG'],
            'original_masked': _mask_preview(raw),
            'validated': True,
            'confidence': 0.90,
        })

    for match in _CEP_RE.finditer(text):
        raw = match.group(1)
        spans.append({
            'type': 'CEP',
            'start': match.start(1),
            'end': match.end(1),
            'token': _TOKEN_BY_TYPE['CEP'],
            'original_masked': _mask_preview(raw),
            'validated': True,
            'confidence': 0.93,
        })

    return spans, invalid_ignored


def _extract_input_text(payload: dict[str, Any]) -> tuple[str, bool]:
    if not isinstance(payload, dict):
        return str(payload or ''), False
    if isinstance(payload.get('texts'), list):
        return '\n\n'.join(str(t or '') for t in payload['texts']), True
    return str(payload.get('text') or ''), False


def lgpd_regex_checksum_execute(payload: dict[str, Any]) -> dict[str, Any]:
    """v1 LGPD anonymizer: fast pure regex + official mod-11 CPF/CNPJ check digit validator."""
    text, multi = _extract_input_text(payload)
    raw_spans, invalid_ignored = _collect_structured_pii(text)
    spans = _resolve_spans(raw_spans)
    anonymized = _apply_redactions(text, spans)
    counts = dict(Counter(s['type'] for s in spans))
    risk = 'alto' if (counts.get('CPF') or counts.get('RG')) else ('moderado' if spans else 'baixo')
    result = {
        'anonymized_text': anonymized,
        'entities_found': spans,
        'redaction_count': len(spans),
        'counts_by_type': counts,
        'implementation_id': 'lgpd.regex_checksum',
        'audit_report': {
            'mode': 'regex_mod11_baseline',
            'risk_level': risk,
            'lgpd_articles': ['Art. 5º, I', 'Art. 12'] if spans else ['Art. 12'],
            'invalid_candidates_ignored': invalid_ignored,
            'contextual_entities_enabled': False,
        },
        'preserved_valid_checksums': True,
    }
    if multi:
        result['anonymized_texts'] = anonymized.split('\n\n')
    return result


def _looks_like_person_name(value: str) -> bool:
    tokens = [_fold(t) for t in value.split() if t.strip()]
    if len(tokens) < 2:
        return False
    if any(tok in _NON_PERSON_TOKENS for tok in tokens):
        return False
    if any(re.search(r'\d', tok) for tok in tokens):
        return False
    return True


def lgpd_contextual_nlp_execute(payload: dict[str, Any]) -> dict[str, Any]:
    """v2 LGPD anonymizer: mod-11 structured PII + contextual PT-BR names, addresses & Art. 5 II data."""
    text, multi = _extract_input_text(payload)
    raw_spans, invalid_ignored = _collect_structured_pii(text)

    for pattern in (_PERSON_LABEL_RE, _HONORIFIC_RE):
        for match in pattern.finditer(text):
            val = match.group('value').strip()
            if not _looks_like_person_name(val):
                continue
            raw_spans.append({
                'type': 'PERSON',
                'start': match.start('value'),
                'end': match.end('value'),
                'token': _TOKEN_BY_TYPE['PERSON'],
                'original_masked': _mask_preview(val),
                'validated': True,
                'confidence': 0.91,
            })

    for match in _ADDRESS_RE.finditer(text):
        val = match.group('value').strip().rstrip('.,;')
        if len(val) < 8:
            continue
        end_pos = match.start('value') + len(val)
        raw_spans.append({
            'type': 'ADDRESS',
            'start': match.start('value'),
            'end': end_pos,
            'token': _TOKEN_BY_TYPE['ADDRESS'],
            'original_masked': _mask_preview(val),
            'validated': True,
            'confidence': 0.88,
        })

    for pattern in (_CID_RE, _SALARY_RE):
        for match in pattern.finditer(text):
            val = match.group(1).strip()
            raw_spans.append({
                'type': 'SENSITIVE_CONTEXT',
                'start': match.start(1),
                'end': match.end(1),
                'token': _TOKEN_BY_TYPE['SENSITIVE_CONTEXT'],
                'original_masked': _mask_preview(val),
                'validated': True,
                'confidence': 0.94,
            })

    spans = _resolve_spans(raw_spans)
    anonymized = _apply_redactions(text, spans)
    counts = dict(Counter(s['type'] for s in spans))
    has_sensitive = bool(counts.get('SENSITIVE_CONTEXT'))
    if has_sensitive or (counts.get('CPF') and counts.get('PERSON')):
        risk = 'alto'
    elif spans:
        risk = 'moderado'
    else:
        risk = 'baixo'

    articles = ['Art. 12']
    if spans:
        articles.insert(0, 'Art. 5º, I')
    if has_sensitive:
        articles.insert(1, 'Art. 5º, II')

    result = {
        'anonymized_text': anonymized,
        'entities_found': spans,
        'redaction_count': len(spans),
        'counts_by_type': counts,
        'implementation_id': 'lgpd.contextual_nlp',
        'audit_report': {
            'mode': 'contextual_ptbr_lgpd',
            'risk_level': risk,
            'lgpd_articles': articles,
            'invalid_candidates_ignored': invalid_ignored,
            'contextual_entities_enabled': True,
            'sensitive_context_detected': has_sensitive,
            'entity_breakdown': counts,
        },
        'preserved_valid_checksums': True,
    }
    if multi:
        result['anonymized_texts'] = anonymized.split('\n\n')
    return result


# ---------------------------------------------------------------------------
# Competing implementations: reranking_ptbr
# ---------------------------------------------------------------------------

_PT_STOPWORDS = frozenset({
    'a', 'ao', 'aos', 'as', 'com', 'como', 'da', 'das', 'de', 'do', 'dos', 'e', 'em', 'entre',
    'na', 'nas', 'no', 'nos', 'o', 'os', 'ou', 'para', 'pela', 'pelas', 'pelo', 'pelos', 'por',
    'que', 'se', 'sem', 'ser', 'sobre', 'um', 'uma', 'uns', 'umas',
})
_TOKEN_RE = re.compile(r'[a-z0-9]+(?:-[0-9]+)?')
_CODE_RE = re.compile(r'\b(?:nr-?\d+|iso\s?\d{4,5}|nbr\s?\d{4,5}|pgr|gro|pcmso|5w2h|fmea|8d)\b')


def _tokenize_pt(text: str) -> list[str]:
    folded = _fold(text)
    return [tok for tok in _TOKEN_RE.findall(folded) if len(tok) > 1 and tok not in _PT_STOPWORDS]


def _normalize_docs(documents: list[Any]) -> list[dict[str, Any]]:
    normalized = []
    for idx, doc in enumerate(documents or ()):
        if isinstance(doc, dict):
            doc_id = str(doc.get('id') or f'doc-{idx + 1}')
            text = str(doc.get('text') or doc.get('body') or '')
            normalized.append({'id': doc_id, 'text': text, 'meta': {k: v for k, v in doc.items() if k not in ('id', 'text', 'body')}})
        else:
            normalized.append({'id': f'doc-{idx + 1}', 'text': str(doc or ''), 'meta': {}})
    return normalized


def rerank_bm25_lexical_execute(payload: dict[str, Any]) -> dict[str, Any]:
    """v1 PT-BR reranker: Okapi BM25 lexical scoring."""
    query = str(payload.get('query') or '')
    docs = _normalize_docs(payload.get('documents') or [])
    top_k = int(payload.get('top_k') or len(docs) or 1)
    q_tokens = _tokenize_pt(query)
    tokenized = [_tokenize_pt(d['text']) for d in docs]
    n_docs = max(len(docs), 1)
    avgdl = sum(len(t) for t in tokenized) / n_docs if tokenized else 1.0
    avgdl = max(avgdl, 1.0)

    df = Counter()
    for toks in tokenized:
        for term in set(toks):
            df[term] += 1

    k1, b = 1.5, 0.75
    scored = []
    for doc, toks in zip(docs, tokenized):
        tf = Counter(toks)
        dl = len(toks)
        score = 0.0
        for q in q_tokens:
            freq = tf.get(q, 0)
            if freq <= 0:
                continue
            idf = math.log(1.0 + (n_docs - df[q] + 0.5) / (df[q] + 0.5))
            denom = freq + k1 * (1.0 - b + b * (dl / avgdl))
            score += idf * ((freq * (k1 + 1.0)) / denom)
        scored.append({'id': doc['id'], 'text': doc['text'], 'score': round(score, 6)})

    scored.sort(key=lambda item: (-item['score'], item['id']))
    top = scored[: max(1, top_k)]
    return {
        'ranked': top,
        'top_ids': [item['id'] for item in top],
        'scores': [item['score'] for item in top],
        'implementation_id': 'rerank.bm25_lexical',
    }


def rerank_tfidf_phrase_execute(payload: dict[str, Any]) -> dict[str, Any]:
    """v2 PT-BR reranker: sublinear TF-IDF cosine + bigram phrase boost + NR/ISO technical code weighting."""
    query = str(payload.get('query') or '')
    docs = _normalize_docs(payload.get('documents') or [])
    top_k = int(payload.get('top_k') or len(docs) or 1)
    q_tokens = _tokenize_pt(query)
    q_bigrams = set(zip(q_tokens, q_tokens[1:]))
    q_codes = set(_CODE_RE.findall(_fold(query)))

    tokenized = [_tokenize_pt(d['text']) for d in docs]
    n_docs = max(len(docs), 1)
    df = Counter()
    for toks in tokenized:
        for term in set(toks):
            df[term] += 1

    def _tfidf_vec(toks: list[str]) -> dict[str, float]:
        counts = Counter(toks)
        vec = {}
        for term, cnt in counts.items():
            idf = math.log((n_docs + 1.0) / (df.get(term, 0) + 1.0)) + 1.0
            vec[term] = (1.0 + math.log(cnt)) * idf
        return vec

    q_vec = _tfidf_vec(q_tokens)
    q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0

    scored = []
    for doc, toks in zip(docs, tokenized):
        d_vec = _tfidf_vec(toks)
        d_norm = math.sqrt(sum(v * v for v in d_vec.values())) or 1.0
        dot = sum(q_vec[t] * d_vec.get(t, 0.0) for t in q_vec)
        cosine = dot / (q_norm * d_norm)

        d_bigrams = set(zip(toks, toks[1:]))
        phrase_boost = (len(q_bigrams & d_bigrams) / len(q_bigrams)) * 0.35 if q_bigrams else 0.0

        d_codes = set(_CODE_RE.findall(_fold(doc['text'])))
        code_boost = (len(q_codes & d_codes) / len(q_codes)) * 0.45 if q_codes else 0.0

        total = cosine + phrase_boost + code_boost
        scored.append({'id': doc['id'], 'text': doc['text'], 'score': round(total, 6)})

    scored.sort(key=lambda item: (-item['score'], item['id']))
    top = scored[: max(1, top_k)]
    return {
        'ranked': top,
        'top_ids': [item['id'] for item in top],
        'scores': [item['score'] for item in top],
        'implementation_id': 'rerank.tfidf_phrase',
    }


# ---------------------------------------------------------------------------
# Competing implementations: extracao_tabular
# ---------------------------------------------------------------------------

def _parse_br_number(raw: Any) -> float | None:
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    text = str(raw or '').strip()
    if not text:
        return None
    cleaned = re.sub(r'^(?:R\$|US\$)\s*', '', text).rstrip('%').strip()
    if re.fullmatch(r'-?\d{1,3}(?:\.\d{3})+,\d+', cleaned):
        cleaned = cleaned.replace('.', '').replace(',', '.')
    elif re.fullmatch(r'-?\d+,\d+', cleaned):
        cleaned = cleaned.replace(',', '.')
    try:
        return float(cleaned)
    except ValueError:
        return None


def _load_tabular_rows(payload: dict[str, Any]) -> tuple[list[str], list[list[Any]]]:
    if isinstance(payload.get('rows'), list) and payload['rows']:
        first = payload['rows'][0]
        if isinstance(first, dict):
            headers = [str(k) for k in first.keys()]
            rows = [[row.get(h) for h in headers] for row in payload['rows']]
            return headers, rows
        headers = [str(c) for c in first]
        return headers, [list(r) for r in payload['rows'][1:]]

    csv_text = payload.get('csv_text')
    if isinstance(csv_text, str) and csv_text.strip():
        sample = csv_text[:2048]
        delimiter = ';' if sample.count(';') > sample.count(',') else ','
        reader = list(csv.reader(StringIO(csv_text.strip()), delimiter=delimiter))
        if not reader:
            return [], []
        return [str(h).strip() for h in reader[0]], [r for r in reader[1:] if any(str(c).strip() for c in r)]

    file_path = payload.get('file_path')
    if file_path:
        path = Path(file_path)
        suffix = path.suffix.lower()
        if suffix == '.csv':
            return _load_tabular_rows({'csv_text': path.read_text(encoding='utf-8-sig', errors='replace')})
        if suffix == '.xlsx':
            from openpyxl import load_workbook

            wb = load_workbook(BytesIO(path.read_bytes()), read_only=True, data_only=True)
            try:
                ws = wb.active
                raw_rows = [list(r) for r in ws.iter_rows(max_row=2000, max_col=60, values_only=True)]
            finally:
                wb.close()
            if not raw_rows:
                return [], []
            headers = [str(c or f'col_{i + 1}').strip() for i, c in enumerate(raw_rows[0])]
            return headers, [r for r in raw_rows[1:] if any(c is not None and str(c).strip() for c in r)]
    return [], []


def tabular_stdlib_openpyxl_execute(payload: dict[str, Any]) -> dict[str, Any]:
    """v1 tabular extractor: stdlib csv + openpyxl baseline."""
    headers, rows = _load_tabular_rows(payload)
    summary: dict[str, dict[str, Any]] = {}
    for col_idx, header in enumerate(headers):
        nums = []
        for row in rows:
            val = row[col_idx] if col_idx < len(row) else None
            parsed = _parse_br_number(val)
            if parsed is not None:
                nums.append(parsed)
        if nums:
            summary[header] = {
                'count': len(nums),
                'min': round(min(nums), 4),
                'max': round(max(nums), 4),
                'mean': round(sum(nums) / len(nums), 4),
            }
    preview = [
        {headers[i]: (row[i] if i < len(row) else None) for i in range(len(headers))}
        for row in rows[:5]
    ]
    return {
        'headers': headers,
        'row_count': len(rows),
        'column_count': len(headers),
        'numeric_summary': summary,
        'rows_preview': preview,
        'implementation_id': 'tabular.stdlib_openpyxl',
    }


def tabular_streaming_typed_execute(payload: dict[str, Any]) -> dict[str, Any]:
    """v1.2 tabular extractor: typed streaming profiler with null-rate & stddev anomaly hints."""
    headers, rows = _load_tabular_rows(payload)
    summary: dict[str, dict[str, Any]] = {}
    column_types: dict[str, str] = {}
    null_rates: dict[str, float] = {}
    total_rows = max(len(rows), 1)
    for col_idx, header in enumerate(headers):
        nums = []
        nulls = 0
        for row in rows:
            val = row[col_idx] if col_idx < len(row) else None
            if val is None or str(val).strip() == '':
                nulls += 1
                continue
            parsed = _parse_br_number(val)
            if parsed is not None:
                nums.append(parsed)
        null_rates[header] = round(nulls / total_rows, 4)
        non_null = len(rows) - nulls
        if nums and non_null > 0 and len(nums) / non_null >= 0.8:
            column_types[header] = 'numeric'
            mean = sum(nums) / len(nums)
            variance = sum((x - mean) ** 2 for x in nums) / len(nums)
            summary[header] = {
                'count': len(nums),
                'min': round(min(nums), 4),
                'max': round(max(nums), 4),
                'mean': round(mean, 4),
                'stddev': round(math.sqrt(variance), 4),
            }
        else:
            column_types[header] = 'text'
    preview = [
        {headers[i]: (row[i] if i < len(row) else None) for i in range(len(headers))}
        for row in rows[:5]
    ]
    return {
        'headers': headers,
        'row_count': len(rows),
        'column_count': len(headers),
        'numeric_summary': summary,
        'column_types': column_types,
        'null_rates': null_rates,
        'rows_preview': preview,
        'implementation_id': 'tabular.streaming_typed',
    }


def tabular_pandas_duckdb_execute(payload: dict[str, Any]) -> dict[str, Any]:
    """v2 tabular extractor: optional accelerated pandas + duckdb engine (raises RuntimeError if missing)."""
    try:
        import duckdb  # type: ignore[import-not-found]
        import pandas as pd  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError('Dependências opcionais pandas/duckdb não estão instaladas neste ambiente.') from exc

    headers, rows = _load_tabular_rows(payload)
    df = pd.DataFrame(rows, columns=headers)
    summary: dict[str, dict[str, Any]] = {}
    con = duckdb.connect(':memory:')
    try:
        con.register('tbl', df)
        for header in headers:
            series = pd.to_numeric(df[header], errors='coerce').dropna()
            if not series.empty:
                summary[header] = {
                    'count': int(series.count()),
                    'min': round(float(series.min()), 4),
                    'max': round(float(series.max()), 4),
                    'mean': round(float(series.mean()), 4),
                }
    finally:
        con.close()
    return {
        'headers': headers,
        'row_count': int(len(df)),
        'column_count': len(headers),
        'numeric_summary': summary,
        'rows_preview': df.head(5).to_dict(orient='records'),
        'implementation_id': 'tabular.pandas_duckdb',
    }


# ---------------------------------------------------------------------------
# Built-in executable candidate catalog & implementation registry
# ---------------------------------------------------------------------------

BUILTIN_CANDIDATES: dict[str, CandidateArtifact] = {
    'integrity.sha256_manifest': CandidateArtifact(
        id='integrity.sha256_manifest', name='Verificacao de integridade documental SHA-256',
        capability='integridade_documental', version='1.0.0', origin_ecosystem='builtin',
        source_url='builtin://sgi/ecosystem_integrity/verify_manifest', license_spdx='MIT',
        provenance='bundled', ram_gib=0.05, implementation_ref='integrity.sha256_manifest',
        tags=('integridade documental','checksum','sha256','hash','documentos'),
        description='Confere a revisao dos arquivos locais contra os hashes registrados no acervo.'),
    'lgpd.regex_checksum': CandidateArtifact(
        id='lgpd.regex_checksum',
        name='Anonimizador LGPD Regex + Mod-11 (v1)',
        capability='anonimizacao_lgpd',
        version='1.0.0',
        origin_ecosystem='builtin',
        source_url='builtin://sgi/ecosystem_catalog/lgpd.regex_checksum',
        license_spdx='MIT',
        artifact_class='executable_capability',
        dependencies=('pydantic>=2.0',),
        min_python='>=3.11',
        ram_gib=0.15,
        vram_gib=0.0,
        offline_capable=True,
        privacy_scope='local',
        cost_tier='free',
        cost_estimate=0.0,
        maintenance_score=92.0,
        pt_br_support=0.95,
        runtime_format='python_callable',
        implementation_ref='lgpd.regex_checksum',
        tags=('lgpd', 'pii', 'privacy', 'pt-br', 'baseline'),
        description='Detecção e mascaramento determinístico de CPF/CNPJ (mod-11), e-mail, telefone, RG e CEP.',
    ),
    'lgpd.contextual_nlp': CandidateArtifact(
        id='lgpd.contextual_nlp',
        name='Anonimizador LGPD Contextual PT-BR (v2)',
        capability='anonimizacao_lgpd',
        version='2.0.0',
        origin_ecosystem='builtin',
        source_url='builtin://sgi/ecosystem_catalog/lgpd.contextual_nlp',
        license_spdx='MIT',
        artifact_class='executable_capability',
        dependencies=('pydantic>=2.0',),
        min_python='>=3.11',
        ram_gib=0.45,
        vram_gib=0.0,
        offline_capable=True,
        privacy_scope='local',
        cost_tier='free',
        cost_estimate=0.0,
        maintenance_score=95.0,
        pt_br_support=0.99,
        runtime_format='python_callable',
        implementation_ref='lgpd.contextual_nlp',
        tags=('lgpd', 'pii', 'contextual', 'pt-br', 'audit'),
        description='Detecção contextual PT-BR de nomes, endereços, dados sensíveis Art. 5º II e CPF/CNPJ mod-11 com relatório de auditoria.',
    ),
    'rerank.bm25_lexical': CandidateArtifact(
        id='rerank.bm25_lexical',
        name='Reranker Lexical BM25 PT-BR (v1)',
        capability='reranking_ptbr',
        version='1.0.0',
        origin_ecosystem='builtin',
        source_url='builtin://sgi/ecosystem_catalog/rerank.bm25_lexical',
        license_spdx='MIT',
        artifact_class='executable_capability',
        dependencies=(),
        min_python='>=3.11',
        ram_gib=0.15,
        vram_gib=0.0,
        offline_capable=True,
        privacy_scope='local',
        cost_tier='free',
        cost_estimate=0.0,
        maintenance_score=90.0,
        pt_br_support=0.94,
        runtime_format='python_callable',
        implementation_ref='rerank.bm25_lexical',
        tags=('search', 'bm25', 'pt-br', 'baseline'),
        description='Reordenação lexical Okapi BM25 com normalização de acentos e stopwords PT-BR.',
    ),
    'rerank.tfidf_phrase': CandidateArtifact(
        id='rerank.tfidf_phrase',
        name='Reranker TF-IDF + Frases e Códigos NR/ISO (v2)',
        capability='reranking_ptbr',
        version='2.0.0',
        origin_ecosystem='builtin',
        source_url='builtin://sgi/ecosystem_catalog/rerank.tfidf_phrase',
        license_spdx='MIT',
        artifact_class='executable_capability',
        dependencies=(),
        min_python='>=3.11',
        ram_gib=0.35,
        vram_gib=0.0,
        offline_capable=True,
        privacy_scope='local',
        cost_tier='free',
        cost_estimate=0.0,
        maintenance_score=94.0,
        pt_br_support=0.98,
        runtime_format='python_callable',
        implementation_ref='rerank.tfidf_phrase',
        tags=('search', 'tfidf', 'phrase', 'pt-br', 'sgi'),
        description='Similaridade cosseno TF-IDF sublinear com reforço de bigramas e códigos técnicos NR/ISO/ABNT.',
    ),
    'tabular.stdlib_openpyxl': CandidateArtifact(
        id='tabular.stdlib_openpyxl',
        name='Extrator Tabular Stdlib + OpenPyXL (v1)',
        capability='extracao_tabular',
        version='1.0.0',
        origin_ecosystem='builtin',
        source_url='builtin://sgi/ecosystem_catalog/tabular.stdlib_openpyxl',
        license_spdx='MIT',
        artifact_class='executable_capability',
        dependencies=('openpyxl>=3.1',),
        min_python='>=3.11',
        ram_gib=0.25,
        vram_gib=0.0,
        offline_capable=True,
        privacy_scope='local',
        cost_tier='free',
        cost_estimate=0.0,
        maintenance_score=92.0,
        pt_br_support=0.95,
        runtime_format='python_callable',
        implementation_ref='tabular.stdlib_openpyxl',
        tags=('tabular', 'csv', 'xlsx', 'baseline'),
        description='Extração e resumo estatístico de CSV/XLSX com parsing numérico brasileiro.',
    ),
    'tabular.streaming_typed': CandidateArtifact(
        id='tabular.streaming_typed',
        name='Extrator Tabular Tipado com Perfilamento (v1.2)',
        capability='extracao_tabular',
        version='1.2.0',
        origin_ecosystem='builtin',
        source_url='builtin://sgi/ecosystem_catalog/tabular.streaming_typed',
        license_spdx='MIT',
        artifact_class='executable_capability',
        dependencies=('openpyxl>=3.1',),
        min_python='>=3.11',
        ram_gib=0.40,
        vram_gib=0.0,
        offline_capable=True,
        privacy_scope='local',
        cost_tier='free',
        cost_estimate=0.0,
        maintenance_score=93.0,
        pt_br_support=0.96,
        runtime_format='python_callable',
        implementation_ref='tabular.streaming_typed',
        tags=('tabular', 'profiling', 'csv', 'xlsx'),
        description='Extrator tabular com inferência de tipos, taxa de nulos e desvio-padrão.',
    ),
    'tabular.pandas_duckdb': CandidateArtifact(
        id='tabular.pandas_duckdb',
        name='Extrator Tabular Pandas + DuckDB (v2)',
        capability='extracao_tabular',
        version='2.0.0',
        origin_ecosystem='pypi',
        source_url='https://pypi.org/project/duckdb/',
        license_spdx='MIT',
        artifact_class='executable_capability',
        dependencies=('pandas>=2.0', 'duckdb>=1.0'),
        min_python='>=3.11',
        ram_gib=1.5,
        vram_gib=0.0,
        offline_capable=True,
        privacy_scope='local',
        cost_tier='free',
        cost_estimate=0.0,
        maintenance_score=95.0,
        pt_br_support=0.95,
        runtime_format='python_callable',
        implementation_ref='tabular.pandas_duckdb',
        tags=('tabular', 'pandas', 'duckdb', 'analytics'),
        description='Motor analítico acelerado via DuckDB/Pandas para grandes planilhas industriais.',
    ),
}

BUILTIN_IMPLEMENTATIONS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    'integrity.sha256_manifest': verify_manifest,
    'lgpd.regex_checksum': lgpd_regex_checksum_execute,
    'lgpd.contextual_nlp': lgpd_contextual_nlp_execute,
    'rerank.bm25_lexical': rerank_bm25_lexical_execute,
    'rerank.tfidf_phrase': rerank_tfidf_phrase_execute,
    'tabular.stdlib_openpyxl': tabular_stdlib_openpyxl_execute,
    'tabular.streaming_typed': tabular_streaming_typed_execute,
    'tabular.pandas_duckdb': tabular_pandas_duckdb_execute,
}


def get_builtin_candidate(candidate_id: str) -> CandidateArtifact | None:
    return BUILTIN_CANDIDATES.get(candidate_id)


def get_builtin_implementation(impl_ref: str) -> Callable[[dict[str, Any]], dict[str, Any]] | None:
    return BUILTIN_IMPLEMENTATIONS.get(impl_ref)


def list_builtin_candidates(capability: str | None = None) -> list[CandidateArtifact]:
    items = list(BUILTIN_CANDIDATES.values())
    if capability:
        items = [c for c in items if c.capability == capability]
    return items


# ---------------------------------------------------------------------------
# Multi-ecosystem discovery adapters (offline deterministic + live HTTP)
# ---------------------------------------------------------------------------

def _matches_query(candidate: CandidateArtifact, query: str) -> bool:
    q = _fold(query).strip()
    if not q:
        return True
    haystack = _fold(
        ' '.join(
            [
                candidate.id,
                candidate.name,
                candidate.capability,
                candidate.origin_ecosystem,
                candidate.description,
                ' '.join(candidate.tags),
            ]
        )
    )
    return all(part in haystack for part in q.split())


class EcosystemAdapter:
    ecosystem: str = 'custom'

    def discover(
        self,
        query: str = '',
        *,
        allow_network: bool = False,
        limit: int = 10,
        client_factory: Callable[..., Any] = httpx.Client,
    ) -> list[CandidateArtifact]:
        raise NotImplementedError


class PyPIAdapter(EcosystemAdapter):
    ecosystem = 'pypi'

    _OFFLINE_SEED: tuple[CandidateArtifact, ...] = (
        CandidateArtifact(
            id='pypi:openpyxl',
            name='openpyxl',
            capability='extracao_tabular',
            version='3.1.5',
            origin_ecosystem='pypi',
            source_url='https://pypi.org/project/openpyxl/',
            license_spdx='MIT',
            artifact_class='executable_capability',
            dependencies=('et-xmlfile>=1.1',),
            min_python='>=3.8',
            ram_gib=0.25,
            offline_capable=True,
            privacy_scope='local',
            cost_tier='free',
            maintenance_score=91.0,
            pt_br_support=0.95,
            runtime_format='python_package',
            implementation_ref='tabular.stdlib_openpyxl',
            tags=('xlsx', 'tabular', 'spreadsheet'),
            description='Leitura e escrita nativa de planilhas Excel XLSX em Python.',
        ),
        CandidateArtifact(
            id='pypi:rapidfuzz',
            name='rapidfuzz',
            capability='reranking_ptbr',
            version='3.12.1',
            origin_ecosystem='pypi',
            source_url='https://pypi.org/project/rapidfuzz/',
            license_spdx='MIT',
            artifact_class='executable_capability',
            dependencies=('rapidfuzz>=3.0',),
            min_python='>=3.9',
            ram_gib=0.2,
            offline_capable=True,
            privacy_scope='local',
            cost_tier='free',
            maintenance_score=94.0,
            pt_br_support=0.96,
            runtime_format='python_package',
            tags=('fuzzy', 'matching', 'search', 'pt-br'),
            description='Correspondência aproximada de strings em C++ com licença MIT.',
        ),
        CandidateArtifact(
            id='pypi:presidio-analyzer',
            name='presidio-analyzer',
            capability='anonimizacao_lgpd',
            version='2.2.357',
            origin_ecosystem='pypi',
            source_url='https://pypi.org/project/presidio-analyzer/',
            license_spdx='MIT',
            artifact_class='executable_capability',
            dependencies=('presidio-analyzer>=2.2', 'spacy>=3.7'),
            min_python='>=3.9',
            ram_gib=1.8,
            offline_capable=True,
            privacy_scope='local',
            cost_tier='free',
            maintenance_score=90.0,
            pt_br_support=0.88,
            runtime_format='python_package',
            tags=('lgpd', 'pii', 'anonymization', 'nlp'),
            description='Framework Microsoft Presidio para reconhecimento de entidades PII.',
        ),
        CandidateArtifact(
            id='pypi:duckdb',
            name='duckdb',
            capability='extracao_tabular',
            version='1.2.1',
            origin_ecosystem='pypi',
            source_url='https://pypi.org/project/duckdb/',
            license_spdx='MIT',
            artifact_class='executable_capability',
            dependencies=('duckdb>=1.0',),
            min_python='>=3.9',
            ram_gib=1.2,
            offline_capable=True,
            privacy_scope='local',
            cost_tier='free',
            maintenance_score=96.0,
            pt_br_support=0.95,
            runtime_format='python_package',
            tags=('sql', 'analytics', 'tabular', 'parquet'),
            description='Banco analítico embarcado in-process para planilhas e grandes volumes.',
        ),
    )

    def discover(
        self,
        query: str = '',
        *,
        allow_network: bool = False,
        limit: int = 10,
        client_factory: Callable[..., Any] = httpx.Client,
    ) -> list[CandidateArtifact]:
        if allow_network and query.strip():
            pkg = re.sub(r'[^a-zA-Z0-9_.-]', '', query.strip().split()[0])
            if pkg:
                try:
                    with client_factory(timeout=8, follow_redirects=True, trust_env=False) as client:
                        resp = client.get(f'https://pypi.org/pypi/{pkg}/json')
                        resp.raise_for_status()
                        data = resp.json()
                    info = data.get('info') or {}
                    lic = str(info.get('license_expression') or info.get('license') or 'UNKNOWN').strip()[:40]
                    min_py = str(info.get('requires_python') or '>=3.11').strip() or '>=3.11'
                    deps = tuple(str(d).split(';')[0].strip() for d in (info.get('requires_dist') or [])[:8] if d and 'extra ==' not in str(d))
                    return [
                        CandidateArtifact(
                            id=f"pypi:{info.get('name', pkg).lower()}",
                            name=str(info.get('name') or pkg),
                            capability='python_extension',
                            version=str(info.get('version') or '0.0.0'),
                            origin_ecosystem='pypi',
                            source_url=str(info.get('package_url') or f'https://pypi.org/project/{pkg}/'),
                            license_spdx=lic or 'UNKNOWN',
                            artifact_class='executable_capability',
                            dependencies=deps,
                            min_python=min_py,
                            ram_gib=0.5,
                            offline_capable=True,
                            privacy_scope='local',
                            cost_tier='free',
                            maintenance_score=80.0,
                            pt_br_support=0.85,
                            runtime_format='python_package',
                            tags=('pypi', 'live'),
                            description=str(info.get('summary') or '')[:240],
                        )
                    ]
                except (httpx.HTTPError, ValueError, KeyError):
                    pass
        return [c for c in self._OFFLINE_SEED if _matches_query(c, query)][:limit]


class WinGetAdapter(EcosystemAdapter):
    ecosystem = 'winget'

    _OFFLINE_SEED: tuple[CandidateArtifact, ...] = (
        CandidateArtifact(
            id='winget:UB-Mannheim.TesseractOCR',
            name='Tesseract OCR (WinGet)',
            capability='ocr_documentos',
            version='5.4.0',
            origin_ecosystem='winget',
            source_url='https://winget.run/pkg/UB-Mannheim/TesseractOCR',
            license_spdx='Apache-2.0',
            artifact_class='executable_capability',
            dependencies=('cli:tesseract',),
            supported_os=('win32',),
            ram_gib=0.6,
            offline_capable=True,
            privacy_scope='local',
            cost_tier='free',
            maintenance_score=88.0,
            pt_br_support=0.92,
            runtime_format='cli_binary',
            tags=('ocr', 'pdf', 'tesseract', 'winget'),
            description='Motor OCR local com suporte ao idioma português (por).',
        ),
        CandidateArtifact(
            id='winget:TheDocumentFoundation.LibreOffice',
            name='LibreOffice Headless (WinGet)',
            capability='conversao_documentos',
            version='24.8.4',
            origin_ecosystem='winget',
            source_url='https://winget.run/pkg/TheDocumentFoundation/LibreOffice',
            license_spdx='MPL-2.0',
            artifact_class='executable_capability',
            dependencies=('cli:soffice',),
            supported_os=('win32', 'linux', 'darwin'),
            ram_gib=1.2,
            offline_capable=True,
            privacy_scope='local',
            cost_tier='free',
            maintenance_score=93.0,
            pt_br_support=0.98,
            runtime_format='cli_binary',
            tags=('docx', 'xlsx', 'pdf', 'office', 'winget'),
            description='Conversão e renderização offline de documentos DOCX/XLSX/PPTX.',
        ),
        CandidateArtifact(
            id='winget:Ollama.Ollama',
            name='Ollama Runtime (WinGet)',
            capability='runtime_ia_local',
            version='0.6.2',
            origin_ecosystem='winget',
            source_url='https://winget.run/pkg/Ollama/Ollama',
            license_spdx='MIT',
            artifact_class='executable_capability',
            dependencies=('cli:ollama',),
            supported_os=('win32', 'linux', 'darwin'),
            ram_gib=2.0,
            offline_capable=True,
            privacy_scope='local',
            cost_tier='free',
            maintenance_score=96.0,
            pt_br_support=0.95,
            runtime_format='cli_binary',
            tags=('ollama', 'llm', 'local', 'winget'),
            description='Runtime local para inferência de modelos GGUF com privacidade total.',
        ),
    )

    def discover(
        self,
        query: str = '',
        *,
        allow_network: bool = False,
        limit: int = 10,
        client_factory: Callable[..., Any] = httpx.Client,
    ) -> list[CandidateArtifact]:
        if allow_network and query.strip() and shutil.which('winget'):
            try:
                proc = subprocess.run(
                    ['winget', 'search', '--accept-source-agreements', query.strip()[:60]],
                    capture_output=True,
                    text=True,
                    encoding='utf-8',
                    errors='replace',
                    timeout=10,
                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                )
                if proc.returncode == 0 and proc.stdout:
                    found: list[CandidateArtifact] = []
                    for line in proc.stdout.splitlines():
                        parts = re.split(r'\s{2,}', line.strip())
                        if len(parts) >= 3 and '.' in parts[1] and not parts[1].startswith('-'):
                            pkg_name, pkg_id, pkg_ver = parts[0], parts[1], parts[2]
                            found.append(
                                CandidateArtifact(
                                    id=f'winget:{pkg_id}',
                                    name=pkg_name[:120],
                                    capability='cli_runtime',
                                    version=pkg_ver[:40],
                                    origin_ecosystem='winget',
                                    source_url=f'https://winget.run/pkg/{pkg_id.replace(".", "/", 1)}',
                                    license_spdx='UNKNOWN',
                                    artifact_class='executable_capability',
                                    supported_os=('win32',),
                                    ram_gib=0.5,
                                    offline_capable=True,
                                    privacy_scope='local',
                                    cost_tier='free',
                                    maintenance_score=75.0,
                                    pt_br_support=0.85,
                                    runtime_format='cli_binary',
                                    tags=('winget', 'live'),
                                )
                            )
                            if len(found) >= limit:
                                break
                    if found:
                        return found
            except (OSError, subprocess.SubprocessError):
                pass
        return [c for c in self._OFFLINE_SEED if _matches_query(c, query)][:limit]


class OllamaCatalogAdapter(EcosystemAdapter):
    ecosystem = 'ollama'

    _OFFLINE_SEED: tuple[CandidateArtifact, ...] = (
        CandidateArtifact(
            id='ollama:qwen2.5:1.5b',
            name='Qwen 2.5 1.5B (Ollama Local)',
            capability='ia_texto_ptbr',
            version='2.5-1.5b',
            origin_ecosystem='ollama',
            source_url='https://ollama.com/library/qwen2.5',
            license_spdx='Apache-2.0',
            artifact_class='ai_model',
            dependencies=('cli:ollama',),
            ram_gib=2.2,
            vram_gib=1.6,
            offline_capable=True,
            privacy_scope='local',
            cost_tier='free',
            cost_estimate=0.0,
            maintenance_score=93.0,
            pt_br_support=0.80,
            param_billions=1.5,
            runtime_format='gguf',
            tags=('llm', 'local', 'compact', 'cpu-friendly', 'pt-br'),
            description='Modelo compacto 1.5B para classificação rápida e estações com pouca RAM.',
        ),
        CandidateArtifact(
            id='ollama:qwen3.5:4b',
            name='Qwen 3.5 4B (Ollama Local)',
            capability='ia_texto_ptbr',
            version='3.5-4b',
            origin_ecosystem='ollama',
            source_url='https://ollama.com/library/qwen3.5',
            license_spdx='Apache-2.0',
            artifact_class='ai_model',
            dependencies=('cli:ollama',),
            ram_gib=4.5,
            vram_gib=3.6,
            offline_capable=True,
            privacy_scope='local',
            cost_tier='free',
            cost_estimate=0.0,
            maintenance_score=96.0,
            pt_br_support=0.90,
            param_billions=4.0,
            runtime_format='gguf',
            tags=('llm', 'local', 'balanced', 'json', 'pt-br'),
            description='Modelo intermediário 4B equilibrado para CPU 16 GiB ou GPU de entrada.',
        ),
        CandidateArtifact(
            id='ollama:llama3.1:8b',
            name='Llama 3.1 8B (Ollama Local)',
            capability='ia_texto_ptbr',
            version='3.1-8b',
            origin_ecosystem='ollama',
            source_url='https://ollama.com/library/llama3.1',
            license_spdx='Llama-3.1',
            artifact_class='ai_model',
            dependencies=('cli:ollama',),
            ram_gib=8.5,
            vram_gib=6.0,
            offline_capable=True,
            privacy_scope='local',
            cost_tier='free',
            cost_estimate=0.0,
            maintenance_score=94.0,
            pt_br_support=0.92,
            param_billions=8.0,
            runtime_format='gguf',
            tags=('llm', 'local', '8b', 'pt-br'),
            description='Modelo 8B de alta aderência documental para estações com >=16 GiB RAM ou GPU 8 GiB.',
        ),
        CandidateArtifact(
            id='ollama:qwen2.5:14b',
            name='Qwen 2.5 14B (Ollama Local)',
            capability='ia_texto_ptbr',
            version='2.5-14b',
            origin_ecosystem='ollama',
            source_url='https://ollama.com/library/qwen2.5',
            license_spdx='Apache-2.0',
            artifact_class='ai_model',
            dependencies=('cli:ollama',),
            ram_gib=14.0,
            vram_gib=10.5,
            offline_capable=True,
            privacy_scope='local',
            cost_tier='free',
            cost_estimate=0.0,
            maintenance_score=95.0,
            pt_br_support=0.96,
            param_billions=14.0,
            runtime_format='gguf',
            tags=('llm', 'local', '14b', 'gpu', 'pt-br'),
            description='Modelo 14B de alta precisão PT-BR para workstations com GPU >=12 GiB VRAM.',
            requires_gpu=False,
        ),
        CandidateArtifact(
            id='ollama:qwen2.5:32b',
            name='Qwen 2.5 32B (Ollama Local)',
            capability='ia_texto_ptbr',
            version='2.5-32b',
            origin_ecosystem='ollama',
            source_url='https://ollama.com/library/qwen2.5',
            license_spdx='Apache-2.0',
            artifact_class='ai_model',
            dependencies=('cli:ollama',),
            ram_gib=26.0,
            vram_gib=21.0,
            offline_capable=True,
            privacy_scope='local',
            cost_tier='free',
            cost_estimate=0.0,
            maintenance_score=95.0,
            pt_br_support=0.98,
            param_billions=32.0,
            runtime_format='gguf',
            tags=('llm', 'local', '32b', 'workstation', 'pt-br'),
            description='Modelo 32B de altíssima qualidade para servidores/GPU 24 GiB+ VRAM.',
            requires_gpu=True,
        ),
    )

    def discover(
        self,
        query: str = '',
        *,
        allow_network: bool = False,
        limit: int = 10,
        client_factory: Callable[..., Any] = httpx.Client,
    ) -> list[CandidateArtifact]:
        results: list[CandidateArtifact] = []
        seen: set[str] = set()

        # Probe local installed Ollama tags safely (loopback only).
        try:
            from .adaptive_ai import _parse_param_billions, model_inventory

            for item in model_inventory(client_factory=client_factory):
                if item.get('role') != 'texto':
                    continue
                name = str(item.get('name') or '')
                if not name:
                    continue
                size_gib = round(float(item.get('size') or 0) / (2**30), 2)
                param_b = round(float(_parse_param_billions(item.get('parameter_size'), int(item.get('size') or 0))), 2)
                cand = CandidateArtifact(
                    id=f'ollama:{name}',
                    name=f'{name} (Ollama Local Instalado)',
                    capability='ia_texto_ptbr',
                    version=str(item.get('parameter_size') or 'installed'),
                    origin_ecosystem='ollama',
                    source_url=f"https://ollama.com/library/{name.split(':')[0]}",
                    license_spdx='Apache-2.0',
                    artifact_class='ai_model',
                    dependencies=(),
                    ram_gib=max(1.0, round(size_gib * 1.35, 2)),
                    vram_gib=max(0.8, round(size_gib * 1.1, 2)),
                    offline_capable=True,
                    privacy_scope='local',
                    cost_tier='free',
                    cost_estimate=0.0,
                    maintenance_score=92.0,
                    pt_br_support=0.90 if param_b >= 3.5 else 0.80,
                    param_billions=max(0.5, param_b),
                    runtime_format='gguf',
                    tags=('llm', 'local', 'installed', 'ollama'),
                    description=f"Modelo local detectado no Ollama ({item.get('family') or 'gguf'}).",
                )
                if _matches_query(cand, query):
                    results.append(cand)
                    seen.add(cand.id)
        except Exception:
            pass

        if allow_network:
            try:
                from .adaptive_ai import _parse_param_billions, search_ollama_catalog

                for item in search_ollama_catalog(query=query, client_factory=client_factory)[:limit]:
                    if item.get('is_cloud'):
                        continue
                    slug = str(item.get('name') or '').strip()
                    if not slug:
                        continue
                    sizes = item.get('sizes') or ['4b']
                    size_label = str(sizes[0])
                    param_b = max(0.5, round(float(_parse_param_billions(size_label, 0)), 2))
                    cid = f'ollama:{slug}:{size_label}'
                    if cid in seen:
                        continue
                    results.append(
                        CandidateArtifact(
                            id=cid,
                            name=f'{slug} {size_label} (Ollama Live)',
                            capability='ia_texto_ptbr',
                            version=size_label,
                            origin_ecosystem='ollama',
                            source_url=str(item.get('url') or f'https://ollama.com/library/{slug}'),
                            license_spdx='Apache-2.0',
                            artifact_class='ai_model',
                            dependencies=('cli:ollama',),
                            ram_gib=round(max(1.5, param_b * 1.05), 2),
                            vram_gib=round(max(1.0, param_b * 0.78), 2),
                            offline_capable=True,
                            privacy_scope='local',
                            cost_tier='free',
                            cost_estimate=0.0,
                            maintenance_score=90.0,
                            pt_br_support=0.90 if param_b >= 4.0 else 0.80,
                            param_billions=param_b,
                            runtime_format='gguf',
                            tags=('llm', 'local', 'ollama', 'live'),
                            description=str(item.get('description') or '')[:240],
                        )
                    )
                    seen.add(cid)
            except Exception:
                pass

        for seed in self._OFFLINE_SEED:
            if seed.id not in seen and _matches_query(seed, query):
                results.append(seed)
                seen.add(seed.id)
        return results[:limit]


class OpenRouterAdapter(EcosystemAdapter):
    ecosystem = 'openrouter'

    _OFFLINE_SEED: tuple[CandidateArtifact, ...] = (
        CandidateArtifact(
            id='openrouter:google/gemini-2.5-flash',
            name='Gemini 2.5 Flash (OpenRouter Cloud)',
            capability='ia_texto_ptbr',
            version='2.5-flash',
            origin_ecosystem='openrouter',
            source_url='https://openrouter.ai/google/gemini-2.5-flash',
            license_spdx='Apache-2.0',
            artifact_class='ai_model',
            dependencies=(),
            ram_gib=0.1,
            vram_gib=0.0,
            offline_capable=False,
            privacy_scope='external',
            cost_tier='low',
            cost_estimate=0.002,
            maintenance_score=97.0,
            pt_br_support=0.98,
            param_billions=30.0,
            runtime_format='api_http',
            tags=('cloud', 'external', 'fast', 'pt-br'),
            description='Modelo externo de baixa latência (somente permitido para documentos públicos autorizados).',
        ),
        CandidateArtifact(
            id='openrouter:openai/gpt-4.1-mini',
            name='GPT-4.1 Mini (OpenRouter Cloud)',
            capability='ia_texto_ptbr',
            version='4.1-mini',
            origin_ecosystem='openrouter',
            source_url='https://openrouter.ai/openai/gpt-4.1-mini',
            license_spdx='MIT',
            artifact_class='ai_model',
            dependencies=(),
            ram_gib=0.1,
            vram_gib=0.0,
            offline_capable=False,
            privacy_scope='external',
            cost_tier='medium',
            cost_estimate=0.015,
            maintenance_score=96.0,
            pt_br_support=0.97,
            param_billions=32.0,
            runtime_format='api_http',
            tags=('cloud', 'external', 'json', 'pt-br'),
            description='Modelo externo pago via API HTTPS para documentos públicos.',
        ),
    )

    def discover(
        self,
        query: str = '',
        *,
        allow_network: bool = False,
        limit: int = 10,
        client_factory: Callable[..., Any] = httpx.Client,
    ) -> list[CandidateArtifact]:
        if allow_network:
            try:
                with client_factory(timeout=8, follow_redirects=True, trust_env=False) as client:
                    resp = client.get('https://openrouter.ai/api/v1/models')
                    resp.raise_for_status()
                    rows = resp.json().get('data') or []
                items: list[CandidateArtifact] = []
                from .cloud_hybrid import _openrouter_models
                free = {model.id for model in _openrouter_models(rows)}
                for row in rows:
                    mid = str(row.get('id') or '').strip()
                    if not mid:
                        continue
                    pricing = row.get('pricing') or {}
                    try:
                        cost = round((float(pricing['prompt']) + float(pricing['completion'])) * 1000, 5)
                    except (KeyError, TypeError, ValueError):
                        cost = 0.0
                    tier: CostTier = ('free' if mid in free else 'unknown' if cost <= 0 else
                                      'low' if cost <= 0.005 else 'medium' if cost <= 0.03 else 'high')
                    cand = CandidateArtifact(
                        id=f'openrouter:{mid}',
                        name=str(row.get('name') or mid)[:140],
                        capability='ia_texto_ptbr',
                        version='live',
                        origin_ecosystem='openrouter',
                        source_url=f'https://openrouter.ai/{mid}',
                        license_spdx='NOASSERTION',
                        artifact_class='ai_model',
                        ram_gib=0.1,
                        vram_gib=0.0,
                        offline_capable=False,
                        privacy_scope='external',
                        cost_tier=tier,
                        cost_estimate=max(0.0, cost),
                        maintenance_score=0.0,
                        pt_br_support=0.0,
                        runtime_format='api_http',
                        tags=('cloud', 'external', 'openrouter', 'live'),
                        description=str(row.get('description') or '')[:240],
                    )
                    if _matches_query(cand, query):
                        items.append(cand)
                        if len(items) >= limit:
                            break
                if items:
                    return items
            except (httpx.HTTPError, ValueError, KeyError):
                pass
        return [c for c in self._OFFLINE_SEED if _matches_query(c, query)][:limit]


class HuggingFaceAdapter(EcosystemAdapter):
    ecosystem = 'huggingface'

    _OFFLINE_SEED: tuple[CandidateArtifact, ...] = (
        CandidateArtifact(
            id='hf:Qwen/Qwen2.5-7B-Instruct-GGUF',
            name='Qwen2.5-7B-Instruct (Hugging Face)',
            capability='ia_texto_ptbr',
            version='2.5-7b',
            origin_ecosystem='huggingface',
            source_url='https://huggingface.co/Qwen/Qwen2.5-7B-Instruct-GGUF',
            license_spdx='Apache-2.0',
            artifact_class='ai_model',
            dependencies=('cli:ollama',),
            ram_gib=7.5,
            vram_gib=5.5,
            offline_capable=True,
            privacy_scope='local',
            cost_tier='free',
            maintenance_score=95.0,
            pt_br_support=0.93,
            param_billions=7.0,
            runtime_format='gguf',
            tags=('huggingface', 'gguf', 'open-weights', 'pt-br'),
            description='Pesos abertos Apache-2.0 para execução local offline.',
        ),
        CandidateArtifact(
            id='hf:BAAI/bge-m3',
            name='BGE-M3 Multilingual Embeddings (Hugging Face)',
            capability='reranking_ptbr',
            version='1.0.0',
            origin_ecosystem='huggingface',
            source_url='https://huggingface.co/BAAI/bge-m3',
            license_spdx='MIT',
            artifact_class='ai_model',
            dependencies=(),
            ram_gib=2.8,
            vram_gib=1.8,
            offline_capable=True,
            privacy_scope='local',
            cost_tier='free',
            maintenance_score=94.0,
            pt_br_support=0.97,
            param_billions=0.6,
            runtime_format='safetensors',
            tags=('embeddings', 'reranking', 'multilingual', 'pt-br'),
            description='Modelo multilíngue denso/esparso para recuperação e reordenação PT-BR.',
        ),
    )

    def discover(
        self,
        query: str = '',
        *,
        allow_network: bool = False,
        limit: int = 10,
        client_factory: Callable[..., Any] = httpx.Client,
    ) -> list[CandidateArtifact]:
        if allow_network:
            try:
                params = {'limit': min(limit, 20), 'sort': 'downloads', 'direction': '-1'}
                if query.strip():
                    params['search'] = query.strip()[:80]
                with client_factory(timeout=8, follow_redirects=True, trust_env=False) as client:
                    resp = client.get('https://huggingface.co/api/models', params=params)
                    resp.raise_for_status()
                    rows = resp.json()
                items: list[CandidateArtifact] = []
                for row in rows[:limit]:
                    mid = str(row.get('id') or '').strip()
                    if not mid:
                        continue
                    tags = tuple(str(t).lower() for t in (row.get('tags') or [])[:12])
                    lic = next((t.removeprefix('license:').upper() for t in tags if t.startswith('license:')), 'UNKNOWN')
                    if lic == 'APACHE-2.0':
                        lic = 'Apache-2.0'
                    items.append(
                        CandidateArtifact(
                            id=f'hf:{mid}',
                            name=mid,
                            capability='ia_texto_ptbr',
                            version=str(row.get('sha') or 'main')[:12],
                            origin_ecosystem='huggingface',
                            source_url=f'https://huggingface.co/{mid}',
                            license_spdx=lic,
                            artifact_class='ai_model',
                            ram_gib=6.0,
                            vram_gib=4.5,
                            offline_capable=True,
                            privacy_scope='local',
                            cost_tier='free',
                            maintenance_score=86.0,
                            pt_br_support=0.88,
                            param_billions=7.0,
                            runtime_format='gguf' if 'gguf' in tags else 'safetensors',
                            tags=('huggingface', 'live', *tags[:4]),
                        )
                    )
                if items:
                    return items
            except (httpx.HTTPError, ValueError, KeyError):
                pass
        return [c for c in self._OFFLINE_SEED if _matches_query(c, query)][:limit]


class GitHubReleasesAdapter(EcosystemAdapter):
    ecosystem = 'github'

    _OFFLINE_SEED: tuple[CandidateArtifact, ...] = (
        CandidateArtifact(
            id='github:ggml-org/llama.cpp',
            name='llama.cpp Release (GitHub)',
            capability='runtime_ia_local',
            version='b5120',
            origin_ecosystem='github',
            source_url='https://github.com/ggml-org/llama.cpp/releases',
            license_spdx='MIT',
            artifact_class='executable_capability',
            ram_gib=1.5,
            offline_capable=True,
            privacy_scope='local',
            cost_tier='free',
            maintenance_score=98.0,
            pt_br_support=0.95,
            runtime_format='cli_binary',
            tags=('gguf', 'inference', 'local', 'github'),
            description='Motor C++ para inferência local de modelos GGUF em CPU e GPU.',
        ),
        CandidateArtifact(
            id='github:microsoft/markitdown',
            name='MarkItDown (GitHub)',
            capability='extracao_documental',
            version='0.1.1',
            origin_ecosystem='github',
            source_url='https://github.com/microsoft/markitdown/releases',
            license_spdx='MIT',
            artifact_class='executable_capability',
            dependencies=('markitdown>=0.1',),
            min_python='>=3.10',
            ram_gib=0.5,
            offline_capable=True,
            privacy_scope='local',
            cost_tier='free',
            maintenance_score=91.0,
            pt_br_support=0.92,
            runtime_format='python_package',
            tags=('markdown', 'pdf', 'docx', 'extraction'),
            description='Conversor local de PDF/DOCX/XLSX/PPTX para Markdown estruturado.',
        ),
    )

    def discover(
        self,
        query: str = '',
        *,
        allow_network: bool = False,
        limit: int = 10,
        client_factory: Callable[..., Any] = httpx.Client,
    ) -> list[CandidateArtifact]:
        if allow_network and '/' in query.strip():
            repo = query.strip().split()[0]
            if re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo):
                try:
                    with client_factory(timeout=8, follow_redirects=True, trust_env=False) as client:
                        resp = client.get(
                            f'https://api.github.com/repos/{repo}/releases/latest',
                            headers={'Accept': 'application/vnd.github+json'},
                        )
                        resp.raise_for_status()
                        rel = resp.json()
                    return [
                        CandidateArtifact(
                            id=f'github:{repo}',
                            name=str(rel.get('name') or repo)[:140],
                            capability='github_release',
                            version=str(rel.get('tag_name') or 'latest').lstrip('v'),
                            origin_ecosystem='github',
                            source_url=str(rel.get('html_url') or f'https://github.com/{repo}/releases'),
                            license_spdx='UNKNOWN',
                            artifact_class='executable_capability',
                            ram_gib=0.5,
                            offline_capable=True,
                            privacy_scope='local',
                            cost_tier='free',
                            maintenance_score=85.0,
                            pt_br_support=0.85,
                            runtime_format='release_artifact',
                            tags=('github', 'release', 'live'),
                        )
                    ]
                except (httpx.HTTPError, ValueError, KeyError):
                    pass
        return [c for c in self._OFFLINE_SEED if _matches_query(c, query)][:limit]


class MCPRegistryAdapter(EcosystemAdapter):
    ecosystem = 'mcp_registry'

    _OFFLINE_SEED: tuple[CandidateArtifact, ...] = (
        CandidateArtifact(
            id='mcp:sgi/local-filesystem-readonly',
            name='MCP Local Filesystem (Read-Only)',
            capability='consulta_documental',
            version='1.0.0',
            origin_ecosystem='mcp_registry',
            source_url='https://registry.modelcontextprotocol.io/servers/filesystem',
            license_spdx='MIT',
            artifact_class='executable_capability',
            dependencies=('cli:node',),
            ram_gib=0.3,
            offline_capable=True,
            privacy_scope='local',
            cost_tier='free',
            maintenance_score=90.0,
            pt_br_support=0.95,
            runtime_format='mcp_server',
            tags=('mcp', 'filesystem', 'local'),
            description='Servidor MCP local somente leitura sob diretório explicitamente autorizado.',
        ),
        CandidateArtifact(
            id='mcp:sgi/prompt-protocol-guide',
            name='MCP Prompt Protocol Template',
            capability='agent_prompting',
            version='1.0.0',
            origin_ecosystem='mcp_registry',
            source_url='https://registry.modelcontextprotocol.io/prompts/sgi-audit',
            license_spdx='MIT',
            artifact_class='agent_instruction',
            ram_gib=0.0,
            offline_capable=True,
            privacy_scope='local',
            cost_tier='free',
            maintenance_score=88.0,
            pt_br_support=0.95,
            runtime_format='markdown_instruction',
            tags=('mcp', 'agent_instruction', 'prompt'),
            description='Template textual de instrução para agentes (não executável diretamente no runtime do produto).',
        ),
    )

    def discover(
        self,
        query: str = '',
        *,
        allow_network: bool = False,
        limit: int = 10,
        client_factory: Callable[..., Any] = httpx.Client,
    ) -> list[CandidateArtifact]:
        if allow_network:
            try:
                with client_factory(timeout=8, follow_redirects=False, trust_env=False) as client:
                    resp = client.get('https://registry.modelcontextprotocol.io/v0.1/servers', params={'limit': min(limit, 20), 'search': query[:120]})
                    resp.raise_for_status()
                    data = resp.json()
                servers = data.get('servers') if isinstance(data, dict) else (data if isinstance(data, list) else [])
                found: list[CandidateArtifact] = []
                for entry in (servers or [])[:20]:
                    if not isinstance(entry, dict):
                        continue
                    srv = entry.get('server', entry)
                    if not isinstance(srv, dict):
                        continue
                    official = (entry.get('_meta') or {}).get('io.modelcontextprotocol.registry/official', {})
                    if official.get('status') not in (None, 'active'):
                        continue
                    name = str(srv.get('name') or srv.get('id') or '').strip()
                    if not name:
                        continue
                    cand = CandidateArtifact(
                        id=f'mcp:{name}',
                        name=name[:140],
                        capability='mcp_connector',
                        version=str(srv.get('version') or 'unknown')[:64],
                        source_sha256=digest(srv), provenance='public_metadata',
                        origin_ecosystem='mcp_registry',
                        source_url=str(srv.get('repository', {}).get('url') or 'https://registry.modelcontextprotocol.io/'),
                        license_spdx='UNKNOWN',
                        artifact_class='executable_capability',
                        ram_gib=0.35,
                        offline_capable=False,
                        privacy_scope='external',
                        cost_tier='unknown',
                        maintenance_score=0.0,
                        pt_br_support=0.0,
                        runtime_format='mcp_server',
                        tags=('mcp', 'live'),
                        description=str(srv.get('description') or '')[:240],
                    )
                    if _matches_query(cand, query):
                        found.append(cand)
                        if len(found) >= limit:
                            break
                return found
            except (httpx.HTTPError, ValueError, KeyError, AttributeError):
                pass
        return [c for c in self._OFFLINE_SEED if _matches_query(c, query)][:limit]


class AgentSkillsAdapter(EcosystemAdapter):
    """Catalog of developer skills & agent instructions — explicitly segregated from product execution."""

    ecosystem = 'agent_skills'

    _OFFLINE_SEED: tuple[CandidateArtifact, ...] = (
        CandidateArtifact(
            id='skill:sgi/systematic-debugging',
            name='Systematic Debugging Skill (SKILL.md)',
            capability='dev_workflow',
            version='1.0.0',
            origin_ecosystem='agent_skills',
            source_url='skill://local/systematic-debugging/SKILL.md',
            license_spdx='MIT',
            artifact_class='dev_skill',
            ram_gib=0.0,
            offline_capable=True,
            privacy_scope='local',
            cost_tier='free',
            maintenance_score=95.0,
            pt_br_support=0.90,
            runtime_format='skill_markdown',
            tags=('dev_skill', 'debugging', 'markdown'),
            description='Skill de engenharia de desenvolvimento; bloqueada para execução no runtime do produto.',
        ),
        CandidateArtifact(
            id='instruction:sgi/auditoria-system-prompt',
            name='Instrução de Auditoria ISO 9001 (Prompt)',
            capability='agent_prompting',
            version='1.0.0',
            origin_ecosystem='agent_skills',
            source_url='instruction://sgi/auditoria-iso-9001.md',
            license_spdx='MIT',
            artifact_class='agent_instruction',
            ram_gib=0.0,
            offline_capable=True,
            privacy_scope='local',
            cost_tier='free',
            maintenance_score=92.0,
            pt_br_support=1.0,
            runtime_format='markdown_instruction',
            tags=('agent_instruction', 'iso9001', 'prompt'),
            description='Guia textual de instrução para agente; nunca promovido como código executável.',
        ),
    )

    def __init__(self, skills_dirs: tuple[str | Path, ...] = ()):
        self.skills_dirs = tuple(Path(p) for p in skills_dirs)

    def discover(
        self,
        query: str = '',
        *,
        allow_network: bool = False,
        limit: int = 10,
        client_factory: Callable[..., Any] = httpx.Client,
    ) -> list[CandidateArtifact]:
        found: list[CandidateArtifact] = []
        seen: set[str] = set()
        for root in self.skills_dirs:
            if not root.exists() or not root.is_dir():
                continue
            for skill_md in sorted(root.glob('*/SKILL.md'))[:500]:
                if not skill_md.resolve().is_relative_to(root.resolve()) or skill_md.stat().st_size > 256_000:
                    continue
                slug = skill_md.parent.name
                cid = f'skill:{slug}'
                if cid in seen:
                    continue
                cand = CandidateArtifact(
                    id=cid,
                    name=f'{slug} (Dev Skill)',
                    capability='dev_workflow',
                    version='1.0.0',
                    origin_ecosystem='agent_skills',
                    source_url=skill_md.as_uri(),
                    license_spdx='UNKNOWN',
                    source_sha256=__import__('hashlib').sha256(skill_md.read_bytes()).hexdigest(),
                    provenance='local_metadata',
                    artifact_class='dev_skill',
                    ram_gib=0.0,
                    offline_capable=True,
                    privacy_scope='local',
                    cost_tier='unknown',
                    maintenance_score=0.0,
                    pt_br_support=0.85,
                    runtime_format='skill_markdown',
                    tags=('dev_skill', 'local'),
                    description=f'Skill local descoberta em {skill_md.name} (não executável no runtime).',
                )
                if _matches_query(cand, query):
                    found.append(cand)
                    seen.add(cid)

        for seed in self._OFFLINE_SEED:
            if seed.id not in seen and _matches_query(seed, query):
                found.append(seed)
                seen.add(seed.id)
        return found[:limit]


class FreeCloudHubAdapter(EcosystemAdapter):
    """Discover free-tier cloud providers & specialized multimodal services (OCR, vision, embeddings, STT/TTS)."""

    ecosystem = 'free_cloud_hub'

    def discover(
        self,
        query: str = '',
        *,
        allow_network: bool = False,
        limit: int = 12,
        client_factory: Callable[..., Any] = httpx.Client,
    ) -> list[CandidateArtifact]:
        from .cloud_hybrid import load_cloud_catalog, refresh_cloud_catalog

        snap = (
            refresh_cloud_catalog(None, allow_network=True, probe_configured=False, client_factory=client_factory)
            if allow_network
            else load_cloud_catalog(None)
        )
        out: list[CandidateArtifact] = []
        cap_by_mod = {
            'text': 'ia_texto_ptbr',
            'vision': 'visao_documental_nuvem',
            'ocr': 'ocr_nuvem_publico',
            'embeddings': 'embeddings_nuvem_publico',
            'rerank': 'reranking_ptbr',
            'audio_stt': 'transcricao_audio_nuvem',
            'audio_tts': 'sintese_voz_nuvem',
            'image': 'geracao_imagem_nuvem',
        }
        for prov in snap.providers:
            if prov.billing_tier == 'pago':
                continue
            models = list(prov.models) or []
            if not models and prov.default_model:
                from .cloud_hybrid import CloudModelRecord
                models = [CloudModelRecord(id=prov.default_model, name=prov.name, provider_id=prov.id, modalities=prov.modalities)]
            for mod_rec in models:
                primary_mod = mod_rec.modalities[0] if mod_rec.modalities else 'text'
                cap = cap_by_mod.get(primary_mod, 'ia_texto_ptbr')
                explicit_free = (prov.id == 'openrouter' and prov.source_feed == 'openrouter_official'
                                 and mod_rec.cost_in_per_1m == mod_rec.cost_out_per_1m == 0)
                cost_est = max(mod_rec.cost_in_per_1m or 0.0, mod_rec.cost_out_per_1m or 0.0)
                cand = CandidateArtifact(
                    id=f'cloud:{prov.id}:{mod_rec.id}',
                    name=f'{mod_rec.name or mod_rec.id} ({prov.name})',
                    capability=cap,
                    version='catalog',
                    origin_ecosystem='free_cloud_hub',
                    source_url=prov.docs_url or prov.signup_url or prov.base_url,
                    license_spdx='NOASSERTION',
                    artifact_class='ai_model',
                    ram_gib=0.1,
                    vram_gib=0.0,
                    offline_capable=False,
                    privacy_scope='external',
                    cost_tier='free' if explicit_free else 'unknown',
                    cost_estimate=cost_est,
                    maintenance_score=0.0,
                    pt_br_support=mod_rec.pt_br_score,
                    runtime_format='api_http',
                    tags=('cloud', 'external', prov.billing_tier, *mod_rec.modalities),
                    description=prov.privacy.policy_summary or prov.rate_limits.notes,
                )
                if _matches_query(cand, query):
                    out.append(cand)
                    if len(out) >= limit:
                        return out
        return out


class EcosystemDiscoveryAggregator:
    """Pluggable multi-ecosystem discovery aggregator (works offline & live)."""

    def __init__(self, adapters: list[EcosystemAdapter] | None = None):
        default_adapters: list[EcosystemAdapter] = [
            PyPIAdapter(),
            WinGetAdapter(),
            OllamaCatalogAdapter(),
            OpenRouterAdapter(),
            HuggingFaceAdapter(),
            FreeCloudHubAdapter(),
            GitHubReleasesAdapter(),
            MCPRegistryAdapter(),
            AgentSkillsAdapter(),
        ]
        self._adapters: dict[str, EcosystemAdapter] = {}
        for adapter in (adapters if adapters is not None else default_adapters):
            self._adapters[adapter.ecosystem] = adapter
        self.last_errors: dict[str, str] = {}

    def register_adapter(self, adapter: EcosystemAdapter) -> None:
        self._adapters[adapter.ecosystem] = adapter

    @property
    def ecosystems(self) -> tuple[str, ...]:
        return tuple(self._adapters.keys())

    def discover(
        self,
        query: str = '',
        *,
        ecosystems: list[str] | tuple[str, ...] | set[str] | None = None,
        allow_network: bool = False,
        limit_per_ecosystem: int = 10,
        include_builtin: bool = True,
        client_factory: Callable[..., Any] = httpx.Client,
    ) -> list[CandidateArtifact]:
        self.last_errors = {}
        selected = {e.strip().lower() for e in ecosystems} if ecosystems is not None else None
        results: list[CandidateArtifact] = []
        seen: set[str] = set()

        if include_builtin and (selected is None or 'builtin' in selected):
            for cand in BUILTIN_CANDIDATES.values():
                if _matches_query(cand, query):
                    results.append(cand)
                    seen.add(cand.id)

        for eco_name, adapter in self._adapters.items():
            if selected is not None and eco_name not in selected:
                continue
            try:
                found = adapter.discover(
                    query=query,
                    allow_network=allow_network,
                    limit=limit_per_ecosystem,
                    client_factory=client_factory,
                )
            except Exception as exc:
                self.last_errors[eco_name] = f'{type(exc).__name__}: {exc}'
                continue
            for cand in found:
                if cand.id not in seen:
                    results.append(cand)
                    seen.add(cand.id)
        return results


def discover_ecosystem_candidates(
    query: str = '',
    *,
    ecosystems: list[str] | tuple[str, ...] | set[str] | None = None,
    allow_network: bool = False,
    limit_per_ecosystem: int = 10,
    custom_adapters: list[EcosystemAdapter] | None = None,
    include_builtin: bool = True,
    client_factory: Callable[..., Any] = httpx.Client,
) -> list[CandidateArtifact]:
    """Convenience entry point to discover candidates across all configured ecosystems."""
    aggregator = EcosystemDiscoveryAggregator()
    for adapter in (custom_adapters or ()):
        aggregator.register_adapter(adapter)
    return aggregator.discover(
        query=query,
        ecosystems=ecosystems,
        allow_network=allow_network,
        limit_per_ecosystem=limit_per_ecosystem,
        include_builtin=include_builtin,
        client_factory=client_factory,
    )
