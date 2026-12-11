from io import BytesIO
import time
from zipfile import ZipFile

from docx import Document
from openpyxl import load_workbook
import pytest

from sgi.analytics import calculate, enrich_measurements
from sgi.data_intelligence import audit_tabular_dataset, execute_multisource_join
from sgi.goals import ExecutionProfile
from sgi.native_service import Service, _resolve_explicit_rate_mapping


@pytest.mark.parametrize('operation', ['soma', 'média'], ids=['sum', 'average'])
@pytest.mark.parametrize(
    ('first', 'second', 'second_period'),
    [('1 kg', '500 g', '2026-01'), ('1 kg', '5', '2026-02'),
     ('1 kg', '3 min', '2026-02'), ('1', '5 kg', '2026-01')],
    ids=['different_scales', 'missing_label', 'different_dimensions', 'missing_label_first'],
)
def test_series_rejects_mixed_units(operation, first, second, second_period):
    raw = f'Periodo;Producao\n2026-01;{first}\n{second_period};{second}\n'.encode()
    with pytest.raises(ValueError, match=r'Linha 3: Unidades inconsistentes'):
        calculate(raw, 'producao.csv', '', 'Periodo', 'Producao', operation, auto_detect_header=True)


def test_percentage_rejects_inconsistent_numerator_and_denominator_units():
    raw = b'Periodo;Refugo;Producao\n2026-01;5 g;10 kg\n'
    with pytest.raises(ValueError, match=r'Linha 2: Unidades inconsistentes'):
        calculate(
            raw, 'indicadores.csv', '', 'Periodo', 'Refugo', 'percentual', 'Producao',
            auto_detect_header=True,
        )


def test_consistent_units_keep_values_and_period_comparisons():
    raw = b'Periodo;Vazao\n2026-01;4 L\n2026-01;6 l\n2026-02;15 L\n'
    result = calculate(raw, 'medidas.csv', '', 'Periodo', 'Vazao', 'soma', auto_detect_header=True)
    assert result['units_detected'] == ['L']
    assert [item['value'] for item in result['measurements']] == [10, 15]
    assert result['measurements'][1]['mom_pct'] == 50


def test_month_over_month_requires_consecutive_months_including_year_boundary():
    source = [
        {'period': '2025-12', 'value': 10}, {'period': '2026-01', 'value': 15},
        {'period': '2026-04', 'value': 12}, {'period': '2026-05', 'value': 18},
    ]
    result = enrich_measurements(source)
    assert [item['mom_pct'] for item in result] == [None, 50, None, 50]
    assert [item['mom_abs'] for item in result] == [None, 5, None, 6]


def test_key_based_cross_reference_does_not_imply_month_over_month():
    result = enrich_measurements([{'period': 'POSTO-01', 'value': 10}, {'period': 'POSTO-02', 'value': 20}])
    assert [item['mom_pct'] for item in result] == [None, None]


def test_key_cross_reference_preserves_target_and_semantics_for_export(monkeypatch):
    from types import SimpleNamespace
    from zipfile import ZipFile
    import sgi.data_exports as data_exports
    import sgi.data_visuals as data_visuals
    import sgi.enterprise_memory as enterprise_memory
    import sgi.native_exports as native_exports

    source_a = audit_tabular_dataset(
        b'Setor;Retrabalhos\nMontagem;2\nUsinagem;6\n', 'setores.csv'
    )
    source_b = audit_tabular_dataset(
        b'Setor;Lotes\nMontagem;100\nUsinagem;100\n', 'lotes.csv'
    )
    result = execute_multisource_join(
        [source_a, source_b],
        join_spec={
            'key_col_a': 'Setor', 'key_col_b': 'Setor',
            'value_col_a': 'Retrabalhos', 'value_col_b': 'Lotes',
            'operation': 'percentual', 'join_mode': 'key',
            'target': 3.0, 'higher_is_better': False,
        },
    )
    assert result['target'] == 3.0
    assert result['higher_is_better'] is False

    base = BytesIO()
    with ZipFile(base, 'w'):
        pass
    monkeypatch.setattr(enterprise_memory, 'artifacts', lambda *_args: {})
    monkeypatch.setattr(native_exports, 'export_bundle', lambda *_args: base.getvalue())
    monkeypatch.setattr(data_exports, 'cruzamento_dados_xlsx', lambda *_args, **_kwargs: b'x')
    monkeypatch.setattr(data_exports, 'cruzamento_dados_docx', lambda *_args, **_kwargs: b'd')
    monkeypatch.setattr(data_visuals, 'render_data_quality_png', lambda *_args, **_kwargs: b'q')
    captured = {}

    def capture_dashboard(_measurements, **kwargs):
        captured.update(kwargs)
        return b'p'

    monkeypatch.setattr(data_visuals, 'render_bi_dashboard_png', capture_dashboard)
    job = SimpleNamespace(
        id=1,
        results=[{'tool': 'cruzamento_dados', 'data': result}],
    )
    company = SimpleNamespace(id=1, name='Empresa sintética')
    native_exports.export_desktop(None, job, company)

    assert captured['join_mode'] == 'key'
    assert captured['target'] == 3.0
    assert captured['higher_is_better'] is False


