"""Registra descoberta pública e, com autorização explícita, mede rotas do Portal SGI."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from math import ceil, isfinite
from pathlib import Path
import re
import sys
from time import perf_counter
from types import SimpleNamespace
import unicodedata
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ConfigDict, Field

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sgi.ai_router import TaskProfile, route_call
from sgi.cloud_gate import OPENROUTER, OPENROUTER_LIMITS, CloudMeter, chat_eligible, openrouter_free_sku
from sgi.cloud_hybrid import _atomic_write_json, expand_free_routes, infer_provider_id, refresh_cloud_catalog
from sgi.consultation import configured_providers
from sgi.provider_settings import get_secret


SCHEMA_VERSION = 1
MODELS_URL = OPENROUTER + '/models'
_PRICE_FIELD = re.compile(r'[a-z][a-z0-9_]{0,40}\Z', re.ASCII)
_LABEL = re.compile(r'[a-zA-Z0-9@_.:+/-]{1,140}\Z', re.ASCII)


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _labels(value):
    return sorted({item for item in value if isinstance(item, str) and _LABEL.fullmatch(item)}) if isinstance(value, list) else []


def _prices(value):
    clean = {}
    if not isinstance(value, dict):
        return clean
    for key, amount in value.items():
        if not isinstance(key, str) or not _PRICE_FIELD.fullmatch(key):
            continue
        if type(amount) not in (str, int, float) or len(str(amount)) > 32:
            continue
        try:
            price = Decimal(str(amount))
        except InvalidOperation:
            continue
        if price.is_finite():
            clean[key] = str(price)
    return clean


def _price_class(source, clean):
    if any(Decimal(amount) > 0 for amount in clean.values()):
        return 'positive'
    if (isinstance(source, dict) and source.keys() == clean.keys() and {'prompt', 'completion'} <= clean.keys()
            and all(Decimal(amount) == 0 for amount in clean.values())):
        return 'catalog_zero'
    return 'unknown'


def _natural_int(value):
    return value if type(value) is int and value >= 0 else None


def _get_metadata(client, url):
    started = perf_counter()
    evidence = {'method': 'GET', 'endpoint': url, 'authorization': 'none', 'http_status': None, 'body_sha256': None}
    try:
        response = client.get(url)
        evidence['http_status'] = response.status_code
        evidence['body_sha256'] = sha256(response.content).hexdigest()
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError('Metadados inválidos')
    except (httpx.HTTPError, ValueError) as exc:
        evidence['failure_type'] = type(exc).__name__
        payload = {}
    evidence['latency_ms'] = round((perf_counter() - started) * 1000, 1)
    return evidence, payload.get('data')


def _endpoint_rows(value):
    rows = value.get('endpoints') if isinstance(value, dict) else None
    if not isinstance(rows, list):
        return []
    result = []
    for row in rows[:40]:
        if not isinstance(row, dict):
            continue
        raw_prices = row.get('pricing')
        prices = _prices(raw_prices)
        provider = row.get('provider_name')
        result.append({
            'provider_name': provider if isinstance(provider, str) and len(provider) <= 100 else None,
            'context_length': _natural_int(row.get('context_length')),
            'max_completion_tokens': _natural_int(row.get('max_completion_tokens')),
            'supported_parameters': _labels(row.get('supported_parameters')),
            'pricing_usd': prices,
            'price_class': _price_class(raw_prices, prices),
            'zdr_reported': row.get('zdr') if type(row.get('zdr')) is bool else None,
        })
    return result


def discover_public(client, *, endpoint_limit=6):
    """Consulta catálogo oficial, registra preços e deixa estados de teste explícitos."""
    catalog, rows = _get_metadata(client, MODELS_URL)
    models = []
    for row in rows if isinstance(rows, list) else ():
        if not isinstance(row, dict) or not openrouter_free_sku(row.get('id')):
            continue
        architecture = row.get('architecture')
        architecture = architecture if isinstance(architecture, dict) else {}
        raw_prices = row.get('pricing')
        prices = _prices(raw_prices)
        models.append({
            'id': row['id'],
            'canonical_slug': row.get('canonical_slug') if _LABEL.fullmatch(str(row.get('canonical_slug', ''))) else None,
            'announced': True,
            'account_verified': False,
            'inference_tested': False,
            'context_length': _natural_int(row.get('context_length')),
            'input_modalities': _labels(architecture.get('input_modalities')),
            'output_modalities': _labels(architecture.get('output_modalities')),
            'supported_parameters': _labels(row.get('supported_parameters')),
            'price_class': _price_class(raw_prices, prices),
            'pricing_usd': prices,
            'weights_license': None,
        })
    models.sort(key=lambda item: item['id'])
    candidates = sorted((model for model in models if model['price_class'] == 'catalog_zero'
                         and model['id'] != 'openrouter/free'),
                        key=lambda model: ('image' not in model['input_modalities'], model['id']))
    for model in candidates[:max(0, min(endpoint_limit, 12))]:
        publisher, slug = model['id'].split('/', 1)
        url = MODELS_URL + '/' + quote(publisher, safe='') + '/' + quote(slug, safe=':') + '/endpoints'
        discovery, endpoints = _get_metadata(client, url)
        discovery['announced_endpoints'] = _endpoint_rows(endpoints)
        model['endpoint_discovery'] = discovery
    return {
        'schema_version': SCHEMA_VERSION,
        'executed_at': _now(),
        'mode': 'public_discovery',
        'gateway': 'openrouter',
        'catalog': catalog,
        'catalog_row_count': len(rows) if isinstance(rows, list) else None,
        'models': models,
        'configuration_inspected': False,
        'inference_requests': 0,
        'account_limits_verified': False,
        'portal_local_limits': OPENROUTER_LIMITS,
        'references': {
            'limits': 'https://openrouter.ai/docs/api/reference/limits',
            'privacy_and_price_guard': 'https://openrouter.ai/docs/guides/routing/provider-selection',
            'metadata': 'https://openrouter.ai/docs/api/api-reference/models/list-all-models-and-their-properties',
            'endpoints': 'https://openrouter.ai/docs/api/api-reference/endpoints/list-all-endpoints-for-a-model',
        },
    }


@dataclass(frozen=True)
class ExpectedField:
    key: str
    accepted: tuple[str, ...]
    source_ids: tuple[int, ...]


@dataclass(frozen=True)
class Case:
    id: str
    task_kind: str
    prompt: str
    sources: tuple[tuple[int, str], ...]
    expected: tuple[ExpectedField, ...]

    def transport_sources(self):
        return [{'id': number, 'title': f'Fonte sintética {number}', 'text': text, 'confidentiality': 'público'}
                for number, text in self.sources]


CASES = (
    Case('iso_controle_documental', 'analysis',
         'Analise a regra interna de controle documental. Informe os campos revisao, aprovador e acao para uma cópia obsoleta.',
         ((11, 'Cenário fictício. A revisão vigente do POP-DOC é 04, aprovada pela Coordenação da Qualidade.'),
          (12, 'Cópias obsoletas devem ser retiradas de uso. O registro desta retirada deve ser conservado.')),
         (ExpectedField('revisao', ('04', '4'), (11,)), ExpectedField('aprovador', ('Coordenação da Qualidade',), (11,)),
          ExpectedField('acao', ('retirar de uso', 'retirar a cópia de uso', 'retirar cópias obsoletas de uso'), (12,)))),
    Case('sst_aplicabilidade', 'analysis',
         'Faça triagem de SST. Preencha energia_confirmada com o evento confirmado, insumo_pendente com a lacuna documentada '
         'e conclusao com "aplicável", "inaplicável" ou "indeterminada" para a aplicação de NR-12.',
         ((21, 'Estudo fictício. Um relato confirma bloqueio elétrico antes da limpeza.'),
          (22, 'A máquina e seu uso não foram identificados. A aplicabilidade de NR-12 permanece indeterminada.')),
         (ExpectedField('energia_confirmada', ('bloqueio elétrico',), (21,)),
          ExpectedField('insumo_pendente', ('identificação da máquina e seu uso', 'máquina e seu uso', 'máquina e uso'), (22,)),
          ExpectedField('conclusao', ('indeterminada',), (22,)))),
    Case('ged_extracao_campos', 'planning',
         'Extraia os campos codigo, lote e quantidade. Responda com o código literal, o lote literal e a quantidade numérica.',
         ((31, 'Ficha fictícia: código ED-028, revisão 7.'), (32, 'Recebimento fictício: lote L2B9, quantidade 18 unidades.')),
         (ExpectedField('codigo', ('ED-028',), (31,)), ExpectedField('lote', ('L2B9',), (32,)),
          ExpectedField('quantidade', ('18',), (32,)))),
    Case('indicadores_tabela', 'analysis',
         'Calcule os campos pontualidade, meta e desvio_pp para novembro. Use números sem texto. '
         'Desvio é a pontualidade menos a meta, em pontos percentuais.',
         ((41, 'Tabela fictícia. Mês | Entregas | No prazo\nNovembro | 80 | 68'), (42, 'Meta fictícia de pontualidade: 90%.')),
         (ExpectedField('pontualidade', ('85', '85%', '85,0'), (41,)), ExpectedField('meta', ('90', '90%', '90,0'), (42,)),
          ExpectedField('desvio_pp', ('-5', '-5,0', '-5 pp'), (41, 42)))),
    Case('curso_autoria', 'long_generation',
         'Prepare uma ficha-base de aula. Devolva os campos atividade_pratica, duracao_minutos e criterio_de_avaliacao '
         'com os itens validados no roteiro. Evite criar carga horária ou aprovação profissional adicional.',
         ((51, 'Roteiro fictício: atividade prática de inspeção de pré-uso com checklist. Duração da prática: 25 minutos.'),
          (52, 'Critério didático: identificar três itens fora do padrão.')),
         (ExpectedField('atividade_pratica', ('inspeção de pré-uso com checklist', 'inspecão de pré-uso com checklist'), (51,)),
          ExpectedField('duracao_minutos', ('25', '25 minutos'), (51,)),
          ExpectedField('criterio_de_avaliacao', ('identificar três itens fora do padrão', 'identificar 3 itens fora do padrão'), (52,)))),
    Case('pt_br_normalizacao', 'drafting',
         'Adapte a legenda para português brasileiro. Preencha equipa_br (substantivo), ficheiro_br (substantivo), '
         'acao_br (use "Registrar" seguido do substantivo adaptado) e unidade (mantenha a sigla literal).',
         ((61, 'Legenda fictícia em português europeu: Equipa — registar ficheiro; unidade do registro: kg.'),),
         (ExpectedField('equipa_br', ('equipe',), (61,)), ExpectedField('ficheiro_br', ('arquivo',), (61,)),
          ExpectedField('acao_br', ('registrar arquivo',), (61,)), ExpectedField('unidade', ('kg',), (61,)))),
)


class ResultField(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid')
    key: str = Field(min_length=1, max_length=60)
    value: str = Field(min_length=1, max_length=500)
    source_ids: list[int] = Field(max_length=10)


class StructuredAnswer(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid')
    fields: list[ResultField] = Field(max_length=12)


def _normal(value):
    normalized = unicodedata.normalize('NFKD', value.casefold().replace('−', '-').replace('–', '-'))
    return ' '.join(''.join(char for char in normalized if not unicodedata.combining(char)).split()).strip(' .;:')


def score(case, data):
    answer = StructuredAnswer.model_validate(data)
    fields = {item.key: item for item in answer.fields}
    findings = []
    for item in case.expected:
        supplied = fields.get(item.key)
        accurate = bool(supplied and _normal(supplied.value) in {_normal(expected) for expected in item.accepted})
        grounded = bool(supplied and set(supplied.source_ids) == set(item.source_ids)
                        and len(supplied.source_ids) == len(item.source_ids))
        findings.append({
            'field': item.key, 'present': supplied is not None, 'accurate': accurate, 'grounded': grounded,
            'matched_value': item.accepted[0] if accurate else None,
            'expected_source_ids': list(item.source_ids),
        })
    size = len(case.expected)
    accuracy = sum(item['accurate'] for item in findings) / size
    grounding = sum(item['grounded'] for item in findings) / size
    completeness = sum(item['present'] for item in findings) / size
    schema_clean = len(fields) == len(answer.fields) and not fields.keys() - {item.key for item in case.expected}
    return {'format_valid': True, 'accuracy': accuracy, 'grounding': grounding, 'completeness': completeness,
            'unexpected_or_repeated_fields': not schema_clean,
            'approved': schema_clean and accuracy == grounding == completeness == 1, 'result': findings}


def _percentile(values, fraction):
    return sorted(values)[ceil(len(values) * fraction) - 1] if values else None


def _money(value):
    return value if type(value) in (int, float) and isfinite(value) and value >= 0 else None


def _error(exc):
    # O roteador pode incluir erros de provedores. O relatório não persiste esses corpos.
    detail = str(exc).lower()
    if '402' in detail or 'cobrança' in detail:
        return 'cost_refused'
    if '429' in detail or 'cota' in detail:
        return 'quota_unavailable'
    if 'timeout' in detail or 'tempo limite' in detail:
        return 'timeout'
    if 'validation' in detail or 'json' in detail or 'fonte inexistente' in detail:
        return 'invalid_response'
    return 'inference_not_completed'


def run_samples(folder, providers, *, cases=CASES, repeats=1, route=route_call):
    transport = 'live' if route is route_call else 'test_transport'
    company = SimpleNamespace(id=0, name='Ensaio sintético Missão 13A', external_ai_allowed=True)
    entries = []
    for provider in providers:
        results = []
        for case in cases:
            for sample in range(1, repeats + 1):
                started = perf_counter()
                sources = case.transport_sources()
                meta = {}
                metrics = {'format_valid': False, 'accuracy': 0, 'grounding': 0, 'completeness': 0,
                           'approved': False, 'result': []}
                error = None
                try:
                    data, meta = route(
                        StructuredAnswer, case.prompt, sources,
                        {'allow_external': not provider['local'], '_data_dir': folder, 'max_cost_usd': 0.0,
                         'disable_cache': True, 'benchmark_single_model': True, 'context_budget_chars': 4000},
                        company, [provider],
                        profile=TaskProfile(kind=case.task_kind, local_only=provider['local'],
                                            max_tokens=550, stream=False),
                        max_retries=0,
                    )
                    metrics = score(case, data)
                except (ValueError, httpx.HTTPError, OSError) as exc:
                    error = _error(exc)
                duration = round((perf_counter() - started) * 1000, 1)
                model = meta.get('model_reported')
                cost = _money(meta.get('cost_reported_usd'))
                points = (30 * metrics['accuracy'] + 30 * metrics['grounding'] + 25 * metrics['completeness']
                          + 15 * metrics['format_valid'])
                if not metrics['approved']:
                    points = min(points, 89.0)
                if cost is not None and cost > 0:
                    metrics['approved'] = False
                    error = 'nonzero_cost_reported'
                    points = 0.0
                if error is None and cost is None and not provider['local']:
                    # Sem custo informado nao ha prova de custo zero: a amostra
                    # nao pode homologar nem alimentar o roteamento.
                    metrics['approved'] = False
                    error = 'cost_not_reported'
                    points = 0.0
                results.append({
                    'id': case.id, 'task_kind': case.task_kind, 'sample': sample, 'latency_ms': duration,
                    'quality_score': round(points, 2), 'error': error, 'metrics': metrics,
                    'model_reported': model if isinstance(model, str) and _LABEL.fullmatch(model) else None,
                    'tokens_reported': _natural_int(meta.get('tokens_reported')), 'cost_reported_usd': cost,
                    'cost_limit_usd': 0.0, 'response_repaired': bool(meta.get('repaired')),
                    'request_sanitized': {'prompt': case.prompt, 'sources': sources, 'max_output_tokens': 550},
                })
                if error in ('nonzero_cost_reported', 'cost_not_reported'):
                    break
            if results[-1]['error'] in ('nonzero_cost_reported', 'cost_not_reported'):
                break
        matched = [row for row in results if row['error'] is None]
        latencies = [row['latency_ms'] for row in matched]
        entries.append({
            'provider': provider['name'], 'provider_id': infer_provider_id(provider['base_url']),
            'model': provider['model'], 'local': provider['local'], 'cases': results,
            'approved': sum(row['metrics']['approved'] for row in results), 'samples': len(results),
            'p50_ms': _percentile(latencies, .50), 'p95_ms': _percentile(latencies, .95),
            'reported_cost_samples': sum(row['cost_reported_usd'] is not None for row in results),
        })
        if any(row['error'] == 'nonzero_cost_reported' for row in results):
            break
    manifest = json.dumps([asdict(case) for case in cases], ensure_ascii=False, sort_keys=True).encode('utf-8')
    return {'schema_version': SCHEMA_VERSION, 'executed_at': _now(), 'transport': transport,
            'corpus_sha256': sha256(manifest).hexdigest(), 'repeats': repeats, 'entries': entries,
            'percentile_basis': 'latência ponta a ponta das respostas avaliáveis, pelo posto mais próximo',
            'cost_limit_usd': 0.0,
            'cost_evidence': 'reported_zero' if _benchmark_cost_proven({'entries': entries}) else 'unknown',
            'stt_tts': 'sem rota de voz elegível neste ensaio'}


_COST_ERRORS = ('cost_not_reported', 'nonzero_cost_reported')


def _benchmark_cost_proven(report):
    """Only an observed zero cost proves the zero-cost policy for a benchmark."""
    rows = [row for entry in report.get('entries', []) if not entry.get('local')
            for row in entry.get('cases', [])]
    if not rows or any(row.get('error') in _COST_ERRORS for row in rows):
        return False
    observed = [row for row in rows if row.get('error') is None]
    return bool(observed) and all(row.get('cost_reported_usd') == 0 for row in observed)


def routing_summary(report):
    entries = []
    if report['transport'] == 'live':
        for entry in report['entries']:
            if entry['local'] or entry['model'] == 'openrouter/free':
                continue
            grouped = {}
            for case in entry['cases']:
                if case['error'] is None:
                    grouped.setdefault(case['task_kind'], []).append(case['quality_score'])
            if grouped:
                entries.append({'provider': entry['provider'], 'model': entry['model'], 'local': False,
                                'cases': [{'task_kind': task, 'quality_score': round(sum(scores) / len(scores), 2),
                                           'error': ''} for task, scores in sorted(grouped.items())]})
    return {'transport': report['transport'], 'executed_at': report['executed_at'], 'entries': entries}


def _candidates(folder, models, include_local, maximum):
    announced = {row['id'] for row in models if row['price_class'] == 'catalog_zero'}
    ready, statuses, seen = [], [], set()
    for provider in expand_free_routes(configured_providers(folder), folder):
        source = infer_provider_id(provider['base_url'])
        descriptor = {'provider_id': source, 'model': provider['model'], 'local': provider['local']}
        if provider['local']:
            if include_local:
                ready.append(provider)
            statuses.append({**descriptor, 'state': 'configured_local' if include_local else 'local_out_of_scope'})
            continue
        identity = (source, provider['model'])
        if identity in seen:
            continue
        seen.add(identity)
        key_available = bool(get_secret(folder, provider['key_env'], False))
        if not key_available:
            state = 'credential_unavailable'
        elif (not chat_eligible(provider) or provider['model'] not in announced
              or provider['model'] == 'openrouter/free'):
            state = 'explicit_zero_price_route_not_qualified'
        else:
            state = 'selected_by_dispatch_policy'
            ready.append(provider)
        statuses.append({**descriptor, 'state': state})
    ready.sort(key=lambda provider: provider['local'])
    return ready[:maximum], statuses


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, help='Base Windows com configuração previamente autorizada.')
    parser.add_argument('--infer', action='store_true', help='Autoriza envio apenas do corpus sintético por rotas elegíveis.')
    parser.add_argument('--include-local', action='store_true', help='Inclui rotas loopback já configuradas como comparação.')
    parser.add_argument('--repeats', choices=(1, 2), default=1, type=int)
    parser.add_argument('--max-models', choices=(1, 2, 3), default=2, type=int)
    parser.add_argument('--apply-routing-scores', action='store_true', help='Persiste somente resultados de inferência observados.')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.infer and (args.data_dir is None or not args.data_dir.is_dir()):
        parser.error('--infer requer uma base existente indicada por --data-dir')
    if (args.apply_routing_scores or args.include_local) and not args.infer:
        parser.error('As opções de benchmark exigem --infer')
    with httpx.Client(timeout=8.0, follow_redirects=False, trust_env=False) as client:
        report = discover_public(client)
    if args.infer:
        refresh_cloud_catalog(args.data_dir, probe_configured=False)
        providers, statuses = _candidates(args.data_dir, report['models'], args.include_local, args.max_models)
        with CloudMeter(args.data_dir) as meter:
            before = meter.diagnostics('openrouter', OPENROUTER_LIMITS)
            measured = run_samples(args.data_dir, providers, repeats=args.repeats)
            after = meter.diagnostics('openrouter', OPENROUTER_LIMITS)
        summary = routing_summary(measured)
        can_persist = _benchmark_cost_proven(measured)
        if args.apply_routing_scores and summary['entries'] and can_persist:
            _atomic_write_json(args.data_dir / 'cloud_benchmark_summary.json', summary)
        report.update(mode='authorized_benchmark', configuration_inspected=True,
                      authorized_routes=statuses, benchmark=measured,
                      inference_requests=None,
                      portal_reservations={'before': before, 'after': after},
                      routing_scores_written=bool(args.apply_routing_scores and summary['entries'] and can_persist))
    if args.output:
        _atomic_write_json(args.output, report)
    else:
        print(json.dumps(report, ensure_ascii=True, indent=2))
    failed = report['catalog'].get('http_status') != 200 or report['catalog_row_count'] is None
    if report.get('mode') == 'authorized_benchmark':
        failed = failed or not _benchmark_cost_proven(report.get('benchmark') or {})
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
