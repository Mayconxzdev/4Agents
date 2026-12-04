"""Testes da missão 15 — Pesquisa profissional e Evidence Graph.

Não dependem de rede real: client_factory e fontes são injetadas via mocks.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from sgi.research_professional import (
    ProfessionalResearchResult,
    cross_verify_identity,
    rank_sources,
    research_company,
    sha256_of,
)


# ---------------------------------------------------------------------------
# Seleção inteligente de fontes
# ---------------------------------------------------------------------------

def test_rank_sources_prioritizes_government():
    sources = [
        {'source_url': 'https://www.diretorio-empresa.com/x', 'kind': 'declaração institucional', 'association': 'site indicado pela profissional'},
        {'source_url': 'https://www.gov.br/trabalho/nr-1', 'kind': 'informação pública cadastral', 'association': 'endereço no provedor cadastral'},
        {'source_url': 'https://www.terceiro.com.br/x', 'kind': 'declaração institucional', 'association': 'marca, domínio e município compatíveis, associação candidata'},
    ]
    ordered = rank_sources(sources)
    urls = [s['source_url'] for s in ordered]
    assert urls.index('https://www.gov.br/trabalho/nr-1') < urls.index('https://www.terceiro.com.br/x')
    assert urls.index('https://www.gov.br/trabalho/nr-1') < urls.index('https://www.diretorio-empresa.com/x')


def test_rank_sources_leg_br():
    sources = [
        {'source_url': 'https://www.planalto.gov.br/leg', 'kind': 'informação pública cadastral'},
        {'source_url': 'https://www.leg.br/norma', 'kind': 'declaração institucional'},
        {'source_url': 'https://www.blog.com/x', 'kind': 'declaração institucional'},
    ]
    ordered = rank_sources(sources)
    assert ordered[0]['source_url'] in ('https://www.planalto.gov.br/leg', 'https://www.leg.br/norma')
    assert ordered[-1]['source_url'] == 'https://www.blog.com/x'


# ---------------------------------------------------------------------------
# Pesquisa profunda com client_factory mockado
# ---------------------------------------------------------------------------

def _make_client(captures=None, registries=None, issues=None):
    def factory(**kwargs):
        return SimpleNamespace()
    return factory


def _monkeypatch_discover(monkeypatch, snapshot):
    import sgi.research_professional as mod

    def fake_discover(identity, *, client_factory=None, render=False, lookup_public=True):
        return snapshot
    monkeypatch.setattr(mod, 'discover', fake_discover)

    def fake_build_profile(identity, snapshot, documents, confirmed, request, *, scoped=False):
        return {
            'identity': {'name': 'Acme Ltda', 'cnpj': '00.000.000/0001-00'},
            'claims': [
                {'topic': 'nome', 'value': 'Acme Ltda', 'kind': 'informação pública cadastral', 'scope': 'estabelecimento cadastrado'},
                {'topic': 'atividade', 'value': 'fabricação de peças', 'kind': 'declaração institucional', 'scope': 'escopo empresarial declarado'},
            ],
            'conflicts': [],
            'questions': [],
            'captures': snapshot.get('captures', []),
            'cache': 'consulta nova',
            'coverage': {'providers': 1, 'public_pages': 1, 'internal_passages': 0, 'confirmed': 0},
            'issues': [],
        }, []
    monkeypatch.setattr(mod, 'build_profile', fake_build_profile)


def test_research_company_structure(monkeypatch):
    snapshot = {
        'registries': [],
        'captures': [
            {
                'source_url': 'https://www.gov.br/orgao/x',
                'title': 'Orgão público',
                'sha256_html': 'abc',
                'location': 'página principal',
                'retrieved_at': '2026-01-01T00:00:00+00:00',
                'kind': 'público autorizado',
                'association': 'endereço no provedor cadastral',
                'excerpts': [{'text': 'Acme Ltda - fabricação de peças', 'locator': 'seção 1'}],
            },
        ],
        'issues': [],
        'candidates': [],
    }
    _monkeypatch_discover(monkeypatch, snapshot)

    result = research_company(
        identity={'name': 'Acme Ltda', 'cnpj': '00.000.000/0001-00', 'city': 'São Paulo', 'uf': 'SP'},
        documents=[],
        confirmed=[],
        request='auditoria de qualidade',
    )

    assert isinstance(result, ProfessionalResearchResult)
    assert result.identity['name'] == 'Acme Ltda'
    assert result.cache == 'consulta nova'
    assert result.verified_count >= 1
    assert result.sources and result.sources[0]['source_url'].startswith('https://www.gov.br')
    summary = result.summary()
    assert 'claims_total' in summary and 'verified_count' in summary


def test_research_company_classifies_hypothesis(monkeypatch):
    snapshot = {
        'registries': [],
        'captures': [
            {
                'source_url': 'https://www.blog.com/x',
                'title': 'Blog',
                'sha256_html': 'def',
                'location': 'página principal',
                'retrieved_at': '2026-01-01T00:00:00+00:00',
                'kind': 'declaração institucional',
                'association': 'marca, domínio e município compatíveis, associação candidata',
                'excerpts': [{'text': 'A empresa atua com fabricação de peças e serviços.', 'locator': 'sobre'}],
            },
        ],
        'issues': [],
        'candidates': [],
    }
    _monkeypatch_discover(monkeypatch, snapshot)

    result = research_company(
        identity={'name': 'Acme Ltda', 'cnpj': '', 'city': '', 'uf': ''},
        documents=[],
        confirmed=[],
        request='auditoria',
    )

    assert result.hypothesis_count >= 1
    assert result.sources[0]['source_url'].startswith('https://www.blog.com')


# ---------------------------------------------------------------------------
# Verificação cruzada de identidade
# ---------------------------------------------------------------------------

def test_cross_verify_identity_consistent():
    result = ProfessionalResearchResult(
        identity={'cnpj': '00.000.000/0001-00', 'city': 'São Paulo', 'uf': 'SP'},
        profile={}, claims=[], conflicts=[], questions=[], sources=[], captures=[
            {'source_url': 'https://x.gov.br', 'title': 'x', 'excerpts': [{'text': 'CNPJ 00.000.000/0001-00', 'locator': 'a'}]},
        ],
        cache='n', coverage={}, issues=[],
        verified_count=1, hypothesis_count=0, contradiction_count=0,
    )
    out = cross_verify_identity(result)
    assert out['consistent'] is True
    assert out['selected_cnpj'] == '00000000000100'


def test_cross_verify_identity_divergent():
    result = ProfessionalResearchResult(
        identity={'cnpj': '11.111.111/0001-11', 'city': 'Rio', 'uf': 'RJ'},
        profile={}, claims=[], conflicts=[], questions=[], sources=[], captures=[
            {'source_url': 'https://x.gov.br', 'title': 'x', 'excerpts': [{'text': 'CNPJ 00.000.000/0001-00', 'locator': 'a'}]},
        ],
        cache='n', coverage={}, issues=[],
        verified_count=0, hypothesis_count=0, contradiction_count=0,
    )
    out = cross_verify_identity(result)
    assert out['consistent'] is False
    assert any('diverge' in o for o in out['observations'])


# ---------------------------------------------------------------------------
# Evidence Graph helpers
# ---------------------------------------------------------------------------

def test_sha256_deterministic():
    assert sha256_of({'a': 1}) == sha256_of({'a': 1})
    assert sha256_of({'a': 1}) != sha256_of({'a': 2})