def test_key_join_never_reports_alphabetical_order_as_a_trend():
    from docx import Document
    from sgi.data_exports import cruzamento_dados_docx, cruzamento_dados_xlsx

    source_a = audit_tabular_dataset(
        b'Setor;Retrabalhos\nAlfa;11\nBeta;101\n', 'retrabalhos.csv'
    )
    source_b = audit_tabular_dataset(
        b'Setor;Lotes\nAlfa;100\nBeta;100\n', 'lotes.csv'
    )
    result = execute_multisource_join(
        [source_a, source_b],
        join_spec={
            'key_col_a': 'Setor', 'key_col_b': 'Setor',
            'value_col_a': 'Retrabalhos', 'value_col_b': 'Lotes',
            'operation': 'percentual', 'join_mode': 'key',
        },
    )

    assert result['trend'] is None
    workbook = load_workbook(BytesIO(cruzamento_dados_xlsx(result)), read_only=True, data_only=True)
    try:
        subtitle = workbook['Série Calculada']['A2'].value
    finally:
        workbook.close()
    report = Document(BytesIO(cruzamento_dados_docx(result)))
    report_text = '\n'.join(
        [paragraph.text for paragraph in report.paragraphs]
        + [cell.text for table in report.tables for row in table.rows for cell in row.cells]
    )
    assert 'Tendência: crescente' not in subtitle
    assert 'não aplicável' in subtitle.casefold()
    assert 'Tendência: crescente' not in report_text
    assert 'não aplicável' in report_text.casefold()


@pytest.mark.parametrize(
    ('rows_b', 'message'),
    [('2026-01;2 kg\n2026-01;500\n', r'Fonte B.csv.*B3.*sem unidade'),
     ('2026-01;2\n', r'Unidades incompatíveis entre fontes.*sem unidade')],
    ids=['partly_unlabelled_column', 'unlabelled_source'],
)
def test_cross_source_calculation_does_not_infer_missing_units(rows_b, message):
    source_a = audit_tabular_dataset(b'Periodo;Peso\n2026-01;500 g\n', 'Fonte A.csv')
    source_b = audit_tabular_dataset(('Periodo;Peso\n' + rows_b).encode(), 'Fonte B.csv')
    with pytest.raises(ValueError, match=message):
        execute_multisource_join([source_a, source_b], join_spec={
            'key_col_a': 'Periodo', 'key_col_b': 'Periodo', 'operation': 'soma',
        })


@pytest.mark.parametrize(
    ('operation', 'expected', 'expected_unit'),
    [('percentual', 20, '%'), ('razao', 0.2, 'índice'), ('soma', 3000, 'g')],
    ids=['percentage', 'ratio', 'sum'],
)
def test_cross_source_calculation_converts_all_compatible_scales(operation, expected, expected_unit):
    source_a = audit_tabular_dataset(b'Periodo;Peso\n2026-01;500 g\n', 'Fonte A.csv')
    source_b = audit_tabular_dataset(b'Periodo;Peso\n2026-01;2 kg\n2026-01;0,5 kg\n2026-01;0 t\n', 'Fonte B.csv')
    result = execute_multisource_join([source_a, source_b], join_spec={
        'key_col_a': 'Periodo', 'key_col_b': 'Periodo', 'operation': operation,
    })
    assert result['measurements'][0]['value'] == pytest.approx(expected)
    assert result['unit'] == expected_unit


