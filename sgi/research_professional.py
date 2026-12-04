"""Pesquisa profissional e Evidence Graph para a missão 15.

Combina cadastro público, site institucional e busca pública autorizada em
um único perfil de empresa, com:
- seleção inteligente de fontes (fontes oficiais gov.br/leg.br priorizadas),
- verificação cruzada de CNPJ/endereço/CNAE entre fontes,
- separação entre afirmações verificadas, hipóteses e contradições,
- ancoragem no Evidence Graph (sgi/enterprise_memory.py) com linhagem por fonte.

Não envia texto do objetivo nem dados privados para fontes externas; consulta
apenas a identidade pública informada (nome/CNPJ/website autorizados).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .enterprise_research import discover, build_profile
from .enterprise_memory import digest


# ---------------------------------------------------------------------------
# Seleção inteligente de fontes
# ---------------------------------------------------------------------------

_OFFICIAL_HOST_SUFFIXES = ('gov.br', 'leg.br', 'gov.', 'gob.', 'gouv.')


def _source_reliability(source: dict[str, Any]) -> int:
    """Rankeia fontes por confiabilidade (maior = mais confiável).

    3: cadastro oficial / fonte pública governamental
    2: site institucional indicado ou autorizado
    1: busca pública autorizada / terceira parte
    0: associação candidata não confirmada
    """
    kind = (source.get('kind') or '').lower()
    association = (source.get('association') or '').lower()
    url = (source.get('source_url') or source.get('url') or '').lower()
    if any(suffix in url for suffix in _OFFICIAL_HOST_SUFFIXES) or kind in ('cadastro público', 'informação pública cadastral'):
        return 3
    if association in ('endereço no provedor cadastral', 'site indicado pela profissional', 'público autorizado'):
        return 2
    if association and 'candidata' in association:
        return 1
    return 0


def rank_sources(sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Retorna fontes ordenadas por confiabilidade, mantendo estável empates."""
    return sorted(sources, key=lambda s: _source_reliability(s), reverse=True)


# ---------------------------------------------------------------------------
# Resultado estruturado da pesquisa profissional
# ---------------------------------------------------------------------------

@dataclass
class ProfessionalResearchResult:
    """Resultado da investigação empresarial verificável."""

    identity: dict[str, str]
    profile: dict[str, Any]
    claims: list[dict[str, Any]]
    conflicts: list[dict[str, Any]]
    questions: list[dict[str, str]]
    sources: list[dict[str, Any]]
    captures: list[dict[str, Any]]
    cache: str
    coverage: dict[str, int]
    issues: list[str]
    verified_count: int = 0
    hypothesis_count: int = 0
    contradiction_count: int = 0

    def summary(self) -> dict[str, Any]:
        return {
            'identity': self.identity,
            'cache': self.cache,
            'coverage': self.coverage,
            'claims_total': len(self.claims),
            'verified_count': self.verified_count,
            'hypothesis_count': self.hypothesis_count,
            'contradiction_count': self.contradiction_count,
            'conflicts_total': len(self.conflicts),
            'questions_total': len(self.questions),
            'sources_total': len(self.sources),
        }


def _classify_claims(claims: list[dict[str, Any]]) -> tuple[int, int, int]:
    verified = hypothesis = contradiction = 0
    for row in claims or []:
        kind = (row.get('kind') or '').lower()
        scope = (row.get('scope') or '').lower()
        if 'contradit' in kind or 'divergente' in scope:
            contradiction += 1
        elif 'confirmada' in kind or 'informação pública cadastral' in kind:
            verified += 1
        else:
            hypothesis += 1
    return verified, hypothesis, contradiction