@pytest.mark.parametrize(
    ('operation', 'expected', 'expected_unit'),
    [('soma', 1003, 'kg'), ('diferenca', 999, 'kg'), ('razao', 500.5, 'índice')],
    ids=['sum', 'difference', 'ratio'],
)
def test_cross_source_calculation_uses_common_scale_when_both_columns_mix_units(operation, expected, expected_unit):
    source_a = audit_tabular_dataset(b'Periodo;Peso\n2026-01;1 kg\n2026-01;1 t\n', 'Fonte A.csv')
    source_b = audit_tabular_dataset(b'Periodo;Peso\n2026-01;1000 g\n2026-01;1 kg\n', 'Fonte B.csv')
    result = execute_multisource_join([source_a, source_b], join_spec={
        'key_col_a': 'Periodo', 'key_col_b': 'Periodo', 'operation': operation,
    })
    assert result['measurements'][0]['value'] == pytest.approx(expected)
    assert result['unit'] == expected_unit


@pytest.mark.parametrize('side', ['a', 'b'], ids=['source_a', 'source_b'])
def test_cross_source_calculation_rejects_misspelled_explicit_value_column(side):
    raw = b'Periodo;Volume;Peso\n2026-01;100;2\n'
    datasets = [audit_tabular_dataset(raw, name) for name in ('Fonte A.csv', 'Fonte B.csv')]
    specification = {
        'key_col_a': 'Periodo', 'key_col_b': 'Periodo', 'operation': 'soma',
        'value_col_a': 'Peso', 'value_col_b': 'Peso',
    }
    specification[f'value_col_{side}'] = 'Pesoo'
    with pytest.raises(ValueError, match='coluna numérica "Pesoo"'):
        execute_multisource_join(datasets, join_spec=specification)


def _inspection_csv(path, *, extra_period=False):
    if extra_period:
        content = 'Data;Periodo;Reprovadas;Inspecionadas\n2026-01;2026-01;1;10\n'
    else:
        content = 'Periodo;Reprovadas;Inspecionadas\n2026-01;1;10\n2026-01;4;20\n2026-02;3;10\n'
    path.write_text(content, encoding='utf-8')
    return path


@pytest.mark.parametrize(
    'request_case',
    [
        ('Calcular taxa de Reprovadas sobre Inspecionadas', True),
        ('Calcule a taxa de Reprovadas sobre Inspecionadas', True),
        ('Audite a taxa de acidentes. Calcule taxa de Reprovadas sobre Inspecionadas.', False),
        ('Audite a taxa de acidentes no relatório e calcule taxa de Reprovadas sobre Inspecionadas.', False),
        ('Calcule taxa de Reprovadas sobre Inspecionadas e apure um 5W2H.', False),
        ('Calcule taxa de Reprovadas sobre Inspecionadas e inspecione o relatório.', False),
    ],
    ids=['direct-formula', 'with-article', 'after-audit-clause', 'after-audit-conjunction', 'followed-by-apure', 'followed-by-inspecione'],
)
def test_natural_request_calculates_explicit_rate_using_exact_spreadsheet_columns(tmp_path, request_case):
    request_text, rate_only = request_case
    svc = Service(tmp_path / 'portal')
    try:
        company = svc.add_company('Operação sintética QA')
        source = _inspection_csv(tmp_path / 'inspecoes.csv')
        doc = svc.import_file(company, source, execution_profile=ExecutionProfile.SYMBOLIC)
        started = svc.start_cooperative_work(
            company, request_text, [doc],
            execution_profile=ExecutionProfile.SYMBOLIC,
        )
        assert not started['needs_input']
        assert 'indicadores' in started['plan']['deliverables']
        if rate_only:
            assert 'bi_auto' not in started['plan']['deliverables']
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            job = next(item for item in svc.jobs(company) if item['id'] == started['job_id'])
            if job['status'] not in ('na fila', 'executando'):
                break
            time.sleep(0.05)
        result = next(item['data'] for item in job['results'] if item['tool'] == 'indicadores')
        assert result['document_id'] == doc
        assert result['mapping']['operation'] == 'percentual'
        assert result['mapping']['value_col'] == 'Reprovadas'
        assert result['mapping']['denominator_col'] == 'Inspecionadas'
        assert [item['value'] for item in result['measurements']] == pytest.approx([100 * 5 / 30, 30])
        assert result['measurements'][0]['coordinates']['columns'] == ['A', 'B', 'C']
    finally:
        svc.close()


@pytest.mark.parametrize('case', ['duplicate_source', 'duplicate_period', 'missing_column', 'missing_denominator'])
def test_natural_rate_request_requires_clarification_instead_of_guessing(tmp_path, case):
    svc = Service(tmp_path / 'portal')
    try:
        company = svc.add_company('Operação sintética QA')
        source = _inspection_csv(tmp_path / 'inspecoes.csv', extra_period=case == 'duplicate_period')
        docs = [svc.import_file(company, source, execution_profile=ExecutionProfile.SYMBOLIC)]
        if case == 'duplicate_source':
            second = tmp_path / 'inspecoes-2.csv'
            second.write_bytes(source.read_bytes().replace(b'4;20', b'5;20'))
            docs.append(svc.import_file(company, second, execution_profile=ExecutionProfile.SYMBOLIC))
        request = 'Calcular taxa de Reprovadas sobre Inspecionadas'
        if case == 'missing_column':
            request = 'Calcular taxa de Reparadas sobre Inspecionadas'
        elif case == 'missing_denominator':
            request = 'Calcule taxa de rejeição mensal da planilha'
        started = svc.start_cooperative_work(company, request, docs, execution_profile=ExecutionProfile.SYMBOLIC)
        assert started['job_id'] is None
        assert started['needs_input']
        assert any(q['key'] == 'indicator_mapping' for q in started['plan']['indispensable_questions'])
    finally:
        svc.close()


@pytest.mark.parametrize(
    'request_text',
    [
        'Audite a taxa de acidentes no relatório',
        'Audite a taxa de acidentes no relatório e gere um 5W2H.',
        'Audite a taxa de acidentes e a taxa de afastamentos no relatório.',
        'Gere um 5W2H para a taxa de acidentes já medida.',
    ],
    ids=['simple-mention', 'other-followup-deliverable', 'multiple-audit-mentions', 'deliverable-before-incidental-rate'],
)
def test_incidental_rate_mentions_during_audit_do_not_trigger_rate_mapping(tmp_path, request_text):
    assert _resolve_explicit_rate_mapping(
        request_text, [], tmp_path,
    ) is None


@pytest.mark.parametrize(
    'second_deliverable',
    [
        'Gere também um painel BI geral da planilha.',
        'Gere indicadores adicionais de desempenho.',
    ],
    ids=['explicit-dashboard', 'additional-performance-indicators'],
)
def test_compound_rate_and_bi_request_keeps_both_deliverables_and_exact_mapping(tmp_path, second_deliverable):
    svc = Service(tmp_path / 'compound-rate')
    try:
        company = svc.add_company('Operação sintética QA')
        source = tmp_path / 'inspecoes.csv'
        source.write_text(
            'Periodo;Reprovadas;Inspecionadas;Volume\n'
            '2026-01;1;10;12\n2026-02;3;10;18\n',
            encoding='utf-8',
        )
        doc = svc.import_file(company, source, execution_profile=ExecutionProfile.SYMBOLIC)
        request = 'Calcule taxa de Reprovadas sobre Inspecionadas. ' + second_deliverable
        started = svc.start_cooperative_work(
            company, request, [doc], execution_profile=ExecutionProfile.SYMBOLIC,
        )

        assert not started['needs_input']
        assert 'indicadores' in started['plan']['deliverables']
        assert 'bi_auto' in started['plan']['deliverables']
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            job = next(item for item in svc.jobs(company) if item['id'] == started['job_id'])
            if job['status'] not in ('na fila', 'executando'):
                break
            time.sleep(0.05)
        assert job['status'] == 'aguardando revisão', job
        rate = next(item['data'] for item in job['results'] if item['tool'] == 'indicadores')
        assert rate['mapping']['value_col'] == 'Reprovadas'
        assert rate['mapping']['denominator_col'] == 'Inspecionadas'

        target = tmp_path / 'compound-delivery.zip'
        svc.export(company, started['job_id'], target, technical=False)
        with ZipFile(target) as package:
            names = package.namelist()
            assert any(name.endswith('/painel-bi.xlsx') for name in names)
            assert any(name.endswith('/dashboard-bi.png') for name in names)
            assert len(names) == len(set(names))
    finally:
        svc.close()