def research_company(
    identity: dict[str, Any],
    confirmed: list[dict[str, Any]] | None = None,
    documents: list[dict[str, Any]] | None = None,
    request: str = '',
    *,
    scoped: bool = False,
    client_factory=None,
    render: bool = False,
    lookup_public: bool = True,
) -> ProfessionalResearchResult:
    """Executa pesquisa profunda e verificada de uma empresa.

    Args:
        identity: dicionário com campos públicos (name, cnpj, website, city, uf, ...).
        documents: trechos de anexos autorizados para este trabalho.
        confirmed: decisões vigentes registradas na memória verificada.
        request: texto do pedido do consultor (usado para foco das perguntas).
        scoped: True quando o escopo é uma unidade/estabelecimento específico.
        client_factory: factory de httpx.Client (injetável em testes).
        render: renderizar páginas (requer playwright; falso por padrão).
        lookup_public: consultar cadastros públicos por CNPJ.

    Returns:
        ProfessionalResearchResult com perfil, claims, conflitos e fontes ranqueadas.
    """
    documents = documents or []
    confirmed = confirmed or []

    snapshot = discover(
        identity,
        client_factory=client_factory,
        render=render,
        lookup_public=lookup_public,
    )

    profile, stage_sources = build_profile(
        identity,
        snapshot,
        documents,
        confirmed,
        request,
        scoped=scoped,
    )

    captures = profile.get('captures', [])
    claims = profile.get('claims', [])
    conflicts = profile.get('conflicts', [])
    questions = profile.get('questions', [])

    sources = rank_sources(captures)

    verified, hypothesis, contradiction = _classify_claims(claims)

    return ProfessionalResearchResult(
        identity=profile.get('identity', {}),
        profile=profile,
        claims=claims,
        conflicts=conflicts,
        questions=questions,
        sources=sources,
        captures=captures,
        cache=profile.get('cache', 'consulta nova'),
        coverage=profile.get('coverage', {}),
        issues=profile.get('issues', []),
        verified_count=verified,
        hypothesis_count=hypothesis,
        contradiction_count=contradiction,
    )


# ---------------------------------------------------------------------------
# Verificação cruzada de identidade entre fontes
# ---------------------------------------------------------------------------

_CNPJ_DIGITS = re.compile(r'\D')


def _cnpj_digits(value: str) -> str:
    return _CNPJ_DIGITS.sub('', value or '')


def cross_verify_identity(result: ProfessionalResearchResult) -> dict[str, Any]:
    """Verifica consistência de CNPJ, município e UF entre cadastro e fontes web.

    Retorna um dicionário com o status de consistência e observações, sem alterar
    o resultado original.
    """
    identity = result.identity
    selected_cnpj = _cnpj_digits(identity.get('cnpj', ''))
    selected_city = (identity.get('city') or '').strip().lower()
    selected_uf = (identity.get('uf') or '').strip().upper()

    observations: list[str] = []
    consistent = True

    # CNPJ declarado em fontes web (a partir dos CNPJs encontrados nos excerpts).
    web_cnpjs: set[str] = set()
    for cap in result.captures:
        for item in cap.get('excerpts', []) or []:
            text = item.get('text', '')
            for m in re.finditer(r'[\d./\-]{8,}', text):
                digits = _cnpj_digits(m.group())
                if len(digits) in (8, 14):
                    web_cnpjs.add(digits)

    if selected_cnpj:
        if selected_cnpj in web_cnpjs:
            observations.append('CNPJ selecionado confirmado em fonte pública web.')
        elif web_cnpjs:
            consistent = False
            observations.append(
                f'CNPJ selecionado ({selected_cnpj}) diverge de CNPJs publicados nas fontes web: '
                f'{", ".join(sorted(web_cnpjs))[:200]}.'
            )
        else:
            observations.append('Nenhum CNPJ encontrado nas fontes web para confirmação.')
    else:
        if web_cnpjs:
            observations.append(f'CNPJs publicados nas fontes web: {", ".join(sorted(web_cnpjs))[:200]}.')
        else:
            observations.append('Informe o CNPJ para verificação cruzada.')

    # Município/UF nas fontes (busca por menção direta é limitada; registra apenas quando explícito).
    cities_found = set()
    for cap in result.captures:
        for item in cap.get('excerpts', []) or []:
            text = (item.get('text') or '').lower()
            if selected_city and selected_city in text:
                cities_found.add(selected_city)
    if selected_city:
        if cities_found:
            observations.append(f'Município "{selected_city}" mencionado em fonte pública web.')
        else:
            observations.append('Município não confirmado explicitamente em fontes web.')

    return {
        'consistent': consistent,
        'selected_cnpj': selected_cnpj or None,
        'web_cnpjs': sorted(web_cnpjs),
        'observations': observations,
    }


def sha256_of(value: Any) -> str:
    return digest(value)