@pytest.mark.parametrize(
    'request_text',
    [
        'Calcule taxa de Reprovadas sobre Inspecionadas e taxa de Retrabalho sobre Produzidas.',
        'Calcule a taxa de Reprovadas sobre Inspecionadas e a taxa de Retrabalho sobre Produzidas.',
        'Calcule a taxa de Reprovadas sobre Inspecionadas. Calcule também a taxa de Retrabalho sobre Produzidas.',
    ],
    ids=['coordinated-rates', 'coordinated-rates-with-articles', 'repeated-action-with-tambem'],
)
def test_multiple_explicit_rates_require_separate_confirmation_instead_of_silent_omission(tmp_path, request_text):
    svc = Service(tmp_path / 'multiple-rates')
    try:
        company = svc.add_company('Operação sintética QA')
        source = tmp_path / 'multipas_taxas.csv'
        source.write_text(
            'Periodo;Reprovadas;Inspecionadas;Retrabalho;Produzidas\n'
            '2026-01;1;10;2;20\n',
            encoding='utf-8',
        )
        doc = svc.import_file(company, source, execution_profile=ExecutionProfile.SYMBOLIC)
        started = svc.start_cooperative_work(
            company,
            request_text,
            [doc], execution_profile=ExecutionProfile.SYMBOLIC,
        )
        assert started['job_id'] is None
        question = next(
            item for item in started['plan']['indispensable_questions']
            if item['key'] == 'indicator_mapping'
        )
        assert 'mais de uma taxa' in question['reason'].casefold()
        assert svc.jobs(company) == []
    finally:
        svc.close()


def test_bi_dashboard_exports_only_valid_series_from_mixed_input(tmp_path):
    svc = Service(tmp_path / 'portal')
    try:
        company = svc.add_company('Operação sintética QA')
        csv = tmp_path / 'inspecoes.csv'
        csv.write_text(
            'Periodo;Peso;Inspecoes\n2026-01;1 kg;3\n2026-01;500 g;5\n2026-02;10 kg;10\n',
            encoding='utf-8',
        )
        doc = svc.import_file(company, csv, execution_profile=ExecutionProfile.SYMBOLIC)
        jid = svc.create_job(
            company, 'dados', 'Calcular indicadores de inspeção e peso', [doc],
            deliverables=['bi_auto'], execution_profile=ExecutionProfile.SYMBOLIC, research=False,
        )
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            job = next(item for item in svc.jobs(company) if item['id'] == jid)
            if job['status'] not in ('na fila', 'executando'):
                break
            time.sleep(0.05)
        assert job['status'] == 'aguardando revisão', job
        data = next(item['data'] for item in job['results'] if item['tool'] == 'bi_auto')
        assert {series['column'] for series in data['series']} == {'Inspecoes'}
        assert any(
            issue['column'] == 'Peso' and 'Unidades inconsistentes' in issue['reason']
            for issue in data['issues']
        )
        target = tmp_path / 'entregaveis.zip'
        svc.export(company, jid, target, technical=False)
        with ZipFile(target) as package:
            path = next(name for name in package.namelist() if name.endswith('/painel-bi.xlsx'))
            with BytesIO(package.read(path)) as raw_workbook:
                workbook = load_workbook(raw_workbook, read_only=True, data_only=True)
                try:
                    cells = [cell for sheet in workbook for row in sheet.values for cell in row]
                    assert 'Pendências dos dados' in workbook.sheetnames
                    alerts = list(workbook['Pendências dos dados'].values)
                finally:
                    workbook.close()
            docx_path = next(name for name in package.namelist() if name.endswith('/relatorio-bi.docx'))
            report = Document(BytesIO(package.read(docx_path)))
            report_alerts = [cell.text for table in report.tables for row in table.rows for cell in row.cells]
        assert 'Inspecoes (soma)' in cells
        assert 8 in cells  # Independent check: January = 3 + 5 inspections.
        assert 'Peso (soma)' not in cells and 501 not in cells
        assert any('Peso' in row and 'Padronize os valores' in row[-1] for row in alerts[1:])
        assert any('Padronize os valores' in alert for alert in report_alerts)
    finally:
        svc.close()
